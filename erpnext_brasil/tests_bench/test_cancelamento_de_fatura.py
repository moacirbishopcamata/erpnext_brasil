# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Cancelar uma fatura submetida, nos dois bancos.

O ERPNext grava `True` em colunas de marcação, que são `smallint`. O MariaDB aceita; o PostgreSQL recusava, e a fatura
não se cancelava. A correção é do Frappe: `contrib/frappe/0004`. Sem ela, estes testes falham no `v16pg`.
"""

import frappe

from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench import test_emissao_nfe as venda
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM

MODULOS_COBERTOS = ()


class TestCancelamentoDeFatura(venda.TestEmissaoNfe):
	"""Herda o preparo da emissão. Nada é confirmado no banco: o `rollback` do fim desfaz a fatura."""

	def test_a_fatura_submetida_se_cancela_e_solta_os_lancamentos(self):
		item = {"item_code": ITEM, "qty": 1, "rate": 100, "uom": "Unidade", **venda.TRIBUTOS}
		doc = base.TestCteDocumento._fatura(self, items=[item])
		self.addCleanup(frappe.db.rollback)
		doc.flags.ignore_permissions = True
		doc.submit()
		doc.cancel()

		da_fatura = {"voucher_type": "Sales Invoice", "voucher_no": doc.name}
		self.assertEqual(frappe.db.get_value("Sales Invoice", doc.name, "docstatus"), 2)

		for doctype, campo in (("Payment Ledger Entry", "delinked"), ("GL Entry", "is_cancelled")):
			with self.subTest(doctype):
				marcas = frappe.get_all(doctype, da_fatura, pluck=campo)
				self.assertTrue(marcas, "a fatura não gerou lançamento: o teste não provaria nada")
				self.assertEqual(set(marcas), {1})

	def test_marcacao_aceita_verdadeiro_e_falso(self):
		"""Outros cinco pontos do ERPNext gravam assim: desfazer conciliação, cancelamento parcial e conciliação em lote."""
		self.addCleanup(frappe.db.rollback)

		for valor in (True, False, True):
			with self.subTest(valor):
				frappe.db.set_value("Item", ITEM, "is_purchase_item", valor)
				self.assertEqual(
					frappe.db.sql("select is_purchase_item from `tabItem` where name = %s", ITEM)[0][0],
					int(valor),
				)


# A classe-mãe serve de preparo. Sem isto, os testes da venda rodariam de novo aqui.
for _nome in [n for n in dir(venda.TestEmissaoNfe) if n.startswith("test_")]:
	setattr(TestCancelamentoDeFatura, _nome, None)
