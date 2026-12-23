# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Regras contábeis do ente público: estágios da despesa, restos a pagar e PCASP.

Fontes:

- Lei 4.320/1964: art. 59 (empenho limitado ao crédito), 60 (sem empenho não há despesa), 62 e 63
  (só se paga o liquidado) e 36 (restos a pagar processados e não processados);
- PCASP: classes 1 a 4 patrimoniais, 5 e 6 orçamentárias, 7 e 8 de controle, com lançamento fechado
  dentro de cada natureza. Lido em material do TCE-MT e de escolas de governo; o MCASP da STN **não
  foi lido** diretamente.

A execução orçamentária oficial fica no sistema do ente (SIAFIC): isto confere e explica, não o
substitui.
"""

from dataclasses import dataclass, replace
from decimal import Decimal

__all__ = [
	"DespesaPublica",
	"RestosAPagar",
	"diferencas_por_natureza",
	"natureza_da_informacao",
]

ZERO = Decimal("0.00")

_NATUREZA_POR_CLASSE = {
	**dict.fromkeys("1234", "patrimonial"),
	**dict.fromkeys("56", "orçamentária"),
	**dict.fromkeys("78", "controle"),
}


@dataclass(frozen=True)
class RestosAPagar:
	"""O que foi empenhado no exercício e não foi pago até o fim dele."""

	processados: Decimal
	"""Liquidados e não pagos: o credor já entregou."""
	nao_processados: Decimal
	"""Empenhados e ainda não liquidados."""


@dataclass(frozen=True)
class DespesaPublica:
	"""Um empenho e o que já andou dele. Cada estágio devolve um novo estado."""

	empenhado: Decimal
	liquidado: Decimal = ZERO
	pago: Decimal = ZERO

	def __post_init__(self):
		if not (ZERO <= self.pago <= self.liquidado <= self.empenhado):
			raise ValueError(
				f"Estágios incoerentes: empenhado {self.empenhado}, liquidado {self.liquidado}, pago {self.pago}"
			)

	@classmethod
	def empenhar(cls, valor: Decimal, credito_disponivel: Decimal) -> "DespesaPublica":
		_positivo(valor)

		if valor > credito_disponivel:
			raise ValueError(
				f"Empenho de {valor} excede o crédito disponível de {credito_disponivel} (art. 59)"
			)

		return cls(empenhado=valor)

	def liquidar(self, valor: Decimal) -> "DespesaPublica":
		_positivo(valor)

		if self.liquidado + valor > self.empenhado:
			raise ValueError(f"Liquidação de {valor} excede o saldo do empenho (art. 60)")

		return replace(self, liquidado=self.liquidado + valor)

	def pagar(self, valor: Decimal) -> "DespesaPublica":
		_positivo(valor)

		if self.pago + valor > self.liquidado:
			raise ValueError(f"Pagamento de {valor} excede o que foi liquidado (art. 62)")

		return replace(self, pago=self.pago + valor)

	def restos_a_pagar(self) -> RestosAPagar:
		"""O que passa de 31 de dezembro sem pagamento (art. 36)."""
		return RestosAPagar(
			processados=self.liquidado - self.pago, nao_processados=self.empenhado - self.liquidado
		)


def _positivo(valor: Decimal) -> None:
	if valor <= 0:
		raise ValueError(f"O valor do estágio tem de ser positivo, recebido {valor}")


def natureza_da_informacao(conta: str) -> str:
	"""Natureza pela classe, que é o primeiro dígito do código da conta."""
	classe = str(conta or "").strip()[:1]

	if classe not in _NATUREZA_POR_CLASSE:
		raise ValueError(f"Conta fora das classes 1 a 8 do PCASP: {conta!r}")

	return _NATUREZA_POR_CLASSE[classe]


def diferencas_por_natureza(linhas: list[tuple[str, Decimal, Decimal]]) -> dict[str, Decimal]:
	"""Débito menos crédito de cada natureza que não fecha. Vazio quando está tudo certo.

	Cada linha é (código da conta, débito, crédito). O total pode fechar e o lançamento estar
	errado: débito patrimonial contra crédito de controle, por exemplo.
	"""
	saldos: dict[str, Decimal] = {}

	for conta, debito, credito in linhas:
		natureza = natureza_da_informacao(conta)
		saldos[natureza] = saldos.get(natureza, ZERO) + debito - credito

	return {natureza: saldo for natureza, saldo in saldos.items() if saldo}
