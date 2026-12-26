# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O desfecho de cada envio de DPS, com a Sefin trocada por um roteiro.

Teste-âncora: `test_a_nota_de_outra_venda_nao_e_adotada`. O identificador da DPS é só série e número: sem comparar o
conteúdo, a fatura ficaria com a nota de outro cliente.
"""

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from erpnext_brasil.fiscal.documento import desfecho_nfse as desfecho
from erpnext_brasil.fiscal.documento.dps import montar_dps
from erpnext_brasil.fiscal.documento.porta_nfse import (
	DesfechoIncerto,
	ErroSefin,
	NadaEnviado,
	NfseAutorizada,
	RespostaDps,
	SefinRecusou,
)
from erpnext_brasil.tests.test_dps import NORMAL, SIMPLES
from erpnext_brasil.tests.test_sefin_nacional import ASSINADA, CHAVE, ID_DPS, nfse

NOTA = NfseAutorizada(CHAVE, ID_DPS, datetime(2026, 12, 26, tzinfo=timezone.utc), nfse())
OUTRO_CONTEUDO = {
	"DPS": {**ASSINADA["DPS"], "infDPS": {**montar_dps(NORMAL, "7")[0]["DPS"]["infDPS"], "@Id": ID_DPS}}
}
DE_OUTRA_VENDA = NfseAutorizada(CHAVE, ID_DPS, NOTA.processada_em, nfse(dps=OUTRO_CONTEUDO))
REJEICAO = RespostaDps(erros=(ErroSefin("E0037", "Município inexistente"), ErroSefin("E0040", "Outro")))
JA_USADA = RespostaDps(erros=(ErroSefin("E0014", "DPS já utilizada"),))
FALHAS = (NadaEnviado("sem rede"), SefinRecusou("HTTP 403"), DesfechoIncerto("caiu"))

BASE = {"id_dps": ID_DPS, "xml_enviado": "<DPS/>", "mensagem": "x"}
PROVA = {"chave_acesso": CHAVE, "xml_nfse": "<NFSe/>", "autorizada_em": "2026-12-26 10:00:00"}
CANCELADA = {
	"situacao": "Cancelada",
	**PROVA,
	"id_evento_cancelamento": "EVT1",
	"cancelada_em": "2026-12-26 11:00:00",
}


class Sefin:
	"""Cada operação responde o próximo item do seu roteiro. Chamada fora do roteiro é erro."""

	def __init__(self, envio=(), dps=(), nfse=()):
		self.roteiros = {"envio": list(envio), "dps": list(dps), "nfse": list(nfse)}
		self.chamadas = []

	def _responder(self, operacao, recebido):
		self.chamadas.append((operacao, recebido))
		resposta = self.roteiros[operacao].pop(0)

		if isinstance(resposta, Exception):
			raise resposta

		return resposta

	def enviar_dps(self, dps):
		return self._responder("envio", dps)

	def consultar_dps(self, id_dps):
		return self._responder("dps", id_dps)

	def consultar_nfse(self, chave):
		return self._responder("nfse", chave)


class TestPrimeiroEnvio(unittest.TestCase):
	def enviar(self, **roteiro):
		self.sefin = Sefin(**roteiro)

		return desfecho.enviar_dps(self.sefin, ASSINADA)

	def test_autorizada(self):
		resposta = RespostaDps(nota=NOTA, alertas=(ErroSefin("A1", "Atenção"),))
		obtido = self.enviar(envio=[resposta])

		self.assertEqual((obtido.situacao, obtido.nota), ("Autorizada", NOTA))
		self.assertIn("A1: Atenção", obtido.mensagem)

	def test_rejeitada_guarda_todos_os_erros(self):
		obtido = self.enviar(envio=[REJEICAO])

		self.assertEqual((obtido.situacao, obtido.codigo, obtido.nota), ("Rejeitada", "E0037", None))
		self.assertEqual(obtido.mensagem, "E0037: Município inexistente; E0040: Outro")

	def test_falhas(self):
		for falha, situacao in zip(FALHAS, ("Não Processada", "Não Processada", "Pendente"), strict=True):
			with self.subTest(type(falha).__name__):
				obtido = self.enviar(envio=[falha])
				self.assertEqual((obtido.situacao, obtido.mensagem), (situacao, str(falha)))

	def test_dps_ja_usada_recupera_a_nota(self):
		self.assertEqual(self.enviar(envio=[JA_USADA], dps=[CHAVE], nfse=[NOTA]).nota, NOTA)
		self.assertEqual(self.sefin.chamadas[1:], [("dps", ID_DPS), ("nfse", CHAVE)])

	def test_a_nota_de_outra_venda_nao_e_adotada(self):
		obtido = self.enviar(envio=[JA_USADA], dps=[CHAVE], nfse=[DE_OUTRA_VENDA])

		self.assertEqual((obtido.situacao, obtido.nota), ("Rejeitada", None))
		self.assertIn(CHAVE, obtido.mensagem)

	def test_ja_usada_sem_consulta_que_esclareca_fica_pendente(self):
		"""A falha da consulta não é do envio: nem `NadaEnviado` autoriza dizer que a DPS não foi processada."""
		self.assertEqual(self.enviar(envio=[JA_USADA], dps=[None]).situacao, "Pendente")
		self.assertEqual(self.enviar(envio=[JA_USADA], dps=[CHAVE], nfse=[None]).situacao, "Pendente")

		for falha in FALHAS:
			with self.subTest(type(falha).__name__):
				self.assertEqual(self.enviar(envio=[JA_USADA], dps=[falha]).situacao, "Pendente")


class TestRetomada(unittest.TestCase):
	def retomar(self, **roteiro):
		self.sefin = Sefin(**roteiro)

		return desfecho.retomar_dps(self.sefin, ASSINADA)

	def test_a_nota_que_existe_e_adotada_sem_reenviar(self):
		self.assertEqual(self.retomar(dps=[CHAVE], nfse=[NOTA]).nota, NOTA)
		self.assertNotIn("envio", [operacao for operacao, _ in self.sefin.chamadas])

	def test_se_nao_existe_reenvia_a_mesma(self):
		self.assertEqual(self.retomar(dps=[None], envio=[RespostaDps(nota=NOTA)]).situacao, "Autorizada")
		self.assertEqual(self.sefin.chamadas[-1], ("envio", ASSINADA))
		self.assertEqual(self.retomar(dps=[None], envio=[REJEICAO]).situacao, "Rejeitada")

	def test_a_primeira_chegou_entre_a_consulta_e_o_reenvio(self):
		self.assertEqual(self.retomar(dps=[None, CHAVE], envio=[JA_USADA], nfse=[NOTA]).nota, NOTA)

	def test_nenhuma_falha_encerra_a_pendencia(self):
		for falha in FALHAS:
			for nome, roteiro in (
				("na consulta da DPS", {"dps": [falha]}),
				("na consulta da nota", {"dps": [CHAVE], "nfse": [falha]}),
				("no reenvio", {"dps": [None], "envio": [falha]}),
			):
				with self.subTest(nome, falha=type(falha).__name__):
					self.assertEqual(self.retomar(**roteiro).situacao, "Pendente")


class TestComparacao(unittest.TestCase):
	def test_reserializar_nao_muda_o_conteudo(self):
		from lxml import etree

		raiz = etree.fromstring(NOTA.xml.encode())
		etree.indent(raiz)
		indentada = NfseAutorizada(
			CHAVE, ID_DPS, NOTA.processada_em, etree.tostring(raiz, encoding="unicode")
		)

		self.assertNotEqual(indentada.xml, NOTA.xml)
		self.assertTrue(desfecho._e_desta_dps(indentada, ASSINADA))

	def test_um_valor_diferente_ja_e_outra(self):
		inf = {**ASSINADA["DPS"]["infDPS"], "dhEmi": "2026-01-01T00:00:00-03:00"}

		self.assertFalse(desfecho._e_desta_dps(NOTA, {"DPS": {**ASSINADA["DPS"], "infDPS": inf}}))
		self.assertFalse(desfecho._e_desta_dps(NOTA, montar_dps(SIMPLES, "8")[0]))


class TestRegistro(unittest.TestCase):
	def test_validos(self):
		for campos, anterior in (
			({"situacao": "Pendente", "dps_assinada": "{}"}, ""),
			({"situacao": "Autorizada", **PROVA}, "Pendente"),
			({"situacao": "Autorizada", **PROVA}, "Autorizada"),
			(CANCELADA, "Autorizada"),
			(CANCELADA, "Cancelada"),
			({"situacao": "Rejeitada"}, "Pendente"),
			({"situacao": "Não Processada"}, "Pendente"),
		):
			with self.subTest(campos["situacao"], anterior=anterior):
				desfecho.validar_registro_nfse({**BASE, **campos}, anterior)

	def test_invalidos(self):
		autorizada = {"situacao": "Autorizada", **PROVA}

		for campos, anterior, trecho in (
			({"situacao": "Outra"}, "", "situação"),
			({"situacao": "Pendente"}, "", "DPS guardada"),
			({**autorizada, "chave_acesso": "1"}, "", "50 posições"),
			({**autorizada, "chave_acesso": ""}, "", "50 posições"),
			({**autorizada, "xml_nfse": ""}, "", "prova"),
			({**autorizada, "autorizada_em": None}, "", "data"),
			({"situacao": "Rejeitada", "mensagem": ""}, "", "mensagem"),
			({"situacao": "Rejeitada", "xml_enviado": ""}, "", "assinada"),
			({"situacao": "Rejeitada", "id_dps": "DPS1"}, "", "fora do padrão"),
			({"situacao": "Rejeitada", "chave_acesso": CHAVE}, "", "não pode ter"),
			({"situacao": "Rejeitada"}, "Autorizada", "já foi registrado"),
			(autorizada, "Rejeitada", "já foi registrado"),
			({"situacao": "Pendente", "dps_assinada": "{}"}, "Autorizada", "já foi registrado"),
			({**CANCELADA, "id_evento_cancelamento": ""}, "Autorizada", "prova"),
			({**CANCELADA, "cancelada_em": None}, "Autorizada", "prova"),
			({**CANCELADA, "xml_nfse": ""}, "Autorizada", "prova"),
			(CANCELADA, "Rejeitada", "não vira"),
			(CANCELADA, "Pendente", "não vira"),
			(CANCELADA, "", "não vira"),
			(autorizada, "Cancelada", "não vira"),
			({**autorizada, "cancelada_em": "2026-12-26"}, "", "evento de cancelamento"),
		):
			with (
				self.subTest(trecho, situacao=campos["situacao"]),
				self.assertRaisesRegex(desfecho.RegistroNfseInvalido, trecho),
			):
				desfecho.validar_registro_nfse({**BASE, **campos}, anterior)

	def test_o_doctype_oferece_as_mesmas_situacoes(self):
		pasta = Path(__file__).resolve().parents[1] / "registros_fiscais" / "doctype" / "transmissao_nfse"
		campos = json.loads((pasta / "transmissao_nfse.json").read_text(encoding="utf-8"))["fields"]
		(situacao,) = [campo for campo in campos if campo["fieldname"] == "situacao"]

		self.assertEqual(tuple(situacao["options"].split("\n")), desfecho._SITUACOES)


if __name__ == "__main__":
	unittest.main()
