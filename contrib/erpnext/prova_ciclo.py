# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt
"""Prova dos patches: compra, produção, venda, reavaliação e relatórios, numa transação desfeita ao fim.

Rode dentro de `sites/`, só em site de teste (usa a empresa `_Teste Consumo Indevido`, criada pelos testes de bench):

    ../env/bin/python prova_ciclo.py <site> <saida.json>

Termina com código 1 se algum passo falhar ou se a base não voltar ao que era.
"""

import json, sys, traceback
import frappe

if len(sys.argv) != 3:
	sys.exit("uso: prova_ciclo.py <site> <saida.json>")

frappe.init(site=sys.argv[1])
frappe.connect()
frappe.set_user("Administrator")
frappe.in_test = True
frappe.flags.in_test = True
frappe.flags.mute_emails = True
frappe.db.commit = lambda *a, **k: None
antes = {
	d: frappe.db.count(d)
	for d in (
		"Item",
		"Stock Ledger Entry",
		"GL Entry",
		"Sales Order",
		"Batch",
		"Serial No",
		"Payment Ledger Entry",
	)
}
import erpnext

print("codigo:", erpnext.__file__)
E, A = "_Teste Consumo Indevido", "_TCI"
CC = f"Main - {A}"
ALM, ACA, WIP = f"Stores - {A}", f"Finished Goods - {A}", f"Work In Progress - {A}"
RELATORIOS = [
	"Available Batch Report",
	"Batch-Wise Balance History",
	"Delayed Item Report",
	"Financial Ratios",
	"Gross and Net Profit Report",
	"Payment Terms Status for Sales Order",
	"Production Planning Report",
	"Profitability Analysis",
	"Stock Qty vs Batch Qty",
	"Total Stock Summary",
	"Trial Balance (Simple)",
	"Balance Sheet",
	"BOM Stock Analysis",
	"Cash Flow",
	"Delayed Order Report",
	"Incorrect Serial and Batch Bundle",
	"Process Loss Report",
	"Product Bundle Balance",
	"Profit and Loss Statement",
	"Requested Items to Order and Receive",
	"Sales Payment Summary",
	"Stock and Account Value Comparison",
	"Stock Projected Qty",
	"Trial Balance",
]
feito, falhas = [], []


def novo(dt, submeter=False, **k):
	d = frappe.get_doc(dict(doctype=dt, **k))
	d.flags.ignore_permissions = True
	d.flags.ignore_mandatory = True
	d.insert()
	if submeter:
		d.submit()
	return d


def passo(nome, f):
	frappe.db.savepoint("p")
	try:
		r = f()
		feito.append(nome)
		print("ok  ", nome)
		return r
	except BaseException as e:
		c = e
		while "InFailed" in type(c).__name__ and (c.__cause__ or c.__context__):
			c = c.__cause__ or c.__context__
		falhas.append(nome)
		print("ERRO", nome, type(c).__name__, str(c)[:230].replace("\n", " "))
		q = [x for x in traceback.extract_tb(c.__traceback__) if "/erpnext/" in x.filename]
		if q:
			print("     ", q[-1].filename.split("/erpnext/", 1)[1], q[-1].lineno)
		frappe.db.rollback(save_point="p")
		return None


uom = "ZZ Un"
novo("UOM", uom_name=uom, must_be_whole_number=0)
FY = frappe.get_all(
	"Fiscal Year",
	{"year_start_date": "2026-01-01", "year_end_date": "2026-12-31"},
	pluck="name",
	order_by="name",
	limit=1,
)[0]
grupo = frappe.get_all("Item Group", {"is_group": 0}, pluck="name", order_by="name", limit=1)[0]


def item(c, **k):
	return novo(
		"Item",
		item_code=c,
		item_name=c,
		description=c + " descricao",
		item_group=grupo,
		stock_uom=uom,
		is_stock_item=k.pop("is_stock_item", 1),
		valuation_method="FIFO",
		**k,
	)


passo(
	"itens",
	lambda: [
		item(
			"ZZ Lote",
			has_batch_no=1,
			create_new_batch=1,
			batch_number_series="ZZL-.####",
			has_expiry_date=1,
			shelf_life_in_days=900,
		),
		item("ZZ Serie", has_serial_no=1, serial_no_series="ZZS-.####"),
		item("ZZ Materia"),
		item("ZZ Produto"),
		item("ZZ Pacote", is_stock_item=0),
	],
)


def se(tipo, linhas, data, **k):
	return novo(
		"Stock Entry",
		True,
		stock_entry_type=tipo,
		purpose=tipo,
		company=E,
		posting_date=data,
		posting_time="10:00:00",
		set_posting_time=1,
		items=[dict(cost_center=CC, uom=uom, stock_uom=uom, conversion_factor=1, **l) for l in linhas],
		**k,
	)


rec = lambda i, q, v: dict(item_code=i, qty=q, t_warehouse=ALM, basic_rate=v)
passo(
	"entrada",
	lambda: se(
		"Material Receipt",
		[rec("ZZ Lote", 100, 10), rec("ZZ Serie", 5, 50), rec("ZZ Materia", 200, 3)],
		"2026-03-02",
	),
)
passo("segundo lote", lambda: se("Material Receipt", [rec("ZZ Lote", 50, 12)], "2026-03-10"))
passo(
	"transferencia de lote",
	lambda: se(
		"Material Transfer",
		[dict(item_code="ZZ Lote", qty=20, s_warehouse=ALM, t_warehouse=ACA)],
		"2026-03-12",
	),
)
passo(
	"saida de lote e serie",
	lambda: se(
		"Material Issue",
		[
			dict(item_code="ZZ Lote", qty=30, s_warehouse=ALM),
			dict(item_code="ZZ Serie", qty=2, s_warehouse=ALM),
		],
		"2026-03-15",
	),
)
forn = frappe.get_all("Supplier", {"disabled": 0}, pluck="name", order_by="name", limit=1)[0]
forn = "_Test Supplier"
cli = (
	"_Test Customer"
	if frappe.db.exists("Customer", "_Test Customer")
	else frappe.get_all("Customer", pluck="name", order_by="name", limit=1)[0]
)


def compra():
	mr = novo(
		"Material Request",
		True,
		material_request_type="Purchase",
		company=E,
		transaction_date="2026-03-01",
		schedule_date="2026-03-20",
		items=[
			dict(
				item_code="ZZ Materia",
				qty=40,
				uom=uom,
				stock_uom=uom,
				conversion_factor=1,
				schedule_date="2026-03-20",
				warehouse=ALM,
				cost_center=CC,
			)
		],
	)
	po = novo(
		"Purchase Order",
		True,
		supplier=forn,
		company=E,
		transaction_date="2026-03-02",
		schedule_date="2026-03-20",
		currency="BRL",
		conversion_rate=1,
		buying_price_list="Standard Buying",
		items=[
			dict(
				item_code="ZZ Materia",
				qty=40,
				rate=3,
				uom=uom,
				stock_uom=uom,
				conversion_factor=1,
				schedule_date="2026-03-20",
				warehouse=ALM,
				material_request=mr.name,
				material_request_item=mr.items[0].name,
				cost_center=CC,
			)
		],
	)
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	pr = make_purchase_receipt(po.name)
	pr.set_posting_time = 1
	pr.posting_date = "2026-03-18"
	pr.posting_time = "09:00:00"
	pr.items[0].qty = pr.items[0].received_qty = 25
	pr.flags.ignore_mandatory = True
	pr.insert()
	pr.submit()
	mr.reload()
	mr.update_status("Stopped")
	return po


passo("compra", compra)


def producao():
	bom = novo(
		"BOM",
		True,
		item="ZZ Produto",
		company=E,
		quantity=1,
		currency="BRL",
		conversion_rate=1,
		rm_cost_as_per="Valuation Rate",
		process_loss_percentage=10,
		items=[
			dict(item_code="ZZ Materia", qty=2, uom=uom, stock_uom=uom, conversion_factor=1),
			dict(item_code="ZZ Lote", qty=1, uom=uom, stock_uom=uom, conversion_factor=1),
			dict(item_code="ZZ Materia", qty=1, uom=uom, stock_uom=uom, conversion_factor=1),
		],
	)
	wo = novo(
		"Work Order",
		True,
		production_item="ZZ Produto",
		bom_no=bom.name,
		qty=10,
		company=E,
		wip_warehouse=WIP,
		fg_warehouse=ACA,
		source_warehouse=ALM,
		planned_start_date="2026-03-20 08:00:00",
		skip_transfer=1,
		stock_uom=uom,
	)
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	s = frappe.get_doc(make_stock_entry(wo.name, "Manufacture", 10))
	s.set_posting_time = 1
	s.posting_date = "2026-03-21"
	s.posting_time = "11:00:00"
	s.insert()
	s.submit()
	return bom.name


bom = passo("producao com perda", producao)


def pedido():
	novo(
		"Product Bundle",
		new_item_code="ZZ Pacote",
		items=[dict(item_code="ZZ Lote", qty=2, uom=uom), dict(item_code="ZZ Materia", qty=1, uom=uom)],
	)
	for t in ("ZZ 50 A", "ZZ 50 B"):
		novo(
			"Payment Term",
			payment_term_name=t,
			invoice_portion=50,
			due_date_based_on="Day(s) after invoice date",
			credit_days=30,
		)
	tt = novo(
		"Payment Terms Template",
		template_name="ZZ 50-50",
		terms=[
			dict(
				payment_term="ZZ 50 A",
				description="a",
				invoice_portion=50,
				due_date_based_on="Day(s) after invoice date",
				credit_days=10,
			),
			dict(
				payment_term="ZZ 50 B",
				description="b",
				invoice_portion=50,
				due_date_based_on="Day(s) after invoice date",
				credit_days=40,
			),
		],
	)
	return novo(
		"Sales Order",
		True,
		customer=cli,
		company=E,
		transaction_date="2026-03-22",
		delivery_date="2026-03-30",
		currency="BRL",
		conversion_rate=1,
		selling_price_list="Standard Selling",
		payment_terms_template=tt.name,
		items=[
			dict(
				item_code=c,
				item_name=c,
				description=c,
				qty=q,
				rate=r,
				uom=uom,
				stock_uom=uom,
				conversion_factor=1,
				delivery_date="2026-03-30",
				warehouse=ALM,
				cost_center=CC,
			)
			for c, q, r in (("ZZ Lote", 10, 30), ("ZZ Pacote", 3, 90), ("ZZ Serie", 1, 120))
		],
	)


so = passo("pedido de venda", pedido)


def separa():
	from erpnext.selling.doctype.sales_order.sales_order import create_pick_list

	p = create_pick_list(so.name)
	p.parent_warehouse = f"All Warehouses - {A}"
	p.set_item_locations()
	p.insert()
	p.submit()
	return p


if so:
	passo("lista de separacao", separa)


def entrega():
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	d = make_delivery_note(so.name)
	d.set_posting_time = 1
	d.posting_date = "2026-12-29"
	d.posting_time = "10:00:00"
	for i in d.items:
		i.qty = min(i.qty, 2)
	d.flags.ignore_mandatory = True
	d.insert()
	d.submit()
	return d


if so:
	passo("entrega", entrega)


def fatura():
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

	s = make_sales_invoice(so.name)
	s.set_posting_time = 1
	s.posting_date = "2026-03-26"
	s.due_date = None
	s.debit_to = f"Debtors - {A}"
	s.flags.ignore_mandatory = True
	s.insert()
	s.submit()
	return s


si = passo("fatura", fatura) if so else None


def recebe():
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	p = get_payment_entry("Sales Invoice", si.name, bank_account=f"Cash - {A}")
	p.posting_date = "2026-03-27"
	p.reference_no = "1"
	p.reference_date = "2026-03-27"
	p.paid_amount = p.received_amount = 100
	p.references[0].allocated_amount = 100
	del p.references[1:]
	p.insert()
	p.submit()
	from erpnext.accounts.doctype.unreconcile_payment.unreconcile_payment import (
		get_linked_payments_for_doc as g,
	)

	assert len(g(E, "Sales Invoice", si.name)) == 1, g(E, "Sales Invoice", si.name)
	return p


if si:
	passo("recebimento", recebe)


def repost():
	se("Material Receipt", [rec("ZZ Lote", 10, 20), rec("ZZ Materia", 10, 9)], "2026-03-01")
	from erpnext.stock.doctype.repost_item_valuation.repost_item_valuation import repost as r

	for n in frappe.get_all(
		"Repost Item Valuation",
		{"status": ["in", ["Queued", "In Progress", "Failed"]], "company": E},
		pluck="name",
		order_by="creation",
	):
		r(frappe.get_doc("Repost Item Valuation", n))
		st = frappe.db.get_value("Repost Item Valuation", n, ["status", "error_log"])
		assert st[0] == "Completed" or st[0] == "Skipped", st


passo("retroativo e reavaliacao", repost)


def cancela():
	s = se("Material Issue", [dict(item_code="ZZ Lote", qty=5, s_warehouse=ALM)], "2026-03-28")
	s.cancel()


passo("cancelamento", cancela)


def reconc():
	novo(
		"Stock Reconciliation",
		True,
		company=E,
		purpose="Stock Reconciliation",
		posting_date="2026-03-29",
		posting_time="10:00:00",
		set_posting_time=1,
		expense_account=f"Stock Adjustment - {A}",
		cost_center=CC,
		items=[dict(item_code="ZZ Materia", warehouse=ALM, qty=150, valuation_rate=4)],
	)


passo("inventario", reconc)
base = dict(
	company=E,
	from_date="2026-01-01",
	to_date="2026-12-31",
	report_date="2026-12-31",
	fiscal_year=FY,
	from_fiscal_year=FY,
	to_fiscal_year=FY,
	period_start_date="2026-01-01",
	period_end_date="2026-12-31",
	filter_based_on="Fiscal Year",
	periodicity="Yearly",
	period="Monthly",
	range="30, 60, 90, 120",
	ageing_based_on="Due Date",
	as_on_date="2026-12-31",
	posting_date="2026-12-31",
	start_date="2026-01-01",
	end_date="2026-12-31",
	date="2026-12-31",
	cost_center=[],
	project=[],
	item_code=[],
	warehouse=[],
	based_on="Sales Invoice",
	valuation_field_type="Currency",
	show_future_payments=0,
	period_based_on="Fiscal Year",
	doctype="Sales Invoice",
	days_since_last_order=1,
	days=1,
	group_by="Invoice",
)
esp = {
	"BOM Stock Analysis": dict(bom=bom, qty_to_make=5, warehouse=ALM),
	"Profitability Analysis": dict(based_on="Cost Center"),
	"Production Planning Report": dict(based_on="Sales Order"),
	"Payment Terms Status for Sales Order": dict(
		period_start_date="2026-01-01", period_end_date="2026-12-31"
	),
	"Trial Balance (Simple)": dict(),
	"Incorrect Serial and Batch Bundle": None,
	"Stock Balance": dict(item_code=[], warehouse=[]),
	"Total Stock Summary": dict(group_by="Company"),
}
rels = RELATORIOS + [
	"Stock Ledger",
	"Stock Balance",
	"General Ledger",
	"Accounts Receivable",
	"Accounts Payable",
	"Inactive Customers",
	"Inactive Sales Items",
	"Sales Order Analysis",
	"Sales Register",
	"Purchase Order Analysis",
	"Stock Ageing",
	"Delivered Items To Be Billed",
	"Item-wise Sales Register",
]
saida = {
	"sle": frappe.db.sql(
		"""select item_code, warehouse, posting_date, actual_qty, qty_after_transaction, valuation_rate, stock_value, stock_value_difference, is_cancelled from `tabStock Ledger Entry` where item_code like 'ZZ%%' order by item_code, warehouse, posting_datetime, creation, actual_qty""",
		as_dict=True,
	)
}

import time

T0 = time.time()


def grava(nome, f):
	r = passo("fn " + nome, f)
	if "fn " + nome in feito:
		saida["fn " + nome] = (
			json.loads(json.dumps(r if isinstance(r, (list, dict)) else [r], default=str))
			if not isinstance(r, dict)
			else [
				[str(k), json.loads(json.dumps(v, default=str))]
				for k, v in sorted(r.items(), key=lambda x: str(x[0]))
			]
		)


def lancamento():
	j = novo(
		"Journal Entry",
		True,
		voucher_type="Bank Entry",
		company=E,
		posting_date="2026-03-28",
		cheque_no="ZZ1",
		cheque_date="2026-03-28",
		accounts=[
			dict(account=f"Cash - {A}", debit_in_account_currency=70, cost_center=CC),
			dict(
				account=f"Debtors - {A}",
				party_type="Customer",
				party=cli,
				credit_in_account_currency=40,
				cost_center=CC,
			),
			dict(
				account=f"Debtors - {A}",
				party_type="Customer",
				party=cli,
				credit_in_account_currency=30,
				cost_center=CC,
			),
		],
	)
	return j


passo("lancamento", lancamento)
from erpnext.manufacturing.doctype.production_plan import production_plan as pp
from erpnext.manufacturing.doctype.bom.bom import get_bom_items_as_dict as gb

D = frappe._dict
if bom:
	grava("bom explodida", lambda: gb(bom, E, qty=3))
	grava("bom itens", lambda: gb(bom, E, qty=3, fetch_exploded=0))
	grava("bom secundarios", lambda: gb(bom, E, qty=3, fetch_secondary_items=1))
	grava("bom uom", lambda: gb(bom, E, qty=3, fetch_exploded=0, fetch_qty_in_stock_uom=False))
	grava("pp explodida", lambda: pp.get_exploded_items({}, E, bom, 1, 2))
	grava("pp subitens", lambda: pp.get_subitems(D(), D(), {}, bom, E, 1, 1, 1, 2))
	grava("pp materias", lambda: pp.get_raw_materials_of_sub_assembly_items(set(), {}, E, bom, 1, {}, 2))

	def desmonta():
		wo = frappe.get_all("Work Order", {"bom_no": bom}, pluck="name")[0]
		s = frappe.new_doc("Stock Entry")
		s.work_order = wo
		s.purpose = "Disassemble"
		s.company = E
		s.source_stock_entry = None
		return s.get_items_from_manufacture_stock_entry()

	grava("desmontagem", desmonta)

	def secundarios():
		s = frappe.new_doc("Stock Entry")
		s.work_order = frappe.get_all("Work Order", {"bom_no": bom}, pluck="name")[0]
		s.company = E
		s.pro_doc = D(operations=[1])
		return s.get_job_card_secondary_items()

	grava("secundarios do cartao", secundarios)
import erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool as brt

for so_ref in (0, 1):
	grava(
		f"conciliacao diario {so_ref}",
		lambda: brt.get_je_matching_query(
			False,
			D(withdrawal=0, deposit=70, unallocated_amount=70, reference_number="ZZ1"),
			"2026-01-01",
			"2026-12-31",
			so_ref,
			"2026-01-01",
			"2026-12-31",
			D(bank_account=f"Cash - {A}"),
		).run(as_dict=True),
	)
import erpnext.accounts.doctype.exchange_rate_revaluation.exchange_rate_revaluation as err

grava(
	"reavaliacao cambial",
	lambda: err.ExchangeRateRevaluation.get_account_balance_from_gle(
		E, "2026-12-31", f"Debtors - {A}", None, None, 0
	),
)
from erpnext.assets.doctype.asset.depreciation import get_depreciable_assets_data

passo("fn depreciacao", lambda: get_depreciable_assets_data("2026-12-31"))
from erpnext.stock.doctype.stock_reservation_entry import stock_reservation_entry as sre

grava("lotes reservados", lambda: sre.get_sre_reserved_batch_nos_details("ZZ Lote", ALM))
for dt in ("Work Order", "Subcontracting Order"):
	passo(
		f"fn reservar {dt}",
		lambda dt=dt: sre.StockReservation(D(items=[])).get_items_to_reserve(
			["x"], "Production Plan" if dt == "Work Order" else "Purchase Order", dt
		),
	)
from erpnext.accounts.doctype.payment_entry import payment_entry as pe

grava(
	"pedidos a faturar",
	lambda: pe.get_orders_to_be_billed("2026-12-31", "Customer", cli, E, "BRL", "BRL", filters=D()),
)
grava(
	"reservado",
	lambda: [
		__import__("erpnext.stock.stock_balance", fromlist=["x"]).get_reserved_qty(i, ALM)
		for i in ("ZZ Lote", "ZZ Materia", "ZZ Serie")
	],
)
from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_mode_of_payments_info

passo("fn formas de pagamento", lambda: get_mode_of_payments_info(["Cash", "Credit Card"], E))
from erpnext.stock.doctype.stock_reconciliation.stock_reconciliation import get_items

grava(
	"itens do inventario",
	lambda: sorted(
		(i.get("item_code"), i.get("qty"))
		for i in get_items(ALM, "2026-12-30", "10:00:00", E)
		if i.get("item_code", "").startswith("ZZ")
	),
)
print("seg funcoes", round(time.time() - T0))
T0 = time.time()
for n in dict.fromkeys(rels):

	def f(n=n):
		_, d = frappe.get_doc("Report", n).get_data(
			filters=frappe._dict(
				{**base, **esp.get(n, {})} if esp.get(n, {}) is not None else {"company": E}
			),
			as_dict=True,
			ignore_prepared_report=True,
		)
		saida[n] = d
		return d

	passo(f"rel {n}", f)
	if n in saida:
		print("       linhas:", len(saida[n]))
print("seg relatorios", round(time.time() - T0))
frappe.db.rollback()
depois = {d: frappe.db.count(d) for d in antes}
print("base intacta:", antes == depois, "" if antes == depois else (antes, depois))
print("passos ok", len(feito), "falhas", falhas)
frappe.destroy()
with open(sys.argv[2], "w", encoding="utf-8") as arquivo:
	json.dump(saida, arquivo, default=str, indent=1, sort_keys=True)
# Passo que falhou ou base alterada não pode terminar como sucesso.
sys.exit(1 if falhas or antes != depois else 0)
