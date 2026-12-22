# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Ente público em site real: classificação, destaque, IBS/CBS, retenção e avisos.

Relê tudo do banco: atribuir a um campo que a instalação não criou não levanta erro nenhum.

    bench --site v16.localhost run-tests --module erpnext_brasil.tests_bench.test_ente_publico
"""

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.integracao.ente_publico import apurar_retencao, grupos_da_nota
from erpnext_brasil.tests_bench import test_cfop_sugestao
from erpnext_brasil.tests_bench._cadastros import garantir_ano_fiscal
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, LISTA, MATRIZ, OUTRO_GRUPO

MODULOS_COBERTOS = ("ente_publico",)

CLIENTE = f"Cliente {OUTRO_GRUPO}"
CNPJ = "11222333000181"
EM_2027 = "2027-03-10"
A_PRAZO = "Fornecimento com pagamento posterior"
DEMAIS_SERVICOS = 5
"""Posição de "demais serviços" em `NATUREZAS`: 4,8% de IR."""


class TestEntePublico(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		test_cfop_sugestao.TestSugestaoDeCfop.setUpClass()
		garantir_ano_fiscal("2027")

	def setUp(self):
		self._empresa(br_regime_tributario="Regime Normal")
		self._gravar("Customer", CLIENTE, br_natureza_juridica="124-4")
		frappe.clear_messages()

	def tearDown(self):
		frappe.db.rollback()
		frappe.clear_cache()

	def _gravar(self, doctype: str, nome: str, **campos):
		doc = frappe.get_doc(doctype, nome)
		doc.update(campos)
		doc.flags.ignore_permissions = True
		doc.save()

	def _empresa(self, **campos):
		"""Direto no banco: salvar `Company` leva segundos e bloqueia as tabelas de quem roda ao lado."""
		frappe.db.set_value("Company", MATRIZ, campos)
		frappe.clear_document_cache("Company", MATRIZ)

	def _natureza(self) -> str:
		opcoes = frappe.get_meta("Sales Invoice").get_field("br_natureza_retencao").options.split("\n")

		return [opcao for opcao in opcoes if opcao][DEMAIS_SERVICOS]

	def _venda(self, data: str = EM_2027, **extras):
		doc = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": MATRIZ,
				"customer": CLIENTE,
				"currency": "BRL",
				"conversion_rate": 1,
				"selling_price_list": LISTA,
				"price_list_currency": "BRL",
				"plc_conversion_rate": 1,
				"set_posting_time": 1,
				"posting_date": data,
				"due_date": data,
				"items": [
					{
						"item_code": ITEM,
						"qty": 2,
						"rate": 500,
						"uom": "Unidade",
						"br_cst_ibs_cbs": "000",
						"br_cclasstrib": "000001",
					}
				],
				**extras,
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert()

		return frappe.get_doc("Sales Invoice", doc.name)

	def _mensagens(self) -> str:
		return " ".join(str(m.get("message")) for m in frappe.get_message_log())

	def test_cadastro_classifica_e_a_venda_mostra(self):
		esperado = frappe.db.get_value("Customer", CLIENTE, "br_ente_publico")

		self.assertIn("Município", esperado)
		self.assertEqual(self._venda().br_ente_publico, esperado)

	def test_deixar_de_ser_ente_publico_apaga_o_destaque(self):
		self._gravar("Customer", CLIENTE, br_natureza_juridica="206-2")

		self.assertFalse(frappe.db.get_value("Customer", CLIENTE, "br_ente_publico"))

	def test_venda_ao_municipio_em_2027_aplica_o_redutor(self):
		comum = self._venda().items[0]
		publica = self._venda(br_operacao_governo=A_PRAZO).items[0]

		self.assertAlmostEqual(comum.br_valor_cbs, 104.0, 2)
		self.assertAlmostEqual(publica.br_valor_cbs, 62.71, 2)

	def test_retencao_municipal_e_so_de_ir_sobre_o_valor_a_pagar(self):
		nota = self._venda(br_operacao_governo=A_PRAZO, br_natureza_retencao=self._natureza())
		linha = nota.items[0]

		self.assertAlmostEqual(nota.br_base_retencao, 1000 + linha.br_valor_ibs + linha.br_valor_cbs, 2)
		self.assertAlmostEqual(nota.br_ir_retido, nota.br_base_retencao * 0.048, 2)
		self.assertEqual(nota.br_csll_retida, 0)
		self.assertAlmostEqual(nota.br_liquido_apos_retencao, nota.br_base_retencao - nota.br_ir_retido, 2)

	def test_uniao_retem_csll_e_grava_o_codigo_de_receita(self):
		self._gravar("Customer", CLIENTE, br_natureza_juridica="101-5")
		nota = self._venda(br_natureza_retencao=self._natureza())

		self.assertGreater(nota.br_csll_retida, 0)
		self.assertEqual(nota.br_codigo_receita_retencao, "5190")

	def test_simples_nacional_nao_sofre_retencao(self):
		self._empresa(br_regime_tributario="Simples Nacional")

		self.assertEqual(self._venda(br_natureza_retencao=self._natureza()).br_ir_retido, 0)

	def test_nfe_exige_a_escolha_da_operacao(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Operação com ente público"):
			grupos_da_nota(self._venda(), CNPJ)

	def test_fornecedor_do_simples_vende_a_ente_publico_sem_redutor(self):
		self._empresa(br_regime_tributario="Simples Nacional")
		nota = self._venda(br_operacao_governo=A_PRAZO)

		self.assertEqual(grupos_da_nota(nota, CNPJ)["compra_governamental"]["pRedutor"], "0.0000")

	def test_nota_de_ano_sem_redutor_e_recusada_com_mensagem(self):
		nota = self._venda(br_operacao_governo=A_PRAZO)
		nota.posting_date = "2028-03-10"

		with self.assertRaisesRegex(frappe.ValidationError, "2028"):
			grupos_da_nota(nota, CNPJ)

	def test_cliente_inexistente_e_recusado_com_mensagem(self):
		nota = self._venda()
		nota.customer = "_Teste cliente que não existe"

		with self.assertRaisesRegex(frappe.DoesNotExistError, "não existe"):
			apurar_retencao(nota)

	def test_grupos_da_nfe(self):
		grupos = grupos_da_nota(
			self._venda(
				br_operacao_governo=A_PRAZO,
				br_nota_empenho="2027NE000123",
				br_natureza_retencao=self._natureza(),
			),
			CNPJ,
		)

		self.assertEqual(set(grupos), {"compra_governamental", "compra", "retencao"})
		self.assertEqual(grupos["compra_governamental"]["tpEnteGov"], "4")
		self.assertEqual(grupos["compra"]["xNEmp"], "2027NE000123")
		self.assertIn("vIRRF", grupos["retencao"])

	def test_antes_da_cobranca_a_nota_leva_so_o_empenho(self):
		grupos = grupos_da_nota(self._venda("2026-12-22", br_nota_empenho="2026NE000001"), CNPJ)

		self.assertIsNone(grupos["compra_governamental"])
		self.assertEqual(grupos["compra"], {"xNEmp": "2026NE000001"})

	def test_lancamento_que_mistura_naturezas_do_pcasp_avisa(self):
		self._empresa(br_natureza_juridica="124-4")
		empresa = frappe.get_doc("Company", MATRIZ)
		empresa.run_method("validate")
		self.assertIn("Município", empresa.br_ente_publico)
		contas = frappe.get_all(
			"Account",
			{"company": MATRIZ, "is_group": 0, "root_type": "Expense", "account_type": ("is", "not set")},
			pluck="name",
			limit=2,
		)
		self.assertEqual(len(contas), 2)

		for conta, numero in zip(contas, ("1.1.1", "8.1.1"), strict=True):
			frappe.db.set_value("Account", conta, "account_number", numero)

		frappe.clear_cache()
		centro = frappe.db.get_value("Cost Center", {"company": MATRIZ, "is_group": 0})
		frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": MATRIZ,
				"posting_date": "2026-12-22",
				"accounts": [
					{"account": contas[0], "debit_in_account_currency": 10, "cost_center": centro},
					{"account": contas[1], "credit_in_account_currency": 10, "cost_center": centro},
				],
			}
		).insert(ignore_permissions=True)

		self.assertIn("PCASP", self._mensagens())
