# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""IBS e CBS na venda a ente público: redutor e destinação ao ente que compra.

Duas regras da LC 214/2025, somadas:

1. **Redutor** (arts. 370 e 472): as alíquotas caem na proporção fixada para o ano. Em 2027 é 39,7%
   (Resolução do Senado nº 61/2026, art. 2º).
2. **Destinação** (arts. 473 e 372): a alíquota dos outros entes vai a zero e a do comprador sobe o
   equivalente. Em 2027 e 2028 isso vale **só para o IBS**: a CBS fica com a União, qualquer que seja
   o comprador.

O resultado foi conferido com as regras UB18-20, UB28-10, UB37-20, UB56-20 e UB82a-20 da NF-e
(NT 2025.002). Consórcio e Comitê Gestor ficam com as alíquotas normais, como exige a UB18-10.

A Resolução fixa o redutor para a CBS e a NF-e tem um `pRedutor` único, que a fórmula da SEFAZ
aplica também ao IBS (0,1%). Seguimos a fórmula, porque divergir dela rejeita a nota.

De 2029 a 2032 a CBS também é destinada, em parcelas: não implementado, e por isso recusado.
"""

from dataclasses import dataclass, fields
from decimal import ROUND_HALF_UP, Decimal

from erpnext_brasil.fiscal.impostos.ibs_cbs import CCLASSTRIB_INTEGRAL, ResultadoIBSCBS
from erpnext_brasil.fiscal.impostos.icms import arredondar

__all__ = [
	"NAO_SE_APLICA",
	"OPERACOES",
	"REDUTOR_POR_ANO",
	"CompraPublica",
	"ResultadoCompraPublica",
	"destinar_ao_ente",
	"redutor_do_ano",
]

INICIO = 2027
FIM_SO_DO_IBS = 2028

REDUTOR_POR_ANO = {2027: Decimal("0.397")}


def redutor_do_ano(ano: int) -> Decimal:
	"""O redutor do ano; recusa o que ainda não foi publicado em vez de supor o anterior."""
	if ano not in REDUTOR_POR_ANO:
		raise ValueError(f"O redutor de compras públicas de {ano} não está embutido")

	return REDUTOR_POR_ANO[ano]


FORNECIMENTO_A_PAGAR = "1"
FORNECIMENTO_JA_PAGO = "3"

NAO_SE_APLICA = "Não se aplica: compra presencial dispensada de licitação"
OPERACOES = {
	"Fornecimento com pagamento posterior": FORNECIMENTO_A_PAGAR,
	"Fornecimento com pagamento já realizado": FORNECIMENTO_JA_PAGO,
}
"""Rótulo -> `tpOperGov`. As notas de recebimento do pagamento (2 e 4) não são emitidas por este app."""

# A alíquota efetiva da NF-e tem 4 casas em percentual, ou 6 como fração.
_CASAS = Decimal("0.000001")
ZERO = Decimal("0")


@dataclass(frozen=True)
class CompraPublica:
	tipo_ente: str
	"""`tpEnteGov`; ver `EntePublico.tipo_na_nfe`."""
	operacao: str
	"""`tpOperGov`."""
	documentos_anteriores: tuple[str, ...] = ()

	def __post_init__(self):
		if self.tipo_ente not in ("1", "2", "3", "4", "5", "6"):
			raise ValueError(f"Tipo de ente governamental inválido: {self.tipo_ente!r}")

		if self.operacao not in OPERACOES.values():
			raise ValueError(f"Tipo de operação com ente governamental não suportado: {self.operacao!r}")

		if self.operacao == FORNECIMENTO_JA_PAGO and not self.documentos_anteriores:
			raise ValueError("Fornecimento já pago exige a chave da NF-e do recebimento do pagamento")

		if self.operacao == FORNECIMENTO_A_PAGAR and self.documentos_anteriores:
			raise ValueError("Fornecimento com pagamento posterior não referencia NF-e anterior")


@dataclass(frozen=True)
class ResultadoCompraPublica(ResultadoIBSCBS):
	"""As alíquotas herdadas são as já destinadas ao ente; os valores já têm o redutor."""

	redutor: Decimal
	efetivas: tuple[Decimal, Decimal, Decimal]
	"""IBS UF, IBS município e CBS depois do redutor."""
	originais: tuple[Decimal, Decimal, Decimal]
	"""As mesmas três, com o redutor e **sem** a destinação: o que a nota detalha à parte."""

	@property
	def valores_originais(self) -> tuple[Decimal, Decimal, Decimal]:
		"""O total cobrado repartido entre os tributos de origem.

		Reparte o total em vez de multiplicar cada alíquota: arredondar alíquotas em separado
		passa da tolerância de R$ 0,04 da SEFAZ em nota de valor alto.
		"""
		soma = sum(self.originais)

		if not soma:
			return ZERO, ZERO, ZERO

		uf, mun = (arredondar(self.total * parte / soma) for parte in self.originais[:2])

		return uf, mun, self.total - uf - mun


def _efetiva(aliquota: Decimal, redutor: Decimal) -> Decimal:
	return (aliquota * (1 - redutor)).quantize(_CASAS, rounding=ROUND_HALF_UP)


def destinar_ao_ente(
	resultado: ResultadoIBSCBS,
	compra: CompraPublica,
	ano: int,
	classificacao: str,
	redutor: Decimal | None = None,
) -> ResultadoIBSCBS:
	"""Aplica redutor e destinação. Antes de 2027 devolve o resultado como veio (art. 372, I)."""
	if ano < INICIO:
		return resultado

	if ano > FIM_SO_DO_IBS:
		raise ValueError(f"A destinação de IBS e CBS a ente público em {ano} ainda não está implementada")

	redutor = redutor_do_ano(ano) if redutor is None else redutor

	if classificacao != CCLASSTRIB_INTEGRAL:
		raise ValueError(
			f"Venda a ente público com cClassTrib {classificacao or 'vazio'} ainda não é suportada: só a tributação "
			f"integral ({CCLASSTRIB_INTEGRAL}). Alíquota uniforme e fornecedor do Simples não têm redutor (art. 472)"
		)

	uf, mun, cbs = resultado.aliquota_ibs_uf, resultado.aliquota_ibs_mun, resultado.aliquota_cbs
	destinadas = {
		"1": (ZERO, ZERO, uf + mun + cbs),
		"2": (uf + mun, ZERO, cbs),
		"3": (uf + mun, ZERO, cbs),
		"4": (ZERO, uf + mun, cbs),
	}.get(compra.tipo_ente, (uf, mun, cbs))
	efetivas = tuple(_efetiva(aliquota, redutor) for aliquota in destinadas)
	valores = [arredondar(resultado.base * aliquota) for aliquota in efetivas]

	herdados = {campo.name: getattr(resultado, campo.name) for campo in fields(ResultadoIBSCBS)}
	herdados.update(zip(("aliquota_ibs_uf", "aliquota_ibs_mun", "aliquota_cbs"), destinadas, strict=True))
	herdados.update(zip(("ibs_uf", "ibs_mun", "cbs"), valores, strict=True))

	return ResultadoCompraPublica(
		**herdados,
		redutor=redutor,
		efetivas=efetivas,
		originais=tuple(_efetiva(aliquota, redutor) for aliquota in (uf, mun, cbs)),
	)
