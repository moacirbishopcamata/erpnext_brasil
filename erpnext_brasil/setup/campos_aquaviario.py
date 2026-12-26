# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Campos do transporte aquaviário: na `Sales Invoice`, para o CT-e, e no `Shipment`, para o MDF-e.

O que é da embarcação e da viagem tem o mesmo nome nos dois. AFRMM e direção são do frete, e só o CT-e os leva; portos e
códigos da embarcação, só o MDF-e. O leiaute está em `docs/cte-modais.md`.

A obrigatoriedade daqui é o aviso da tela. Quem recusa é a montagem, em `fiscal/cte_aquaviario.py` e
`fiscal/mdfe_aquaviario.py`.
"""

from erpnext_brasil.fiscal.cte_aquaviario import DIRECOES, TIPOS_NAVEGACAO
from erpnext_brasil.fiscal.mdfe import MODAL_AQUAVIARIO, MODAL_RODOVIARIO

__all__ = [
	"DIRECAO_POR_ROTULO",
	"MODAL_MDFE_POR_ROTULO",
	"NAVEGACAO_POR_ROTULO",
	"SO_FORA_DO_AQUAVIARIO",
	"campo_do_modal_mdfe",
	"get_custom_fields",
]

DIRECAO_POR_ROTULO = {nome.capitalize(): codigo for codigo, nome in DIRECOES.items()}
NAVEGACAO_POR_ROTULO = {nome.capitalize(): codigo for codigo, nome in TIPOS_NAVEGACAO.items()}
MODAL_MDFE_POR_ROTULO = {"Rodoviário": MODAL_RODOVIARIO, "Aquaviário": MODAL_AQUAVIARIO}
"""Só os modais com montagem pronta. Os códigos não são os do CT-e."""

SO_FORA_DO_AQUAVIARIO = "eval:doc.br_modal_mdfe!='Aquaviário'"
"""Negado de propósito: o embarque salvo antes deste campo tem o modal vazio, e é rodoviário."""

_NO_CTE = "eval:doc.br_modal_cte=='Aquaviário'"
_NO_MDFE = "eval:doc.br_modal_mdfe=='Aquaviário'"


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


def _campo(nome: str, rotulo: str, descricao: str, tipo: str = "Data", **extras) -> dict:
	return {"fieldname": nome, "label": rotulo, "fieldtype": tipo, "description": descricao, **extras}


def _irin(quando: str) -> dict:
	return _campo(
		"br_irin",
		"IRIN",
		"Identificação da embarcação, até 10 posições. O leiaute não emite sem ele.",
		length=10,
		mandatory_depends_on=quando,
	)


def _embarcacao(quando: str) -> dict:
	return _campo(
		"br_embarcacao",
		"Nome da embarcação",
		"Navio ou empurrador, até 60 posições.",
		length=60,
		mandatory_depends_on=quando,
	)


def _viagem(descricao: str, **extras) -> dict:
	return _campo("br_numero_viagem", "Número da viagem", descricao, length=10, **extras)


def _navegacao() -> dict:
	return _campo(
		"br_tipo_navegacao",
		"Tipo de navegação",
		"Interior, em rios e lagos, ou cabotagem, entre portos do país. Opcional.",
		"Select",
		options="\n".join(["", *NAVEGACAO_POR_ROTULO]),
	)


def _balsas(descricao: str) -> dict:
	return _campo("br_balsas", "Balsas", descricao, "Table", options="Balsa do Comboio")


def _da_fatura() -> list[dict]:
	return [
		_irin(_NO_CTE),
		_embarcacao(_NO_CTE),
		_campo(
			"br_direcao_navegacao",
			"Direção",
			"Para onde a embarcação segue.",
			"Select",
			options="\n".join(["", *DIRECAO_POR_ROTULO]),
			mandatory_depends_on=_NO_CTE,
		),
		_viagem("Só dígitos, sem zero à esquerda. Opcional no CT-e."),
		{"fieldname": "br_coluna_aquaviario", "fieldtype": "Column Break"},
		_navegacao(),
		_campo(
			"br_sem_afrmm",
			"Sem AFRMM",
			"Marque quando a prestação não tem o adicional de frete da marinha mercante. O CT-e declara zero.",
			"Check",
		),
		_campo(
			"br_base_afrmm",
			"Base do AFRMM",
			"Valor da prestação sobre o qual o AFRMM incide. Vazio só com Sem AFRMM marcado.",
			"Currency",
		),
		_campo(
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
		_campo(
			"br_codigo_embarcacao",
			"Código da embarcação",
			"Até 10 posições.",
			length=10,
			mandatory_depends_on=_NO_MDFE,
		),
		_campo(
			"br_tipo_embarcacao",
			"Tipo de embarcação",
			"2 dígitos da tabela do Ministério dos Transportes, que o sistema não confere.",
			length=2,
			mandatory_depends_on=_NO_MDFE,
		),
		_campo("br_mmsi", "MMSI", "9 dígitos, da Anatel. Opcional.", length=9),
		{"fieldname": "br_coluna_aquaviario", "fieldtype": "Column Break"},
		_viagem("Só dígitos, sem zero à esquerda. Obrigatório no MDF-e.", mandatory_depends_on=_NO_MDFE),
		_navegacao(),
		_campo(
			"br_porto_embarque",
			"Porto de embarque",
			"Código na tabela de portos do Ministério dos Transportes, que o sistema não confere.",
			length=5,
			mandatory_depends_on=_NO_MDFE,
		),
		_campo(
			"br_porto_destino",
			"Porto de destino",
			"Código na tabela de portos do Ministério dos Transportes, que o sistema não confere.",
			length=5,
			mandatory_depends_on=_NO_MDFE,
		),
		_campo("br_porto_transbordo", "Porto de transbordo", "Nome do porto. Opcional.", length=60),
		_balsas("Embarcações do comboio, até 30, cada uma com o código. Opcional."),
	]


def _secao(campos: list[dict], quando: str, depois_de: str) -> list[dict]:
	"""A seção e os campos, cada um inserido depois do anterior."""
	secao = {
		"fieldname": "br_secao_aquaviario",
		"label": "Transporte aquaviário",
		"fieldtype": "Section Break",
		"depends_on": quando,
	}
	encadeados = []

	for campo in (secao, *campos):
		encadeados.append({**campo, "insert_after": depois_de})
		depois_de = campo["fieldname"]

	return encadeados


def get_custom_fields() -> dict[str, list[dict]]:
	return {
		"Sales Invoice": _secao(_da_fatura(), _NO_CTE, "br_tipo_servico_cte"),
		"Shipment": _secao(_do_embarque(), _NO_MDFE, "br_protocolo_autorizacao"),
	}
