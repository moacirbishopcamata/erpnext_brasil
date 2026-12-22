# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""No bench: CNAE e CBO chegam ao `Common Code` pela migração, e a falha de gravação não é engolida."""

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.codigos.tabelas_oficiais import TABELAS_OFICIAIS
from erpnext_brasil.integracao.importar_codigos import importar_csv
from erpnext_brasil.integracao.seed_codigos import carregar_tabelas_oficiais

MODULOS_COBERTOS = ("seed_codigos", "importar_codigos")


class TestTabelasOficiaisNoSite(FrappeTestCase):
	def test_a_migracao_carregou_as_duas_listas(self):
		for tabela in TABELAS_OFICIAIS:
			with self.subTest(tabela.nome):
				linhas = len(tabela.conteudo().splitlines()) - 1

				self.assertEqual(frappe.db.count("Common Code", {"code_list": tabela.nome}), linhas)
				self.assertEqual(
					frappe.db.get_value("Code List", tabela.nome, "version"), tabela.versao
				)

	def test_o_zero_a_esquerda_e_o_acento_chegam_ao_banco(self):
		titulo = frappe.db.get_value("Common Code", {"code_list": "CBO", "common_code": "010110"}, "title")

		self.assertEqual(titulo, "Oficial general do exército")

	def test_a_mesma_versao_nao_e_recarregada(self):
		self.assertEqual(carregar_tabelas_oficiais(), {})

	def test_falha_de_gravacao_interrompe_a_carga(self):
		"""Título acima do limite do `Common Code`: quem recusa é o Frappe, ao gravar."""
		with self.assertRaises(frappe.CharacterLengthExceededError):
			importar_csv("_Teste Carga", f"CODIGO;TITULO\n1;{'x' * 400}\n", "CODIGO", "TITULO")
