# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os campos do `Item` com a tributação padrão da venda dentro do estado. Ver `fiscal/tributacao_padrao.py`."""

from erpnext_brasil.setup.custom_fields import OPCOES_CSOSN, OPCOES_CST_ICMS

__all__ = ["get_custom_fields"]


def get_custom_fields() -> dict[str, list[dict]]:
	"""Campos do `Item`, no formato de `create_custom_fields`."""
	campos = [
		{
			"fieldname": "br_secao_tributacao_venda",
			"label": "Tributação padrão na venda dentro do estado (Brasil)",
			"fieldtype": "Section Break",
			"collapsible": 1,
			"description": (
				"Preenche a venda, inclusive a do caixa, quando a linha ainda não tem tributação. O que for "
				"digitado na venda prevalece. Não vale para outro estado nem devolução."
			),
		},
		{
			"fieldname": "br_cst_icms_venda",
			"label": "CST do ICMS",
			"fieldtype": "Select",
			"options": OPCOES_CST_ICMS,
			"description": "Para empresa do regime normal ou com excesso de sublimite.",
		},
		{
			"fieldname": "br_aliquota_icms_venda",
			"label": "Alíquota do ICMS (%)",
			"fieldtype": "Percent",
			"depends_on": "eval:['00', '20'].includes(doc.br_cst_icms_venda) || doc.br_aliquota_icms_venda",
			"description": "Obrigatória nos CST 00 e 20.",
		},
		{
			"fieldname": "br_reducao_icms_venda",
			"label": "Redução da base do ICMS (%)",
			"fieldtype": "Percent",
			"depends_on": "eval:doc.br_cst_icms_venda == '20' || doc.br_reducao_icms_venda",
			"description": "Obrigatória no CST 20.",
		},
		{
			"fieldname": "br_csosn_venda",
			"label": "CSOSN",
			"fieldtype": "Select",
			"options": OPCOES_CSOSN,
			"description": (
				"Para empresa do Simples Nacional ou MEI, no lugar do CST. O 101 vira 102 na venda a não "
				"contribuinte, que não aproveita crédito."
			),
		},
		{"fieldname": "br_coluna_tributacao_venda", "fieldtype": "Column Break"},
		{
			"fieldname": "br_cst_ibs_cbs_venda",
			"label": "CST do IBS/CBS",
			"fieldtype": "Data",
			"length": 3,
			"description": "3 dígitos. Informe junto com o cClassTrib.",
		},
		{
			"fieldname": "br_cclasstrib_venda",
			"label": "cClassTrib",
			"fieldtype": "Data",
			"length": 6,
			"description": "6 dígitos.",
		},
	]
	anterior = "br_ex_ipi"

	for campo in campos:
		campo["insert_after"] = anterior
		anterior = campo["fieldname"]

	return {"Item": campos}
