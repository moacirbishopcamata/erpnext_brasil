# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os campos que a NFS-e lê: do serviço (`Item`), do prestador (`Company`) e da operação (`Sales Invoice`).

O emissor e a série já estão em `custom_fields.py`. Quem lê é `integracao/dps_documento.py`; os rótulos e os códigos
deles, `fiscal/documento/fatura_de_servico.py`.
"""

from erpnext_brasil.fiscal.documento.fatura_de_servico import (
	APURACOES_DO_SIMPLES,
	REGIMES_ESPECIAIS,
	TIPOS_DE_IMUNIDADE,
	TRIBUTACOES_DO_ISS,
)
from erpnext_brasil.setup.larguras import LARGURA

__all__ = ["get_custom_fields"]

_DO_SIMPLES = (
	"eval:(doc.br_regime_tributario||'').startsWith('Simples') && !doc.br_regime_tributario.endsWith('MEI')"
)
_NAO_MEI = "eval:!(doc.br_regime_tributario||'').endsWith('MEI')"


def _opcoes(rotulos) -> str:
	return "\n".join(["", *rotulos])


def _encadear(anterior: str, campos: list[dict]) -> list[dict]:
	encadeados = []

	for campo in campos:
		encadeados.append({**campo, "insert_after": anterior})
		anterior = campo["fieldname"]

	return encadeados


def _do_servico() -> list[dict]:
	return [
		{
			"fieldname": "br_secao_nfse_item",
			"label": "NFS-e (Brasil)",
			"fieldtype": "Section Break",
			"collapsible": 1,
			"depends_on": "eval:!doc.is_stock_item",
		},
		{
			"fieldname": "br_codigo_tributacao_nacional",
			"label": "Código de tributação nacional (NFS-e)",
			"fieldtype": "Data",
			"length": 6,
			"description": "6 dígitos da lista nacional de serviços: item, subitem e desdobro. Obrigatório para emitir.",
		},
		{
			"fieldname": "br_servico_nacional",
			"label": "Serviço na lista nacional",
			"fieldtype": "Small Text",
			"read_only": 1,
			"description": "Nome oficial do código, preenchido ao salvar. Confira se é o serviço prestado.",
		},
		{
			"fieldname": "br_codigo_tributacao_municipal",
			"label": "Código de tributação municipal",
			"fieldtype": "Data",
			"length": 3,
			"description": "3 dígitos, só se o município do prestador tem código próprio para o serviço.",
		},
		{"fieldname": "br_coluna_nfse_item", "fieldtype": "Column Break"},
		{
			"fieldname": "br_codigo_nbs",
			"label": "Código NBS",
			"fieldtype": "Data",
			"length": 9,
			"description": "9 dígitos da NBS 2.0, sem pontos. Obrigatório na nota com IBS e CBS.",
		},
		{
			"fieldname": "br_indicador_operacao",
			"label": "Indicador da operação (cIndOp)",
			"fieldtype": "Data",
			"length": 6,
			"description": "6 dígitos da tabela de IBS e CBS da NFS-e. Obrigatório quando o serviço é tributado por eles.",
		},
	]


def _do_prestador() -> list[dict]:
	return [
		{
			"fieldname": "br_apuracao_simples_nfse",
			"label": "Apuração do ISS no Simples",
			"fieldtype": "Select",
			"options": _opcoes(APURACOES_DO_SIMPLES),
			"length": LARGURA,
			"depends_on": _DO_SIMPLES,
			"description": "Obrigatória na NFS-e de ME e EPP. O ISS vai por fora para quem passou do sublimite.",
		},
		{
			"fieldname": "br_regime_especial_iss",
			"label": "Regime especial do ISS",
			"fieldtype": "Select",
			"options": _opcoes(REGIMES_ESPECIAIS),
			"length": LARGURA,
			"depends_on": _NAO_MEI,
			"description": "Deixe em branco se a prefeitura não concedeu nenhum.",
		},
		{
			"fieldname": "br_informar_im_nfse",
			"label": "Informar a inscrição municipal na NFS-e",
			"fieldtype": "Check",
			"description": (
				"Marque só se o município registrou a inscrição no cadastro nacional da NFS-e: com registro ela é "
				"exigida, e sem ele é recusada."
			),
		},
		{
			"fieldname": "br_carga_simples",
			"label": "Alíquota efetiva do Simples (%)",
			"fieldtype": "Percent",
			"depends_on": _DO_SIMPLES,
			"description": "Vai à NFS-e como carga tributária aproximada (Lei nº 12.741/2012). Atualize todo mês.",
		},
		{
			"fieldname": "br_carga_federal",
			"label": "Carga tributária federal (%)",
			"fieldtype": "Percent",
			"depends_on": _NAO_MEI,
			"description": "Total aproximado de tributos federais do serviço (Lei nº 12.741/2012).",
		},
		{
			"fieldname": "br_carga_estadual",
			"label": "Carga tributária estadual (%)",
			"fieldtype": "Percent",
			"depends_on": _NAO_MEI,
			"description": "Total aproximado de tributos estaduais do serviço. Em geral, zero.",
		},
		{
			"fieldname": "br_carga_municipal",
			"label": "Carga tributária municipal (%)",
			"fieldtype": "Percent",
			"depends_on": _NAO_MEI,
			"description": "Total aproximado de tributos municipais do serviço, como o ISS.",
		},
	]


def _da_operacao() -> list[dict]:
	return [
		{
			"fieldname": "br_secao_nfse_fatura",
			"label": "NFS-e",
			"fieldtype": "Section Break",
			"collapsible": 1,
		},
		{
			"fieldname": "br_competencia_nfse",
			"label": "Data da prestação do serviço",
			"fieldtype": "Date",
			"allow_on_submit": 1,
			"no_copy": 1,
			"description": "Competência da NFS-e. Em branco, vale a data de lançamento da fatura.",
		},
		{
			"fieldname": "br_municipio_prestacao",
			"label": "Município da prestação (código IBGE)",
			"fieldtype": "Data",
			"length": 7,
			"allow_on_submit": 1,
			"description": "7 dígitos. Em branco, vale o município da empresa.",
		},
		{
			"fieldname": "br_tributacao_iss",
			"label": "Tributação do ISS",
			"fieldtype": "Select",
			"options": "\n".join(TRIBUTACOES_DO_ISS),
			"default": next(iter(TRIBUTACOES_DO_ISS)),
			"length": LARGURA,
			"allow_on_submit": 1,
			"description": "Situação do serviço perante o ISS. A exportação ainda não é emitida.",
		},
		{
			"fieldname": "br_tipo_imunidade_iss",
			"label": "Tipo de imunidade",
			"fieldtype": "Select",
			"options": _opcoes(TIPOS_DE_IMUNIDADE),
			"length": 100,
			"allow_on_submit": 1,
			"depends_on": "eval:doc.br_tributacao_iss == 'Imune'",
			"description": "Obrigatório no serviço imune.",
		},
		{"fieldname": "br_coluna_nfse_fatura", "fieldtype": "Column Break"},
		{
			"fieldname": "br_iss_retido",
			"label": "ISS retido pelo tomador",
			"fieldtype": "Check",
			"allow_on_submit": 1,
			"description": "Exige o endereço completo do cliente.",
		},
		{
			"fieldname": "br_aliquota_iss",
			"label": "Alíquota do ISS (%)",
			"fieldtype": "Percent",
			"allow_on_submit": 1,
			"description": (
				"Em geral fica vazia: o emissor nacional a lê do cadastro do município. Preencha se a prefeitura não "
				"a informou, ou no ISS retido de quem é do Simples."
			),
		},
		{
			"fieldname": "br_numero_dps",
			"label": "Número da DPS",
			"fieldtype": "Data",
			"length": 15,
			"read_only": 1,
			"no_copy": 1,
			"description": "Alocado na primeira emissão. Repetir a emissão usa o mesmo número.",
		},
		{
			"fieldname": "br_chave_nfse",
			"label": "Chave da NFS-e",
			"fieldtype": "Data",
			"length": 50,
			"read_only": 1,
			"no_copy": 1,
			"description": "50 posições, gravada quando a nota é autorizada. O histórico está em Transmissao Nfse.",
		},
	]


def get_custom_fields() -> dict[str, list[dict]]:
	"""`{DocType: [definições]}`, no formato de `create_custom_fields`."""
	return {
		"Item": _encadear("br_cclasstrib_venda", _do_servico()),
		"Company": _encadear("br_serie_nfse", _do_prestador()),
		"Sales Invoice": _encadear("br_protocolo_autorizacao", _da_operacao()),
	}
