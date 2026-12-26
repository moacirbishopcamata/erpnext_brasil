# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que os campos dos modais têm em comum: a escolha do modal no `Shipment` e a forma de cada seção."""

from erpnext_brasil.fiscal.mdfe import MODAL_AEREO, MODAL_AQUAVIARIO, MODAL_FERROVIARIO, MODAL_RODOVIARIO

__all__ = [
	"MODAL_MDFE_POR_ROTULO",
	"SO_NO_RODOVIARIO",
	"campo",
	"campo_do_modal_mdfe",
	"coluna",
	"no_cte",
	"no_mdfe",
	"secao",
]

MODAL_MDFE_POR_ROTULO = {
	"Rodoviário": MODAL_RODOVIARIO,
	"Aéreo": MODAL_AEREO,
	"Aquaviário": MODAL_AQUAVIARIO,
	"Ferroviário": MODAL_FERROVIARIO,
}
"""Os códigos não são os do CT-e."""

SO_NO_RODOVIARIO = "eval:!doc.br_modal_mdfe||doc.br_modal_mdfe=='Rodoviário'"
"""O embarque salvo antes de o campo existir tem o modal vazio, e é rodoviário."""


def no_cte(modal: str) -> str:
	return f"eval:doc.br_modal_cte=='{modal}'"


def no_mdfe(modal: str) -> str:
	return f"eval:doc.br_modal_mdfe=='{modal}'"


def campo_do_modal_mdfe(depois_de: str) -> dict:
	return {
		"fieldname": "br_modal_mdfe",
		"label": "Modal do MDF-e",
		"fieldtype": "Select",
		"options": "\n".join(MODAL_MDFE_POR_ROTULO),
		"default": "Rodoviário",
		"insert_after": depois_de,
		"description": "Meio de transporte da viagem. Decide quais dados o manifesto pede.",
	}


def campo(nome: str, rotulo: str, descricao: str, tipo: str = "Data", **extras) -> dict:
	return {"fieldname": nome, "label": rotulo, "fieldtype": tipo, "description": descricao, **extras}


def coluna(nome: str) -> dict:
	return {"fieldname": nome, "fieldtype": "Column Break"}


def secao(nome: str, rotulo: str, campos: list[dict], quando: str, depois_de: str) -> list[dict]:
	"""A seção e os campos, cada um inserido depois do anterior."""
	inicio = {"fieldname": nome, "label": rotulo, "fieldtype": "Section Break", "depends_on": quando}
	encadeados = []

	for item in (inicio, *campos):
		encadeados.append({**item, "insert_after": depois_de})
		depois_de = item["fieldname"]

	return encadeados
