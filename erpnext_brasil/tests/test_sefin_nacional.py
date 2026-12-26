# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O contrato REST da Sefin Nacional: endereços, corpo do envio e o que cada resposta quer dizer. Sem rede."""

import base64
import gzip
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from erpnext_brasil.fiscal.documento import sefin_nacional as sefin
from erpnext_brasil.fiscal.documento.dps import NAMESPACE_NFSE, montar_dps
from erpnext_brasil.fiscal.documento.porta import TransporteIndisponivel
from erpnext_brasil.fiscal.documento.porta_nfse import DesfechoIncerto, ErroSefin, NadaEnviado, SefinRecusou
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.tests.test_dps import SIMPLES

DPS, ID_DPS = montar_dps(SIMPLES, "7")
ASSINADA = {"DPS": {**DPS["DPS"], "Signature": {"SignatureValue": "x"}}}
CHAVE = "1100205" + "1" * 43
OUTRA_CHAVE = "1100205" + "2" * 43
REJEICAO = {"erros": [{"Codigo": "E0037", "Descricao": "Município inexistente", "Complemento": "cLocEmi"}]}


def nfse(chave=CHAVE, dps=None, processada_em="2026-12-26T10:31:00-04:00"):
	data = f"<dhProc>{processada_em}</dhProc>" if processada_em else ""

	return (
		f'<NFSe xmlns="{NAMESPACE_NFSE}" versao="1.02"><infNFSe Id="NFS{chave}">{data}'
		f"{para_xml(dps or ASSINADA)}</infNFSe></NFSe>"
	)


def evento(chave=CHAVE):
	return (
		f'<evento xmlns="{NAMESPACE_NFSE}" versao="1.02"><infEvento Id="EVT1"><pedRegEvento versao="1.02">'
		f"<infPedReg><chNFSe>{chave}</chNFSe></infPedReg></pedRegEvento></infEvento></evento>"
	)


def com_nota(xml=None, **outros):
	return json.dumps({"nfseXmlGZipB64": sefin.compactar(xml or nfse()), **outros}).encode()


def com_evento(xml=None):
	return json.dumps({"eventoXmlGZipB64": sefin.compactar(xml or evento())}).encode()


class TestRotas(unittest.TestCase):
	def test_enderecos_oficiais_do_leiaute_1_02(self):
		self.assertEqual(sefin.rota_de_envio("1"), "https://sefin.nfse.gov.br/v2/nfse")
		producao_restrita = "https://sefin.producaorestrita.nfse.gov.br/API/SefinNacional"

		self.assertEqual(sefin.rota_de_envio("2"), f"{producao_restrita}/nfse")
		self.assertEqual(sefin.rota_da_nfse("2", CHAVE), f"{producao_restrita}/nfse/{CHAVE}")
		self.assertEqual(sefin.rota_da_dps("2", ID_DPS), f"{producao_restrita}/dps/{ID_DPS}")
		self.assertEqual(sefin.rota_de_eventos("2", CHAVE), f"{producao_restrita}/nfse/{CHAVE}/eventos")

	def test_o_que_mudaria_a_rota_e_recusado(self):
		for montar in (
			lambda: sefin.rota_de_envio("3"),
			lambda: sefin.rota_da_nfse("2", "../" + CHAVE),
			lambda: sefin.rota_da_nfse("2", ""),
			lambda: sefin.rota_da_dps("2", ID_DPS + "?x=1"),
			lambda: sefin.rota_da_dps("2", None),
		):
			with self.assertRaises(NadaEnviado):
				montar()


class TestCorpo(unittest.TestCase):
	def test_ida_e_volta(self):
		xml = para_xml(ASSINADA, declaracao=True)
		corpo = sefin.corpo_da_dps(ASSINADA, xml, "2")

		self.assertEqual(list(corpo), ["dpsXmlGZipB64"])
		# Aberto pela biblioteca padrão, e não pelo `descompactar` do app.
		self.assertEqual(gzip.decompress(base64.b64decode(corpo["dpsXmlGZipB64"])).decode(), xml)
		self.assertEqual(sefin.descompactar(corpo["dpsXmlGZipB64"]), xml)

	def test_dps_que_nao_pode_sair(self):
		antiga = {"DPS": {**ASSINADA["DPS"], "@versao": "1.01"}}

		for dps, ambiente, trecho in (
			(DPS, "2", "não está assinada"),
			(antiga, "2", "1.02"),
			(ASSINADA, "1", "ambiente"),
		):
			with self.subTest(trecho), self.assertRaisesRegex(NadaEnviado, trecho):
				sefin.corpo_da_dps(dps, "<DPS/>", ambiente)

	def test_pedido_de_evento(self):
		pedido = {
			"pedRegEvento": {
				"infPedReg": {"tpAmb": "2", "chNFSe": CHAVE},
				"Signature": {"SignatureValue": "x"},
			}
		}
		sem_assinatura = {"pedRegEvento": {"infPedReg": pedido["pedRegEvento"]["infPedReg"]}}

		self.assertEqual(
			list(sefin.corpo_do_evento(pedido, "<x/>", CHAVE, "2")), ["pedidoRegistroEventoXmlGZipB64"]
		)

		for arvore, chave, ambiente, trecho in (
			(sem_assinatura, CHAVE, "2", "assinado"),
			(pedido, OUTRA_CHAVE, "2", "outra NFS-e"),
			(pedido, CHAVE, "1", "ambiente"),
		):
			with self.subTest(trecho), self.assertRaisesRegex(NadaEnviado, trecho):
				sefin.corpo_do_evento(arvore, "<x/>", chave, ambiente)

	def test_conteudo_que_nao_abre_ou_e_grande_demais(self):
		for texto in ("???", base64.b64encode(b"texto").decode(), sefin.compactar("x" * 500)[:20]):
			with self.subTest(texto), self.assertRaises(ValueError):
				sefin.descompactar(texto)

		with patch.object(sefin, "_MAXIMO_DESCOMPACTADO", 100):
			self.assertEqual(sefin.descompactar(sefin.compactar("x" * 100)), "x" * 100)

			with self.assertRaisesRegex(ValueError, "limite"):
				sefin.descompactar(sefin.compactar("x" * 101))


class TestRespostaDaDps(unittest.TestCase):
	def ler(self, status, corpo):
		return sefin.ler_resposta_da_dps(status, corpo, ID_DPS)

	def test_autorizada(self):
		resposta = self.ler(201, com_nota(alertas=[{"Codigo": "A1", "Descricao": "Atenção"}]))

		self.assertTrue(resposta.autorizada)
		self.assertEqual((resposta.nota.chave, resposta.nota.id_dps), (CHAVE, ID_DPS))
		self.assertEqual(
			resposta.nota.processada_em, datetime(2026, 12, 26, 10, 31, tzinfo=timezone(timedelta(hours=-4)))
		)
		self.assertEqual(resposta.nota.xml, nfse())
		self.assertEqual(resposta.alertas, (ErroSefin("A1", "Atenção"),))

	def test_a_chave_vem_do_documento_e_nao_do_json(self):
		self.assertEqual(self.ler(201, com_nota(chaveAcesso=OUTRA_CHAVE)).nota.chave, CHAVE)

	def test_rejeitada(self):
		resposta = self.ler(400, json.dumps(REJEICAO).encode())

		self.assertFalse(resposta.autorizada)
		self.assertFalse(resposta.dps_ja_usada)
		self.assertEqual(resposta.erros, (ErroSefin("E0037", "Município inexistente", "cLocEmi"),))
		self.assertEqual(str(resposta.erros[0]), "E0037: Município inexistente (cLocEmi)")

	def test_formas_do_erro(self):
		for corpo, esperado in (
			({"erro": {"codigo": "E1", "descricao": "Um"}}, (ErroSefin("E1", "Um"),)),
			({"erros": [{"codigo": "E1", "mensagem": "Um"}, "solto", {}]}, (ErroSefin("E1", "Um"),)),
			({"erros": [], "erro": {"descricao": "Só texto"}}, (ErroSefin("", "Só texto"),)),
		):
			with self.subTest(corpo):
				self.assertEqual(self.ler(400, json.dumps(corpo).encode()).erros, esperado)

	def test_dps_ja_usada(self):
		self.assertTrue(self.ler(400, b'{"erros": [{"Codigo": "E0014", "Descricao": "x"}]}').dps_ja_usada)

	def test_o_que_nao_prova_nada_e_incerto(self):
		outra_dps = {"DPS": {**ASSINADA["DPS"], "infDPS": montar_dps(SIMPLES, "8")[0]["DPS"]["infDPS"]}}

		for nome, status, corpo in (
			("5xx em HTML", 502, b"<html>Bad Gateway</html>"),
			("5xx com erro", 500, json.dumps(REJEICAO).encode()),
			("408", 408, b""),
			("2xx vazio", 201, b""),
			("2xx sem o XML", 201, json.dumps({"chaveAcesso": CHAVE}).encode()),
			("2xx com erro", 200, json.dumps(REJEICAO).encode()),
			("XML que não abre", 201, b'{"nfseXmlGZipB64": "????"}'),
			("campo de outro tipo", 201, b'{"nfseXmlGZipB64": 5}'),
			("XML malformado", 201, com_nota("<NFSe>")),
			("outro documento", 201, com_nota(para_xml(ASSINADA))),
			("nota de outra DPS", 201, com_nota(nfse(dps=outra_dps))),
			("sem data", 201, com_nota(nfse(processada_em=""))),
			("sem chave", 201, com_nota(nfse(chave="1"))),
			("nota em HTTP 500", 500, com_nota()),
		):
			with self.subTest(nome), self.assertRaises(DesfechoIncerto):
				self.ler(status, corpo)

	def test_o_incerto_conta_o_que_a_sefin_disse(self):
		with self.assertRaisesRegex(DesfechoIncerto, "E0037"):
			self.ler(500, json.dumps(REJEICAO).encode())

	def test_barrada_sem_processar(self):
		for status, trecho in (
			(302, "302"),
			(401, "certificado"),
			(403, "certificado"),
			(404, "404"),
			(415, "415"),
			(429, "Aguarde"),
		):
			with self.subTest(status), self.assertRaisesRegex(SefinRecusou, trecho):
				self.ler(status, b"<html></html>")

	def test_todo_desfecho_sem_resposta_e_transporte_indisponivel(self):
		for tipo in (DesfechoIncerto, SefinRecusou, NadaEnviado):
			self.assertTrue(issubclass(tipo, TransporteIndisponivel))


class TestRespostaDoEvento(unittest.TestCase):
	def test_registrado(self):
		resposta = sefin.ler_resposta_do_evento(201, com_evento(), CHAVE)

		self.assertTrue(resposta.registrado)
		self.assertEqual(resposta.xml, evento())

	def test_recusado(self):
		resposta = sefin.ler_resposta_do_evento(400, json.dumps(REJEICAO).encode(), CHAVE)

		self.assertFalse(resposta.registrado)
		self.assertEqual(resposta.erros[0].codigo, "E0037")

	def test_incerto(self):
		for status, corpo in ((201, com_evento(evento(OUTRA_CHAVE))), (201, com_evento(nfse())), (503, b"")):
			with self.subTest(status=status), self.assertRaises(DesfechoIncerto):
				sefin.ler_resposta_do_evento(status, corpo, CHAVE)


class TestConsultas(unittest.TestCase):
	def test_nfse(self):
		self.assertEqual(sefin.ler_consulta_nfse(200, com_nota(), CHAVE).id_dps, ID_DPS)

		with self.assertRaises(DesfechoIncerto):
			sefin.ler_consulta_nfse(200, com_nota(), OUTRA_CHAVE)

	def test_dps(self):
		self.assertEqual(sefin.ler_consulta_dps(200, json.dumps({"chaveAcesso": CHAVE}).encode()), CHAVE)

	def test_so_a_sefin_diz_que_nao_existe(self):
		"""Um 404 em HTML é endereço errado: lido como "não existe", autorizaria emitir outra nota."""
		nao_ha = b'{"erro": {"codigo": "E2401", "descricao": "x"}}'

		self.assertIsNone(sefin.ler_consulta_nfse(404, nao_ha, CHAVE))
		self.assertIsNone(sefin.ler_consulta_dps(404, nao_ha))

		for ler in (lambda *r: sefin.ler_consulta_nfse(*r, CHAVE), sefin.ler_consulta_dps):
			for status, corpo, esperado in (
				(404, b"<html></html>", SefinRecusou),
				(403, b"", SefinRecusou),
				(400, json.dumps(REJEICAO).encode(), SefinRecusou),
				(503, b"", DesfechoIncerto),
				(200, b"{}", DesfechoIncerto),
				(200, b"[]", DesfechoIncerto),
			):
				with self.subTest(status=status, corpo=corpo), self.assertRaises(esperado):
					ler(status, corpo)


if __name__ == "__main__":
	unittest.main()
