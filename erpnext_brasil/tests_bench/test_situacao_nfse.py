# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""`situacao_nfse` em site real: a ação oferecida é a que o servidor aceita, do primeiro envio ao cancelamento.

Teste-âncora: `test_da_emissao_ao_cancelamento`.
"""

import frappe

from erpnext_brasil.fiscal.documento.porta import RespostaTransmissao
from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_PENDENTE, TIPO_AUTORIZACAO
from erpnext_brasil.integracao.registro_de_transmissao import registrar_evento
from erpnext_brasil.integracao.situacao_fiscal import situacao_fiscal
from erpnext_brasil.integracao.situacao_nfse import situacao_nfse
from erpnext_brasil.tests.test_cancelamento_nfse import REGISTRA
from erpnext_brasil.tests.test_desfecho_nfse import REJEICAO
from erpnext_brasil.tests.test_sefin_nacional import CHAVE
from erpnext_brasil.tests_bench import test_cancelamento_nfse as cancelamento
from erpnext_brasil.tests_bench._cadastros import corrigir_documento
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, MATRIZ
from erpnext_brasil.tests_bench.test_emissao_nfse import DESCONTO_TOTAL, USUARIO
from erpnext_brasil.tests_bench.test_mdfe_documento import CHAVE_NFE

MODULOS_COBERTOS = ("situacao_nfse", "nfse_da_fatura")


class TestSituacaoNfse(cancelamento.ComCancelamento):
	def estado(self, fatura):
		frappe.db.rollback()
		lido = situacao_nfse(fatura)

		return lido["situacao"], lido["acao"]

	def tentar(self, chamada, *args, **roteiro):
		with self.assertRaises(frappe.ValidationError):
			chamada(*args, **roteiro)

	def cancelar_fatura(self, fatura):
		doc = frappe.get_doc("Sales Invoice", fatura)
		doc.flags.ignore_permissions = True
		doc.cancel()
		frappe.db.commit()

	def test_da_emissao_ao_cancelamento(self):
		fatura = self.fatura()
		self.assertEqual(self.estado(fatura), ("Não emitida", "emitir"))

		self.tentar(self.emitir, fatura, envio=[REJEICAO])
		self.assertEqual(self.estado(fatura), ("Rejeitada", "emitir"))
		self.assertTrue(situacao_nfse(fatura)["mensagem"])

		self.tentar(self.emitir, fatura, envio=[cancelamento.QUEDA])
		self.assertEqual(self.estado(fatura), ("Pendente", "retomar"))

		self.emitir(fatura, dps=[None], envio=[cancelamento.AUTORIZA])
		self.assertEqual(self.estado(fatura), ("Autorizada", "cancelar"))
		lido = situacao_nfse(fatura)
		self.assertEqual((lido["chave_acesso"], lido["ambiente"]), (CHAVE, "Homologação"))
		self.assertTrue(frappe.db.exists("Transmissao Nfse", lido["registro"]))
		self.assertIsNone(lido["cancelamento_pendente"])

		self.tentar(self.cancelar, fatura, motivo="9", envio=[cancelamento.QUEDA])
		self.assertEqual(
			situacao_nfse(fatura)["cancelamento_pendente"],
			{"motivo": "9", "justificativa": cancelamento.JUSTIFICATIVA},
		)

		# A nota sobrevive à fatura, e continua com onde ser cancelada.
		self.cancelar_fatura(fatura)
		self.assertEqual(self.estado(fatura), ("Autorizada", "cancelar"))

	def test_depois_de_cancelada_nao_ha_o_que_fazer(self):
		fatura = self.autorizada()
		self.cancelar(fatura, envio=[REGISTRA])

		self.assertEqual(self.estado(fatura), ("Cancelada", ""))

	def test_a_cancelada_sem_nota_nao_oferece_emitir(self):
		fatura = self.fatura()
		self.cancelar_fatura(fatura)

		self.assertEqual(self.estado(fatura), ("Não emitida", ""))

	def test_a_corrigida_diz_o_que_a_impede(self):
		original = self.autorizada()
		corrigida = corrigir_documento("Sales Invoice", original)
		self.faturas.append(corrigida.name)
		frappe.db.commit()

		self.assertEqual(self.estado(corrigida.name), ("Não emitida", ""))
		self.assertIn(original, situacao_nfse(corrigida.name)["impedimento"])

	def test_a_fatura_sem_cobranca_nao_oferece_emitir(self):
		fatura = self.fatura(**DESCONTO_TOTAL)

		self.assertEqual(self.estado(fatura), ("Não emitida", ""))
		lido = situacao_nfse(fatura)
		self.assertIn("não tem cobrança", lido["impedimento"])
		self.assertEqual(lido["tomador"], "")

	def test_a_nfe_sem_resposta_impede(self):
		fatura = self.fatura()
		registrar_evento(
			frappe.get_doc("Sales Invoice", fatura),
			TIPO_AUTORIZACAO,
			RespostaTransmissao("", "Sem resposta"),
			"homologacao",
			CHAVE_NFE,
			SITUACAO_PENDENTE,
		)
		frappe.db.commit()
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, "Transmissao Fiscal", {"documento": fatura})

		self.assertEqual(self.estado(fatura), ("Não emitida", ""))
		self.assertIn("sem resposta", situacao_nfse(fatura)["impedimento"])

	def test_so_a_fatura_de_servicos_oferece_nfse_e_so_ela_dispensa_a_nfe(self):
		fatura = self.fatura()
		self.assertTrue(situacao_fiscal("Sales Invoice", fatura)["de_servico"])

		for item in ({"is_stock_item": 1}, {"br_codigo_tributacao_nacional": ""}):
			with self.subTest(item=item):
				antes = frappe.db.get_value("Item", ITEM, list(item), as_dict=True)
				self.gravar("Item", ITEM, item)

				try:
					self.assertEqual(situacao_nfse(fatura)["acao"], "")
					self.assertFalse(situacao_fiscal("Sales Invoice", fatura)["de_servico"])
				finally:
					self.gravar("Item", ITEM, antes)

		for campo in ("is_return", "is_consolidated"):
			with self.subTest(campo=campo):
				frappe.db.set_value("Sales Invoice", fatura, campo, 1)
				self.assertEqual(situacao_nfse(fatura)["acao"], "")
				frappe.db.set_value("Sales Invoice", fatura, campo, 0)

		frappe.db.set_value("Sales Invoice", fatura, "br_chave_acesso", CHAVE_NFE)
		self.assertEqual(situacao_nfse(fatura)["acao"], "")

	def test_a_nota_de_outro_ambiente_nao_e_a_da_venda(self):
		fatura = self.autorizada()
		self.gravar("Company", MATRIZ, {"br_ambiente_sefaz": "Produção"})
		lido = situacao_nfse(fatura)

		self.assertEqual(
			(lido["ambiente"], lido["situacao"], lido["acao"]), ("Produção", "Não emitida", "emitir")
		)

	def test_sem_papel_nada_e_lido(self):
		fatura = self.fatura()
		frappe.set_user(USUARIO)

		with self.assertRaises(frappe.PermissionError):
			situacao_nfse(fatura)
