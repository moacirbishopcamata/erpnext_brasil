# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Alíquota de IBS e CBS vazia numa venda: quando é zero mesmo, e quando é falta de informação.

O Frappe entrega campo de percentual vazio como `0`. Até 2026-12-26 a apuração aceitava esse zero, e a venda de março de
2027 em diante com redução de 60% saía sem CBS e IBS, sem aviso.

Fonte
-----
Informe Técnico 2025.002 v1.80 (12/2026), p. 5 e 7, que define `ind_gIBSCBS`, "Tipo de Alíquota", `pRedIBS` e `pRedCBS`;
lido em cópia de reformatributaria.com. Os valores de cada código foram lidos em 2026-12-26 na tabela do portal da SVRS
(dfe-portal.svrs.rs.gov.br/CFF/ClassificacaoTributaria). Nela, a suspensão (550) e o diferimento 510 **exigem** o grupo
`gIBSCBS`, mas são do tipo "Sem Alíquota": olhar só o indicador do CST recusaria as duas.

Escolhas deste projeto
----------------------
- Sem a tabela importada, o zero é recusado: não há como saber se é o certo, e a nota sairia com imposto a menos.
- A compra fica de fora, e quem chama decide isso: o regime do fornecedor não está no cadastro.
"""

from decimal import Decimal, InvalidOperation

from erpnext_brasil.fiscal.codigos.classificacao import ClassificacaoTributaria
from erpnext_brasil.fiscal.codigos.repositorio import RepositorioClassificacao
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao
from erpnext_brasil.fiscal.impostos.ibs_cbs import ANO_TESTE, CCLASSTRIB_INTEGRAL
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import composicao_do_regime
from erpnext_brasil.fiscal.impostos.simples_nacional import ibs_cbs_fora_da_nota

__all__ = ["problemas_de_aliquota"]

_TIPO_SEM_ALIQUOTA = "sem al"
"""Início do rótulo em minúsculas: a própria SVRS escreve "Sem Alíquota" e "Sem aliquota"."""

_REDUCAO_TOTAL = Decimal(100)


def problemas_de_aliquota(
	itens: list[ItemFiscal], operacao: Operacao, repositorio: RepositorioClassificacao
) -> list[str]:
	"""Uma mensagem por item de venda que não pode ser apurado, dizendo o que informar. Vazio quando está tudo certo."""
	if operacao.ano <= ANO_TESTE or ibs_cbs_fora_da_nota(operacao.crt, operacao.ano):
		return []

	composicao = composicao_do_regime(operacao.crt, operacao.regime_ibs_cbs, operacao.ano)

	if not composicao.regular:
		return []

	mensagens = []

	for numero, item in enumerate(itens, start=1):
		vazias = _aliquotas_vazias(item, com_cbs=composicao.cbs_regular)
		problema = vazias and _problema(item, vazias, operacao.crt, repositorio)

		if problema:
			mensagens.append(f"Item {numero}: {problema}")

	return mensagens


def _aliquotas_vazias(item: ItemFiscal, com_cbs: bool) -> dict[str, str]:
	"""Nome na tela → tributo, das alíquotas sem valor. A CBS que está no DAS não se informa."""
	aliquotas = {
		"IBS estadual": ("IBS", item.aliquota_ibs_uf),
		"IBS municipal": ("IBS", item.aliquota_ibs_mun),
		"CBS": ("CBS", item.aliquota_cbs),
	}

	return {
		nome: tributo
		for nome, (tributo, aliquota) in aliquotas.items()
		if not aliquota and (com_cbs or tributo != "CBS")
	}


def _problema(
	item: ItemFiscal, vazias: dict[str, str], crt: str, repositorio: RepositorioClassificacao
) -> str | None:
	codigo = item.classificacao_tributaria

	if not codigo:
		return "escolha o cClassTrib de IBS e CBS, ou informe as alíquotas na linha."

	if codigo == CCLASSTRIB_INTEGRAL:
		if crt:
			# `calcular_ibs_cbs` usa a alíquota do ano, ou recusa o ano que não conhece.
			return None

		return (
			"cadastre o regime tributário na empresa para o sistema usar as alíquotas-padrão de IBS e CBS, ou "
			"informe-as na linha."
		)

	classificacao = repositorio.classificacoes().get(codigo)

	if classificacao is None:
		return (
			f"não há como saber se o cClassTrib {codigo} tem alíquota zero. Importe a Tabela de Classificação "
			"Tributária do IBS e da CBS, ou informe as alíquotas na linha."
		)

	if _sem_tributacao(classificacao, repositorio):
		return None

	reducoes = {"IBS": classificacao.reducao_ibs, "CBS": classificacao.reducao_cbs}
	faltam = [nome for nome, tributo in vazias.items() if _percentual(reducoes[tributo]) < _REDUCAO_TOTAL]

	if not faltam:
		return None

	return (
		f"informe a alíquota de {', '.join(faltam)} em percentual, já com a redução. O cClassTrib {codigo} é "
		"tributado, e o sistema só conhece as alíquotas da tributação integral."
	)


def _sem_tributacao(classificacao: ClassificacaoTributaria, repositorio: RepositorioClassificacao) -> bool:
	if classificacao.tipo_aliquota.strip().lower().startswith(_TIPO_SEM_ALIQUOTA):
		return True

	cst = repositorio.cst().get(classificacao.cst)

	return cst is not None and cst.proibe("ind_gIBSCBS")


def _percentual(texto: str) -> Decimal:
	"""`60`, `60,0` ou `60.0`. O que não se lê vale zero: sem redução comprovada, a alíquota é exigida."""
	try:
		return Decimal(str(texto).strip().rstrip("%").replace(",", "."))
	except InvalidOperation:
		return Decimal(0)
