# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NF-e de devolução de venda contra um site real, com transporte falso: nada é enviado à SEFAZ.

A devolução nasce pela função do próprio ERPNext (`make_sales_return`): o que ela copia, inverte ou deixa de fora é
justamente o que a emissão tem de tratar. Teste-âncora: `test_a_devolucao_parcial_sai_como_entrada_e_espelha_a_venda`.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

import frappe
from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_CANCELADO, TIPO_CANCELAMENTO
from erpnext_brasil.integracao import efd_escrituracao
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench import test_emissao_nfe as venda
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM

MODULOS_COBERTOS = ("devolucao_nfe",)


class TestDevolucaoNfe(venda.TestEmissaoNfe):
	"""Herda o preparo da emissão. Os testes da venda ficam no módulo dela: ver o fim deste arquivo."""

	def setUp(self):
		super().setUp()
		item = {"item_code": ITEM, "qty": 5, "rate": 100, "uom": "Unidade", **venda.TRIBUTOS}
		original = base.TestCteDocumento._fatura(
			self,
			br_natureza_operacao="Venda de mercadoria",
			br_modalidade_frete=venda.SEM_FRETE,
			br_indicador_ie="Não Contribuinte",
			items=[item],
		)
		original.flags.ignore_permissions = True
		original.submit()
		self.original = original.name
		self.chave = emitir_nfe("Sales Invoice", self.original)["chave_acesso"]
		self.addCleanup(self._apagar, self.original)
		venda.TransporteFalso.enviados = []

	@staticmethod
	def _apagar(fatura: str) -> None:
		"""A emissão confirma a transação: sem isto, cada execução deixaria faturas submetidas no site.

		Sem `cancel()`: no PostgreSQL ele falha no ERPNext, que grava `True` em `Payment Ledger Entry.delinked`, um smallint.
		"""
		frappe.db.rollback()
		frappe.db.delete("Transmissao Fiscal", {"documento": fatura})

		for doctype in ("GL Entry", "Payment Ledger Entry"):
			frappe.db.delete(doctype, {"voucher_type": "Sales Invoice", "voucher_no": fatura})

		for tabela in frappe.get_meta("Sales Invoice").get_table_fields():
			frappe.db.delete(tabela.options, {"parent": fatura, "parenttype": "Sales Invoice"})

		frappe.db.delete("Sales Invoice", {"name": fatura})
		frappe.db.commit()

	def _devolucao(self, quantidade: int = 2, **campos):
		doc = make_sales_return(self.original)
		doc.items[0].qty = -quantidade
		doc.update(campos)
		doc.flags.ignore_permissions = True
		doc.insert()
		self.addCleanup(self._apagar, doc.name)

		return doc

	def _recusada(self, doc, motivo: str) -> None:
		with self.assertRaises(frappe.ValidationError) as contexto:
			emitir_nfe("Sales Invoice", doc.name)

		self.assertIn("[1208]", str(contexto.exception))
		self.assertIn(motivo, str(contexto.exception))
		self.assertEqual(venda.TransporteFalso.enviados, [])
		self.assertFalse(
			frappe.db.get_value("Sales Invoice", doc.name, "br_numero_nfe"), "a recusa consumiu número"
		)

	def test_a_devolucao_parcial_sai_como_entrada_e_espelha_a_venda(self):
		doc = self._devolucao(2)
		resultado = emitir_nfe("Sales Invoice", doc.name)
		(enviada,) = venda.TransporteFalso.enviados
		inf = enviada["NFe"]["infNFe"]
		(det,) = inf["det"]
		icms = det["imposto"]["ICMS"]["ICMS00"]

		self.assertEqual(
			[inf["ide"][tag] for tag in ("tpNF", "finNFe", "NFref", "natOp")],
			["0", "4", {"refNFe": self.chave}, "Devolucao de mercadoria remetida em transferencia"],
		)
		# O cliente do cenário é filial do mesmo titular. A volta da venda comum (1202) está em `test_cfop_sugestao`.
		self.assertEqual(det["prod"]["CFOP"], "1209")
		self.assertEqual((float(det["prod"]["qCom"]), det["prod"]["vProd"]), (2.0, "200.00"))
		self.assertEqual((icms["vBC"], icms["vICMS"]), ("200.00", "39.00"))
		self.assertEqual(det["imposto"]["IBSCBS"]["cClassTrib"], "000001")
		self.assertEqual([p["tPag"] for p in inf["pag"]["detPag"]], ["90"])
		self.assertNotIn("cobr", inf)
		self.assertEqual(venda.grupos_aninhados(enviada), [])

		# Relido do banco: a chave é da devolução, e o documento do ERPNext segue negativo.
		gravada = frappe.db.get_value(
			"Sales Invoice", doc.name, ["br_chave_acesso", "posting_date", "grand_total"], as_dict=True
		)
		self.assertEqual(gravada.br_chave_acesso, resultado["chave_acesso"])
		self.assertNotEqual(gravada.br_chave_acesso, self.chave)
		self.assertLess(gravada.grand_total, 0)
		self.assertEqual(frappe.db.get_value("Sales Invoice Item", {"parent": doc.name}, "qty"), -2)

	def test_a_devolucao_no_ano_seguinte_leva_os_tributos_da_venda(self):
		"""Venda de dezembro de 2026 que volta em março de 2027, quando PIS e COFINS já foram extintos."""
		linha = {"br_aliquota_ibs_uf": 0.1, "br_aliquota_ibs_mun": 0, "br_aliquota_cbs": 0.9}
		frappe.db.set_value("Sales Invoice", self.original, "posting_date", "2026-12-10")
		frappe.db.set_value("Sales Invoice Item", {"parent": self.original}, linha)
		doc = self._devolucao(1)
		em_2027 = SimpleNamespace(
			momento=datetime(2027, 3, 10, 9, tzinfo=timezone(timedelta(hours=-3))), deslocamento_ms=0
		)

		with mock.patch("erpnext_brasil.integracao.emissao_nfe.instante_de_emissao", lambda: em_2027):
			emitir_nfe("Sales Invoice", doc.name)

		(enviada,) = venda.TransporteFalso.enviados
		inf = enviada["NFe"]["infNFe"]
		self.assertEqual(inf["ide"]["dhEmi"][:7], "2027-03")
		self.assertGreater(float(inf["total"]["ICMSTot"]["vPIS"]), 0)

	def test_o_c100_da_devolucao_e_entrada(self):
		devolucao = self._devolucao(1).name
		emitir_nfe("Sales Invoice", devolucao)
		doc = frappe.get_doc("Sales Invoice", devolucao)

		self.assertEqual(efd_escrituracao._documento_fiscal(doc, "Sales Invoice", "1").operacao, "0")
		original = frappe.get_doc("Sales Invoice", self.original)
		self.assertEqual(efd_escrituracao._documento_fiscal(original, "Sales Invoice", "1").operacao, "1")

	def test_tributacao_mudada_na_devolucao_e_recusada(self):
		doc = self._devolucao(1)
		frappe.db.set_value("Sales Invoice Item", {"parent": doc.name}, "br_aliquota_icms", 12)

		self._recusada(doc, "alíquota do ICMS era 19.5 e está 12")

	def test_o_contribuinte_emite_a_nota_dele(self):
		self._recusada(self._devolucao(1, br_indicador_ie="Contribuinte ICMS"), "emitida por ele")

	def test_sem_nota_original_nao_ha_o_que_referenciar(self):
		doc = self._devolucao(1)
		frappe.db.set_value("Sales Invoice", self.original, "br_chave_acesso", "")

		self._recusada(doc, "não tem chave de acesso")

	def test_nota_original_cancelada_nao_se_devolve(self):
		doc = self._devolucao(1)
		# O cancelamento é outro registro; o da autorização não muda.
		evento = frappe.copy_doc(frappe.get_doc("Transmissao Fiscal", {"documento": self.original}))
		evento.update({"tipo": TIPO_CANCELAMENTO, "situacao": SITUACAO_CANCELADO})
		evento.insert(ignore_permissions=True)

		self._recusada(doc, "não há o que devolver")

	def test_linha_sem_ligacao_com_a_venda_e_recusada(self):
		doc = self._devolucao(1)
		frappe.db.set_value("Sales Invoice Item", {"parent": doc.name}, "sales_invoice_item", "")

		self._recusada(doc, "não está ligada")

	def test_natureza_escrita_na_devolucao_e_mantida(self):
		doc = self._devolucao(1, br_natureza_operacao="Devolução por defeito")

		self.assertEqual(
			frappe.db.get_value("Sales Invoice", doc.name, "br_natureza_operacao"), "Devolução por defeito"
		)


# A classe-mãe serve de preparo. Sem isto, os testes da venda rodariam de novo aqui.
for _nome in [n for n in dir(venda.TestEmissaoNfe) if n.startswith("test_")]:
	if _nome not in vars(TestDevolucaoNfe):
		setattr(TestDevolucaoNfe, _nome, None)
