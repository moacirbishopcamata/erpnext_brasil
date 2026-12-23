# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Autorizar depois a NFC-e de contingência, com um transporte falso que conta cada pergunta feita à SEFAZ.

Teste-âncora: `test_resposta_perdida_nao_vira_segunda_emissao`. A nota autorizada cuja resposta se perdeu tem de ser
descoberta pela consulta, e nunca reenviada.
"""

import unittest
from datetime import datetime, timezone

from erpnext_brasil.fiscal.autorizacao_posterior import autorizar_depois
from erpnext_brasil.fiscal.contingencia_nfce import (
	Resultado,
	SituacaoDaPendencia,
	SituacaoDaPrimeiraNota,
	classificar_codigo,
	situacao_da_primeira_nota,
)
from erpnext_brasil.fiscal.documento.porta import (
	Autorizacao,
	RespostaTransmissao,
	ResultadoConsulta,
	SefazSemResposta,
)

CHAVE = "3" * 44
NOTA = {"NFe": {"infNFe": {}}}


def _resposta(codigo: str) -> RespostaTransmissao:
	autorizacao = None

	if codigo in ("100", "150"):
		autorizacao = Autorizacao(
			protocolo="P1", recebido_em=datetime(2026, 12, 22, tzinfo=timezone.utc), chave_acesso=CHAVE
		)

	return RespostaTransmissao(codigo=codigo, mensagem=f"motivo {codigo}", autorizacao=autorizacao)


class TransporteFalso:
	"""Responde o programado, em ordem; exceção na lista é levantada."""

	def __init__(self, transmissoes=(), consultas=()):
		self._transmissoes, self._consultas = list(transmissoes), list(consultas)
		self.chamadas: list[str] = []

	def _proxima(self, fila, nome):
		self.chamadas.append(nome)
		proxima = fila.pop(0)

		if isinstance(proxima, Exception):
			raise proxima

		return proxima

	def transmitir(self, nota):
		return self._proxima(self._transmissoes, "transmitir")

	def consultar(self, chave):
		return self._proxima(self._consultas, "consultar")


class TestAutorizarDepois(unittest.TestCase):
	def _tentar(self, tentativas=0, **programado):
		transporte = TransporteFalso(**programado)

		return autorizar_depois(transporte, CHAVE, NOTA, tentativas), transporte.chamadas

	def test_primeira_tentativa_envia_sem_consultar(self):
		desfecho, chamadas = self._tentar(transmissoes=[_resposta("100")])

		self.assertEqual((desfecho.situacao, desfecho.protocolo), (SituacaoDaPendencia.AUTORIZADA, "P1"))
		self.assertEqual(chamadas, ["transmitir"])

	def test_a_data_da_autorizacao_e_a_da_sefaz_nos_dois_caminhos(self):
		"""A autorização pode ser de horas antes, e o cupom imprime a data dela."""
		autorizada_em = datetime(2026, 12, 22, tzinfo=timezone.utc)
		consta = ResultadoConsulta("100", "Autorizado", "100", "P9", autorizada_em)

		enviada, _ = self._tentar(transmissoes=[_resposta("100")])
		consultada, _ = self._tentar(1, consultas=[consta])

		self.assertEqual((enviada.recebido_em, consultada.recebido_em), (autorizada_em, autorizada_em))

	def test_resposta_perdida_nao_vira_segunda_emissao(self):
		desfecho, chamadas = self._tentar(1, consultas=[ResultadoConsulta("100", "Autorizado", "100", "P9")])

		self.assertEqual((desfecho.situacao, desfecho.protocolo), (SituacaoDaPendencia.AUTORIZADA, "P9"))
		self.assertEqual(chamadas, ["consultar"])

	def test_nota_que_nao_consta_e_enviada(self):
		desfecho, chamadas = self._tentar(
			2, consultas=[ResultadoConsulta("217", "Não consta")], transmissoes=[_resposta("150")]
		)

		self.assertIs(desfecho.situacao, SituacaoDaPendencia.AUTORIZADA)
		self.assertEqual(chamadas, ["consultar", "transmitir"])

	def test_duplicidade_vira_consulta_e_nao_rejeicao(self):
		desfecho, chamadas = self._tentar(
			transmissoes=[_resposta("204")], consultas=[ResultadoConsulta("100", "Autorizado", "100", "P2")]
		)

		self.assertEqual((desfecho.situacao, desfecho.protocolo), (SituacaoDaPendencia.AUTORIZADA, "P2"))
		self.assertEqual(chamadas, ["transmitir", "consultar"])

	def test_cada_desfecho_tem_a_sua_situacao(self):
		for codigo, situacao in (
			("225", SituacaoDaPendencia.REJEITADA),
			("302", SituacaoDaPendencia.DENEGADA),
			("108", SituacaoDaPendencia.PENDENTE),
			("656", SituacaoDaPendencia.PENDENTE),
		):
			with self.subTest(codigo=codigo):
				desfecho, _ = self._tentar(transmissoes=[_resposta(codigo)])

				self.assertIs(desfecho.situacao, situacao)
				self.assertEqual(desfecho.codigo, codigo)

	def test_sem_resposta_continua_pendente_e_interrompe_a_rodada(self):
		for tentativas, programado in (
			(0, {"transmissoes": [SefazSemResposta("tempo esgotado")]}),
			(1, {"consultas": [SefazSemResposta("tempo esgotado")]}),
		):
			with self.subTest(tentativas=tentativas):
				desfecho, chamadas = self._tentar(tentativas, **programado)

				self.assertIs(desfecho.situacao, SituacaoDaPendencia.PENDENTE)
				self.assertTrue(desfecho.interrompe_a_rodada)
				self.assertEqual(len(chamadas), 1)

	def test_autorizada_sem_protocolo_nao_fecha_a_pendencia(self):
		desfecho, _ = self._tentar(1, consultas=[ResultadoConsulta("100", "Autorizado")])

		self.assertIs(desfecho.situacao, SituacaoDaPendencia.PENDENTE)


class TestCodigos(unittest.TestCase):
	def test_servico_paralisado_e_ausencia_de_codigo_sao_falta_de_resposta(self):
		for codigo in ("", None, "108", "109"):
			with self.subTest(codigo=codigo):
				self.assertIs(classificar_codigo(codigo), Resultado.SEM_RESPOSTA)

	def test_consumo_indevido_nunca_e_falta_de_resposta(self):
		self.assertIs(classificar_codigo("656"), Resultado.BLOQUEADO)

	def test_o_que_fazer_com_a_primeira_nota(self):
		for codigo, esperada in (
			("100", SituacaoDaPrimeiraNota.CANCELAR),
			("150", SituacaoDaPrimeiraNota.CANCELAR),
			("217", SituacaoDaPrimeiraNota.INUTILIZAR),
			("101", SituacaoDaPrimeiraNota.RESOLVIDA),
			("302", SituacaoDaPrimeiraNota.RESOLVIDA),
			("", SituacaoDaPrimeiraNota.A_CONSULTAR),
			("108", SituacaoDaPrimeiraNota.A_CONSULTAR),
			("656", SituacaoDaPrimeiraNota.A_CONSULTAR),
			("999", SituacaoDaPrimeiraNota.CONFERIR),
		):
			with self.subTest(codigo=codigo):
				self.assertIs(situacao_da_primeira_nota(codigo), esperada)


if __name__ == "__main__":
	unittest.main()
