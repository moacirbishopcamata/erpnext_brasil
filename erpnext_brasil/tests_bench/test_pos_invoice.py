# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A venda do caixa (`POS Invoice`) passa pelas validações fiscais e os campos persistem.

O ERPNext 16 exige um caixa aberto até para gravar o rascunho, então o teste abre um. Tudo é desfeito no fim. A emissão da NFC-e ainda não existe (`openspec/changes/emitir-nfce-do-pos`).
"""

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, LISTA, MATRIZ

MODULOS_COBERTOS = ("documento", "validacao_fiscal")


class TestPosInvoice(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestCteDocumento.setUpClass()

	def setUp(self):
		# No ERPNext 16 o caixa pode gerar `Sales Invoice` direto; este teste é do outro modo.
		frappe.db.set_single_value("POS Settings", "invoice_type", "POS Invoice")
		abreviatura = frappe.db.get_value("Company", MATRIZ, "abbr")
		conta = {"company": MATRIZ, "is_group": 0}
		deposito = frappe.db.get_value("Warehouse", conta, "name")
		caixa = frappe.db.get_value("Account", {**conta, "account_type": "Cash"}, "name")
		modo = frappe.get_doc("Mode of Payment", "Cash")

		if MATRIZ not in [linha.company for linha in modo.accounts]:
			modo.append("accounts", {"company": MATRIZ, "default_account": caixa})
			modo.save()

		self.perfil = (
			frappe.get_doc(
				{
					"doctype": "POS Profile",
					"name": f"Caixa de teste {abreviatura}",
					"company": MATRIZ,
					"warehouse": deposito,
					"currency": "BRL",
					"selling_price_list": LISTA,
					"write_off_account": frappe.db.get_value(
						"Account", {**conta, "root_type": "Expense"}, "name"
					),
					"write_off_cost_center": frappe.db.get_value("Cost Center", conta, "name"),
					"write_off_limit": 1,
					"payments": [{"mode_of_payment": "Cash", "default": 1}],
				}
			)
			.insert()
			.name
		)
		frappe.get_doc(
			{
				"doctype": "POS Opening Entry",
				"company": MATRIZ,
				"pos_profile": self.perfil,
				"user": frappe.session.user,
				"period_start_date": frappe.utils.now_datetime(),
				"posting_date": frappe.utils.today(),
				"balance_details": [{"mode_of_payment": "Cash", "opening_amount": 0}],
			}
		).insert().submit()

	def _venda(self, **linha) -> str:
		item = {"item_code": ITEM, "qty": 2, "rate": 100, "uom": "Unidade"}
		venda = frappe.get_doc(
			{
				"doctype": "POS Invoice",
				"company": MATRIZ,
				"customer": base.DESTINATARIO,
				"is_pos": 1,
				"pos_profile": self.perfil,
				"currency": "BRL",
				"conversion_rate": 1,
				"selling_price_list": LISTA,
				"price_list_currency": "BRL",
				"plc_conversion_rate": 1,
				"items": [{**item, "br_aliquota_icms": 19.5, **linha}],
				"payments": [{"mode_of_payment": "Cash", "amount": 200}],
			}
		)
		venda.flags.ignore_permissions = True

		return venda.insert().name

	def test_a_apuracao_da_venda_do_caixa_persiste(self):
		nome = self._venda()
		linha = frappe.db.get_value(
			"POS Invoice Item",
			{"parent": nome},
			["br_aliquota_icms", "br_base_icms", "br_valor_icms", "br_valor_pis"],
			as_dict=True,
		)

		self.assertEqual((float(linha.br_aliquota_icms), float(linha.br_base_icms)), (19.5, 200.0))
		self.assertAlmostEqual(float(linha.br_valor_icms), 39.0)
		self.assertGreater(float(linha.br_valor_pis), 0)
