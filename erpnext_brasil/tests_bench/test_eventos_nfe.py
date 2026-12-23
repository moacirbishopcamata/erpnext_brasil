# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Cancelamento da NF-e em site real, com o transporte trocado por um duplo.

Teste-âncora: `test_o_que_a_sefaz_nao_aceitou_deixa_registro_depois_do_rollback`. A recusa era gravada e desfeita pelo
próprio `throw`: um teste que só olhasse a mensagem passaria.
"""

from datetime import datetime
from typing import ClassVar
from unittest import mock

import frappe

from erpnext_brasil.fiscal.documento.porta import Autorizacao, RespostaTransmissao, SefazSemResposta
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.eventos_nfe import cancelar_nfe, enviar_carta_correcao
from erpnext_brasil.integracao.situacao_fiscal import situacao_fiscal
from erpnext_brasil.tests_bench import test_emissao_nfe as emissao

MODULOS_COBERTOS = ("eventos_nfe",)

JUSTIFICATIVA = "Pedido cancelado pelo cliente"


class TransporteDeEvento:
	resposta = None
	cartas: ClassVar[list] = []

	def __init__(self, *args, **kwargs):
		pass

	def __enter__(self):
		return self

	def __exit__(self, *_exc):
		return None

	def cancelar(self, chave, protocolo, justificativa):
		if isinstance(self.resposta, Exception):
			raise self.resposta

		return self.resposta

	def corrigir(self, chave, texto, sequencia=1):
		self.cartas.append(sequencia)

		return self.cancelar(chave, "", texto)


class TestEventosNfe(emissao.TestEmissaoNfe):
	locals().update({nome: None for nome in vars(emissao.TestEmissaoNfe) if nome.startswith("test_")})

	def setUp(self):
		super().setUp()
		eventos = "erpnext_brasil.integracao.eventos_nfe"

		for alvo, substituto in (
			("TransporteSefaz", TransporteDeEvento),
			("carregar_certificado_da_empresa", lambda company: (b"", "")),
		):
			trecho = mock.patch(f"{eventos}.{alvo}", substituto)
			trecho.start()
			self.addCleanup(trecho.stop)

		TransporteDeEvento.cartas = []
		self.chave = emitir_nfe("Sales Invoice", self.fatura)["chave_acesso"]
		frappe.db.commit()

	def _cancelar(self, resposta):
		with mock.patch.object(TransporteDeEvento, "resposta", resposta):
			return cancelar_nfe("Sales Invoice", self.fatura, JUSTIFICATIVA)

	def _aceita(self, protocolo: str = "135260000000001") -> RespostaTransmissao:
		aceita = Autorizacao(
			protocolo=protocolo, recebido_em=datetime.now().astimezone(), chave_acesso=self.chave
		)

		return RespostaTransmissao(codigo="135", mensagem="Registrado", autorizacao=aceita, bruto={})

	def _corrigir(self, resposta):
		with mock.patch.object(TransporteDeEvento, "resposta", resposta):
			return enviar_carta_correcao("Sales Invoice", self.fatura, "Correção do endereço de entrega")

	def _cancelamentos(self) -> list:
		return frappe.get_all(
			"Transmissao Fiscal", {"documento": self.fatura, "tipo": "Cancelamento"}, pluck="situacao"
		)

	def test_o_que_a_sefaz_nao_aceitou_deixa_registro_depois_do_rollback(self):
		recusa = RespostaTransmissao(codigo="501", mensagem="Rejeição: prazo", bruto={"cStat": "501"})

		for resposta, situacao in ((recusa, "Rejeitado"), (SefazSemResposta("ReadTimeout"), "Pendente")):
			with self.subTest(situacao=situacao):
				self.assertRaises(frappe.ValidationError, self._cancelar, resposta)
				frappe.db.rollback()

				self.assertIn(situacao, self._cancelamentos())
				self.assertTrue(situacao_fiscal("Sales Invoice", self.fatura)["vale"])

	def test_o_cancelamento_aceito_muda_a_situacao(self):
		self._cancelar(self._aceita())

		self.assertEqual(situacao_fiscal("Sales Invoice", self.fatura)["situacao"], "Cancelado")

	def test_cada_carta_aceita_avanca_a_sequencia_e_a_recusada_nao(self):
		"""Com a sequência fixa em 1, a segunda carta tinha o mesmo `Id` da primeira e era recusada como duplicada."""
		self._corrigir(self._aceita("135260000000011"))
		recusa = RespostaTransmissao(codigo="501", mensagem="Rejeição: prazo", bruto={"cStat": "501"})
		self.assertRaises(frappe.ValidationError, self._corrigir, recusa)
		self._corrigir(self._aceita("135260000000012"))

		self.assertEqual(TransporteDeEvento.cartas, [1, 2, 2])
