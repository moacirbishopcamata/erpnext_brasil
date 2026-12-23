# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O cadastro da empresa e do endereço chega inteiro aos registros 0000 e 0030 da ECF.

A costura que só o bench prova: cada Custom Field lido existe, é gravado pelo formulário e volta com o nome certo.
Um campo que a instalação não cria devolve vazio, e o registro sai em branco sem erro nenhum.
"""

from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.integracao.ecf_dados_empresa import (
	montar_dados_cadastrais_0030,
	montar_identificacao_0000,
)

MODULOS_COBERTOS = ("ecf_dados_empresa",)

ENDERECO = {
	"address_line1": "Avenida Sete de Setembro",
	"br_numero_endereco": "1234",
	"address_line2": "Sala 5",
	"br_bairro": "Centro",
	"city": "Porto Velho",
	"state": "RO",
	"br_codigo_municipio_ibge": "1100205",
	"pincode": "76801-000",
	"phone": "6932221111",
	"email_id": "fiscal@example.com",
}
# O CNPJ é gravado aqui: a primeira empresa do site pode não ter um (no v16pg, é a `_Test Company`).
EMPRESA = {"br_natureza_juridica": "2062", "br_cnae_principal": "4711302", "tax_id": "11222333000181"}


class TestDadosDaEmpresaNaEcf(FrappeTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", limit=1, pluck="name")[0]
		empresa = frappe.get_doc("Company", self.company)
		empresa.update(EMPRESA)
		empresa.save()
		self.address = (
			frappe.get_doc(
				{"doctype": "Address", "address_title": "ECF teste", "address_type": "Billing"}
				| {"country": "Brazil"}
				| ENDERECO
			)
			.insert()
			.name
		)

	def test_todo_campo_do_0030_vem_do_que_foi_gravado(self):
		dados = montar_dados_cadastrais_0030(self.company, self.address)

		self.assertEqual(
			(dados.natureza_juridica, dados.cnae_fiscal), (EMPRESA["br_natureza_juridica"], "4711302")
		)
		self.assertEqual(
			{
				"address_line1": dados.endereco,
				"br_numero_endereco": dados.numero,
				"address_line2": dados.complemento,
				"br_bairro": dados.bairro,
				"state": dados.uf,
				"br_codigo_municipio_ibge": dados.codigo_municipio,
				"pincode": dados.cep,
				"phone": dados.telefone,
				"email_id": dados.email,
			},
			{campo: valor for campo, valor in ENDERECO.items() if campo != "city"},
		)

	def test_o_0000_traz_o_cnpj_e_o_nome_do_banco(self):
		identificacao = montar_identificacao_0000(
			self.company,
			date(2025, 1, 1),
			date(2025, 12, 31),
			indicador_situacao_inicio_periodo="0",
			tipo_ecf="0",
		)
		cnpj, nome = frappe.db.get_value("Company", self.company, ["tax_id", "company_name"])

		self.assertEqual((identificacao.cnpj, identificacao.nome_empresarial), (cnpj, nome))
		self.assertEqual(cnpj, EMPRESA["tax_id"])

	def test_empresa_ou_endereco_inexistente_falha_alto(self):
		with self.assertRaises(frappe.DoesNotExistError):
			montar_dados_cadastrais_0030("Empresa que não existe", self.address)

		with self.assertRaises(frappe.DoesNotExistError):
			montar_dados_cadastrais_0030(self.company, "Endereço que não existe")
