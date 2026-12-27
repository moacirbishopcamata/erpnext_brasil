# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Apuração de um item: a ordem em que as bases se compõem.

O problema que este módulo resolve
----------------------------------
Cada módulo de tributo sabe calcular o seu imposto a partir de uma base. Nenhum deles
sabe **qual** base — e é aí que mora o erro, porque as bases dependem umas das outras:

1. o **IPI** entra na base do ICMS ou não, conforme a natureza da operação;
2. o **ICMS** é calculado sobre essa base composta;
3. o **ICMS destacado sai** da base de PIS/COFINS (RE 574.706), e o **DIFAL** também (STJ, Tema 1372);
4. **IBS e CBS** são por fora e não integram base nenhuma; o Imposto Seletivo integra a
   deles, e ICMS, PIS e COFINS saem dela de 2026 a 2032 (LC 214/2025, art. 12, § 2º, V;
   o ISS também sai, mas não é apurado aqui).

Calcular os quatro isoladamente e somar produz números plausíveis e errados. A ordem
acima é a regra, e ela fica escrita num lugar só — aqui.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass, field, replace
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.compra_publica import CompraPublica, destinar_ao_ente
from erpnext_brasil.fiscal.impostos.ibs_cbs import (
	ANO_TESTE,
	CRT_REGIME_NORMAL,
	ResultadoIBSCBS,
	calcular_ibs_cbs,
)
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import (
	composicao_do_regime,
	incluir_simples,
	sem_grupo_regular,
)
from erpnext_brasil.fiscal.impostos.icms import ResultadoICMS, arredondar, calcular_difal, calcular_icms
from erpnext_brasil.fiscal.impostos.ipi import ResultadoIPI, calcular_ipi
from erpnext_brasil.fiscal.impostos.pis_cofins import (
	ResultadoContribuicao,
	calcular_pis_cofins,
	contribuicao_extinta,
)
from erpnext_brasil.fiscal.impostos.simples_nacional import (
	CRT_COM_CSOSN,
	CRT_COM_FEDERAIS_NO_DAS,
	contribuicao_no_das,
	ibs_cbs_fora_da_nota,
)
from erpnext_brasil.fiscal.impostos.st_devido import ParametrosSt, StRetido, apurar_st

__all__ = ["ApuracaoItem", "ItemFiscal", "Operacao", "apurar", "apurar_documento"]

ZERO = Decimal("0.00")

# LC 214/2025, art. 12, § 2º, V: os tributos que IBS e CBS substituem ficam fora da base
# enquanto convivem com eles.
ULTIMO_ANO_DE_EXCLUSAO_DA_BASE = 2032


@dataclass(frozen=True)
class Operacao:
	"""Natureza da operação — o que decide as regras, não os valores."""

	destinatario_contribuinte: bool = True
	destinado_a_industrializacao_ou_comercio: bool = True
	regime_pis_cofins: str = "cumulativo"
	ano: int = ANO_TESTE
	excluir_icms_de_pis_cofins: bool = True
	crt: str = ""
	regime_ibs_cbs: str = ""
	"""`tpRegimeIBSCBS`: vazio na maioria das empresas (`ibs_cbs_do_simples.py`)."""
	devolucao: bool = False
	"""Valores chegam negativos e o resultado estorna o que a nota original apurou."""
	compra_publica: CompraPublica | None = None
	"""Venda a ente público: redutor e destinação de IBS e CBS (LC 214/2025, arts. 472 e 473)."""


@dataclass(frozen=True)
class ItemFiscal:
	"""Valores e alíquotas de um item. Alíquotas sempre como fração."""

	valor_produtos: Decimal
	frete: Decimal = ZERO
	seguro: Decimal = ZERO
	outras_despesas: Decimal = ZERO
	descontos: Decimal = ZERO

	aliquota_icms: Decimal = ZERO
	reducao_icms: Decimal = ZERO
	aliquota_interna_destino: Decimal | None = None
	"""Alíquota do ICMS na UF do comprador. `None` quando a venda não deve DIFAL (`difal.py`); zero é alíquota."""
	aliquota_fcp_destino: Decimal = ZERO
	st: ParametrosSt | None = None
	"""`None` quando a linha não retém ICMS-ST (`st_devido.py`)."""
	aliquota_ipi: Decimal = ZERO
	aliquota_credito_sn: Decimal = ZERO
	"""Crédito de ICMS que o optante do Simples transfere no CSOSN 101 (LC 123/2006, art. 23)."""
	aliquota_ibs_sn: Decimal = ZERO
	aliquota_cbs_sn: Decimal = ZERO
	"""Alíquotas efetivas de IBS e CBS dentro do DAS."""
	atividade_sn: str = ""
	"""`cAtivSN`."""
	imposto_seletivo: Decimal = ZERO

	aliquota_ibs_uf: Decimal | None = None
	aliquota_ibs_mun: Decimal | None = None
	aliquota_cbs: Decimal | None = None

	cst_ibs_cbs: str = ""
	classificacao_tributaria: str = ""

	@property
	def valor_liquido(self) -> Decimal:
		"""Valor da operação: produtos mais acessórios, menos descontos.

		É a base de partida de tudo. O IPI **não** entra aqui — ele é calculado sobre
		esta base e depois, conforme a operação, pode ou não se somar à do ICMS.
		"""
		return self.valor_produtos + self.frete + self.seguro + self.outras_despesas - self.descontos


@dataclass(frozen=True)
class ApuracaoItem:
	item: ItemFiscal
	ipi: ResultadoIPI
	icms: ResultadoICMS
	pis_cofins: ResultadoContribuicao
	ibs_cbs: ResultadoIBSCBS
	base_icms: Decimal
	ipi_na_base_do_icms: bool
	difal: dict[str, Decimal] | None = None
	"""O que `calcular_difal` devolve, ou `None` quando não é devido."""
	st: StRetido | None = None

	@property
	def valor_difal(self) -> Decimal:
		return self.difal["difal"] if self.difal else ZERO

	@property
	def valor_fcp_destino(self) -> Decimal:
		return self.difal["fcp"] if self.difal else ZERO

	@property
	def total_item(self) -> Decimal:
		"""Total do item com os tributos que se somam ao preço.

		Somam-se por fora: IPI, ICMS-ST com o seu FCP, IBS, CBS e Imposto Seletivo. **Não** se soma o ICMS, que
		já está dentro do preço (o DIFAL também: LC 87/1996, art. 13, § 1º, I), nem PIS/COFINS, que também são por dentro. Somar o ICMS
		aqui dobraria o imposto — é o erro que a distinção por dentro/por fora existe
		para evitar.
		"""
		return arredondar(
			self.item.valor_liquido
			+ self.ipi.valor
			+ self.item.imposto_seletivo
			+ self.ibs_cbs.ibs
			+ self.ibs_cbs.cbs
			+ (self.st.valor + self.st.fcp if self.st else ZERO)
		)


def apurar(item: ItemFiscal, operacao: Operacao | None = None) -> ApuracaoItem:
	"""Apura todos os tributos de um item, na ordem em que as bases se compõem."""
	operacao = operacao or Operacao()

	if operacao.devolucao:
		return _estornar(apurar(_com_sinal(item, abs), replace(operacao, devolucao=False)))

	if item.valor_liquido < 0:
		raise ValueError("O valor líquido do item ficou negativo; verifique descontos")

	# 0. O que o optante do Simples recolhe no DAS não é apurado na nota, mesmo com alíquota na linha.
	aliquota_ipi = ZERO if operacao.crt in CRT_COM_FEDERAIS_NO_DAS else item.aliquota_ipi
	aliquota_icms = ZERO if operacao.crt in CRT_COM_CSOSN else item.aliquota_icms

	# 1. IPI sobre o valor da operação. O resultado carrega a decisão constitucional
	#    sobre entrar ou não na base do ICMS.
	ipi = calcular_ipi(
		item.valor_produtos,
		aliquota_ipi,
		frete=item.frete,
		seguro=item.seguro,
		outras_despesas=item.outras_despesas,
		descontos=item.descontos,
		destinatario_contribuinte=operacao.destinatario_contribuinte,
		destinado_a_industrializacao_ou_comercio=(operacao.destinado_a_industrializacao_ou_comercio),
	)

	# 2. Base do ICMS: o valor da operação, mais o IPI quando ele compõe. Sem alíquota não há base: o item
	#    isento não a informa, e o total da nota tem de bater com a soma dos itens (rejeição 531).
	base_icms = item.valor_liquido + (ipi.valor if ipi.compoe_base_icms else ZERO) if aliquota_icms else ZERO
	icms = calcular_icms(base_icms, aliquota_icms, item.reducao_icms)
	difal = _apurar_difal(item, base_icms, aliquota_icms)
	icms_do_destino = difal["difal"] + difal["fcp"] if difal else ZERO

	# 3. PIS/COFINS sobre a receita, com o ICMS destacado fora da base.
	#    A partir de 2027 as duas não existem, qualquer que seja o regime cadastrado.
	pis_cofins = (
		contribuicao_extinta(operacao.ano)
		or contribuicao_no_das(operacao.crt)
		or calcular_pis_cofins(
			item.valor_liquido,
			operacao.regime_pis_cofins,
			icms_destacado=icms.valor + icms_do_destino,
			excluir_icms=operacao.excluir_icms_de_pis_cofins,
		)
	)

	# 4. IBS e CBS por fora, sobre o valor da operação sem os tributos que eles substituem,
	#    acrescido do Imposto Seletivo.
	#    O DIFAL é ICMS, e sai junto; a NT 2025.002 o desconta com o FCP na base do Imposto Seletivo (`vBCIS`).
	excluidos = (
		icms.valor + icms_do_destino + pis_cofins.total
		if operacao.ano <= ULTIMO_ANO_DE_EXCLUSAO_DA_BASE
		else ZERO
	)
	ibs_cbs = ibs_cbs_fora_da_nota(operacao.crt, operacao.ano) or _apurar_ibs_cbs(
		item, operacao, item.valor_liquido - excluidos
	)

	return ApuracaoItem(
		item=item,
		ipi=ipi,
		icms=icms,
		pis_cofins=pis_cofins,
		ibs_cbs=ibs_cbs,
		base_icms=arredondar(base_icms),
		ipi_na_base_do_icms=ipi.compoe_base_icms,
		difal=difal,
		st=_apurar_st(item, ipi.valor),
	)


def _apurar_difal(item: ItemFiscal, base: Decimal, interestadual: Decimal) -> dict[str, Decimal] | None:
	"""Sobre a base cheia: a redução dada pela origem não diminui o do destino (Convênio ICMS 153/2015, cl. 1ª, § 2º)."""
	if item.aliquota_interna_destino is None or not interestadual:
		return None

	# Carga interna abaixo da interestadual não gera crédito para o vendedor: o diferencial é zero, e o FCP continua.
	interna = max(item.aliquota_interna_destino, interestadual)

	return calcular_difal(base, interestadual, interna, aliquota_fcp=item.aliquota_fcp_destino)


def _apurar_st(item: ItemFiscal, ipi: Decimal) -> StRetido | None:
	"""Fora de todas as outras bases: não é receita de quem vende, e sim imposto do comprador recolhido por ele."""
	if not item.st:
		return None

	return apurar_st(
		item.st,
		valor_produtos=item.valor_produtos,
		ipi=ipi,
		frete=item.frete,
		seguro=item.seguro,
		outras_despesas=item.outras_despesas,
		descontos=item.descontos,
		reducao_propria=item.reducao_icms,
	)


def _apurar_ibs_cbs(item: ItemFiscal, operacao: Operacao, base: Decimal) -> ResultadoIBSCBS:
	"""A parcela do regime regular, a destinação ao ente público e a parcela do DAS, nessa ordem."""
	composicao = composicao_do_regime(operacao.crt, operacao.regime_ibs_cbs, operacao.ano)

	if composicao.regular:
		ibs_cbs = calcular_ibs_cbs(
			base,
			ano=operacao.ano,
			aliquota_ibs_uf=item.aliquota_ibs_uf,
			aliquota_ibs_mun=item.aliquota_ibs_mun,
			aliquota_cbs=item.aliquota_cbs,
			imposto_seletivo=item.imposto_seletivo,
			# Quem apura pelo regime regular usa as alíquotas dele, seja qual for o CRT.
			crt=operacao.crt and CRT_REGIME_NORMAL,
			classificacao=item.classificacao_tributaria,
		)

		if operacao.compra_publica:
			ibs_cbs = destinar_ao_ente(
				ibs_cbs, operacao.compra_publica, operacao.ano, item.classificacao_tributaria
			)
	else:
		ibs_cbs = sem_grupo_regular()

	return incluir_simples(
		ibs_cbs,
		composicao,
		item.valor_liquido,
		(item.aliquota_ibs_sn, item.aliquota_cbs_sn),
		item.atividade_sn,
		operacao.ano,
		operacao.compra_publica,
	)


def _negar(objeto, *campos: str):
	return replace(objeto, **{campo: -getattr(objeto, campo) for campo in campos})


def _com_sinal(item: ItemFiscal, sinal) -> ItemFiscal:
	"""O ERPNext inverte `net_amount` na devolução, mas copia os campos `br_*` como estavam."""
	campos = ("valor_produtos", "frete", "seguro", "outras_despesas", "descontos", "imposto_seletivo")

	return replace(item, **{campo: sinal(getattr(item, campo)) for campo in campos})


def _estornar(apuracao: ApuracaoItem) -> ApuracaoItem:
	"""A mesma apuração com bases e valores negativos; alíquotas não mudam de sinal."""
	ibs_cbs = _negar(apuracao.ibs_cbs, "base", "ibs_uf", "ibs_mun", "cbs")

	if ibs_cbs.simples:
		ibs_cbs = replace(ibs_cbs, simples=_negar(ibs_cbs.simples, "ibs", "cbs"))

	return replace(
		apuracao,
		item=_com_sinal(apuracao.item, lambda valor: -valor),
		ipi=_negar(apuracao.ipi, "base", "valor"),
		icms=_negar(apuracao.icms, "base", "valor"),
		pis_cofins=_negar(apuracao.pis_cofins, "base", "pis", "cofins"),
		ibs_cbs=ibs_cbs,
		base_icms=-apuracao.base_icms,
		difal=apuracao.difal and {nome: -valor for nome, valor in apuracao.difal.items()},
		st=apuracao.st and apuracao.st.estornado(),
	)


@dataclass(frozen=True)
class ApuracaoDocumento:
	itens: list[ApuracaoItem] = field(default_factory=list)

	def _somar(self, extrair) -> Decimal:
		return sum((extrair(i) for i in self.itens), ZERO)

	@property
	def total_produtos(self) -> Decimal:
		return self._somar(lambda i: i.item.valor_liquido)

	@property
	def total_ipi(self) -> Decimal:
		return self._somar(lambda i: i.ipi.valor)

	@property
	def total_icms(self) -> Decimal:
		return self._somar(lambda i: i.icms.valor)

	@property
	def total_ibs(self) -> Decimal:
		return self._somar(lambda i: i.ibs_cbs.ibs)

	@property
	def total_cbs(self) -> Decimal:
		return self._somar(lambda i: i.ibs_cbs.cbs)

	@property
	def total_documento(self) -> Decimal:
		"""Soma dos totais de item — nunca recalculada sobre a base agregada.

		O validador confere o total contra a soma dos itens; recalcular divergiria em
		centavos e produziria rejeição.
		"""
		return self._somar(lambda i: i.total_item)


def apurar_documento(itens: list[ItemFiscal], operacao: Operacao | None = None) -> ApuracaoDocumento:
	"""Apura um documento inteiro, item a item."""
	if not itens:
		raise ValueError("Documento sem itens")

	return ApuracaoDocumento(itens=[apurar(item, operacao) for item in itens])
