# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A instalação dos campos contra o banco de verdade, relida do catálogo e não do Frappe."""

from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.setup.custom_fields import DOCUMENTOS_COM_CHAVE_DE_ACESSO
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

	def test_os_dados_da_nota_ficam_na_secao_do_documento_fiscal(self):
		"""A modalidade do frete, sem a qual a NF-e não sai, aparecia na fatura dentro da seção do ICMS do CT-e."""
		esperados = [
			"br_chave_acesso",
			"br_protocolo_autorizacao",
			"br_numero_nfe",
			"br_numero_nfce",
			"br_modalidade_frete",
			"br_transportadora",
		]

		for doctype in DOCUMENTOS_COM_CHAVE_DE_ACESSO:
			with self.subTest(doctype=doctype):
				campos = [campo.fieldname for campo in frappe.get_meta(doctype).fields]
				inicio = campos.index("br_secao_chave_acesso") + 1

				self.assertEqual(campos[inicio : inicio + len(esperados)], esperados)

	def test_as_secoes_seguintes_da_fatura_continuam_inteiras(self):
		"""Mover os dados da nota não pode levar campo de uma seção para outra."""
		secao, secoes = "", {}

		for campo in frappe.get_meta("Sales Invoice").fields:
			if campo.fieldtype in ("Section Break", "Tab Break"):
				secao = campo.fieldname

			secoes[campo.fieldname] = secao

		for campo, esperada in (
			("br_nota_empenho", "br_secao_ente_publico"),
			("br_codigo_receita_retencao", "br_secao_ente_publico"),
			("br_competencia_nfse", "br_secao_nfse_fatura"),
			("br_chave_nfse", "br_secao_nfse_fatura"),
			("br_natureza_transporte", "br_secao_transporte"),
			("br_municipio_fim", "br_secao_municipios"),
			("br_valor_carga", "br_secao_partes_cte"),
		):
			self.assertEqual(secoes[campo], esperada, campo)

	def test_os_campos_que_disputavam_posicao_estao_na_propria_secao(self):
		"""Com o mesmo `insert_after`, a seção dependia do banco: certa no PostgreSQL e errada no MariaDB, ou o contrário."""
		for doctype, campo, esperada in (
			("Sales Invoice", "br_natureza_operacao", "br_secao_fiscal"),
			("Purchase Invoice", "br_indicador_ie", "br_secao_fiscal"),
			("Sales Invoice Item", "br_cst_icms", "br_secao_fiscal"),
			("Sales Invoice Item", "br_origem_mercadoria", "br_secao_fiscal"),
			("Company", "br_natureza_juridica", "br_secao_fiscal_br"),
			("Company", "br_apuracao_simples_nfse", "br_secao_nfse"),
		):
			with self.subTest(doctype=doctype, campo=campo):
				campos = frappe.get_meta(doctype).fields
				posicao = [c.fieldname for c in campos].index(campo)
				secoes = [
					c.fieldname for c in campos[:posicao] if c.fieldtype in ("Section Break", "Tab Break")
				]

				self.assertEqual(secoes[-1], esperada)

	def test_os_campos_curtos_da_empresa_ficaram_curtos(self):
		larguras = _colunas("Company")

		self.assertEqual({larguras[campo] for campo in CURTOS_DA_EMPRESA}, {64})
