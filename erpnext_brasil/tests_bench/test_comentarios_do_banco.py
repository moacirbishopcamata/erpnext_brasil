# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A descrição dos campos chega ao catálogo do PostgreSQL, relida por SQL e não pelo Frappe."""

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.setup.comentarios_do_banco import comentar_colunas

MODULOS_COBERTOS = ()
"""O alvo é `setup/`, e não um módulo de `integracao/`."""

COLUNAS = """
	SELECT t.relname, c.attname, col_description(t.oid, c.attnum)
	FROM pg_attribute c JOIN pg_class t ON t.oid = c.attrelid JOIN pg_namespace n ON n.oid = t.relnamespace
	WHERE n.nspname = current_schema() AND t.relkind = 'r' AND c.attnum > 0 AND NOT c.attisdropped
"""


class TestComentariosDoBanco(FrappeTestCase):
	def test_toda_coluna_do_app_tem_comentario(self):
		if frappe.db.db_type != "postgres":
			self.assertEqual(comentar_colunas(), 0)
			return

		self.assertGreater(comentar_colunas(), 0)

		comentarios = {(tabela, coluna): texto for tabela, coluna, texto in frappe.db.sql(COLUNAS)}
		declarados = {
			(f"tab{c.dt}", c.fieldname) for c in frappe.get_all("Custom Field", {}, ["dt", "fieldname"])
		}
		# Coluna `br_*` sem Custom Field é resto de versão antiga: ninguém a lê, e não há o que dizer dela.
		sem = [k for k in declarados & set(comentarios) if k[1].startswith("br_") and not comentarios[k]]

		self.assertEqual(sorted(sem), [])
		esperado = frappe.db.get_value(
			"Custom Field", {"dt": "Sales Invoice Item", "fieldname": "br_cclasstrib"}, "description"
		)
		self.assertEqual(comentarios["tabSales Invoice Item", "br_cclasstrib"], f"cClassTrib: {esperado}")
		self.assertTrue(comentarios["tabTransmissao Fiscal", "protocolo"].startswith("Protocolo: "))
