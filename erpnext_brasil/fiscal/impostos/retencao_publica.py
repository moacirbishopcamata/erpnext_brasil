# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Retenção de IR e CSLL nos pagamentos feitos por órgão público a pessoa jurídica.

Fonte: IN RFB 2.356/2026 (vigente em 01/01/2027), arts. 13 a 22, 135 e Anexo X.

- União, inclusive estatais: IR + CSLL. Estados, DF e Municípios: só o IR, que fica com o ente.
- A dispensa até R$ 10,00 (art. 135) **não** alcança o IR retido por Estado, DF ou Município.
- A base é o valor a ser pago (art. 14). A norma não exclui IBS e CBS; aqui eles ficam na base
  quando são cobrados. É leitura nossa: confirme com a contabilidade.

Antes de 2027 vale a IN RFB 1.234/2012. O IR é o mesmo, porque os dois textos aplicam 15% sobre a
presunção da Lei 9.249/1995, art. 15. A retenção federal da época soma PIS e COFINS, e a tabela dela
não foi conferida na fonte: o cálculo federal anterior a 2027 é recusado.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erpnext_brasil.fiscal.ente_publico import ESTATAL, EntePublico
from erpnext_brasil.fiscal.impostos.icms import arredondar

__all__ = [
	"DISPENSADO",
	"NATUREZAS",
	"RetencaoPublica",
	"calcular_retencao_publica",
]

INICIO_DA_IN_2356 = date(2027, 1, 1)
CSLL = Decimal("0.01")
MINIMO_FEDERAL = Decimal("10.00")
ZERO = Decimal("0.00")

DISPENSADO = "Fornecedor dispensado (Simples, imune ou outro do art. 22)"

NATUREZAS: dict[str, tuple[Decimal, str]] = {
	"Mercadorias, alimentação, energia, obra ou serviço com materiais, transporte de cargas": (
		Decimal("0.012"),
		"6147",
	),
	"Combustíveis e derivados": (Decimal("0.0024"), "8739"),
	"Passagens e transporte de passageiros": (Decimal("0.024"), "8850"),
	"Bancos, seguros e previdência": (Decimal("0.024"), "5188"),
	"Associações profissionais e cooperativas": (ZERO, "8863"),
	"Demais serviços, locação, limpeza, vigilância e mão de obra": (Decimal("0.048"), "5190"),
}
"""Anexo X: natureza do fornecimento -> (alíquota do IR, código de receita federal)."""


@dataclass(frozen=True)
class RetencaoPublica:
	base: Decimal
	ir: Decimal
	csll: Decimal
	codigo_receita: str = ""
	"""Só na retenção federal; o IR de Estado, DF e Município é receita própria do ente."""
	motivo: str = ""
	"""Por que nada foi retido, quando for o caso."""

	@property
	def total(self) -> Decimal:
		return self.ir + self.csll

	@property
	def liquido(self) -> Decimal:
		return self.base - self.total


def calcular_retencao_publica(
	ente: EntePublico, natureza: str, base: Decimal, data: date, fornecedor_no_simples: bool = False
) -> RetencaoPublica:
	"""O que o ente retém do pagamento. Devolução chega negativa e estorna a retenção."""
	if ente.tipo == ESTATAL and not ente.esfera:
		raise ValueError("Informe no cadastro se a empresa estatal é da União, do Estado ou do Município")

	def nada(motivo: str) -> RetencaoPublica:
		return RetencaoPublica(base=arredondar(base), ir=ZERO, csll=ZERO, motivo=motivo)

	if not ente.retem_ir:
		return nada("Este ente não está obrigado à retenção dos arts. 13 e 15 da IN RFB 2.356/2026.")

	if natureza == DISPENSADO or fornecedor_no_simples:
		return nada("Fornecedor dispensado da retenção (IN RFB 2.356/2026, art. 22).")

	if natureza not in NATUREZAS:
		raise ValueError(f"Natureza do fornecimento desconhecida: {natureza!r}")

	aliquota_ir, codigo = NATUREZAS[natureza]

	if not ente.retem_csll:
		return RetencaoPublica(base=arredondar(base), ir=arredondar(base * aliquota_ir), csll=ZERO)

	if data < INICIO_DA_IN_2356:
		raise ValueError(
			"A retenção por órgão federal antes de 01/01/2027 segue a IN RFB 1.234/2012 (com PIS e COFINS), "
			"que não está embutida. Deixe a natureza em branco e lance a retenção pela tabela da época."
		)

	ir, csll = arredondar(base * aliquota_ir), arredondar(base * CSLL)

	if abs(ir + csll) <= MINIMO_FEDERAL:
		return nada("Retenção de até R$ 10,00 é dispensada (IN RFB 2.356/2026, art. 135).")

	return RetencaoPublica(base=arredondar(base), ir=ir, csll=csll, codigo_receita=codigo)
