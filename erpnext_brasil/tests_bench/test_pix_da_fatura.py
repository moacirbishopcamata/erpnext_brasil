# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Pix da fatura: o saldo vem do banco, a recusa vem antes do código, e gerar não é receber."""

import frappe
from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.integracao.pix import dados_do_pix, gerar_pix
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench.test_cte_documento import MATRIZ

MODULOS_COBERTOS = ("pix",)

CHAVE = "00.038.166/0001-05"
SEM_PAPEL = "_teste_pix_sem_papel@example.com"
DE_OUTRA_EMPRESA = "_teste_pix_outra_empresa@example.com"


class TestPixDaFatura(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestCteDocumento.setUpClass()

	def setUp(self):
		self.addCleanup(frappe.set_user, "Administrator")
		self._empresa(br_chave_pix=CHAVE)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _empresa(self, **valores) -> None:
		frappe.db.set_value("Company", MATRIZ, valores, update_modified=False)
		frappe.clear_document_cache("Company", MATRIZ)

	def _fatura(self, enviar: bool = True, **extras):
		doc = base.TestCteDocumento._fatura(self, br_natureza_transporte="", **extras)

		if enviar and doc.docstatus == 0:
			doc.submit()

		return doc

	def _pagar(self, fatura: str, valor: float) -> None:
		conta = frappe.db.get_value("Account", {"company": MATRIZ, "account_type": "Cash", "is_group": 0})
		pagamento = get_payment_entry("Sales Invoice", fatura, party_amount=valor, bank_account=conta)
		pagamento.reference_no, pagamento.reference_date = "1", frappe.utils.today()
		pagamento.insert(ignore_permissions=True)
		pagamento.submit()

	def _saldo(self, fatura: str) -> float:
		return frappe.db.get_value("Sales Invoice", fatura, "outstanding_amount")

	def _recusada(self, fatura: str, motivo: str) -> None:
		for chamar in (lambda: dados_do_pix(fatura), lambda: gerar_pix(fatura, "Porto Velho")):
			with self.assertRaisesRegex(frappe.ValidationError, motivo):
				chamar()

	def test_o_codigo_leva_a_chave_o_saldo_e_a_fatura_e_nao_recebe_nada(self):
		fatura = self._fatura().name
		saldo = self._saldo(fatura)
		lancamentos = frappe.db.count("GL Entry", {"voucher_no": fatura})

		pix = gerar_pix(fatura, "Porto Velho")

		self.assertIn("br.gov.bcb.pix011400038166000105", pix["codigo"])
		self.assertIn(f"54{len(f'{saldo:.2f}'):02d}{saldo:.2f}58", pix["codigo"])
		self.assertIn("6011Porto Velho", pix["codigo"])
		self.assertIn("".join(c for c in fatura if c.isalnum())[-25:], pix["codigo"])
		self.assertEqual(self._saldo(fatura), saldo)
		self.assertEqual(frappe.db.count("GL Entry", {"voucher_no": fatura}), lancamentos)
		self.assertFalse(frappe.db.exists("Payment Entry Reference", {"reference_name": fatura}))

	def test_paga_em_parte_cobra_o_saldo_e_quitada_e_recusada(self):
		fatura = self._fatura().name
		total = self._saldo(fatura)
		self._pagar(fatura, 30)

		self.assertEqual(self._saldo(fatura), total - 30)
		self.assertEqual(dados_do_pix(fatura)["valor"], total - 30)
		self.assertIn(f"{total - 30:.2f}58", gerar_pix(fatura, "Porto Velho")["codigo"])

		self._pagar(fatura, total - 30)
		self._recusada(fatura, "saldo a receber")

	def test_rascunho_cancelada_e_devolucao_sao_recusados(self):
		self._recusada(self._fatura(enviar=False).name, "não está enviada")

		original = self._fatura()
		devolucao = make_sales_return(original.name)
		devolucao.insert(ignore_permissions=True)
		devolucao.submit()
		self._recusada(devolucao.name, "devolução")

		cancelada = self._fatura()
		cancelada.cancel()
		self._recusada(cancelada.name, "não está enviada")

	def test_outra_moeda_na_fatura_ou_na_conta_do_cliente_e_recusada(self):
		"""O saldo é gravado na moeda da conta do cliente, que pode não ser a da fatura."""
		for campo in ("currency", "party_account_currency"):
			with self.subTest(campo=campo):
				fatura = self._fatura().name
				frappe.db.set_value("Sales Invoice", fatura, campo, "USD", update_modified=False)
				self._recusada(fatura, "reais")

	def test_empresa_sem_chave_ou_com_chave_errada_diz_o_campo(self):
		fatura = self._fatura().name

		for chave in ("", None, "  ", "(69) 91234-5678"):
			with self.subTest(chave=chave):
				self._empresa(br_chave_pix=chave)
				self._recusada(fatura, "campo Chave Pix no cadastro da empresa")

	def test_a_cidade_vem_do_endereco_da_empresa_e_sem_ela_nao_ha_codigo(self):
		doc = self._fatura()
		vinculo = {"link_doctype": "Company", "link_name": MATRIZ}
		endereco = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": "Pix",
				"address_type": "Billing",
				"address_line1": "Rua A",
				"city": "Ariquemes",
				"country": "Brazil",
				"links": [dict(vinculo)],
			}
		)
		endereco.flags.ignore_validate = True
		endereco.insert(ignore_permissions=True)
		doc.db_set("company_address", endereco.name, update_modified=False)
		self.assertEqual(dados_do_pix(doc.name)["cidade"], "Ariquemes")

		doc.db_set("company_address", None, update_modified=False)
		frappe.db.delete("Dynamic Link", {**vinculo, "parenttype": "Address"})
		self.assertEqual(dados_do_pix(doc.name)["cidade"], "")

		for vazia in (None, "", "  "):
			with self.subTest(cidade=vazia), self.assertRaisesRegex(frappe.ValidationError, "cidade"):
				gerar_pix(doc.name, vazia)

	def _usuario(self, email: str, *papeis: str) -> None:
		doc = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Teste", "send_welcome_email": 0}
		)
		doc.insert(ignore_permissions=True)
		doc.add_roles(*papeis)

	def test_quem_nao_pode_ler_a_fatura_nao_gera(self):
		fatura = self._fatura().name
		outra = frappe.db.get_value("Company", {"name": ("!=", MATRIZ)})
		self._usuario(SEM_PAPEL)
		self._usuario(DE_OUTRA_EMPRESA, "Accounts User")
		frappe.set_user(DE_OUTRA_EMPRESA)
		self.assertIn("codigo", gerar_pix(fatura, "Porto Velho"))

		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "User Permission", "user": DE_OUTRA_EMPRESA, "allow": "Company", "for_value": outra}
		).insert(ignore_permissions=True)

		for usuario in (SEM_PAPEL, DE_OUTRA_EMPRESA):
			frappe.set_user(usuario)

			for chamar in (lambda: dados_do_pix(fatura), lambda: gerar_pix(fatura, "Porto Velho")):
				with self.subTest(usuario=usuario), self.assertRaises(frappe.PermissionError):
					chamar()
