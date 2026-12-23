# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Campos de ente público: classificação no cadastro, destaque nas telas, empenho e retenção.

O destaque vem do cadastro por `fetch_from`, então a venda e a compra mostram a mesma classificação
sem redigitar nada. Sem dependência do Frappe.
"""

from erpnext_brasil.fiscal.ente_publico import ESFERAS
from erpnext_brasil.fiscal.impostos.compra_publica import NAO_SE_APLICA, OPERACOES
from erpnext_brasil.fiscal.impostos.retencao_publica import DISPENSADO, NATUREZAS

__all__ = ["get_custom_fields"]

DE_VENDA = ("Sales Order", "Delivery Note", "Sales Invoice", "POS Invoice")
DE_COMPRA = ("Purchase Order", "Purchase Receipt", "Purchase Invoice")
COM_NFE = ("Delivery Note", "Sales Invoice")

E_ESTATAL = "eval:['2011','2038'].includes((doc.br_natureza_juridica||'').replace(/\\D/g,''))"


def _encadear(anterior: str, campos: list[dict]) -> list[dict]:
	"""Põe cada campo depois do anterior, na ordem da lista."""
	encadeados = []

	for campo in campos:
		encadeados.append({**campo, "insert_after": anterior})
		anterior = campo["fieldname"]

	return encadeados


def _esfera() -> dict:
	return {
		"fieldname": "br_esfera_estatal",
		"label": "Esfera da empresa estatal",
		"fieldtype": "Select",
		"options": "\n".join(["", *ESFERAS]),
		"depends_on": E_ESTATAL,
		"description": "Só para empresa pública e sociedade de economia mista: a da União retém tributos.",
	}


def _destaque(**extra) -> dict:
	return {
		"fieldname": "br_ente_publico",
		"label": "Ente público",
		"fieldtype": "Data",
		"read_only": 1,
		"in_standard_filter": 1,
		**extra,
	}


def _natureza() -> dict:
	return {
		"fieldname": "br_natureza_juridica",
		"label": "Natureza jurídica",
		"fieldtype": "Data",
		"description": "Código da Receita (ex.: 124-4, Município). A consulta de CNPJ sugere.",
	}


def _da_nfe() -> list[dict]:
	return [
		{
			"fieldname": "br_operacao_governo",
			"label": "Operação com ente público",
			"fieldtype": "Select",
			"options": "\n".join(["", *OPERACOES, NAO_SE_APLICA]),
			"description": "Define redutor e destinação de IBS e CBS a partir da cobrança de 2027 (LC 214/2025).",
		},
		{
			"fieldname": "br_nfe_anteriores_governo",
			"label": "NF-e do recebimento do pagamento",
			"fieldtype": "Small Text",
			"no_copy": 1,
			"depends_on": "eval:doc.br_operacao_governo=='Fornecimento com pagamento já realizado'",
			"mandatory_depends_on": "eval:doc.br_operacao_governo=='Fornecimento com pagamento já realizado'",
			"description": "Uma chave de acesso de 44 dígitos por linha.",
		},
		{
			"fieldname": "br_contrato_publico",
			"label": "Contrato",
			"fieldtype": "Data",
			"length": 60,
		},
	]


def _empenho() -> dict:
	return {
		"fieldname": "br_nota_empenho",
		"label": "Nota de empenho",
		"fieldtype": "Data",
		"length": 22,
		"description": "Até 22 caracteres. Na venda, vai para a NF-e.",
	}


def _retencao() -> list[dict]:
	valores = (
		("br_base_retencao", "Valor a ser pago"),
		("br_ir_retido", "IR retido"),
		("br_csll_retida", "CSLL retida"),
		("br_liquido_apos_retencao", "Líquido após a retenção"),
	)

	return [
		{"fieldname": "br_coluna_retencao_publica", "fieldtype": "Column Break"},
		{
			"fieldname": "br_natureza_retencao",
			"label": "Natureza do fornecimento (retenção)",
			"fieldtype": "Select",
			"options": "\n".join(["", *NATUREZAS, DISPENSADO]),
			"description": "Anexo X da IN RFB 2.356/2026. Em branco, nenhuma retenção é calculada.",
		},
		*(
			{
				"fieldname": nome,
				"label": rotulo,
				"fieldtype": "Currency",
				"options": "currency",
				"read_only": 1,
				"no_copy": 1,
				"depends_on": "br_natureza_retencao",
			}
			for nome, rotulo in valores
		),
		{
			"fieldname": "br_codigo_receita_retencao",
			"label": "Código de receita",
			"fieldtype": "Data",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "br_codigo_receita_retencao",
		},
	]


def _secao(depende_de: str) -> dict:
	return {
		"fieldname": "br_secao_ente_publico",
		"label": "Ente público",
		"fieldtype": "Section Break",
		"depends_on": depende_de,
	}


def get_custom_fields() -> dict[str, list[dict]]:
	"""`{DocType: [definições]}` dos campos de ente público."""
	campos = {
		doctype: _encadear("br_suframa", [_natureza(), _esfera(), _destaque(in_list_view=1)])
		for doctype in ("Customer", "Supplier")
	}
	campos["Company"] = _encadear("br_natureza_juridica", [_esfera(), _destaque()])

	for doctype in DE_VENDA:
		campos[doctype] = _encadear("customer_name", [_destaque(fetch_from="customer.br_ente_publico")])

	for doctype in DE_COMPRA:
		campos[doctype] = _encadear("supplier_name", [_destaque(fetch_from="supplier.br_ente_publico")])

	for doctype in COM_NFE:
		retencao = _retencao() if doctype == "Sales Invoice" else []
		campos[doctype] += _encadear(
			"br_protocolo_autorizacao", [_secao("br_ente_publico"), _empenho(), *_da_nfe(), *retencao]
		)

	campos["Purchase Invoice"] += _encadear(
		"br_ente_publico",
		[
			{
				"fieldname": "br_empresa_ente_publico",
				"label": "A empresa é ente público",
				"fieldtype": "Data",
				"fetch_from": "company.br_ente_publico",
				"read_only": 1,
				"hidden": 1,
			}
		],
	) + _encadear("br_protocolo_autorizacao", [_secao("br_empresa_ente_publico"), _empenho(), *_retencao()])

	return campos
