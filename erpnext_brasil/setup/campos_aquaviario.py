# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Campos do transporte aquaviário: na `Sales Invoice`, para o CT-e, e no `Shipment`, para o MDF-e.

O que é da embarcação e da viagem tem o mesmo nome nos dois. AFRMM e direção são do frete, e só o CT-e os leva; portos e
códigos da embarcação, só o MDF-e. O leiaute está em `docs/cte-modais.md`.

A obrigatoriedade daqui é o aviso da tela. Quem recusa é a montagem, em `fiscal/cte_aquaviario.py` e
`fiscal/mdfe_aquaviario.py`.
"""

from erpnext_brasil.fiscal.cte_aquaviario import DIRECOES, TIPOS_NAVEGACAO
from erpnext_brasil.setup.campos_modal import campo, coluna, no_cte, no_mdfe, secao

__all__ = [
	"DIRECAO_POR_ROTULO",
	"NAVEGACAO_POR_ROTULO",
	"get_custom_fields",
]

DIRECAO_POR_ROTULO = {nome.capitalize(): codigo for codigo, nome in DIRECOES.items()}
NAVEGACAO_POR_ROTULO = {nome.capitalize(): codigo for codigo, nome in TIPOS_NAVEGACAO.items()}

_NO_CTE = no_cte("Aquaviário")
_NO_MDFE = no_mdfe("Aquaviário")


def _irin(quando: str) -> dict:
	return campo(
		"br_irin",
		"IRIN",
		"Identificação da embarcação, até 10 posições. O leiaute não emite sem ele.",
		length=10,
		mandatory_depends_on=quando,
	)


def _embarcacao(quando: str) -> dict:
	return campo(
		"br_embarcacao",
		"Nome da embarcação",
		"Navio ou empurrador, até 60 posições.",
		length=60,
		mandatory_depends_on=quando,
	)


def _viagem(descricao: str, **extras) -> dict:
	return campo("br_numero_viagem", "Número da viagem", descricao, length=10, **extras)


def _navegacao() -> dict:
	return campo(
		"br_tipo_navegacao",
		"Tipo de navegação",
		"Interior, em rios e lagos, ou cabotagem, entre portos do país. Opcional.",
		"Select",
		options="\n".join(["", *NAVEGACAO_POR_ROTULO]),
	)


def _balsas(descricao: str) -> dict:
	return campo("br_balsas", "Balsas", descricao, "Table", options="Balsa do Comboio")


def _da_fatura() -> list[dict]:
	return [
		_irin(_NO_CTE),
		_embarcacao(_NO_CTE),
		campo(
			"br_direcao_navegacao",
			"Direção",
			"Para onde a embarcação segue.",
			"Select",
			options="\n".join(["", *DIRECAO_POR_ROTULO]),
			mandatory_depends_on=_NO_CTE,
		),
		_viagem("Só dígitos, sem zero à esquerda. Opcional no CT-e."),
		coluna("br_coluna_aquaviario"),
		_navegacao(),
		campo(
			"br_sem_afrmm",
			"Sem AFRMM",
			"Marque quando a prestação não tem o adicional de frete da marinha mercante. O CT-e declara zero.",
			"Check",
		),
		campo(
			"br_base_afrmm",
			"Base do AFRMM",
			"Valor da prestação sobre o qual o AFRMM incide. Vazio só com Sem AFRMM marcado.",
			"Currency",
		),
		campo(
			"br_valor_afrmm",
			"Valor do AFRMM",
			"Adicional de frete para renovação da marinha mercante. Informado, não calculado. Vazio só com Sem AFRMM marcado.",
			"Currency",
		),
		_balsas("Até 3 no CT-e. Opcional."),
	]


def _do_embarque() -> list[dict]:
	return [
		_irin(_NO_MDFE),
		_embarcacao(_NO_MDFE),
		campo(
			"br_codigo_embarcacao",
			"Código da embarcação",
			"Até 10 posições.",
			length=10,
			mandatory_depends_on=_NO_MDFE,
		),
		campo(
			"br_tipo_embarcacao",
			"Tipo de embarcação",
			"2 dígitos da tabela do Ministério dos Transportes, que o sistema não confere.",
			length=2,
			mandatory_depends_on=_NO_MDFE,
		),
		campo("br_mmsi", "MMSI", "9 dígitos, da Anatel. Opcional.", length=9),
		coluna("br_coluna_aquaviario"),
		_viagem("Só dígitos, sem zero à esquerda. Obrigatório no MDF-e.", mandatory_depends_on=_NO_MDFE),
		_navegacao(),
		campo(
			"br_porto_embarque",
			"Porto de embarque",
			"Código na tabela de portos do Ministério dos Transportes, que o sistema não confere.",
			length=5,
			mandatory_depends_on=_NO_MDFE,
		),
		campo(
			"br_porto_destino",
			"Porto de destino",
			"Código na tabela de portos do Ministério dos Transportes, que o sistema não confere.",
			length=5,
			mandatory_depends_on=_NO_MDFE,
		),
		campo("br_porto_transbordo", "Porto de transbordo", "Nome do porto. Opcional.", length=60),
		_balsas("Embarcações do comboio, até 30, cada uma com o código. Opcional."),
	]


def get_custom_fields() -> dict[str, list[dict]]:
	nome, rotulo = "br_secao_aquaviario", "Transporte aquaviário"

	return {
		"Sales Invoice": secao(nome, rotulo, _da_fatura(), _NO_CTE, "br_tipo_servico_cte"),
		"Shipment": secao(nome, rotulo, _do_embarque(), _NO_MDFE, "br_protocolo_autorizacao"),
	}
