# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Campos do transporte ferroviário: na `Sales Invoice`, para o CT-e, e no `Shipment`, para o MDF-e.

O CT-e descreve o contrato e o tráfego mútuo; o MDF-e, o trem e os vagões. O leiaute está em `docs/cte-modais.md`. A
obrigatoriedade daqui é o aviso da tela; quem recusa é a montagem.
"""

from erpnext_brasil.fiscal.cte_ferroviario import FERROVIAS, TIPOS_DE_TRAFEGO, TRAFEGO_MUTUO
from erpnext_brasil.setup.campos_modal import campo, coluna, no_cte, no_mdfe, secao

__all__ = ["FERROVIA_POR_ROTULO", "TRAFEGO_POR_ROTULO", "get_custom_fields"]

TRAFEGO_POR_ROTULO = {nome.capitalize(): codigo for codigo, nome in TIPOS_DE_TRAFEGO.items()}
FERROVIA_POR_ROTULO = {nome.capitalize(): codigo for codigo, nome in FERROVIAS.items()}

_NO_CTE = no_cte("Ferroviário")
_NO_MDFE = no_mdfe("Ferroviário")
_NO_MUTUO = f"{_NO_CTE}&&doc.br_tipo_trafego=='{TIPOS_DE_TRAFEGO[TRAFEGO_MUTUO].capitalize()}'"


def _da_fatura() -> list[dict]:
	return [
		campo(
			"br_tipo_trafego",
			"Tipo de tráfego",
			"Mútuo quando mais de uma ferrovia faz o transporte.",
			"Select",
			options="\n".join(["", *TRAFEGO_POR_ROTULO]),
			mandatory_depends_on=_NO_CTE,
		),
		campo(
			"br_fluxo_ferroviario",
			"Fluxo ferroviário",
			"Número do contrato com o cliente, até 10 posições.",
			length=10,
			mandatory_depends_on=_NO_CTE,
		),
		coluna("br_coluna_ferroviario"),
		campo(
			"br_responsavel_faturamento",
			"Responsável pelo faturamento",
			"Se for a ferrovia de origem, ela também tem de emitir o CT-e.",
			"Select",
			options="\n".join(["", *FERROVIA_POR_ROTULO]),
			depends_on=_NO_MUTUO,
			mandatory_depends_on=_NO_MUTUO,
		),
		campo(
			"br_ferrovia_emitente",
			"Ferrovia emitente do CT-e",
			"Qual das ferrovias é a sua empresa neste transporte.",
			"Select",
			options="\n".join(["", *FERROVIA_POR_ROTULO]),
			depends_on=_NO_MUTUO,
			mandatory_depends_on=_NO_MUTUO,
		),
		campo(
			"br_frete_trafego_mutuo",
			"Frete do tráfego mútuo",
			"Valor do frete do tráfego mútuo. Obrigatório nesse tráfego.",
			"Currency",
			depends_on=_NO_MUTUO,
		),
		campo(
			"br_chave_cte_origem",
			"Chave do CT-e da ferrovia de origem",
			"44 posições. Obrigatória quando a ferrovia de destino é a responsável pelo faturamento.",
			length=60,
			depends_on=_NO_MUTUO,
		),
		campo(
			"br_ferrovias",
			"Ferrovias envolvidas",
			"As outras ferrovias do tráfego mútuo. Opcional.",
			"Table",
			options="Ferrovia Envolvida",
			depends_on=_NO_MUTUO,
		),
	]


def _do_embarque() -> list[dict]:
	return [
		campo(
			"br_prefixo_trem",
			"Prefixo do trem",
			"Até 10 posições.",
			length=10,
			mandatory_depends_on=_NO_MDFE,
		),
		campo(
			"br_liberacao_trem",
			"Liberação do trem na origem",
			"Data e hora, no fuso do site. Opcional.",
			"Datetime",
		),
		coluna("br_coluna_ferroviario"),
		campo(
			"br_estacao_origem",
			"Estação de origem",
			"Sigla da estação, até 3 posições.",
			length=3,
			mandatory_depends_on=_NO_MDFE,
		),
		campo(
			"br_estacao_destino",
			"Estação de destino",
			"Sigla da estação, até 3 posições.",
			length=3,
			mandatory_depends_on=_NO_MDFE,
		),
		campo(
			"br_vagoes",
			"Vagões carregados",
			"Um por linha, com os pesos em toneladas. Vagão vazio não entra.",
			"Table",
			options="Vagao do Trem",
			mandatory_depends_on=_NO_MDFE,
		),
	]


def get_custom_fields() -> dict[str, list[dict]]:
	nome, rotulo = "br_secao_ferroviario", "Transporte ferroviário"

	return {
		"Sales Invoice": secao(nome, rotulo, _da_fatura(), _NO_CTE, "br_artigos_perigosos"),
		"Shipment": secao(nome, rotulo, _do_embarque(), _NO_MDFE, "br_aerodromo_destino"),
	}
