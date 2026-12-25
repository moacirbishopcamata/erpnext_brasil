# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes reais (bench) do saldo de inventário do Bloco H — a única consulta SQL crua do app.

Por que este arquivo existe
------------------------------------
`integracao/efd_inventario.saldos_na_data` é a única função do app com `frappe.db.sql` de
verdade, e a suíte pura só consegue inspecionar o **texto** da consulta
(`tests/test_efd_inventario.py`). Aqui ela roda contra o razão de estoque real — e, desde
a troca do banco, roda igual em MariaDB e em PostgreSQL (`docs/postgresql.md`).

Teste-âncora: `test_o_saldo_e_o_da_data_e_nao_o_de_hoje`. Duas entradas submetidas em
datas diferentes; o saldo lido **na data intermediária** tem de ser o daquela data. A
versão anterior da consulta escolhia o lançamento "mais recente" ordenando texto
(`MAX(CONCAT(posting_date, posting_time, name))`), o que no PostgreSQL dependia do
`DateStyle` da sessão; a atual usa `ROW_NUMBER()` sobre os tipos de verdade. Este teste é
o que prova que a troca não mudou o resultado.

Como rodar
-----------------
    bench --site v16.localhost   run-tests --module erpnext_brasil.tests_bench.test_efd_inventario
    bench --site v16pg.localhost run-tests --module erpnext_brasil.tests_bench.test_efd_inventario
"""

from decimal import Decimal

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.integracao.efd_inventario import bloco_h_do_periodo, saldos_na_data
from erpnext_brasil.tests_bench._cadastros import garantir_ano_fiscal

MODULOS_COBERTOS = ("efd_inventario",)
"""Os módulos de `integracao/` que este arquivo exercita — declarados, lidos por
`scripts/cobertura_de_bench.py`."""

CNPJ = "11.222.333/0001-81"
EMPRESA = "_Teste Consumo Indevido"
"""A mesma empresa dos outros testes de bench: um plano de contas a mais não provaria nada."""

ARMAZEM = "Stores - _TCI"


class TestSaldoNaData(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		# Os mesmos sete cadastros que um site sem assistente não tem — ver
		# `docs/ambiente-dev-bench.md`, "Site sem assistente de configuração".
		if not frappe.db.exists("Warehouse Type", "Transit"):
			frappe.get_doc({"doctype": "Warehouse Type", "name": "Transit"}).insert(ignore_permissions=True)

		if not frappe.db.exists("Company", EMPRESA):
			frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": EMPRESA,
					"abbr": "_TCI",
					"default_currency": "BRL",
					"country": "Brazil",
					"tax_id": CNPJ,
				}
			).insert(ignore_permissions=True)

		if not frappe.db.exists("UOM", "Unidade"):
			frappe.get_doc({"doctype": "UOM", "uom_name": "Unidade"}).insert(ignore_permissions=True)

		if not frappe.db.exists("Item Group", "Teste GS1"):
			frappe.get_doc({"doctype": "Item Group", "item_group_name": "Teste GS1", "is_group": 0}).insert(
				ignore_permissions=True
			)

		if not frappe.db.exists("Stock Entry Type", "Material Receipt"):
			frappe.get_doc(
				{"doctype": "Stock Entry Type", "name": "Material Receipt", "purpose": "Material Receipt"}
			).insert(ignore_permissions=True)

		# Duas entradas em datas distintas do ano corrente; o ano fiscal cobre as duas.
		ano = str(frappe.utils.now_datetime().year)

		garantir_ano_fiscal(ano)
		garantir_ano_fiscal(str(int(ano) - 1))

		cls.ano = ano
		frappe.db.commit()

	def setUp(self):
		"""Um item novo por teste — e por execução.

		Entradas submetidas ficam no razão (o rollback do `FrappeTestCase` não as alcança), e
		um item compartilhado faria o saldo de um teste somar as entradas do outro, e o de
		uma execução somar as da anterior. Item próprio torna cada saldo previsível.
		"""
		self.item = f"_Teste Inventario H {frappe.generate_hash(length=8)}"
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": self.item,
				"item_name": "Item de teste do inventário",
				"item_group": "Teste GS1",
				"stock_uom": "Unidade",
				"is_stock_item": 1,
				"valuation_rate": 10,
			}
		).insert(ignore_permissions=True)

	def _entrada(self, quantidade: int, data: str, hora: str) -> None:
		doc = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"purpose": "Material Receipt",
				"company": EMPRESA,
				"set_posting_time": 1,
				"posting_date": data,
				"posting_time": hora,
				"items": [
					{
						"item_code": self.item,
						"qty": quantidade,
						"uom": "Unidade",
						"basic_rate": 10,
						"t_warehouse": ARMAZEM,
					}
				],
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert()
		doc.submit()

	def _saldo(self, data: str) -> Decimal | None:
		for item in saldos_na_data(EMPRESA, data):
			if item.codigo_item == self.item:
				return item.quantidade

		return None

	def test_o_saldo_e_o_da_data_e_nao_o_de_hoje(self):
		"""Teste-âncora. `Bin` diria o saldo de hoje; o inventário é de uma data."""
		self._entrada(10, f"{self.ano}-01-10", "09:00:00")
		self._entrada(5, f"{self.ano}-01-20", "09:00:00")

		self.assertEqual(Decimal("10"), self._saldo(f"{self.ano}-01-15"), "entre as duas entradas")
		self.assertEqual(Decimal("15"), self._saldo(f"{self.ano}-01-31"), "depois das duas")
		self.assertIsNone(self._saldo(f"{self.ano}-01-05"), "antes de qualquer entrada")

	def test_dois_lancamentos_no_mesmo_dia_usam_o_mais_tarde(self):
		"""A ordem é por `posting_time` de verdade, não por texto: 09:00 < 15:00."""
		self._entrada(3, f"{self.ano}-02-10", "15:00:00")
		self._entrada(4, f"{self.ano}-02-10", "09:00:00")

		self.assertEqual(Decimal("7"), self._saldo(f"{self.ano}-02-10"))

	def _inventarios(self, fim: str, periodicidade: str | None) -> list[tuple[str, list[Decimal]]]:
		"""`[(data, quantidades do item deste teste)]` de cada `H005` do período."""
		frappe.db.set_value("Company", EMPRESA, "br_efd_inventario", periodicidade, update_modified=False)
		frappe.clear_document_cache("Company", EMPRESA)
		inventarios = []

		for linha in bloco_h_do_periodo(EMPRESA, fim):
			if linha["REG"] == "H005":
				inventarios.append((str(linha["DT_INV"]), []))
			elif linha.get("COD_ITEM") == self.item:
				inventarios[-1][1].append(linha["QTD"])

		return inventarios

	def test_fevereiro_declara_o_estoque_de_31_de_dezembro(self):
		"""Até a 0.245.1 saía o de 28/02, com a data de 28/02, e o PVA advertia da falta do de 31/12."""
		dezembro = f"{int(self.ano) - 1}-12-31"
		self._entrada(10, dezembro, "09:00:00")
		self._entrada(5, f"{self.ano}-02-05", "09:00:00")

		for vazio_ou_anual in ("Anual", "", None):
			with self.subTest(vazio_ou_anual):
				self.assertEqual(
					self._inventarios(f"{self.ano}-02-28", vazio_ou_anual), [(dezembro, [Decimal("10")])]
				)

		self.assertEqual(self._inventarios(f"{self.ano}-03-31", "Anual"), [])
		self.assertEqual(
			self._inventarios(f"{self.ano}-02-28", "Mensal"),
			[(dezembro, [Decimal("10")]), (f"{self.ano}-02-28", [Decimal("15")])],
		)

	def test_o_valor_acompanha_a_quantidade(self):
		"""`stock_value` é o acumulado do mesmo lançamento que dá a quantidade."""
		self._entrada(2, f"{self.ano}-03-01", "09:00:00")

		for item in saldos_na_data(EMPRESA, f"{self.ano}-03-01"):
			if item.codigo_item == self.item:
				self.assertEqual(Decimal("2"), item.quantidade)
				self.assertEqual(Decimal("20.00"), item.valor_item)
				self.assertEqual(Decimal("10.000000"), item.valor_unitario)
				return

		self.fail("o item não apareceu no inventário")
