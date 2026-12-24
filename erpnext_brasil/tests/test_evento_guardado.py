# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O XML assinado de cada evento é entregue a quem o guarda antes de a requisição sair.

Teste-âncora: `test_e_entregue_antes_do_envio_e_a_falta_de_resposta_nao_o_perde`. Entregue só com a resposta, o evento
que ficou sem ela seria justamente o que ninguém poderia reconstituir.
"""

import base64
import unittest

from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.evento_mdfe import montar_evento_cancelamento_mdfe
from erpnext_brasil.fiscal.documento.porta import SefazSemResposta
from erpnext_brasil.tests.test_eventos_sefaz_cte import _cancelamento as cancelamento_cte
from erpnext_brasil.tests.test_transporte_sefaz import (
	CHAVE_VALIDA,
	JUSTIFICATIVA_TESTE,
	TEM_DEPENDENCIAS,
	_gerar_pfx,
)

CNPJ = "11222333000181"
SENHA = "senha-que-nao-pode-vazar"


def _chave(modelo: str) -> str:
	return montar_chave("11", "2610", CNPJ, modelo, "1", "7", "1", "12345678")


class SessaoQueCai:
	"""Anota o que já tinha sido entregue quando a requisição saiu, e não responde."""

	def __init__(self, entregues: list[str]):
		self.entregues = entregues
		self.antes: list[str] = []
		self.enviado = ""

	def post(self, url, data, headers, cert, timeout):
		from requests.exceptions import ReadTimeout

		self.antes = list(self.entregues)
		self.enviado = data.decode("utf-8")

		raise ReadTimeout


@unittest.skipUnless(TEM_DEPENDENCIAS, "requer cryptography e requests")
class TestEventoGuardado(unittest.TestCase):
	def setUp(self):
		from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz

		self.entregues: list[str] = []
		self.sessao = SessaoQueCai(self.entregues)
		self.pfx = _gerar_pfx(SENHA)
		self.transporte = TransporteSefaz(self.pfx, SENHA, "RO", CNPJ, "homologacao", sessao=self.sessao)
		self.transporte.ao_assinar = self.entregues.append
		self.addCleanup(self.transporte.fechar)

	def _operacoes(self) -> dict:
		mdfe = montar_evento_cancelamento_mdfe(
			_chave("58"), "111260000000001", JUSTIFICATIVA_TESTE, CNPJ, "2026-10-09T10:00:00-04:00"
		)
		cte = cancelamento_cte(_chave("57"))

		return {
			"NF-e": lambda: self.transporte.cancelar(CHAVE_VALIDA, "135260000000001", JUSTIFICATIVA_TESTE),
			"carta": lambda: self.transporte.corrigir(CHAVE_VALIDA, "Correção do endereço de entrega"),
			"CT-e": lambda: self.transporte.transmitir_evento_cte(cte, _chave("57")),
			"MDF-e": lambda: self.transporte.transmitir_evento_mdfe(mdfe, _chave("58")),
		}

	def test_e_entregue_antes_do_envio_e_a_falta_de_resposta_nao_o_perde(self):
		for documento, enviar in self._operacoes().items():
			with self.subTest(documento):
				self.entregues.clear()
				self.assertRaises(SefazSemResposta, enviar)

				(xml,) = self.sessao.antes
				assinatura = xml.split("<SignatureValue>")[1].split("</SignatureValue>")[0]
				self.assertIn(assinatura, self.sessao.enviado, "o guardado não é o que foi enviado")

	def test_o_xml_guardado_nao_leva_a_chave_privada_nem_a_senha(self):
		from cryptography.hazmat.primitives.serialization import pkcs12

		numeros = pkcs12.load_key_and_certificates(self.pfx, SENHA.encode())[0].private_numbers()
		# Os primos bastam para refazer a chave; o módulo e o expoente públicos podem aparecer no certificado.
		primos = [n.to_bytes((n.bit_length() + 7) // 8, "big") for n in (numeros.p, numeros.q)]

		for documento, enviar in self._operacoes().items():
			with self.subTest(documento):
				self.entregues.clear()
				self.assertRaises(SefazSemResposta, enviar)
				(xml,) = self.entregues

				self.assertNotIn(SENHA, xml)
				self.assertNotIn("PRIVATE KEY", xml)
				self.assertNotIn(base64.b64encode(self.pfx).decode(), xml)

				for trecho in xml.replace(">", "<").split("<"):
					binario = _decodificar(trecho)
					self.assertFalse(any(primo in binario for primo in primos))

	def test_se_a_gravacao_falha_o_erro_sobe_e_nada_e_enviado(self):
		def banco_fora(_xml):
			raise OSError("banco fora do ar")

		self.transporte.ao_assinar = banco_fora

		for documento, enviar in self._operacoes().items():
			with self.subTest(documento):
				self.assertRaisesRegex(OSError, "banco fora do ar", enviar)
				self.assertEqual(self.sessao.enviado, "", "enviou um evento que não ficou guardado")

	def test_sem_quem_guarde_o_envio_segue(self):
		self.transporte.ao_assinar = None
		self.assertRaises(SefazSemResposta, self._operacoes()["NF-e"])


def _decodificar(trecho: str) -> bytes:
	try:
		return base64.b64decode("".join(trecho.split()), validate=True)
	except ValueError:
		return b""


if __name__ == "__main__":
	unittest.main()
