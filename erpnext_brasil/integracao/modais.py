# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Qual leitor traz os dados de cada modal. O rodoviário não está aqui: os dados dele são do CT-e e do MDF-e em si."""

from erpnext_brasil.fiscal import cte, mdfe
from erpnext_brasil.integracao.modal_aereo import aereo_do_cte, aereo_do_mdfe
from erpnext_brasil.integracao.modal_aquaviario import aquaviario_do_cte, aquaviario_do_mdfe
from erpnext_brasil.integracao.modal_ferroviario import ferroviario_do_cte, ferroviario_do_mdfe

__all__ = ["dados_do_modal_cte", "dados_do_modal_mdfe"]

_DO_CTE = {
	cte.MODAL_AEREO: ("aereo", aereo_do_cte),
	cte.MODAL_AQUAVIARIO: ("aquaviario", aquaviario_do_cte),
	cte.MODAL_FERROVIARIO: ("ferroviario", ferroviario_do_cte),
}
_DO_MDFE = {
	mdfe.MODAL_AEREO: ("aereo", aereo_do_mdfe),
	mdfe.MODAL_AQUAVIARIO: ("aquaviario", aquaviario_do_mdfe),
	mdfe.MODAL_FERROVIARIO: ("ferroviario", ferroviario_do_mdfe),
}


def dados_do_modal_cte(doc, modal: str) -> dict:
	"""O que `DadosCte` recebe do modal, e só dele. Vazio quando o modal não tem leitor."""
	return _ler(_DO_CTE, doc, modal)


def dados_do_modal_mdfe(shipment, modal: str) -> dict:
	"""O que `DadosMdfe` recebe do modal, e só dele. Vazio quando o modal não tem leitor."""
	return _ler(_DO_MDFE, shipment, modal)


def _ler(leitores: dict, documento, modal: str) -> dict:
	if modal not in leitores:
		return {}

	atributo, ler = leitores[modal]

	return {atributo: ler(documento)}
