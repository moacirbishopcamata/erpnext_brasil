# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A instalação dos campos contra o banco de verdade, relida do catálogo e não do Frappe."""

from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.setup.install import criar_campos_fiscais, garantir_colunas
from erpnext_brasil.setup.larguras import CURTOS_DA_EMPRESA

MODULOS_COBERTOS = ()
"""O alvo é `setup/`, e não um módulo de `integracao/`."""

DOCTYPE, CAMPO = "Delivery Note Item", "br_valor_fcp_destino"
"""Campo calculado e recente: derrubar a coluna não perde cadastro de ninguém."""


def _colunas(doctype: str) -> dict[str, int | None]:
	esquema = "current_schema()" if frappe.db.db_type == "postgres" else "database()"

	return dict(
		frappe.db.sql(
			f"""SELECT column_name, character_maximum_length FROM information_schema.columns
			WHERE table_schema = {esquema} AND table_name = %s""",
			(f"tab{doctype}",),
		)
	)


class TestInstalacao(FrappeTestCase):
	def _derrubar(self) -> None:
		self.addCleanup(criar_campos_fiscais)
		aspas = '"' if frappe.db.db_type == "postgres" else "`"
		frappe.db.commit()
		frappe.db.sql_ddl(f"ALTER TABLE {aspas}tab{DOCTYPE}{aspas} DROP COLUMN {aspas}{CAMPO}{aspas}")

	def test_campo_declarado_sem_coluna_e_reposto(self):
		"""Teste-âncora. É o estado em que fica o site depois de um `migrate` interrompido."""
		self._derrubar()
		self.assertNotIn(CAMPO, _colunas(DOCTYPE))

		criar_campos_fiscais()

		self.assertIn(CAMPO, _colunas(DOCTYPE))

	def test_se_a_coluna_nao_volta_a_instalacao_para(self):
		self._derrubar()

		with (
			mock.patch.object(frappe.db, "updatedb"),
			self.assertRaisesRegex(frappe.ValidationError, CAMPO),
		):
			garantir_colunas({DOCTYPE: [{"fieldname": CAMPO, "fieldtype": "Currency"}]})

	def test_sem_campo_com_valor_nao_ha_o_que_conferir(self):
		with mock.patch.object(frappe.db, "updatedb") as alteracao:
			garantir_colunas({})
			garantir_colunas({DOCTYPE: []})
			garantir_colunas({DOCTYPE: [{"fieldname": "br_inexistente", "fieldtype": "Section Break"}]})

		alteracao.assert_not_called()

	def test_os_campos_curtos_da_empresa_ficaram_curtos(self):
		larguras = _colunas("Company")

		self.assertEqual({larguras[campo] for campo in CURTOS_DA_EMPRESA}, {64})
