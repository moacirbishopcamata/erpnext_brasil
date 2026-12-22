# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes reais (bench) do DocType `Respostas ECF` e de `integracao/ecf_geracao.py`.

O alvo é a costura: o que a tela grava, relido por outro caminho; o que a confirmação recusa; quem pode gerar o
arquivo e o que fica gravado depois. Nenhum teste aqui confere o conteúdo do arquivo (isso é da suíte pura): o
que só o bench prova é que o DocType existe com os campos certos e que a geração respeita permissão.
"""

import hashlib
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.contabil.ecf_parametros import INDICADORES_0020
from erpnext_brasil.contabil.ecf_respostas import nome_do_campo

MODULOS_COBERTOS = ("ecf_geracao", "ecf_dados_empresa")

ANO = 2025
USUARIO_SEM_PAPEL = "ecf-sem-papel@example.com"


def _ficha(company: str, **mudancas) -> dict:
	dados = {
		"doctype": "Respostas ECF",
		"company": company,
		"ano_calendario": ANO,
		"indicador_situacao_inicio_periodo": "0",
		"orgao_publico": "Não",
		"inativa_o_ano_todo": "Não",
		"optante_refis": "N",
		"forma_tributacao": "1",
		"forma_apuracao": "T",
		"qualificacao_pj": "01",
		"forma_tributacao_periodo": "RRRR",
		"aliquota_csll": "1",
		**{nome_do_campo(i): "N" for i in INDICADORES_0020},
		"representante_nome": "Maria Representante",
		"representante_cpf_cnpj": "52998224725",
		"representante_qualificacao": "203",
		"representante_email": "maria@empresa.com.br",
		"representante_telefone": "6932221111",
		"contador_nome": "Jose Contador",
		"contador_cpf": "11144477735",
		"contador_crc": "RO012345",
		"contador_email": "jose@contador.com.br",
		"contador_telefone": "6932223333",
	}

	return {**dados, **mudancas}


class TestRespostasEcf(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.get_all("Company", limit=1, pluck="name")[0]

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Respostas ECF", {"company": self.company, "ano_calendario": ANO})

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_o_que_foi_salvo_e_o_que_se_relê_por_outro_caminho(self):
		ficha = frappe.get_doc(_ficha(self.company)).insert()

		relido = frappe.db.get_value(
			"Respostas ECF",
			{"company": self.company, "ano_calendario": ANO},
			[
				"name",
				"forma_tributacao",
				"forma_tributacao_periodo",
				"ind_op_ext",
				"contador_crc",
				"confirmado",
			],
			as_dict=True,
		)

		self.assertEqual(relido.name, ficha.name)
		self.assertEqual(relido.forma_tributacao, "1")
		self.assertEqual(relido.forma_tributacao_periodo, "RRRR")
		self.assertEqual(relido.ind_op_ext, "N")
		self.assertEqual(relido.contador_crc, "RO012345")
		self.assertFalse(relido.confirmado)

	def test_nada_e_preenchido_pelo_sistema(self):
		"""Ficha mínima: o que não foi respondido continua vazio, sem padrão."""
		ficha = frappe.get_doc(
			{
				"doctype": "Respostas ECF",
				"company": self.company,
				"ano_calendario": ANO,
				"indicador_situacao_inicio_periodo": "0",
				"optante_refis": "N",
				"forma_tributacao": "1",
				"aliquota_csll": "1",
			}
		).insert()

		for campo in ("ind_op_ext", "ind_pj_hab", "orgao_publico", "contador_nome", "criterio_receita"):
			with self.subTest(campo=campo):
				self.assertFalse(ficha.get(campo))

	def test_confirmar_incompleta_e_recusado_pelo_nome_do_campo(self):
		ficha = frappe.get_doc(_ficha(self.company, ind_op_ext="", confirmado=1))

		with self.assertRaises(frappe.ValidationError) as erro:
			ficha.insert()

		self.assertIn("IND_OP_EXT", str(erro.exception))

	def test_rascunho_incompleto_pode_ser_salvo(self):
		ficha = frappe.get_doc(_ficha(self.company, ind_op_ext="")).insert()

		self.assertTrue(frappe.db.exists("Respostas ECF", ficha.name))

	def test_uma_ficha_por_empresa_e_ano(self):
		frappe.get_doc(_ficha(self.company)).insert()

		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc(_ficha(self.company)).insert()

	def test_gerar_sem_papel_levanta_permission_error_e_nao_cria_registro(self):
		from erpnext_brasil.integracao.ecf_geracao import gerar_ecf

		if not frappe.db.exists("User", USUARIO_SEM_PAPEL):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": USUARIO_SEM_PAPEL,
					"first_name": "Sem Papel",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)

		antes = frappe.db.count("Arquivo SPED", {"tipo": "ECF"})
		frappe.set_user(USUARIO_SEM_PAPEL)

		with self.assertRaises(frappe.PermissionError):
			gerar_ecf(self.company, "qualquer", ANO)

		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Arquivo SPED", {"tipo": "ECF"}), antes)

	def test_gerar_com_ficha_nao_confirmada_e_recusado(self):
		from erpnext_brasil.integracao.ecf_geracao import gerar_ecf

		frappe.get_doc(_ficha(self.company)).insert()
		antes = frappe.db.count("Arquivo SPED", {"tipo": "ECF"})

		with self.assertRaises(frappe.ValidationError):
			gerar_ecf(self.company, "qualquer", ANO)

		self.assertEqual(frappe.db.count("Arquivo SPED", {"tipo": "ECF"}), antes)

	def test_gerar_sem_ficha_e_recusado(self):
		from erpnext_brasil.integracao.ecf_geracao import gerar_ecf

		with self.assertRaises(frappe.ValidationError):
			gerar_ecf(self.company, "qualquer", ANO)

	def test_gerar_guarda_o_arquivo_que_o_usuario_leva_ao_pva(self):
		"""O caminho feliz: relê do disco o que foi gerado e confere com o registro."""
		from erpnext_brasil.integracao.ecf_geracao import gerar_ecf

		frappe.db.set_value(
			"Company",
			self.company,
			{
				"tax_id": "11222333000181",
				"br_regime_tributario": "Regime Normal",
				"br_natureza_juridica": "2062",
				"br_cnae_principal": "6201501",
			},
		)
		frappe.clear_document_cache("Company", self.company)
		endereco = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": "_Teste ECF",
				"address_type": "Billing",
				"address_line1": "Avenida São João",
				"br_numero_endereco": "100",
				"br_bairro": "Centro",
				"br_codigo_municipio_ibge": "1100205",
				"city": "Porto Velho",
				"state": "RO",
				"pincode": "76801000",
				"country": "Brazil",
				"phone": "6932221111",
				"email_id": "ecf@example.com",
				"links": [{"link_doctype": "Company", "link_name": self.company}],
			}
		).insert()
		frappe.get_doc(_ficha(self.company, confirmado=1)).insert()

		retorno = gerar_ecf(self.company, endereco.name, ANO)
		registro = frappe.db.get_value(
			"Arquivo SPED",
			retorno["registro"],
			["arquivo", "hash_conteudo", "quantidade_de_linhas"],
			as_dict=True,
		)
		anexo = frappe.get_doc("File", {"file_url": registro.arquivo})
		self.addCleanup(Path(anexo.get_full_path()).unlink, missing_ok=True)
		conteudo = Path(anexo.get_full_path()).read_bytes()

		self.assertTrue(anexo.is_private)
		self.assertTrue(conteudo.startswith(b"|0000|LECF|"))
		self.assertIn("São João".encode("latin-1"), conteudo)
		self.assertEqual(hashlib.sha256(conteudo).hexdigest(), registro.hash_conteudo)
		self.assertEqual(conteudo.count(b"\r\n"), registro.quantidade_de_linhas)
