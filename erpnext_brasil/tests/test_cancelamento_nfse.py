# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O desfecho de cada pedido de cancelamento, com a Sefin trocada por um roteiro.

Teste-âncora: `test_ja_vinculado_sem_evento_achado_fica_pendente`. O `E0840` não diz se a nota está cancelada, e a
consulta pode atrasar: qualquer certeza ali seria inventada.
"""

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from erpnext_brasil.fiscal.documento import cancelamento_nfse as cancelamento
from erpnext_brasil.fiscal.documento.evento_nfse import montar_cancelamento
from erpnext_brasil.fiscal.documento.porta_nfse import ErroSefin, EventoRegistrado, RespostaEvento
from erpnext_brasil.tests.test_desfecho_nfse import FALHAS
from erpnext_brasil.tests.test_evento_nfse import DADOS
from erpnext_brasil.tests.test_sefin_nacional import CHAVE, evento

EVENTO = EventoRegistrado(
	f"EVT{CHAVE}101101001", datetime(2026, 12, 26, 19, 1, tzinfo=timezone.utc), evento()
)
REGISTRA = RespostaEvento(evento=EVENTO)
FORA_DO_PRAZO = RespostaEvento(erros=(ErroSefin("E0999", "Prazo encerrado"), ErroSefin("E0998", "Outro")))
JA_VINCULADO = RespostaEvento(erros=(ErroSefin("E0840", "Evento já vinculado"),))
PEDIDO = montar_cancelamento(DADOS)

BASE = {"chave_acesso": CHAVE, "xml_enviado": "<x/>", "mensagem": "x"}
PROVA = {"id_evento": EVENTO.identificador, "registrado_em": "2026-12-26 10:00:00", "xml_evento": "<e/>"}


class SefinDeEventos:
	"""`eventos` é o que a consulta acha por tipo, ou uma falha. `envio` é o roteiro do POST."""

	def __init__(self, envio=(), eventos=None):
		self.envio = list(envio)
		self.eventos = eventos or {}
		self.chamadas = []

	def enviar_evento(self, chave, pedido):
		self.chamadas.append(("envio", pedido))
		return self._devolver(self.envio.pop(0))

	def consultar_evento(self, chave, tipo):
		self.chamadas.append(("consulta", tipo))
		return self._devolver(self.eventos.get(tipo))

	@staticmethod
	def _devolver(resposta):
		if isinstance(resposta, Exception):
			raise resposta

		return resposta


class ComSefin(unittest.TestCase):
	def pedir(self, funcao, **roteiro):
		self.sefin = SefinDeEventos(**roteiro)

		return funcao(self.sefin, CHAVE, PEDIDO)

	def enviar(self, **roteiro):
		return self.pedir(cancelamento.enviar_cancelamento, **roteiro)

	def retomar(self, **roteiro):
		return self.pedir(cancelamento.retomar_cancelamento, **roteiro)


class TestPrimeiroEnvio(ComSefin):
	def test_registrado(self):
		obtido = self.enviar(envio=[REGISTRA])

		self.assertEqual((obtido.situacao, obtido.evento), ("Registrado", EVENTO))
		self.assertEqual(self.sefin.chamadas, [("envio", PEDIDO)])

	def test_recusado_guarda_todos_os_erros(self):
		obtido = self.enviar(envio=[FORA_DO_PRAZO])

		self.assertEqual((obtido.situacao, obtido.codigo, obtido.evento), ("Rejeitado", "E0999", None))
		self.assertEqual(obtido.mensagem, "E0999: Prazo encerrado; E0998: Outro")

	def test_a_nota_cancelada_por_fora_e_descoberta_em_qualquer_recusa(self):
		for resposta in (JA_VINCULADO, FORA_DO_PRAZO):
			for tipo in ("101101", "105102", "105104", "305101"):
				with self.subTest(resposta.erros[0].codigo, tipo=tipo):
					obtido = self.enviar(envio=[resposta], eventos={tipo: EVENTO})
					self.assertEqual((obtido.situacao, obtido.evento), ("Registrado", EVENTO))
					self.assertIn(EVENTO.identificador, obtido.mensagem)

	def test_ja_vinculado_por_pedido_de_analise_nao_cancela(self):
		obtido = self.enviar(envio=[JA_VINCULADO], eventos={"101103": EVENTO})

		self.assertEqual((obtido.situacao, obtido.codigo, obtido.evento), ("Rejeitado", "E0840", None))
		self.assertIn("análise fiscal", obtido.mensagem)

	def test_ja_vinculado_sem_evento_achado_fica_pendente(self):
		for eventos in ({}, *({"101101": falha} for falha in FALHAS)):
			with self.subTest(eventos=eventos):
				obtido = self.enviar(envio=[JA_VINCULADO], eventos=eventos)
				self.assertEqual((obtido.situacao, obtido.evento), ("Pendente", None))

	def test_a_consulta_que_falha_nao_apaga_a_recusa(self):
		for falha in FALHAS:
			with self.subTest(type(falha).__name__):
				obtido = self.enviar(envio=[FORA_DO_PRAZO], eventos={"101101": falha})
				self.assertEqual((obtido.situacao, obtido.codigo), ("Rejeitado", "E0999"))
				self.assertIn("Não foi possível conferir", obtido.mensagem)

	def test_falhas_do_envio(self):
		for falha, situacao in zip(FALHAS, ("Não Processado", "Não Processado", "Pendente"), strict=True):
			with self.subTest(type(falha).__name__):
				obtido = self.enviar(envio=[falha])
				self.assertEqual((obtido.situacao, obtido.mensagem), (situacao, str(falha)))


class TestRetomada(ComSefin):
	def test_o_evento_que_existe_e_adotado_sem_reenviar(self):
		self.assertEqual(self.retomar(eventos={"101101": EVENTO}).evento, EVENTO)
		self.assertEqual(self.sefin.chamadas, [("consulta", "101101")])

	def test_se_nada_e_achado_reenvia_o_mesmo(self):
		self.assertEqual(self.retomar(envio=[REGISTRA]).situacao, "Registrado")
		self.assertEqual(self.sefin.chamadas[-1], ("envio", PEDIDO))
		self.assertEqual(self.retomar(envio=[FORA_DO_PRAZO]).situacao, "Rejeitado")

	def test_nenhuma_falha_encerra_a_pendencia(self):
		for falha in FALHAS:
			for nome, roteiro in (
				("na consulta", {"eventos": {"101101": falha}}),
				("no reenvio", {"envio": [falha]}),
			):
				with self.subTest(nome, falha=type(falha).__name__):
					self.assertEqual(self.retomar(**roteiro).situacao, "Pendente")

	def test_recusa_no_reenvio_sem_consulta_nao_encerra(self):
		"""O pedido anterior pode ter cancelado a nota: a recusa é só do reenvio."""
		sefin = SefinDeEventos(envio=[FORA_DO_PRAZO])
		respostas = [None, None, None, None, FALHAS[0]]
		sefin.consultar_evento = lambda chave, tipo: sefin._devolver(respostas.pop(0))

		self.assertEqual(cancelamento.retomar_cancelamento(sefin, CHAVE, PEDIDO).situacao, "Pendente")
		self.assertEqual(respostas, [])


class TestRegistro(unittest.TestCase):
	def test_validos(self):
		for campos, anterior in (
			({"situacao": "Pendente", "pedido_assinado": "{}"}, ""),
			({"situacao": "Registrado", **PROVA}, "Pendente"),
			({"situacao": "Rejeitado"}, "Pendente"),
			({"situacao": "Não Processado"}, "Pendente"),
		):
			with self.subTest(campos["situacao"]):
				cancelamento.validar_registro_de_evento({**BASE, **campos}, anterior)

	def test_invalidos(self):
		registrado = {"situacao": "Registrado", **PROVA}

		for campos, anterior, trecho in (
			({"situacao": "Outra"}, "", "situação"),
			({"situacao": "Pendente"}, "", "pedido guardado"),
			({**registrado, "id_evento": ""}, "", "prova"),
			({**registrado, "registrado_em": None}, "", "prova"),
			({**registrado, "xml_evento": ""}, "", "prova"),
			({"situacao": "Rejeitado", "id_evento": "EVT1"}, "", "não pode ter"),
			({"situacao": "Rejeitado", "mensagem": ""}, "", "mensagem"),
			({"situacao": "Rejeitado", "xml_enviado": ""}, "", "assinado"),
			({"situacao": "Rejeitado", "chave_acesso": "1"}, "", "chave"),
			({"situacao": "Rejeitado"}, "Registrado", "já foi registrado"),
			(registrado, "Rejeitado", "já foi registrado"),
		):
			with (
				self.subTest(trecho, situacao=campos["situacao"]),
				self.assertRaisesRegex(cancelamento.RegistroDeEventoInvalido, trecho),
			):
				cancelamento.validar_registro_de_evento({**BASE, **campos}, anterior)

	def test_o_doctype_oferece_as_mesmas_opcoes(self):
		from erpnext_brasil.fiscal.documento.evento_nfse import MOTIVOS_DE_CANCELAMENTO

		pasta = Path(__file__).resolve().parents[1] / "registros_fiscais" / "doctype" / "evento_nfse"
		campos = json.loads((pasta / "evento_nfse.json").read_text(encoding="utf-8"))["fields"]
		opcoes = {campo["fieldname"]: campo.get("options", "").split("\n") for campo in campos}

		self.assertEqual(tuple(opcoes["situacao"]), cancelamento._SITUACOES)
		self.assertEqual(opcoes["motivo"], list(MOTIVOS_DE_CANCELAMENTO.values()))


if __name__ == "__main__":
	unittest.main()
