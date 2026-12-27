# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""As linhas de imposto da fatura: o que a apuração soma ao total, o que só reclassifica e o que o usuário lançou à mão.

Não importa `frappe`: é testado sem bench.
"""

from decimal import Decimal

from erpnext_brasil.fiscal.impostos.apuracao import ApuracaoItem

__all__ = ["FCP_ST", "ICMS_ST", "MARCA_AUTOMATICA", "linhas_de_imposto", "reconciliar_tabela_de_impostos"]

# Marca as linhas criadas por este app, para distingui-las das lançadas à mão.
MARCA_AUTOMATICA = "br_gerado_automaticamente"

ICMS_ST = "ICMS-ST"
FCP_ST = "FCP-ST"
"""Como na tabela `Conta do Tributo Retido`."""

ZERO = Decimal("0.00")


def linhas_de_imposto(
	apuracoes: list[ApuracaoItem], contas: dict[str, str], conta_de_deducao: str = ""
) -> list[dict]:
	"""Monta as linhas da tabela `taxes` a partir da apuração do documento.

	`contas` mapeia o tributo à conta contábil: `{"ICMS": "ICMS a Recolher - _TC", ...}`.
	Tributo sem conta configurada é **omitido**, não gravado numa conta genérica — lançar
	imposto em conta errada é pior que não lançar, porque some na conciliação.

	ICMS, DIFAL, FCP, PIS e COFINS já estão no preço: saem em par, o tributo a recolher e a dedução da receita pelo mesmo valor,
	que se anulam no total (`docs/lancamentos-contabeis.md`). `included_in_print_rate` não serve: o ERPNext recusa a
	marca em linha de valor fixo, e a venda não passava da segunda gravação. Sem `conta_de_deducao` o par é omitido;
	é o caso da compra, em que o direito ao crédito não é decidido aqui.

	IBS e CBS de 2026 são informativos: não há recolhimento, e somá-los cobraria do cliente um valor que não é devido.
	"""
	if not apuracoes:
		return []

	def soma(extrair) -> Decimal:
		return sum((extrair(a) for a in apuracoes), ZERO)

	def devido(extrair) -> Decimal:
		return sum((extrair(a.ibs_cbs) for a in apuracoes if not a.ibs_cbs.informativo), ZERO)

	candidatos = [
		("ICMS", soma(lambda a: a.icms.valor), True),
		("DIFAL", soma(lambda a: a.valor_difal), True),
		("FCP do destino", soma(lambda a: a.valor_fcp_destino), True),
		("IPI", soma(lambda a: a.ipi.valor), False),
		(ICMS_ST, soma(lambda a: a.st.valor if a.st else ZERO), False),
		(FCP_ST, soma(lambda a: a.st.fcp if a.st else ZERO), False),
		("PIS", soma(lambda a: a.pis_cofins.pis), True),
		("COFINS", soma(lambda a: a.pis_cofins.cofins), True),
		("IBS", devido(lambda r: r.ibs), False),
		("CBS", devido(lambda r: r.cbs), False),
	]

	linhas = []

	for tributo, valor, por_dentro in candidatos:
		conta = contas.get(tributo)

		if not conta or valor == ZERO or (por_dentro and not conta_de_deducao):
			continue

		linhas.append(_linha_de_imposto(conta, tributo, valor))

		if por_dentro:
			descricao = f"{tributo} sobre vendas (dedução da receita)"
			linhas.append(_linha_de_imposto(conta_de_deducao, descricao, -valor))

	return linhas


def _linha_de_imposto(conta: str, descricao: str, valor: Decimal) -> dict:
	return {
		"charge_type": "Actual",
		"account_head": conta,
		"description": descricao,
		"tax_amount": valor,
		"included_in_print_rate": 0,
	}


def reconciliar_tabela_de_impostos(existentes: list[dict], geradas: list[dict]) -> list[dict]:
	"""Decide a nova tabela de impostos preservando o que o usuário lançou à mão.

	Regra: linhas **sem** a marca automática são de autoria do usuário e sobrevivem
	intactas, na ordem original; as marcadas são descartadas e substituídas pelas recém
	apuradas. Apagar a tabela inteira e regravar destruiria uma linha de frete ou de
	desconto lançada manualmente — e o usuário só perceberia ao conferir o total.

	Está aqui, e não na camada Frappe, para ser testável sem bench: é uma decisão de
	regra, não de persistência.
	"""
	manuais = [linha for linha in existentes if not linha.get(MARCA_AUTOMATICA)]
	novas = [{**linha, MARCA_AUTOMATICA: 1} for linha in geradas]

	return manuais + novas
