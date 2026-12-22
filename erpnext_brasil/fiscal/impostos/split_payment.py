# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Simulação do split payment: quanto do pagamento vai para o fisco e quanto ao fornecedor.

Fonte: LC 214/2025, arts. 31 a 35, com a redação da LC 227/2026. **Confiança baixa**: os
artigos foram lidos apenas em resumo, não no texto literal; conferir antes de tratar o
resultado como mais que simulação. Regras usadas:

- **padrão** (art. 32): retém o débito de IBS/CBS do documento menos o que já foi extinto;
- **simplificado** (art. 33): retém um percentual do valor pago, fixado em ato do Comitê
  Gestor e da RFB. Esses percentuais **não estão embutidos**: quem simula os informa;
- **parcelado** (art. 34, II): segregação proporcional na liquidação de cada parcela.

Nenhum dinheiro se move e nada é lançado.
"""

from dataclasses import dataclass
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.icms import arredondar

__all__ = [
	"PROCEDIMENTOS",
	"ParcelaSegregada",
	"Simulacao",
	"SplitInvalido",
	"pagamentos_da_nota",
	"simular",
]

PROCEDIMENTOS = ("padrao", "simplificado")
ZERO = Decimal("0.00")


class SplitInvalido(ValueError):
	"""Dado que impede a simulação."""


@dataclass(frozen=True)
class ParcelaSegregada:
	numero: int
	valor: Decimal
	ibs: Decimal
	cbs: Decimal

	@property
	def fornecedor(self) -> Decimal:
		return self.valor - self.ibs - self.cbs


@dataclass(frozen=True)
class Simulacao:
	procedimento: str
	parcelas: tuple[ParcelaSegregada, ...]

	@property
	def total_pago(self) -> Decimal:
		return sum((p.valor for p in self.parcelas), ZERO)

	@property
	def total_ibs(self) -> Decimal:
		return sum((p.ibs for p in self.parcelas), ZERO)

	@property
	def total_cbs(self) -> Decimal:
		return sum((p.cbs for p in self.parcelas), ZERO)

	@property
	def total_fornecedor(self) -> Decimal:
		return sum((p.fornecedor for p in self.parcelas), ZERO)


def _ratear(total: Decimal, pesos: list[Decimal]) -> list[Decimal]:
	"""Rateia pelo valor acumulado, para a soma fechar no centavo."""
	soma = sum(pesos, ZERO)
	acumulado = anterior = ZERO
	cotas = []

	for peso in pesos:
		acumulado += peso
		ate_aqui = arredondar(total * acumulado / soma)
		cotas.append(ate_aqui - anterior)
		anterior = ate_aqui

	return cotas


def pagamentos_da_nota(adiantamento: Decimal, parcelas: list[Decimal]) -> list[Decimal]:
	"""Todos os pagamentos da nota, com o adiantamento em primeiro.

	O ERPNext já desconta o adiantamento das parcelas, mas o débito de IBS/CBS é o da nota
	inteira: sem ele aqui, o tributo todo cairia sobre o saldo.
	"""
	return [valor for valor in (adiantamento, *parcelas) if valor]


def simular(
	parcelas: list[Decimal],
	*,
	procedimento: str = "padrao",
	ibs: Decimal = ZERO,
	cbs: Decimal = ZERO,
	ibs_extinto: Decimal = ZERO,
	cbs_extinta: Decimal = ZERO,
	percentual_ibs: Decimal | None = None,
	percentual_cbs: Decimal | None = None,
) -> Simulacao:
	"""Simula a segregação de cada parcela. Percentuais são frações (`0.05` é 5%)."""
	if procedimento not in PROCEDIMENTOS:
		raise SplitInvalido(f"Procedimento deve ser um de {PROCEDIMENTOS}, recebido {procedimento!r}")

	if not parcelas or any(valor <= 0 for valor in parcelas):
		raise SplitInvalido("Informe ao menos uma parcela, todas com valor maior que zero")

	if not all(v.is_finite() for v in (*parcelas, ibs, cbs, ibs_extinto, cbs_extinta)):
		raise SplitInvalido("Informe apenas números válidos")

	if min(ibs, cbs, ibs_extinto, cbs_extinta) < 0:
		raise SplitInvalido("Débitos e valores extintos não podem ser negativos")

	if procedimento == "padrao":
		cotas_ibs = _ratear(max(ibs - ibs_extinto, ZERO), parcelas)
		cotas_cbs = _ratear(max(cbs - cbs_extinta, ZERO), parcelas)
	else:
		percentuais = (percentual_ibs, percentual_cbs)

		if any(p is None or not (0 <= p < 1) for p in percentuais):
			raise SplitInvalido(
				"O simplificado exige os percentuais de IBS e CBS fixados em ato oficial; "
				"nenhum está embutido"
			)

		cotas_ibs = [arredondar(valor * percentual_ibs) for valor in parcelas]
		cotas_cbs = [arredondar(valor * percentual_cbs) for valor in parcelas]

	segregadas = tuple(
		ParcelaSegregada(numero=n, valor=valor, ibs=cota_ibs, cbs=cota_cbs)
		for n, (valor, cota_ibs, cota_cbs) in enumerate(
			zip(parcelas, cotas_ibs, cotas_cbs, strict=True), start=1
		)
	)

	if any(p.fornecedor < 0 for p in segregadas):
		raise SplitInvalido("Os tributos segregados superam o valor do pagamento")

	return Simulacao(procedimento=procedimento, parcelas=segregadas)
