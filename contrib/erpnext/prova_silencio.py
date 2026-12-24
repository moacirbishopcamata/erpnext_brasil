# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt
"""Mede, num site, as diferenças do PostgreSQL que não aparecem como defeito. Uso, dentro de `sites/`:

    ../env/bin/python prova_silencio.py <site> <saida.json> [-v]
    python prova_silencio.py --comparar <mariadb.json> <postgres.json>

Cria os dados numa transação, chama as funções do próprio ERPNext e desfaz tudo ao fim. O MariaDB é a
referência. Sai com 1 se a base mudar ou, na comparação, se algum caso diferir. `-v` mostra cada recusa.
"""

import json
import sys

if sys.argv[1:2] == ["--comparar"]:
	lidos = []
	for caminho in sys.argv[2:4]:
		with open(caminho, encoding="utf-8") as arquivo:
			lidos.append(json.load(arquivo))

	maria, postgres = lidos
	casos = sorted(maria.keys() | postgres.keys())
	diferentes = [k for k in casos if maria.get(k) != postgres.get(k)]

	for k in diferentes:
		print(f"DIFERENTE {k}\n    MariaDB    {maria.get(k)}\n    PostgreSQL {postgres.get(k)}")

	print(f"{len(diferentes)} de {len(casos)} casos diferem")
	sys.exit(bool(diferentes))

import frappe
from frappe.utils import add_days, today

saida = {}
P = "SILPG"
VERBOSO = "-v" in sys.argv


def caso(nome):
	"""Roda a função na hora, guarda o que ela devolveu e desfaz o que ela gravou."""

	def aplicar(funcao):
		frappe.db.savepoint("caso")
		frappe.local.message_log = []

		try:
			saida[nome] = funcao()
		except Exception as erro:
			saida[nome] = f"RECUSADO {type(erro).__name__}"

			if VERBOSO:
				print("   ", nome, repr(erro)[:300])

		frappe.db.rollback(save_point="caso")
		print(f"{nome:46} {saida[nome]}", flush=True)

	return aplicar


def novo(doctype, **campos):
	return frappe.get_doc({"doctype": doctype, **campos}).insert(ignore_permissions=True)


def gravar(doctype, nome, **campos):
	"""Linha direto na tabela, sem as validações: monta o estado que a função vai ler."""
	doc = frappe.get_doc({"doctype": doctype, **campos})
	doc.name = nome
	doc.db_insert()
	return doc


def item(codigo, **campos):
	return novo(
		"Item", item_code=codigo, item_name=codigo, item_group=GRUPO, stock_uom=UOM, **campos
	).name


def precos(codigo):
	"""Preço base de 100, sem data inicial, e preço de 80 vigente desde ontem."""
	for inicio, valor in ((None, 100), (add_days(today(), -1), 80)):
		preco = novo("Item Price", item_code=codigo, price_list=LISTA, uom=UOM, price_list_rate=valor)
		preco.db_set("valid_from", inicio)


def aceita(*criar):
	"""Quantos dos documentos o sistema aceitou."""
	aceitos = 0

	for funcao in criar:
		frappe.db.savepoint("um")

		try:
			funcao()
			aceitos += 1
		except Exception as erro:
			if VERBOSO:
				print("   ", repr(erro)[:200])

			frappe.db.rollback(save_point="um")

	return aceitos


def importando(criar):
	"""A mesma criação, como na importação de dados."""

	def funcao():
		frappe.flags.in_import = True

		try:
			criar()
		finally:
			frappe.flags.in_import = False

	return funcao


def repeticao(doctype, criar, nome):
	"""O que o cadastro aceita quando o nome só muda na caixa ou no acento. `nome` monta o identificador."""

	def renomear(de, para):
		return lambda: frappe.rename_doc(doctype, nome(de), nome(para), force=True)

	return {
		"mesmo texto": aceita(lambda: criar("silpg a"), lambda: criar("silpg a")),
		"outra caixa": aceita(lambda: criar("silpg b"), lambda: criar("SILPG B")),
		"outro acento": aceita(lambda: criar("Silpg São"), lambda: criar("silpg sao")),
		"importado": aceita(importando(lambda: criar("Silpg B"))),
		"diferentes": aceita(lambda: criar("silpg c"), lambda: criar("silpg d")),
		"renomeado para existente": aceita(renomear("silpg c", "SILPG D")),
		"renomeado so na caixa": aceita(renomear("silpg c", "SILPG C")),
	}


def folha(doctype):
	return frappe.get_all(doctype, {"is_group": 0}, pluck="name", order_by="name", limit=1)[0]


def provar_precos():
	@caso("preco: base sem data x vigente desde ontem")
	def _():
		from erpnext.stock.get_item_details import get_item_price, get_item_prices_for_stock_uom

		i = item(P + "-1")
		precos(i)
		ctx = {"price_list": LISTA, "uom": UOM, "transaction_date": today()}
		return [
			float(get_item_price(ctx, i)[0].price_list_rate),
			float(get_item_prices_for_stock_uom(ctx, [i])[i].price_list_rate),
		]

	@caso("preco no PDV: base sem data x vigente")
	def _():
		from erpnext.selling.page.point_of_sale import point_of_sale as pdv

		i = item(P + "-2", is_stock_item=0)
		precos(i)
		pdv.check_pos_profile_access = lambda *a, **k: None
		gravar("POS Profile", P, company=EMPRESA, warehouse=DEPOSITO, currency="BRL")
		achados = pdv.get_items(0, 20, LISTA, "All Item Groups", P, i)["items"]
		return [float(d["price_list_rate"]) for d in achados if d["item_code"] == i]

	@caso("regra de preco: sem prioridade, 1 e 5 (grupo)")
	def _():
		from erpnext.accounts.doctype.pricing_rule.pricing_rule import get_pricing_rule_for_item
		from erpnext.stock.get_item_details import ItemDetailsCtx

		i = item(P + "-3")
		comum = {
			"selling": 1,
			"company": EMPRESA,
			"currency": "BRL",
			"rate_or_discount": "Discount Percentage",
			"price_or_product_discount": "Price",
			"valid_from": add_days(today(), -5),
		}
		no_item = {"apply_on": "Item Code", "items": [{"item_code": i, "uom": UOM}]}
		no_grupo = {"apply_on": "Item Group", "item_groups": [{"item_group": GRUPO}]}
		novo("Pricing Rule", title="a", discount_percentage=5, **no_item, **comum)
		novo("Pricing Rule", title="b", discount_percentage=10, has_priority=1, priority="1", **no_item, **comum)
		novo("Pricing Rule", title="c", discount_percentage=30, has_priority=1, priority="5", **no_grupo, **comum)
		regra = get_pricing_rule_for_item(
			ItemDetailsCtx(
				item_code=i,
				item_group=GRUPO,
				qty=1,
				stock_qty=1,
				uom=UOM,
				stock_uom=UOM,
				conversion_factor=1,
				conversion_rate=1,
				price_list=LISTA,
				price_list_rate=100,
				currency="BRL",
				company=EMPRESA,
				customer=CLIENTE,
				warehouse=DEPOSITO,
				transaction_date=today(),
				transaction_type="selling",
				doctype="Sales Invoice",
				parenttype="Sales Invoice",
				name=None,
			)
		)
		return float(regra.get("discount_percentage") or 0)


def provar_igualdade():
	@caso("nota do fornecedor repetida (nf-1a / NF-1A)")
	def _():
		frappe.db.set_single_value("Accounts Settings", "check_supplier_invoice_uniqueness", 1)
		i = item(P + "-5", is_stock_item=0)
		fornecedor = novo(
			"Supplier", supplier_name=P + " Fornecedor", supplier_group=folha("Supplier Group")
		).name

		def nota(numero):
			return lambda: novo(
				"Purchase Invoice",
				company=EMPRESA,
				supplier=fornecedor,
				bill_no=numero,
				bill_date=today(),
				currency="BRL",
				conversion_rate=1,
				items=[{"item_code": i, "qty": 1, "rate": 10, "uom": UOM, "conversion_factor": 1}],
			)

		return {
			"mesmo texto": aceita(nota("nf-9z"), nota("nf-9z")),
			"outra caixa": aceita(nota("nf-1a"), nota("NF-1A")),
			"numeros diferentes": aceita(nota("nf-2a"), nota("nf-2b"), nota("nf-2")),
		}

	@caso("codigo de barras repetido (abc / ABC)")
	def _():
		def com(codigo, barras):
			return lambda: item(codigo, barcodes=[{"barcode": barras}])

		return {
			"mesmo texto": aceita(com(P + "-6", "zz-9"), com(P + "-7", "zz-9")),
			"outra caixa": aceita(com(P + "-8", "silpg-abc"), com(P + "-9", "SILPG-ABC")),
			"diferentes": aceita(com(P + "-20", "silpg-abd"), com(P + "-21", "silpg-abe")),
			"numero, e nao texto": aceita(com(P + "-22", 98761234), com(P + "-23", 98761234)),
		}

	@caso("leitura de codigo de barras em outra caixa")
	def _():
		from erpnext.stock.doctype.quick_stock_balance.quick_stock_balance import get_stock_item_details
		from erpnext.stock.get_item_details import get_item_code
		from erpnext.stock.utils import scan_barcode

		i = item(P + "-10", barcodes=[{"barcode": "silpg-leitura"}])
		lido = "SILPG-LEITURA"
		return {
			"formulario": scan_barcode(lido).get("item_code") == i,
			"detalhes do item": aceita(lambda: get_item_code(barcode=lido)),
			"saldo rapido": aceita(lambda: get_stock_item_details(DEPOSITO, today(), barcode=lido)),
			"inexistente": bool(scan_barcode("SILPG-LEITURA-2")),
			"numero inexistente": bool(scan_barcode(98769876)),
		}

	@caso("item repetido (silpg-x / SILPG-X)")
	def _():
		return {
			"outra caixa": aceita(lambda: item("silpg-x"), lambda: item("SILPG-X")),
			"importado": aceita(importando(lambda: item("Silpg-X"))),
			"diferentes": aceita(lambda: item("silpg-y"), lambda: item("silpg-z")),
			"renomeado para existente": aceita(lambda: frappe.rename_doc("Item", "silpg-y", "SILPG-Z")),
			"renomeado so na caixa": aceita(lambda: frappe.rename_doc("Item", "silpg-y", "SILPG-Y")),
		}

	@caso("cliente repetido (caixa e acento)")
	def _():
		for nome in ("Silpg Padaria São João", "SILPG PADARIA SAO JOAO", "silpg padaria são joão", "Silpg Padaria Sol"):
			novo(
				"Customer",
				customer_name=nome,
				customer_type="Company",
				customer_group=folha("Customer Group"),
				territory=folha("Territory"),
			)

		return sorted(frappe.get_all("Customer", {"customer_name": ["like", "silpg padaria%"]}, pluck="name"))

	@caso("lead repetido por e-mail (caixa)")
	def _():
		def lead(email):
			return lambda: novo("Lead", lead_name=P, email_id=email)

		return {
			"mesmo texto": aceita(lead("a@silpg.test"), lead("a@silpg.test")),
			"outra caixa": aceita(lead("b@silpg.test"), lead("B@silpg.test")),
			"diferentes": aceita(lead("c@silpg.test"), lead("d@silpg.test")),
		}

	@caso("lead achado pelo e-mail em outra caixa")
	def _():
		"""As rotinas que criam o lead quando não o acham têm de achar o que já existe."""
		from erpnext.crm.doctype.lead.lead import make_lead_from_communication

		lead = novo("Lead", lead_name=P, email_id="e@silpg.test").name
		oportunidade = frappe.get_doc({"doctype": "Opportunity", "contact_email": "E@silpg.test"})
		oportunidade.make_new_lead_if_required()
		agenda = frappe.get_doc({"doctype": "Appointment", "customer_email": "E@silpg.test", "customer_name": P})
		agenda.link_customer_lead()
		mensagem = novo("Communication", subject=P, sender="E@silpg.test", communication_type="Communication")
		return [
			oportunidade.party_name == lead,
			agenda.party == lead,
			make_lead_from_communication(mensagem.name) == lead,
		]

	@caso("cliente achado pelo e-mail do contato em outra caixa")
	def _():
		cliente = novo(
			"Customer",
			customer_name=P + " Contato",
			customer_type="Company",
			customer_group=folha("Customer Group"),
			territory=folha("Territory"),
		).name
		novo(
			"Contact",
			first_name=P,
			email_ids=[{"email_id": "f@silpg.test", "is_primary": 1}],
			links=[{"link_doctype": "Customer", "link_name": cliente}],
		)
		oportunidade = frappe.get_doc({"doctype": "Opportunity", "contact_email": "F@silpg.test"})
		oportunidade.make_new_lead_if_required()
		agenda = frappe.get_doc({"doctype": "Appointment", "customer_email": "F@silpg.test", "customer_name": P})
		agenda.link_customer_lead()
		return [oportunidade.party_name == cliente, agenda.party == cliente]

	@caso("regra de imposto (Cuiabá/CUIABÁ/Cuiaba/Santos)")
	def _():
		from erpnext.accounts.doctype.tax_rule import tax_rule

		gravar(
			"Tax Rule",
			P,
			tax_type="Sales",
			billing_city="Cuiabá",
			company=EMPRESA,
			sales_tax_template=P,
			priority=1,
		)
		gravar("Sales Taxes and Charges Template", P, title=P, company=EMPRESA)
		return [
			bool(tax_rule.get_tax_template(today(), {"billing_city": cidade, "company": EMPRESA}))
			for cidade in ("Cuiabá", "CUIABÁ", "Cuiaba", "Santos")
		]

	@caso("cupom repetido (caixa)")
	def _():
		def cupom(nome, codigo):
			return lambda: novo(
				"Coupon Code",
				coupon_name=nome,
				coupon_code=codigo,
				coupon_type="Promotional",
				from_external_ecomm_platform=1,
			)

		return {
			"mesmo codigo": aceita(cupom("silpg a", "silpg10"), cupom("silpg b", "silpg10")),
			"codigo em outra caixa": aceita(cupom("silpg c", "silpg20"), cupom("silpg d", "SILPG20")),
			"nome em outra caixa": aceita(cupom("silpg e", "silpg30"), cupom("SILPG E", "silpg31")),
			"diferentes": aceita(cupom("silpg f", "silpg40"), cupom("silpg g", "silpg41")),
		}


def provar_cadastros():
	sigla = frappe.db.get_value("Company", EMPRESA, "abbr")
	grupo = frappe.get_all(
		"Account",
		{"company": EMPRESA, "is_group": 1, "root_type": "Liability", "parent_account": ["is", "set"]},
		pluck="name",
		order_by="name",
		limit=1,
	)[0]

	def com_sigla(nome):
		return f"{nome} - {sigla}"

	def conta(nome, **campos):
		return novo("Account", account_name=nome, company=EMPRESA, parent_account=grupo, **campos)

	def fornecedor(nome):
		return novo(
			"Supplier", supplier_name=nome, supplier_type="Company", supplier_group=folha("Supplier Group")
		)

	def contas(nome):
		"""Contas da empresa com esse nome, sem olhar a caixa."""
		todas = frappe.get_all("Account", {"company": EMPRESA}, pluck="account_name")
		return sorted(n for n in todas if n.lower() == nome.lower())

	@caso("fornecedor repetido (caixa e acento)")
	def _():
		return repeticao("Supplier", fornecedor, str)

	@caso("conta repetida (caixa e acento)")
	def _():
		return repeticao("Account", conta, com_sigla)

	@caso("deposito repetido (caixa e acento)")
	def _():
		return repeticao(
			"Warehouse", lambda nome: novo("Warehouse", warehouse_name=nome, company=EMPRESA), com_sigla
		)

	@caso("numero de conta repetido (caixa)")
	def _():
		def numerada(nome, numero):
			return lambda: conta(nome, account_number=numero)

		return {
			"mesmo texto": aceita(numerada("silpg n1", "9z.1"), numerada("silpg n2", "9z.1")),
			"outra caixa": aceita(numerada("silpg n3", "9z.a"), numerada("silpg n4", "9Z.A")),
			"diferentes": aceita(numerada("silpg n5", "9z.b"), numerada("silpg n6", "9z.c")),
			"numero, e nao texto": aceita(numerada("silpg n7", 98761), numerada("silpg n8", 98761)),
		}

	@caso("conta da filial achada em outra caixa")
	def _():
		conta("Silpg Filial")
		matriz = frappe.get_doc({"doctype": "Account", "account_name": "SILPG FILIAL", "parent_account": grupo})
		matriz.create_account_for_child_company({EMPRESA: grupo}, [EMPRESA], "grupo")
		return contas("silpg filial")

	@caso("conta de imposto achada em outra caixa")
	def _():
		from erpnext.setup.setup_wizard.operations.taxes_setup import get_or_create_account

		existente = conta("Silpg Imposto").name
		return get_or_create_account(EMPRESA, {"account_name": "SILPG IMPOSTO"}).name == existente

	@caso("conta do meio de pagamento em outra caixa")
	def _():
		from erpnext.accounts.utils import create_payment_gateway_account

		conta("Silpg Gateway")

		try:
			create_payment_gateway_account("SILPG GATEWAY", company=EMPRESA)
		except frappe.DoesNotExistError:
			pass  # sem o app payments, para depois de achar ou criar a conta, que é o que se mede

		return contas("silpg gateway")

	@caso("fornecedor da nota importada em outra caixa")
	def _():
		from erpnext.regional.doctype.import_supplier_invoice.import_supplier_invoice import create_supplier

		return [
			create_supplier(folha("Supplier Group"), {"supplier": nome, "tax_id": f"{P}{n}"})
			for n, nome in enumerate(("Silpg Itália", "SILPG ITALIA", "silpg itália", "Silpg Italiana"))
		]


def provar_estoque():
	@caso("lote por validade: sem validade, 30 e 90 dias")
	def _():
		from erpnext.stock.doctype.serial_and_batch_bundle.serial_and_batch_bundle import get_auto_batch_nos

		i = item(P + "-4", has_batch_no=1)

		for sufixo, validade in (("SEM", None), ("30D", add_days(today(), 30)), ("90D", add_days(today(), 90))):
			lote = f"{P}-{sufixo}"
			novo("Batch", batch_id=lote, item=i, expiry_date=validade)
			linha = {
				"item_code": i,
				"qty": 5,
				"t_warehouse": DEPOSITO,
				"basic_rate": 1,
				"batch_no": lote,
				"use_serial_batch_fields": 1,
				"uom": UOM,
				"stock_uom": UOM,
				"conversion_factor": 1,
			}
			novo("Stock Entry", company=EMPRESA, stock_entry_type="Material Receipt", items=[linha]).submit()

		lotes = get_auto_batch_nos(
			frappe._dict(item_code=i, warehouse=DEPOSITO, qty=7, based_on="Expiry")
		)
		return [[d.batch_no, float(d.qty)] for d in lotes]

	@caso("busca de lote: rotulo sem e com validade")
	def _():
		from erpnext.controllers.queries import get_batch_no

		i = item(P + "-11", has_batch_no=1)
		resposta = {}

		for sufixo, validade in (("SEM", None), ("COM", "2099-12-31")):
			lote = f"{P}-R{sufixo}"
			novo("Batch", batch_id=lote, item=i, manufacturing_date=None, expiry_date=validade).db_set(
				"manufacturing_date", None
			)

			for legado in (0, 1):
				if legado:
					gravar(
						"Stock Ledger Entry",
						f"{lote}-L",
						item_code=i,
						warehouse=DEPOSITO,
						batch_no=lote,
						actual_qty=5,
						company=EMPRESA,
						posting_datetime=today(),
						docstatus=1,
					)
				else:
					linha = {
						"item_code": i,
						"qty": 5,
						"t_warehouse": DEPOSITO,
						"basic_rate": 1,
						"batch_no": lote,
						"use_serial_batch_fields": 1,
						"uom": UOM,
						"stock_uom": UOM,
						"conversion_factor": 1,
					}
					novo(
						"Stock Entry", company=EMPRESA, stock_entry_type="Material Receipt", items=[linha]
					).submit()

				achados = get_batch_no("Batch", lote, "name", 0, 20, {"item_code": i, "warehouse": DEPOSITO})
				resposta[f"{sufixo} {'livro antigo' if legado else 'pacote'}"] = [list(d[:4]) for d in achados]

		return resposta

	@caso("custo na ficha tecnica com saldo zerado")
	def _():
		from erpnext.manufacturing.doctype.bom.bom import get_valuation_rate

		i = item(P + "-12", valuation_rate=7)
		frappe.db.delete("Bin", {"item_code": i})
		gravar("Bin", P, item_code=i, warehouse=DEPOSITO, actual_qty=0, stock_value=0)
		return float(get_valuation_rate(frappe._dict(item_code=i, company=EMPRESA)) or 0)

	@caso("custo de servico comprado e devolvido")
	def _():
		from erpnext.stock.get_item_details import _get_valuation_rate

		i = item(P + "-13", is_stock_item=0)

		for n, qtd in enumerate((1, -1)):
			gravar(
				"Purchase Invoice Item",
				f"{P}-{n}",
				item_code=i,
				qty=qtd,
				conversion_factor=1,
				base_net_amount=10 * qtd,
				docstatus=1,
				parent=P,
				parenttype="Purchase Invoice",
			)

		return float(_get_valuation_rate(i, EMPRESA, DEPOSITO)["valuation_rate"])

	@caso("custo do lote antigo com saldo zerado")
	def _():
		from erpnext.stock.stock_ledger import get_valuation_rate

		i = item(P + "-14", has_batch_no=1, valuation_rate=7)
		novo("Batch", batch_id=P + "-Z", item=i).db_set("use_batchwise_valuation", 1)

		for n, qtd in enumerate((5, -5)):
			gravar(
				"Stock Ledger Entry",
				f"{P}-S{n}",
				item_code=i,
				warehouse=DEPOSITO,
				batch_no=P + "-Z",
				actual_qty=qtd,
				stock_value_difference=10 * qtd,
				company=EMPRESA,
				voucher_type="Stock Entry",
				voucher_no=f"{P}-{n}",
				posting_date=today(),
				posting_time="00:00:00",
				posting_datetime=today(),
				docstatus=1,
			)

		taxa = get_valuation_rate(i, DEPOSITO, "Stock Entry", "outro", company=EMPRESA, batch_no=P + "-Z")
		return float(taxa or 0)

	@caso("ordem do Total Stock Summary")
	def _():
		from erpnext.stock.report.total_stock_summary.total_stock_summary import execute

		for n in (3, 1, 5, 2, 4):
			i = item(f"{P}-ORD{n}")
			frappe.db.delete("Bin", {"item_code": i})
			gravar("Bin", f"{P}-B{n}", item_code=i, warehouse=DEPOSITO, actual_qty=n)

		linhas = execute(frappe._dict(company=EMPRESA, group_by="Warehouse"))[1]
		return [n for linha in linhas for n in "12345" if f"{P}-ORD{n}" in str(linha)]


frappe.init(site=sys.argv[1])
frappe.connect()
frappe.set_user("Administrator")
frappe.db.commit = lambda *a, **k: None
frappe.flags.in_test = True
CONTADOS = (
	"Item",
	"Customer",
	"Supplier",
	"Account",
	"Warehouse",
	"Lead",
	"Item Price",
	"Purchase Invoice",
	"Batch",
	"Pricing Rule",
	"Bin",
)
antes = {d: frappe.db.count(d) for d in CONTADOS}

try:
	EMPRESA = frappe.get_all("Company", {"country": "Brazil"}, pluck="name", order_by="creation", limit=1)[0]
	DEPOSITO = frappe.get_all(
		"Warehouse",
		{"company": EMPRESA, "is_group": 0, "warehouse_type": ["is", "not set"]},
		pluck="name",
		order_by="name",
		limit=1,
	)[0]
	GRUPO = folha("Item Group")
	UOM = "Nos" if frappe.db.exists("UOM", "Nos") else frappe.get_all("UOM", pluck="name", limit=1)[0]
	LISTA = novo("Price List", price_list_name=P, currency="BRL", selling=1, buying=1, enabled=1).name
	CLIENTE = frappe.get_all("Customer", pluck="name", limit=1)[0]
	provar_precos()
	provar_igualdade()
	provar_cadastros()
	provar_estoque()
finally:
	frappe.db.rollback()
	frappe.clear_cache()

depois = {d: frappe.db.count(d) for d in antes}
print("base intacta" if antes == depois else f"BASE ALTERADA {antes} {depois}")

with open(sys.argv[2], "w", encoding="utf-8") as arquivo:
	json.dump(saida, arquivo, ensure_ascii=False, indent=1, sort_keys=True, default=str)

sys.exit(antes != depois)
