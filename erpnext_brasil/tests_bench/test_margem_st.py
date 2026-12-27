# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O cadastro da margem do ICMS-ST num site real, relido do banco."""

import frappe
from frappe.tests import IntegrationTestCase

from erpnext_brasil.fiscal.impostos.margem_st import AJUSTAR
from erpnext_brasil.tests_bench.test_cfop_sugestao import MATRIZ

MODULOS_COBERTOS = ()

CADASTRO = "Margem ICMS ST"


class TestMargemSt(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	@staticmethod
	def _cadastrar(**outros):
		campos = {
			"company": MATRIZ,
			"uf": "PE",
			"cest": "01.001.00",
			"prefixo_ncm": "8708.30",
			"margem": 71.78,
			"ajuste": AJUSTAR,
			"vigente_desde": "2026-01-01",
			"fundamento": "Número de teste, sem valor legal",
		}

		return frappe.get_doc({"doctype": CADASTRO, **campos, **outros}).insert()

	def test_grava_sem_mascara_e_o_nome_e_a_chave(self):
		nome = self._cadastrar().name
		gravado = frappe.db.get_value(
			CADASTRO, nome, ["cest", "prefixo_ncm", "margem", "ajuste"], as_dict=True
		)

		self.assertEqual(
			nome, f"PE-0100100-870830-2026-01-01 - {frappe.db.get_value('Company', MATRIZ, 'abbr')}"
		)
		self.assertEqual((gravado.cest, gravado.prefixo_ncm), ("0100100", "870830"))
		self.assertEqual((float(gravado.margem), gravado.ajuste), (71.78, AJUSTAR))

	def test_a_mesma_chave_nao_entra_duas_vezes_e_outra_vigencia_entra(self):
		self._cadastrar()
		self._cadastrar(vigente_desde="2026-07-01")

		with self.assertRaises(frappe.DuplicateEntryError):
			self._cadastrar(margem=40)

	def test_margem_acima_de_cem_por_cento_e_gravada_inteira(self):
		nome = self._cadastrar(margem=250.5).name

		self.assertEqual(float(frappe.db.get_value(CADASTRO, nome, "margem")), 250.5)

	def test_o_impossivel_e_o_incompleto_sao_recusados(self):
		casos = (
			{"cest": "123"},
			{"margem": -1},
			{"vigente_ate": "2025-12-31"},
			{"ajuste": ""},
			{"fundamento": ""},
		)

		for caso in casos:
			with self.subTest(caso), self.assertRaises(frappe.ValidationError):
				self._cadastrar(**caso)

	def test_o_que_a_nota_usou_nao_muda_mas_o_fim_da_vigencia_pode_ser_informado(self):
		doc = self._cadastrar()
		doc.vigente_ate = "2026-12-31"
		doc.save()
		self.assertEqual(str(frappe.db.get_value(CADASTRO, doc.name, "vigente_ate")), "2026-12-31")

		doc.uf = "SP"

		with self.assertRaises(frappe.CannotChangeConstantError):
			doc.save()

	def test_quem_nao_tem_papel_nao_cadastra(self):
		frappe.set_user("Guest")

		with self.assertRaises(frappe.PermissionError):
			self._cadastrar()
