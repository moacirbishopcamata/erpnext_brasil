# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Carga de dados fictícios para testar o sistema à mão, num site de desenvolvimento.

	bench --site v16pg.localhost execute erpnext_brasil.tests_bench.dados_de_exemplo.carregar

Cria uma empresa do regime normal com filial, os cadastros e três meses de movimento, tudo pelos documentos do ERPNext: os
hooks do app rodam como na digitação. Nada é transmitido, e nenhuma chave ou protocolo é inventado.

Pessoas, nomes e valores são inventados. CNPJ e CPF têm dígito válido, com raiz `991`/`999`, escolhida por ser alta; isso
**não garante** que o número não exista, então nunca use esta empresa em produção. O NCM é ilustrativo.
"""

from datetime import date, timedelta

import frappe
from frappe.utils import flt, getdate, today

from erpnext_brasil.setup.custom_fields import MODALIDADES_FRETE

MATRIZ, FILIAL = "Papelaria Exemplo Ltda", "Papelaria Exemplo Ltda - Filial Rio"
EMPRESAS = (
	(MATRIZ, "PEX", "99100001000175", "990000003002", "SP"),
	(FILIAL, "PEXRJ", "99100001000256", "99000104", "RJ"),
)

# UF: município, código do IBGE e CEP.
CIDADES = {
	"SP": ("São Paulo", "3550308", "01001-000"),
	"RJ": ("Rio de Janeiro", "3304557", "20040-002"),
	"MG": ("Belo Horizonte", "3106200", "30130-010"),
	"BA": ("Salvador", "2927408", "40020-000"),
	"PR": ("Curitiba", "4106902", "80010-000"),
}

SEM_FRETE = next(rotulo for rotulo, codigo in MODALIDADES_FRETE.items() if str(codigo) == "9")
CONTRIBUINTE, NAO_CONTRIBUINTE = "Contribuinte ICMS", "Não Contribuinte"

# Nome, documento, UF e inscrição estadual (vazia = não contribuinte).
CLIENTES = (
	("Escritório Aurora Ltda", "99100002000110", "SP", "990000012003"),
	("Colégio Horizonte Ltda", "99100003000164", "RJ", "99001119"),
	("Livraria Serra Azul Ltda", "99100004000109", "MG", "9900000000107"),
	("Distribuidora Baía Norte Ltda", "99100005000153", "BA", "990000186"),
	("Gráfica Araucária Ltda", "99100006000106", "PR", "9900000186"),
	("Ana Exemplo da Silva", "99900000188", "SP", ""),
	("Bruno Exemplo Souza", "99900000269", "SP", ""),
	("Carla Exemplo Lima", "99900000340", "RJ", ""),
)
FORNECEDORES = (
	("Fábrica de Cadernos Modelo Ltda", "99100007000142", "SP", "990000021004"),
	("Canetas do Vale Ltda", "99100008000197", "SP", "990000030005"),
	("Tecnologia Exemplo Importadora Ltda", "99100009000131", "PR", "9900001239"),
)

# Código, nome, NCM, custo, venda e fornecedor (posição em FORNECEDORES).
ITENS = (
	("PEX-001", "Caderno universitário 200 folhas", "48202000", 14, 27.9, 0),
	("PEX-002", "Caderno brochura 96 folhas", "48202000", 5.5, 11.9, 0),
	("PEX-003", "Agenda executiva", "48201000", 22, 49.9, 0),
	("PEX-004", "Caneta esferográfica azul", "96081000", 0.9, 2.5, 1),
	("PEX-005", "Lápis preto nº 2", "96091000", 0.6, 1.8, 1),
	("PEX-006", "Marca-texto amarelo", "96082000", 2.1, 5.9, 1),
	("PEX-007", "Mouse USB", "84716053", 18, 39.9, 2),
	("PEX-008", "Teclado USB", "84716052", 35, 79.9, 2),
)
FUNCIONARIOS = (
	("Daniela", "Exemplo Ramos", "99900000420", "Female", "411010"),
	("Eduardo", "Exemplo Nunes", "99900000501", "Male", "521110"),
	("Fernanda", "Exemplo Rocha", "99900000692", "Female", "252210"),
)

DIAS_DE_MOVIMENTO = 84
"""Doze semanas: dá três fechamentos de mês sem deixar a carga lenta. Número escolhido, sem norma por trás."""


def carregar() -> dict:
	"""Cria o que faltar e devolve a contagem **relida do banco**. Repetir não duplica nada."""
	_so_em_desenvolvimento()
	_auxiliares()

	for empresa in EMPRESAS:
		_empresa(*empresa)

	for grupo, doctype in ((CLIENTES, "Customer"), (FORNECEDORES, "Supplier")):
		for parte in grupo:
			_parte(doctype, *parte)

	for item in ITENS:
		_item(*item)

	for funcionario in FUNCIONARIOS:
		_funcionario(*funcionario)

	# Movimento é tudo ou nada: ele só entra se a empresa ainda não tem nenhum.
	if not frappe.db.exists("Purchase Invoice", {"company": MATRIZ}):
		_movimento()

	frappe.db.commit()

	return _contagem()


def _so_em_desenvolvimento() -> None:
	"""A carga submete lançamentos contábeis; num site de cliente seria estrago difícil de desfazer."""
	if not (frappe.conf.get("developer_mode") or frappe.conf.get("allow_tests")):
		frappe.throw("Carga de exemplo só em site com `developer_mode` ou `allow_tests`.")


def _criar(doctype: str, **valores):
	doc = frappe.get_doc({"doctype": doctype, **valores})
	doc.flags.ignore_permissions = True

	return doc.insert()


def _garantir(doctype: str, nome: str, **valores) -> None:
	if not frappe.db.exists(doctype, nome):
		_criar(doctype, **valores)


def _auxiliares() -> None:
	_garantir("Item Group", "Papelaria", item_group_name="Papelaria", parent_item_group="All Item Groups")
	_garantir("UOM", "Unidade", uom_name="Unidade")
	_garantir("Designation", "Assistente", designation_name="Assistente")
	_garantir("Mode of Payment", "Pix", mode_of_payment="Pix", type="Bank")

	for nome, uso in (("Venda Exemplo", "selling"), ("Compra Exemplo", "buying")):
		_garantir("Price List", nome, price_list_name=nome, currency="BRL", enabled=1, **{uso: 1})


def _empresa(nome: str, sigla: str, cnpj: str, ie: str, uf: str) -> None:
	if frappe.db.exists("Company", nome):
		return

	_criar(
		"Company",
		company_name=nome,
		abbr=sigla,
		default_currency="BRL",
		country="Brazil",
		tax_id=cnpj,
		br_inscricao_estadual=ie,
		br_regime_tributario="Regime Normal",
		br_ambiente_sefaz="Homologação",
		br_cnae_principal="4761003",
		br_serie_nfe="1",
		br_serie_nfce="1",
		br_serie_cte="1",
		br_serie_mdfe="1",
	)
	_endereco("Company", nome, uf)


def _endereco(doctype: str, nome: str, uf: str) -> None:
	cidade, ibge, cep = CIDADES[uf]
	_criar(
		"Address",
		address_title=nome,
		address_type="Billing",
		address_line1="Rua dos Exemplos",
		br_numero_endereco="100",
		br_bairro="Centro",
		city=cidade,
		br_codigo_municipio_ibge=ibge,
		state=uf,
		pincode=cep,
		country="Brazil",
		is_primary_address=1,
		is_shipping_address=1,
		links=[{"link_doctype": doctype, "link_name": nome}],
	)


def _parte(doctype: str, nome: str, documento: str, uf: str, ie: str) -> None:
	if frappe.db.exists(doctype, nome):
		return

	prefixo = doctype.lower()
	pessoa = "Company" if len(documento) == 14 else "Individual"
	grupo = {"customer_group": "Commercial", "territory": "All Territories"}
	_criar(
		doctype,
		**{f"{prefixo}_name": nome, f"{prefixo}_type": pessoa},
		**(grupo if doctype == "Customer" else {"supplier_group": "Distributor"}),
		tax_id=documento,
		default_currency="BRL",
		br_indicador_ie=CONTRIBUINTE if ie else NAO_CONTRIBUINTE,
		br_inscricao_estadual=ie,
	)
	_endereco(doctype, nome, uf)


def _item(codigo: str, nome: str, ncm: str, custo: float, venda: float, _fornecedor: int) -> None:
	if frappe.db.exists("Item", codigo):
		return

	_criar(
		"Item",
		item_code=codigo,
		item_name=nome,
		description=nome,
		item_group="Papelaria",
		stock_uom="Unidade",
		is_stock_item=1,
		br_ncm=ncm,
		br_origem_mercadoria=_origem_nacional(),
		br_finalidade_compra="Comercialização",
		br_cst_icms_venda="00",
		br_aliquota_icms_venda=18,
		br_cst_ibs_cbs_venda="000",
		br_cclasstrib_venda="000001",
	)

	for lista, preco in (("Venda Exemplo", venda), ("Compra Exemplo", custo)):
		_criar("Item Price", item_code=codigo, price_list=lista, price_list_rate=preco, uom="Unidade")


def _origem_nacional() -> str:
	"""O rótulo do `Select` que começa com o código 0; o texto inteiro mora na tabela normativa."""
	opcoes = frappe.get_meta("Item").get_field("br_origem_mercadoria").options.splitlines()

	return next(opcao for opcao in opcoes if opcao.startswith("0"))


def _funcionario(nome: str, sobrenome: str, cpf: str, genero: str, cbo: str) -> None:
	if frappe.db.exists("Employee", {"br_cpf": cpf}):
		return

	_criar(
		"Employee",
		first_name=nome,
		last_name=sobrenome,
		company=MATRIZ,
		gender=genero,
		date_of_birth="1990-05-10",
		date_of_joining="2024-03-01",
		designation="Assistente",
		status="Active",
		br_cpf=cpf,
		br_cod_categoria="101",
		br_cod_cbo=cbo,
	)


def _movimento() -> None:
	"""Compra a cada quatro semanas e venda dia sim, dia não. As quantidades seguem o índice: toda carga sai igual."""
	inicio = getdate(today()) - timedelta(days=DIAS_DE_MOVIMENTO)
	deposito = frappe.db.get_value(
		"Warehouse", {"company": MATRIZ, "is_group": 0, "warehouse_type": ("is", "not set")}
	)

	for semana in range(0, 12, 4):
		for posicao, (fornecedor, *_resto) in enumerate(FORNECEDORES):
			_compra(fornecedor, posicao, inicio + timedelta(weeks=semana), deposito)

	for venda in range(DIAS_DE_MOVIMENTO // 2):
		_venda(venda, inicio + timedelta(days=1 + venda * 2), deposito)

	_pedidos_em_aberto(deposito)


def _compra(fornecedor: str, posicao: int, quando: date, deposito: str) -> None:
	nota = _criar(
		"Purchase Invoice",
		company=MATRIZ,
		supplier=fornecedor,
		set_posting_time=1,
		posting_date=quando,
		due_date=quando + timedelta(days=28),
		bill_no=f"{posicao + 1}{quando:%m%d}",
		bill_date=quando,
		currency="BRL",
		buying_price_list="Compra Exemplo",
		update_stock=1,
		set_warehouse=deposito,
		items=[
			{"item_code": codigo, "qty": 200, "rate": custo, "uom": "Unidade", "warehouse": deposito}
			for codigo, _nome, _ncm, custo, _venda, dono in ITENS
			if dono == posicao
		],
	)
	nota.submit()
	_pagar(nota, quando + timedelta(days=28))


def _venda(indice: int, quando: date, deposito: str) -> None:
	cliente, _documento, uf, ie = CLIENTES[indice % len(CLIENTES)]
	escolhidos = [ITENS[(indice + salto) % len(ITENS)] for salto in range(1 + indice % 3)]
	nota = _criar(
		"Sales Invoice",
		company=MATRIZ,
		customer=cliente,
		set_posting_time=1,
		posting_date=quando,
		due_date=quando + timedelta(days=14),
		currency="BRL",
		selling_price_list="Venda Exemplo",
		update_stock=1,
		set_warehouse=deposito,
		br_natureza_operacao="Venda de mercadoria",
		br_indicador_ie=CONTRIBUINTE if ie else NAO_CONTRIBUINTE,
		br_modalidade_frete=SEM_FRETE,
		items=[
			{
				"item_code": codigo,
				"qty": 1 + (indice + ordem) % 5,
				"rate": venda,
				"uom": "Unidade",
				"warehouse": deposito,
				"br_cst_icms": "00",
				# Resolução do Senado 22/1989: 7% do Sudeste para o Nordeste, 12% entre os demais daqui.
				"br_aliquota_icms": {"SP": 18, "BA": 7}.get(uf, 12),
				"br_cst_ibs_cbs": "000",
				"br_cclasstrib": "000001",
			}
			for ordem, (codigo, _nome, _ncm, _custo, venda, _dono) in enumerate(escolhidos)
		],
	)

	# Uma em cada sete fica em rascunho e uma em cada quatro sem pagamento: a tela precisa dos três estados.
	if indice % 7 == 6:
		return

	nota.submit()

	if indice % 4:
		_pagar(nota, quando + timedelta(days=14))


def _pagar(nota, quando: date) -> None:
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	# Pagamento no futuro não existe: a nota recente continua em aberto.
	if quando > getdate(today()):
		return

	pagamento = get_payment_entry(nota.doctype, nota.name, bank_account=_banco())
	pagamento.update(
		{
			"posting_date": quando,
			"mode_of_payment": "Pix",
			"reference_no": nota.name,
			"reference_date": quando,
		}
	)
	pagamento.flags.ignore_permissions = True
	pagamento.insert().submit()


def _banco() -> str:
	return frappe.db.get_value("Account", {"company": MATRIZ, "account_type": "Bank", "is_group": 0})


def _pedidos_em_aberto(deposito: str) -> None:
	entrega = getdate(today()) + timedelta(days=10)
	comum = {"company": MATRIZ, "currency": "BRL", "set_warehouse": deposito}

	for indice in range(4):
		codigo, _nome, _ncm, custo, venda, dono = ITENS[indice * 2]
		linha = {"item_code": codigo, "qty": 10 + indice, "uom": "Unidade", "warehouse": deposito}
		pedido = _criar(
			"Sales Order",
			**comum,
			customer=CLIENTES[indice][0],
			delivery_date=entrega,
			selling_price_list="Venda Exemplo",
			items=[{**linha, "rate": venda, "delivery_date": entrega}],
		)
		compra = _criar(
			"Purchase Order",
			**comum,
			supplier=FORNECEDORES[dono][0],
			schedule_date=entrega,
			buying_price_list="Compra Exemplo",
			items=[{**linha, "rate": custo, "schedule_date": entrega}],
		)

		if indice:
			pedido.submit()
			compra.submit()


def _contagem() -> dict:
	doctypes = (
		"Purchase Invoice",
		"Sales Invoice",
		"Payment Entry",
		"Sales Order",
		"Purchase Order",
		"Employee",
	)
	contagem = {doctype: frappe.db.count(doctype, {"company": MATRIZ}) for doctype in doctypes}
	contagem["Sales Invoice em rascunho"] = frappe.db.count(
		"Sales Invoice", {"company": MATRIZ, "docstatus": 0}
	)
	contagem["Razão: débito menos crédito"] = flt(
		sum(
			flt(linha.debit) - flt(linha.credit)
			for linha in frappe.get_all(
				"GL Entry", {"company": MATRIZ, "is_cancelled": 0}, ["debit", "credit"]
			)
		),
		2,
	)

	return contagem
