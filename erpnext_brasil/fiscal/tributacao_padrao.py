# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A tributação que o cadastro do item sugere para a venda dentro do estado.

O caixa não pergunta CST, alíquota nem classificação do IBS/CBS, e sem eles a nota é recusada. Levar só o CST seria
pior do que não levar nada: a nota sairia aceita, com ICMS de 0%. Por isso o ICMS vale em bloco ou não vale.

Não há regra fiscal aqui: quem escolhe a tributação é quem cadastra o item. Este módulo só confere se a escolha está
completa e a leva a linhas que ainda não têm nenhuma.
"""

from erpnext_brasil.fiscal.documento.imposto_item import (
	CSOSN_COM_CREDITO,
	CSOSN_SUPORTADOS,
	CST_ICMS_SUPORTADOS,
)

__all__ = [
	"CAMPOS_DO_IBS_CBS",
	"CAMPOS_DO_ICMS",
	"CAMPOS_DO_SIMPLES",
	"falta_a_aliquota_do_icms",
	"problemas_do_icms",
	"problemas_do_padrao",
	"sugestao_para_linha",
]

CAMPOS_DO_ICMS = {
	"br_cst_icms": "br_cst_icms_venda",
	"br_aliquota_icms": "br_aliquota_icms_venda",
	"br_reducao_icms": "br_reducao_icms_venda",
}
"""Campo da linha → campo do `Item`."""

CAMPOS_DO_SIMPLES = {"br_csosn": "br_csosn_venda"}
"""No lugar de `CAMPOS_DO_ICMS` quando quem vende é do Simples ou MEI. O mesmo item pode ter os dois padrões, um
para cada empresa."""

CSOSN_SEM_CREDITO = "102"

CAMPOS_DO_IBS_CBS = {
	"br_cst_ibs_cbs": "br_cst_ibs_cbs_venda",
	"br_cclasstrib": "br_cclasstrib_venda",
}

CST_COM_ALIQUOTA = ("00", "10", "20", "70")
CST_COM_REDUCAO = ("20", "70")


def falta_a_aliquota_do_icms(linha: dict) -> bool:
	"""O CST da linha exige alíquota e ela está vazia. Zero é vazio: com esses CST a nota de 0% é recusada."""
	return linha.get("br_cst_icms") in CST_COM_ALIQUOTA and not linha.get("br_aliquota_icms")


def problemas_do_icms(cst: str, aliquota, reducao) -> list[str]:
	"""CST, alíquota e redução que não combinam. Vale para o cadastro e para a linha da nota.

	Sem isto o item saía de um jeito e o total de outro: CST 40 com alíquota não leva `vICMS`, mas a apuração o somava no
	total (rejeição 532) e o descontava da base de PIS e COFINS.
	"""
	problemas = []

	if cst in CST_COM_ALIQUOTA and (aliquota or 0) <= 0:
		problemas.append(f"o CST {cst} do ICMS pede a alíquota: sem ela a nota sairia com ICMS de 0%")

	if cst not in CST_COM_ALIQUOTA and aliquota:
		problemas.append("há alíquota de ICMS, mas o CST não é de operação tributada (00, 10, 20 ou 70)")

	if (cst in CST_COM_REDUCAO) != bool(reducao):
		problemas.append("a redução da base do ICMS só existe com o CST 20 ou 70, e eles não existem sem ela")

	return problemas


def problemas_do_padrao(item: dict) -> list[str]:
	"""O que falta ou sobra na tributação cadastrada; lista vazia quando está completa ou ausente."""
	cst = item.get("br_cst_icms_venda") or ""
	problemas = []

	if cst and cst not in CST_ICMS_SUPORTADOS:
		problemas.append(f"o CST {cst} do ICMS não é emitido por este app")
	else:
		problemas += problemas_do_icms(
			cst, item.get("br_aliquota_icms_venda"), item.get("br_reducao_icms_venda")
		)

	csosn = item.get("br_csosn_venda") or ""

	if csosn and csosn not in CSOSN_SUPORTADOS:
		problemas.append(f"o CSOSN {csosn} não é emitido por este app")

	if bool(item.get("br_cst_ibs_cbs_venda")) != bool(item.get("br_cclasstrib_venda")):
		problemas.append("o CST do IBS/CBS e o cClassTrib só existem juntos")

	return problemas


def sugestao_para_linha(
	linha: dict, item: dict, simples: bool = False, nao_contribuinte: bool = False
) -> dict:
	"""Os campos a preencher na linha. Bloco em que a linha já tem algo digitado fica como está.

	O CSOSN 101 cadastrado vira 102 na venda a não contribuinte: a diferença entre os dois é só a permissão de
	crédito, que o consumidor não tem, e a SEFAZ recusa o 101 (600 e 383).
	"""
	if problemas_do_padrao(item):
		return {}

	sugestao = {
		destino: item.get(origem)
		for campos in (CAMPOS_DO_SIMPLES if simples else CAMPOS_DO_ICMS, CAMPOS_DO_IBS_CBS)
		if not any(linha.get(destino) for destino in campos)
		for destino, origem in campos.items()
		if item.get(origem)
	}

	if nao_contribuinte and sugestao.get("br_csosn") == CSOSN_COM_CREDITO:
		sugestao["br_csosn"] = CSOSN_SEM_CREDITO

	return sugestao
