# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""`TransporteSefinNacional` contra um servidor HTTPS local que **exige** certificado de cliente.

O servidor é de verdade (TLS, HTTP e quedas), porque é na costura com o `requests` que uma falha de rede vira desfecho
errado; um dublê da sessão devolveria a exceção que o teste imaginasse. Só o endereço da Sefin é trocado.

Prova o mecanismo, não o contrato: os nomes dos campos do JSON são os de `sefin_nacional.py`, e a Sefin não foi chamada.
"""

import http.server
import ipaddress
import json
import pathlib
import socket
import ssl
import tempfile
import threading
import traceback
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from erpnext_brasil.fiscal.documento import sefin_nacional as sefin
from erpnext_brasil.fiscal.documento.porta_nfse import (
	DesfechoIncerto,
	NadaEnviado,
	SefinRecusou,
	TransporteNfse,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.tests.test_sefin_nacional import (
	ASSINADA,
	CHAVE,
	DPS,
	ID_DPS,
	REJEICAO,
	com_evento,
	com_eventos,
	com_nota,
	evento,
)

try:
	import requests
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes
	from cryptography.hazmat.primitives.asymmetric import rsa
	from cryptography.hazmat.primitives.serialization import (
		BestAvailableEncryption,
		Encoding,
		NoEncryption,
		PrivateFormat,
		pkcs12,
	)
	from cryptography.x509.oid import NameOID

	TEM_DEPENDENCIAS = True
except ImportError:
	TEM_DEPENDENCIAS = False

SENHA = "senha-secreta-do-a1"
PEDIDO = {
	"pedRegEvento": {
		"infPedReg": {"@Id": f"PRE{CHAVE}101101", "tpAmb": "2", "chNFSe": CHAVE},
		"Signature": {"SignatureValue": "x"},
	}
}


def _certificado(nome):
	chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	titular = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nome)])
	agora = datetime.now(timezone.utc)

	return chave, (
		x509.CertificateBuilder()
		.subject_name(titular)
		.issuer_name(titular)
		.public_key(chave.public_key())
		.serial_number(x509.random_serial_number())
		.not_valid_before(agora - timedelta(days=1))
		.not_valid_after(agora + timedelta(days=30))
		.add_extension(
			x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False
		)
		.add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
		.sign(chave, hashes.SHA256())
	)


def _pem(chave):
	return chave.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())


def _pfx(chave, certificado):
	return pkcs12.serialize_key_and_certificates(
		b"a1", chave, certificado, None, BestAvailableEncryption(SENHA.encode())
	)


class _Atendente(http.server.BaseHTTPRequestHandler):
	def _atender(self):
		corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
		titular = dict(campo[0] for campo in self.connection.getpeercert()["subject"])
		self.server.pedidos.append((self.command, self.path, corpo, titular["commonName"]))

		if self.server.resposta is None:
			self.close_connection = True
			return

		status, resposta = self.server.resposta
		self.send_response(status)
		self.send_header("Content-Length", str(len(resposta) + self.server.falta))
		if status == 302:
			self.send_header("Location", "/outro")
		self.end_headers()
		self.wfile.write(resposta)

		if self.server.falta:
			self.close_connection = True

	do_GET = do_POST = _atender

	def log_message(self, *_args):
		pass


class _Servidor(http.server.ThreadingHTTPServer):
	daemon_threads = True

	def handle_error(self, *_args):
		"""Aperto de mão recusado é o que alguns testes provocam."""


@unittest.skipUnless(TEM_DEPENDENCIAS, "requer requests e cryptography, disponíveis no bench")
class TestContraServidorTls(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		pasta = tempfile.TemporaryDirectory()
		cls.addClassCleanup(pasta.cleanup)
		base = pathlib.Path(pasta.name)

		chave_servidor, certificado_servidor = _certificado("Servidor de Teste")
		cls.chave_cliente, cls.certificado_cliente = _certificado("Empresa de Teste")
		cls.pfx = _pfx(cls.chave_cliente, cls.certificado_cliente)
		cls.confiavel = base / "servidor.pem"
		cls.confiavel.write_bytes(certificado_servidor.public_bytes(Encoding.PEM))
		(base / "servidor.key").write_bytes(_pem(chave_servidor))
		(base / "cliente.pem").write_bytes(cls.certificado_cliente.public_bytes(Encoding.PEM))

		contexto = cls.contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
		contexto.load_cert_chain(cls.confiavel, base / "servidor.key")
		contexto.load_verify_locations(base / "cliente.pem")
		contexto.verify_mode = ssl.CERT_REQUIRED

		cls.servidor = _Servidor(("127.0.0.1", 0), _Atendente)
		# O aperto de mão fica para a thread de cada conexão: na aceitação, um recusado travaria os seguintes.
		cls.servidor.socket = contexto.wrap_socket(
			cls.servidor.socket, server_side=True, do_handshake_on_connect=False
		)
		threading.Thread(
			target=cls.servidor.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
		).start()
		cls.addClassCleanup(cls.servidor.server_close)
		cls.addClassCleanup(cls.servidor.shutdown)

	def setUp(self):
		self.servidor.pedidos = []
		self.servidor.falta = 0
		self.apontar(f"https://127.0.0.1:{self.servidor.server_port}")

	def apontar(self, endereco):
		troca = patch.dict(sefin._ENDERECOS, {"2": endereco})
		troca.start()
		self.addCleanup(troca.stop)

	def transporte(self, pfx=None, confiar=True):
		from erpnext_brasil.integracao.transporte_nfse import TransporteSefinNacional

		sessao = requests.Session()
		sessao.trust_env = False
		sessao.verify = str(self.confiavel) if confiar else True
		self.addCleanup(sessao.close)

		return TransporteSefinNacional(pfx or self.pfx, SENHA, "2", sessao=sessao)

	def responder(self, status, corpo=b""):
		self.servidor.resposta = (status, corpo)

	def test_satisfaz_a_porta(self):
		with self.transporte() as transporte:
			self.assertIsInstance(transporte, TransporteNfse)

	def test_autorizada_com_o_certificado_da_empresa(self):
		self.responder(201, com_nota())

		with self.transporte() as transporte:
			resposta = transporte.enviar_dps(ASSINADA)

		self.assertEqual(resposta.nota.chave, CHAVE)
		((metodo, rota, corpo, titular),) = self.servidor.pedidos
		self.assertEqual((metodo, rota, titular), ("POST", "/nfse", "Empresa de Teste"))
		self.assertEqual(
			sefin.descompactar(json.loads(corpo)["dpsXmlGZipB64"]), para_xml(ASSINADA, declaracao=True)
		)

	def test_rejeitada(self):
		self.responder(400, json.dumps(REJEICAO).encode())

		with self.transporte() as transporte:
			self.assertEqual(transporte.enviar_dps(ASSINADA).erros[0].codigo, "E0037")

	def test_consultas_e_evento(self):
		with self.transporte() as transporte:
			self.responder(200, com_nota())
			self.assertEqual(transporte.consultar_nfse(CHAVE).id_dps, ID_DPS)
			self.responder(200, json.dumps({"chaveAcesso": CHAVE}).encode())
			self.assertEqual(transporte.consultar_dps(ID_DPS), CHAVE)
			self.responder(201, com_evento())
			self.assertTrue(transporte.enviar_evento(CHAVE, PEDIDO).registrado)
			self.responder(200, com_eventos(evento()))
			self.assertEqual(transporte.consultar_evento(CHAVE, "101101").xml, evento())

		self.assertEqual(
			[pedido[:2] for pedido in self.servidor.pedidos],
			[
				("GET", f"/nfse/{CHAVE}"),
				("GET", f"/dps/{ID_DPS}"),
				("POST", f"/nfse/{CHAVE}/eventos"),
				("GET", f"/nfse/{CHAVE}/eventos/101101/1"),
			],
		)

	def test_queda_depois_do_envio_e_incerta_e_nao_se_repete(self):
		for nome, resposta, falta in (
			("sem resposta", None, 0),
			("resposta pela metade", (201, com_nota()), 50),
			("fora do ar", (503, b"<html></html>"), 0),
		):
			with self.subTest(nome), self.transporte() as transporte:
				self.servidor.pedidos = []
				self.servidor.resposta, self.servidor.falta = resposta, falta

				with self.assertRaises(DesfechoIncerto):
					transporte.enviar_dps(ASSINADA)

				self.assertEqual(len(self.servidor.pedidos), 1)

	def test_tempo_de_resposta_esgotado_e_incerto(self):
		liberar = threading.Event()
		self.addCleanup(liberar.set)
		self.responder(201, com_nota())

		with (
			patch.object(_Atendente, "send_response", lambda *_: liberar.wait(10)),
			patch("erpnext_brasil.integracao.transporte_nfse._ESPERA", (5, 0.3)),
			self.transporte() as transporte,
			self.assertRaisesRegex(DesfechoIncerto, "ReadTimeout"),
		):
			transporte.enviar_dps(ASSINADA)

	def test_sem_conexao_nada_saiu(self):
		self.apontar("https://127.0.0.1:1")

		with self.transporte() as transporte, self.assertRaises(NadaEnviado):
			transporte.enviar_dps(ASSINADA)

	def test_nome_que_nao_resolve_ou_conexao_que_nao_abre(self):
		for falha in (socket.gaierror(11001, "x"), TimeoutError("x")):
			with (
				self.subTest(type(falha).__name__),
				patch("socket.getaddrinfo", side_effect=falha),
				self.transporte() as transporte,
				self.assertRaises(NadaEnviado),
			):
				transporte.enviar_dps(ASSINADA)

	def test_servidor_em_que_nao_se_confia_nao_recebe_a_nota(self):
		with (
			self.transporte(confiar=False) as transporte,
			self.assertRaisesRegex(NadaEnviado, "certificado do servidor"),
		):
			transporte.enviar_dps(ASSINADA)

		self.assertEqual(self.servidor.pedidos, [])

	def test_certificado_recusado_no_aperto_de_mao(self):
		self.addCleanup(setattr, self.contexto, "maximum_version", self.contexto.maximum_version)
		self.contexto.maximum_version = ssl.TLSVersion.TLSv1_2

		with (
			self.transporte(_pfx(*_certificado("Desconhecida"))) as transporte,
			self.assertRaisesRegex(SefinRecusou, "certificado da empresa"),
		):
			transporte.enviar_dps(ASSINADA)

		self.assertEqual(self.servidor.pedidos, [])

	def test_certificado_recusado_no_tls_1_3(self):
		"""A recusa só chega depois do envio, e o alerta pode se perder na queda: aí vale o incerto, que é seguro."""
		with (
			self.transporte(_pfx(*_certificado("Desconhecida"))) as transporte,
			self.assertRaises((SefinRecusou, DesfechoIncerto)),
		):
			transporte.enviar_dps(ASSINADA)

		self.assertEqual(self.servidor.pedidos, [])

	def test_redirecionamento_nao_e_seguido(self):
		self.responder(302)

		with self.transporte() as transporte, self.assertRaises(SefinRecusou):
			transporte.enviar_dps(ASSINADA)

		self.assertEqual(len(self.servidor.pedidos), 1)

	def test_o_que_nao_pode_sair_nem_conecta(self):
		with self.transporte() as transporte, self.assertRaises(NadaEnviado):
			transporte.enviar_dps(DPS)

		self.assertEqual(self.servidor.pedidos, [])

	def test_o_erro_nao_leva_segredo_nem_dado_do_tomador(self):
		segredos = {
			"senha": SENHA,
			"chave": _pem(self.chave_cliente).decode().splitlines()[1],
			"certificado": self.certificado_cliente.public_bytes(Encoding.PEM).decode().splitlines()[1],
			"CPF do tomador": ASSINADA["DPS"]["infDPS"]["toma"]["CPF"],
			"DPS enviada": sefin.compactar(para_xml(ASSINADA, declaracao=True))[:60],
		}

		def cair():
			self.servidor.resposta = None

		for nome, preparar, confiar in (
			("queda", cair, True),
			("acesso negado", lambda: self.responder(403), True),
			("servidor não confiável", cair, False),
			("sem conexão", lambda: self.apontar("https://127.0.0.1:1"), True),
		):
			preparar()

			with self.subTest(nome), self.transporte(confiar=confiar) as transporte:
				with self.assertRaises(Exception) as contexto:
					transporte.enviar_dps(ASSINADA)

				texto = "".join(traceback.format_exception(contexto.exception)) + repr(vars(transporte))

				for segredo, valor in segredos.items():
					self.assertNotIn(valor, texto, segredo)

	def test_a_chave_some_do_disco_mesmo_com_erro(self):
		self.servidor.resposta = None

		with self.assertRaises(DesfechoIncerto), self.transporte() as transporte:
			arquivo = transporte._tls.chave
			self.assertTrue(arquivo.exists())
			transporte.enviar_dps(ASSINADA)

		self.assertFalse(arquivo.exists())

	def test_ambiente_desconhecido_e_sessao_propria(self):
		from erpnext_brasil.integracao.transporte_nfse import TransporteSefinNacional

		with self.assertRaises(NadaEnviado):
			TransporteSefinNacional(self.pfx, SENHA, "producao")

		self.apontar("https://127.0.0.1:1")

		with TransporteSefinNacional(self.pfx, SENHA, "2") as transporte:
			with self.assertRaises(NadaEnviado):
				transporte.consultar_dps(ID_DPS)

		self.assertIsNone(transporte._sessao)


if __name__ == "__main__":
	unittest.main()
