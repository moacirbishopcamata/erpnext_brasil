# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A tributação do cadastro do item chegando à venda, num site real.

Teste-âncora: `test_venda_com_conta_de_icms_grava_duas_vezes_e_envia`. Com o CST preenchido sozinho, toda venda do
caixa passa a ter ICMS, e o lançamento na conta contábil não pode impedir a gravação seguinte.
"""

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.codigos.tabelas import ORIGEM_MERCADORIA, opcoes_select
from erpnext_brasil.integracao.tributacao_sugestao import sugerir_tributacao
from erpnext_brasil.tests_bench import test_emissao_nfce as nfce
from erpnext_brasil.tests_bench import test_emissao_nfe as base
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, LISTA, MATRIZ

MODULOS_COBERTOS = ("tributacao_sugestao",)

PADRAO = {
	"br_cst_icms_venda": "00",
	"br_aliquota_icms_venda": 19.5,
	"br_cst_ibs_cbs_venda": "000",
	"br_cclasstrib_venda": "000001",
	"br_csosn_venda": "101",
}
CLIENTE_DE_FORA = "_Teste Tributação SP"


class TestSugestaoDeTributacao(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		nfce.TestEmissaoNfce.setUpClass()
		cls.caixa = nfce.TestEmissaoNfce.caixa

	def setUp(self):
		frappe.db.savepoint("tributacao")
		self.addCleanup(self._desfazer)
		item = frappe.get_doc("Item", ITEM)
		item.update(PADRAO)
		item.save(ignore_permissions=True)

	def _desfazer(self):
		frappe.db.rollback(save_point="tributacao")
		frappe.clear_document_cache("Item", ITEM)
		frappe.clear_document_cache("Company", MATRIZ)

	def _venda(self, cliente=nfce.CONSUMIDOR, linha=None, **extras):
		venda = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": MATRIZ,
				"customer": cliente,
				"currency": "BRL",
				"conversion_rate": 1,
				"selling_price_list": LISTA,
				"price_list_currency": "BRL",
				"plc_conversion_rate": 1,
				"is_pos": 1,
				"account_for_change_amount": self.caixa,
				"items": [{"item_code": ITEM, "qty": 1, "rate": 100, "uom": "Unidade", **(linha or {})}],
				"payments": [{"mode_of_payment": "Cash", "account": self.caixa, "amount": 100}],
				**extras,
			}
		)
		venda.flags.ignore_permissions = True

		return venda.insert()

	def _linha(self, venda) -> dict:
		campos = ["br_cst_icms", "br_aliquota_icms", "br_valor_icms", "br_cst_ibs_cbs", "br_cclasstrib"]

		return frappe.db.get_value("Sales Invoice Item", {"parent": venda.name}, campos, as_dict=True)

	def test_venda_do_caixa_sai_tributada_sem_ninguem_digitar(self):
		self.assertEqual(
			self._linha(self._venda()),
			{**base.TRIBUTOS, "br_valor_icms": 19.5},
		)

	def _conta_de_tributo(self, tributo: str) -> str:
		"""Cria a conta a recolher e a configura na empresa."""
		pai = frappe.db.get_value("Account", {"company": MATRIZ, "is_group": 1, "root_type": "Liability"})
		conta = frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": f"{tributo} a Recolher (teste)",
				"company": MATRIZ,
				"parent_account": pai,
				"account_type": "Tax",
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Company", MATRIZ, f"br_conta_{tributo.lower()}", conta.name)
		frappe.clear_document_cache("Company", MATRIZ)

		return conta.name

	def _saldos(self, venda) -> dict:
		"""Crédito menos débito por conta, lido do razão."""
		return dict(
			frappe.db.sql(
				"select account, sum(credit) - sum(debit) from `tabGL Entry` where voucher_no = %s group by account",
				venda.name,
			)
		)

	def test_venda_com_conta_de_icms_grava_duas_vezes_e_envia(self):
		icms = self._conta_de_tributo("ICMS")
		deducao = frappe.get_cached_value("Company", MATRIZ, "default_income_account")

		venda = self._venda()
		venda.reload()
		venda.flags.ignore_permissions = True
		venda.save()
		venda.submit()

		self.assertEqual((venda.grand_total, venda.outstanding_amount), (100, 0))
		linhas = [(linha.account_head, linha.tax_amount) for linha in venda.taxes]
		self.assertEqual(linhas, [(icms, 19.5), (deducao, -19.5)])

		saldos = self._saldos(venda)
		receita = venda.items[0].income_account
		self.assertEqual(saldos[icms], 19.5)
		self.assertEqual(sum(saldos[conta] for conta in {receita, deducao}), 80.5)

	def test_ipi_soma_ao_total_as_parcelas_e_ao_razao(self):
		ipi = self._conta_de_tributo("IPI")
		venda = self._venda(linha={"br_aliquota_ipi": 10}, is_pos=0, payments=[])

		self.assertEqual((venda.grand_total, venda.payment_schedule[0].payment_amount), (110, 110))

		venda.submit()
		self.assertEqual((self._saldos(venda)[ipi], venda.outstanding_amount), (10, 110))

	def test_o_que_foi_digitado_prevalece(self):
		linha = self._linha(self._venda(linha={"br_cst_icms": "40"}))

		self.assertEqual((linha.br_cst_icms, linha.br_aliquota_icms, linha.br_cst_ibs_cbs), ("40", 0, "000"))

	def _cliente_de_fora(self, estado="SP", pais="Brazil") -> str:
		frappe.get_doc(
			{"doctype": "Customer", "customer_name": CLIENTE_DE_FORA, "customer_type": "Individual"}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": CLIENTE_DE_FORA,
				"address_type": "Billing",
				"address_line1": "Rua de Teste, 1",
				"city": "São Paulo",
				"state": estado,
				"country": pais,
				"links": [{"link_doctype": "Customer", "link_name": CLIENTE_DE_FORA}],
			}
		).insert(ignore_permissions=True)

		return CLIENTE_DE_FORA

	def _origem(self, codigo: str) -> None:
		rotulo = next((o for o in opcoes_select(ORIGEM_MERCADORIA).split("\n") if o[:1] == codigo), "")
		frappe.db.set_value("Item", ITEM, "br_origem_mercadoria", rotulo)
		frappe.clear_document_cache("Item", ITEM)

	def _aliquota_e_avisos(self, cliente, linha=None, **extras) -> tuple:
		"""A alíquota relida do banco e os avisos da gravação, numa venda fora do caixa."""
		frappe.clear_messages()
		venda = self._venda(cliente, {"br_cst_icms": "00", **(linha or {})}, is_pos=0, payments=[], **extras)

		return self._linha(venda).br_aliquota_icms, " ".join(str(aviso) for aviso in frappe.get_message_log())

	def test_venda_para_outro_estado_nao_recebe_a_aliquota_interna(self):
		self.assertFalse(self._linha(self._venda(self._cliente_de_fora())).br_cst_icms)

	def test_interestadual_recebe_a_aliquota_do_par_ou_a_de_importados(self):
		cliente = self._cliente_de_fora()

		for origem, aliquota in (("0", 12), ("1", 4), ("6", 12)):
			with self.subTest(origem=origem):
				self._origem(origem)
				gravada, avisos = self._aliquota_e_avisos(cliente)

				self.assertEqual(gravada, aliquota)
				self.assertIn("Alíquota interestadual do ICMS preenchida nas linhas 1", avisos)

	def test_interestadual_mantem_a_aliquota_digitada(self):
		self._origem("0")
		gravada, avisos = self._aliquota_e_avisos(self._cliente_de_fora(), {"br_aliquota_icms": 7})

		self.assertEqual(gravada, 7)
		self.assertNotIn("Alíquota interestadual", avisos)

	def test_interestadual_sem_origem_fica_em_branco_e_diz_por_que(self):
		self._origem("")
		gravada, avisos = self._aliquota_e_avisos(self._cliente_de_fora())

		self.assertEqual(gravada, 0)
		self.assertIn("sem a origem da mercadoria", avisos)

	def _sugerida(self, cliente, **extras):
		"""A alíquota depois da sugestão, sem gravar: basta para dizer se ela agiu."""
		doc = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": MATRIZ,
				"customer": cliente,
				"br_apurar_impostos": 1,
				"items": [{"item_code": ITEM, "qty": 1, "rate": 100, "br_cst_icms": "00", "idx": 1}],
				**extras,
			}
		)
		sugerir_tributacao(doc)

		return doc.items[0].get("br_aliquota_icms") or 0

	def test_interestadual_so_age_onde_a_regra_vale(self):
		self._origem("0")
		cliente = self._cliente_de_fora()
		endereco = frappe.db.get_value("Address", {"address_title": CLIENTE_DE_FORA})
		self.assertEqual(self._sugerida(cliente), 12, "sem isto, as recusas abaixo não provariam nada")

		self.assertEqual(self._sugerida(cliente, is_return=1), 0)

		for caso, valores in (
			# "Amazonas" também é departamento da Colômbia: o nome do estado sozinho não prova que a venda é interna.
			("exportação", {"state": "Amazonas", "country": "Colombia"}),
			("UF desconhecida", {"state": "não informado", "country": "Brazil"}),
			("venda interna", {"state": "RO", "country": "Brazil"}),
		):
			with self.subTest(caso=caso):
				frappe.db.set_value("Address", endereco, valores)
				self.assertEqual(self._sugerida(cliente), 0)

		frappe.db.set_value("Address", endereco, {"state": "SP", "country": "Brazil"})
		self.assertEqual(self._sugerida(cliente), 12)

		frappe.db.set_value("Customer", cliente, {"is_internal_customer": 1, "represents_company": MATRIZ})
		frappe.clear_document_cache("Customer", cliente)
		self.assertEqual(self._sugerida(cliente), 0, "transferência do mesmo titular")

		frappe.db.set_value("Customer", cliente, {"is_internal_customer": 0, "represents_company": None})
		frappe.clear_document_cache("Customer", cliente)
		self._do_simples()
		self.assertEqual(self._sugerida(cliente), 0, "Simples Nacional")

	def _do_simples(self) -> None:
		empresa = {"br_regime_tributario": "Simples Nacional", "br_aliquota_credito_sn": 1.25}
		frappe.db.set_value("Company", MATRIZ, empresa)
		frappe.clear_document_cache("Company", MATRIZ)

	def _simples_da_linha(self, venda) -> tuple:
		campos = ["br_cst_icms", "br_csosn", "br_aliquota_credito_sn", "br_valor_pis"]
		linha = frappe.db.get_value("Sales Invoice Item", {"parent": venda.name}, campos)

		return (linha[0] or "", *linha[1:])

	def test_simples_vendendo_a_consumidor_recebe_102_e_nenhum_tributo(self):
		self._do_simples()
		self._conta_de_tributo("PIS")
		venda = self._venda()

		self.assertEqual(self._simples_da_linha(venda), ("", "102", 0, 0))
		self.assertEqual((venda.taxes, venda.grand_total), ([], 100))

	def test_simples_vendendo_a_contribuinte_grava_a_aliquota_do_credito(self):
		self._do_simples()
		contribuinte = self._venda(br_indicador_ie="Contribuinte ICMS")

		self.assertEqual(self._simples_da_linha(contribuinte), ("", "101", 1.25, 0))

	def test_item_com_padrao_pela_metade_nao_grava(self):
		item = frappe.get_doc("Item", ITEM)
		item.br_aliquota_icms_venda = 0

		self.assertRaises(frappe.ValidationError, item.save, ignore_permissions=True)
