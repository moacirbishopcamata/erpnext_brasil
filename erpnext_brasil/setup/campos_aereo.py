# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Campos do transporte aéreo: na `Sales Invoice`, para o CT-e, e no `Shipment`, para o MDF-e.

O CT-e descreve o frete (tarifa, natureza da carga, artigos perigosos) e o MDF-e, o voo: nenhum campo se repete. O leiaute
está em `docs/cte-modais.md`. A obrigatoriedade daqui é o aviso da tela; quem recusa é a montagem.
"""

from erpnext_brasil.fiscal.cte_aereo import CLASSES_DE_TARIFA, MANUSEIOS, UNIDADES_DO_ARTIGO_PERIGOSO
from erpnext_brasil.setup.campos_modal import campo, coluna, no_cte, no_mdfe, secao

__all__ = [
	"CLASSE_POR_ROTULO",
	"MANUSEIO_POR_ROTULO",
	"UNIDADE_PERIGOSA_POR_ROTULO",
	"get_custom_fields",
]

CLASSE_POR_ROTULO = {nome.capitalize(): codigo for codigo, nome in CLASSES_DE_TARIFA.items()}
MANUSEIO_POR_ROTULO = {f"{codigo} - {nome}": codigo for codigo, nome in MANUSEIOS.items()}
"""As opções de `Manuseio de Carga Aerea`. Os códigos que pedem observação ficam fora (`fiscal/cte_aereo.py`)."""
UNIDADE_PERIGOSA_POR_ROTULO = {nome: codigo for codigo, nome in UNIDADES_DO_ARTIGO_PERIGOSO.items()}
"""As opções da unidade em `Artigo Perigoso`."""

_NO_CTE = no_cte("Aéreo")
_NO_MDFE = no_mdfe("Aéreo")


def _da_fatura() -> list[dict]:
	return [
		campo(
			"br_previsao_entrega",
			"Previsão de entrega",
			"Data prevista para a carga chegar ao destinatário.",
			"Date",
			mandatory_depends_on=_NO_CTE,
		),
		campo(
			"br_classe_tarifa",
			"Classe da tarifa",
			"Tarifa mínima, geral ou específica.",
			"Select",
			options="\n".join(["", *CLASSE_POR_ROTULO]),
			mandatory_depends_on=_NO_CTE,
		),
		campo(
			"br_valor_tarifa",
			"Valor da tarifa",
			"Por kg. Só pode ficar em zero na tarifa mínima.",
			"Currency",
		),
		campo("br_codigo_tarifa", "Código da tarifa", "Até 4 posições. Opcional.", length=4),
		coluna("br_coluna_aereo"),
		campo(
			"br_dimensoes_carga",
			"Dimensões da carga (cm)",
			"Três medidas, como 120X80X100. Vazio só quando a quantidade da carga está em m³.",
			length=14,
		),
		campo("br_minuta", "Número da minuta", "9 dígitos. Opcional.", length=9),
		campo(
			"br_conhecimento_aereo",
			"Número do conhecimento aéreo",
			"11 dígitos: 3 do operador, 7 da série e o verificador. Opcional.",
			length=14,
		),
		campo(
			"br_manuseios",
			"Manuseio da carga",
			"Instruções especiais de manuseio. Opcional.",
			"Table",
			options="Manuseio de Carga Aerea",
		),
		campo(
			"br_artigos_perigosos",
			"Artigos perigosos",
			"Obrigatório quando a carga tem produto que a ONU classifica como perigoso.",
			"Table",
			options="Artigo Perigoso",
		),
	]


def _do_embarque() -> list[dict]:
	aeronave_e_voo = [
		campo(
			"br_nacionalidade_aeronave",
			"Marca de nacionalidade",
			"O começo da matrícula da aeronave, como PR em PR-ABC.",
			length=4,
		),
		campo("br_matricula_aeronave", "Matrícula", "Sem a nacionalidade, como ABC em PR-ABC.", length=6),
		campo(
			"br_numero_voo", "Número do voo", "Empresa e número, como AB1234. De 5 a 9 posições.", length=9
		),
		coluna("br_coluna_aereo"),
		campo("br_data_voo", "Data do voo", "Dia da partida.", "Date"),
		campo(
			"br_aerodromo_embarque",
			"Aeródromo de embarque",
			"Código IATA, com 3 letras. Sem ele, o OACI, com 4. O sistema não confere se o código existe.",
			length=4,
		),
		campo(
			"br_aerodromo_destino",
			"Aeródromo de destino",
			"Código IATA, com 3 letras. Sem ele, o OACI, com 4. O sistema não confere se o código existe.",
			length=4,
		),
	]

	return [
		item if item["fieldtype"] == "Column Break" else {**item, "mandatory_depends_on": _NO_MDFE}
		for item in aeronave_e_voo
	]


def get_custom_fields() -> dict[str, list[dict]]:
	nome, rotulo = "br_secao_aereo", "Transporte aéreo"

	return {
		"Sales Invoice": secao(nome, rotulo, _da_fatura(), _NO_CTE, "br_balsas"),
		"Shipment": secao(nome, rotulo, _do_embarque(), _NO_MDFE, "br_balsas"),
	}
