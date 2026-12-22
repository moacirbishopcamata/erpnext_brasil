# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""No bench: os campos de jornada existem em `Employee` e o aviso não impede salvar."""

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.integracao.jornada import avisar_jornada

MODULOS_COBERTOS = ("jornada",)


class TestAvisoDeJornada(FrappeTestCase):
	def test_campos_foram_criados(self):
		meta = frappe.get_meta("Employee")

		for campo in ("br_horas_semanais", "br_dias_de_descanso", "br_fora_da_regra_de_jornada"):
			self.assertTrue(meta.has_field(campo), campo)

	def test_avisa_sem_impedir(self):
		empresa = frappe.db.get_value("Company", {"country": "Brazil"})

		if not empresa:
			self.skipTest("site sem empresa brasileira")

		doc = frappe.new_doc("Employee")
		doc.update({"company": empresa, "br_horas_semanais": 48, "br_dias_de_descanso": 1})
		frappe.clear_messages()

		avisar_jornada(doc)

		self.assertIn("EC 141/2026", str(frappe.get_message_log()))
