# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ICMS-ST da venda: quando a linha o pede, com que números ele é calculado e o que falta para calculá-lo.

Quem pede é a **situação tributária** da linha: CST 10 ou 70, CSOSN 201 ou 202. O app não deduz sozinho, porque a cláusula
nona do Convênio ICMS 142/2018 traz exceções que só quem vende conhece, como a venda ao fabricante do mesmo produto. Produto
com margem cadastrada e outra situação gera aviso.

Fontes, lidas em 2026-12-27
---------------------------
- Convênio ICMS 142/2018, no CONFAZ: cláusula décima primeira, III (base), décima segunda (uso e consumo tem outra conta,
  que este app não faz) e décima terceira e § 1º (dedução do imposto da operação própria, também para o Simples).
- Resolução CGSN 140/2018, art. 28, §§ 2º e 3º: o optante do Simples deduz a alíquota interna ou interestadual sobre a
  operação própria, embora não a destaque. Lida na Consulta 115/2018 da SEF/SC, que a transcreve, e não no original.
- FCP na alíquota interna da margem ajustada: **não há regra nacional**. A IN SEFAZ-CE 43/2017 o soma; outros estados o
  tratam à parte (fontes secundárias). Por isso é resposta do cadastro da margem.
- FCP retido: base do ICMS-ST vezes o percentual, menos o FCP da operação própria (NT 2016.002, regra N23d-10, lida em fonte
  secundária). O app não destaca o FCP próprio, e por isso recusa a venda interna com FCP.

Em aberto: se IBS e CBS, cobrados do comprador a partir de 2027, entram na base do ICMS-ST. O convênio fala em "impostos,
contribuições e outros encargos", e não achei norma que decida. Hoje não entram.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass, replace
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.aliquota_interestadual import (
	ALIQUOTA_GERAL,
	ALIQUOTA_IMPORTADO,
	ALIQUOTA_REDUZIDA,
	OrigemDaMercadoriaInvalida,
	aliquota_por_origem_da_mercadoria,
)
from erpnext_brasil.fiscal.impostos.difal import AliquotaInterna
from erpnext_brasil.fiscal.impostos.icms import arredondar, calcular_icms_st
from erpnext_brasil.fiscal.impostos.margem_st import (
	AJUSTAR,
	FCP_SOMADO,
	MargemSt,
	margem_da_operacao,
)
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN

__all__ = [
	"CSOSN_COM_ST",
	"CST_COM_ST",
	"ParametrosSt",
	"StIncompleto",
	"StRetido",
	"VendaSt",
	"apurar_st",
	"margem_sem_uso",
	"parametros_do_st",
	"pede_st",
]

CST_COM_ST = ("10", "70")
CSOSN_COM_ST = ("201", "202")
SITUACOES_FORA_DO_AVISO = ("60", "500")
"""Imposto já retido por outro: a margem não se aplica de novo."""

_INTERESTADUAIS = (ALIQUOTA_IMPORTADO, ALIQUOTA_REDUZIDA, ALIQUOTA_GERAL)


class StIncompleto(ValueError):
	"""A linha pede ICMS-ST, e falta ou sobra algo para calculá-lo."""


@dataclass(frozen=True)
class VendaSt:
	"""O que o documento diz, igual para todas as linhas."""

	uf_origem: str
	uf_destino: str
	contribuinte: bool
	revenda: bool
	crt: str

	@property
	def interestadual(self) -> bool:
		return self.uf_origem != self.uf_destino

	@property
	def do_simples(self) -> bool:
		return self.crt in CRT_COM_CSOSN


@dataclass(frozen=True)
class ParametrosSt:
	"""Os números que a linha guarda, como fração. Mudar o cadastro depois não os altera."""

	margem: Decimal
	aliquota_interna: Decimal
	aliquota_fcp: Decimal
	aliquota_propria: Decimal
	"""A que se deduz. No regime normal é a da própria linha; no Simples, a que um não optante usaria."""


@dataclass(frozen=True)
class StRetido:
	base: Decimal
	valor: Decimal
	fcp: Decimal

	def estornado(self) -> "StRetido":
		return replace(self, base=-self.base, valor=-self.valor, fcp=-self.fcp)


def pede_st(cst: str, csosn: str) -> bool:
	return cst in CST_COM_ST or csosn in CSOSN_COM_ST


def margem_sem_uso(venda: VendaSt, cst: str, csosn: str, margem: MargemSt | None) -> bool:
	"""Produto com margem no estado, vendido a contribuinte para revenda, sem a situação que calcula o ICMS-ST."""
	situacao = cst or csosn

	return bool(
		margem
		and situacao
		and venda.contribuinte
		and venda.revenda
		and not pede_st(cst, csosn)
		and situacao not in SITUACOES_FORA_DO_AVISO
	)


def parametros_do_st(
	venda: VendaSt,
	margem: MargemSt | None,
	interna: AliquotaInterna | None,
	aliquota_da_linha: Decimal,
	origem_da_mercadoria: str,
) -> ParametrosSt:
	"""Os números do cálculo, ou `StIncompleto` com o que falta."""
	if not venda.uf_origem or not venda.uf_destino:
		raise StIncompleto("falta o estado da empresa ou do cliente para calcular o ICMS-ST")

	if not venda.contribuinte or not venda.revenda:
		raise StIncompleto(
			"o ICMS-ST é calculado só na venda a contribuinte, para industrialização ou comércio. "
			"Para uso, consumo ou ativo do comprador a conta é outra, e o app não a faz"
		)

	if not margem:
		raise StIncompleto(
			f"falta a margem do produto em {venda.uf_destino}. Confira o CEST do item e cadastre-a em Margem ICMS ST"
		)

	if not interna:
		raise StIncompleto(
			f"falta a alíquota interna de {venda.uf_destino}. Cadastre-a em Aliquota Interna ICMS"
		)

	if interna.fcp and not venda.interestadual:
		raise StIncompleto(
			f"{venda.uf_destino} cobra FCP deste produto, e o app não destaca o FCP da venda interna, que se deduz do retido"
		)

	propria = _aliquota_propria(venda, interna, aliquota_da_linha, origem_da_mercadoria)

	return ParametrosSt(
		margem=margem_da_operacao(
			margem,
			interestadual=venda.interestadual,
			remetente_do_simples=venda.do_simples,
			aliquota_interestadual=propria,
			aliquota_interna=_interna_do_ajuste(venda, margem, interna),
		),
		aliquota_interna=interna.aliquota,
		aliquota_fcp=interna.fcp,
		aliquota_propria=propria,
	)


def _aliquota_propria(
	venda: VendaSt, interna: AliquotaInterna, da_linha: Decimal, mercadoria: str
) -> Decimal:
	if not venda.do_simples:
		if da_linha <= 0:
			raise StIncompleto("falta a alíquota do ICMS da operação própria")

		if venda.interestadual and da_linha not in _INTERESTADUAIS:
			raise StIncompleto(
				f"a venda para {venda.uf_destino} precisa da alíquota interestadual do ICMS (4%, 7% ou 12%), e a linha tem "
				f"{(da_linha * 100).normalize():f}%"
			)

		return da_linha

	if not venda.interestadual:
		return interna.aliquota

	try:
		return aliquota_por_origem_da_mercadoria(venda.uf_origem, venda.uf_destino, mercadoria)
	except OrigemDaMercadoriaInvalida as erro:
		raise StIncompleto(f"falta a origem da mercadoria no item: {erro}") from erro


def _interna_do_ajuste(venda: VendaSt, margem: MargemSt, interna: AliquotaInterna) -> Decimal:
	"""A "ALQ intra" da fórmula. Só pergunta pelo FCP quando a resposta muda a conta."""
	if not interna.fcp or not venda.interestadual or venda.do_simples or margem.ajuste != AJUSTAR:
		return interna.aliquota

	if not margem.fcp_no_ajuste:
		raise StIncompleto(
			f"{venda.uf_destino} cobra FCP deste produto: diga no cadastro {margem.nome} se ele entra no ajuste da margem"
		)

	return interna.aliquota + interna.fcp if margem.fcp_no_ajuste == FCP_SOMADO else interna.aliquota


def apurar_st(
	parametros: ParametrosSt,
	*,
	valor_produtos: Decimal,
	ipi: Decimal,
	frete: Decimal,
	seguro: Decimal,
	outras_despesas: Decimal,
	descontos: Decimal,
	reducao_propria: Decimal,
) -> StRetido:
	"""O imposto retido de uma linha, cobrado do comprador além do preço."""
	resultado = calcular_icms_st(
		valor_produtos,
		parametros.aliquota_propria,
		parametros.aliquota_interna,
		parametros.margem,
		ipi=ipi,
		frete=frete,
		seguro=seguro,
		outras_despesas=outras_despesas,
		descontos=descontos,
		percentual_reducao_proprio=reducao_propria,
	)

	return StRetido(
		base=resultado.base_st,
		valor=resultado.icms_st,
		fcp=arredondar(resultado.base_st * parametros.aliquota_fcp),
	)
