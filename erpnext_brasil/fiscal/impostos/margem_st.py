# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Margem de valor agregado (MVA) do ICMS-ST: qual vale para o produto e quanto ela é na operação interestadual.

A margem **não vem embutida**: é da lei de cada estado, muda durante o ano e pode depender de contrato da própria empresa.
Quem emite a cadastra com o fundamento legal (DocType `Margem ICMS ST`). A conta do imposto é de `icms.calcular_icms_st`.

Fontes, lidas em 2026-12-27
---------------------------
- Convênio ICMS 142/2018, no CONFAZ: cláusula sétima (o CEST e o NCM identificam o produto), décima primeira, III (base pela
  margem) e § 1º (o remetente do Simples usa a margem interna).
- Protocolo ICMS 97/2010, cláusula segunda, § 1º, no CONFAZ: a fórmula da margem ajustada. Outros protocolos a repetem.
- Os protocolos mandam usar a margem original quando a alíquota interna é menor que a interestadual. Isto foi lido só em
  resultado de busca do CONFAZ, sem abrir o protocolo. Com alíquotas iguais, a fórmula já devolve a original.
- SEFAZ-PE, "Fórmula da MVA Ajustada": o exemplo numérico dos testes.

A margem ajustada é arredondada a 4 casas do percentual, o máximo que o `pMVAST` da NF-e aceita. O arredondamento para cima no
meio é escolha deste projeto.

Fora do escopo: base por preço tabelado, sugerido ou PMPF.

Funções puras: nenhuma dependência do Frappe.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from erpnext_brasil.fiscal.ufs import SIGLAS

__all__ = [
	"AJUSTAR",
	"FCP_NO_AJUSTE",
	"FCP_SOMADO",
	"FORMAS_DE_AJUSTE",
	"NAO_AJUSTAR",
	"MargemInvalida",
	"MargemSt",
	"conferir_margem",
	"escolher_margem",
	"margem_da_operacao",
]

AJUSTAR = "Ajustar pela alíquota interestadual"
NAO_AJUSTAR = "Usar a margem original"
FORMAS_DE_AJUSTE = (AJUSTAR, NAO_AJUSTAR)

FCP_SOMADO = "Somar o FCP à alíquota interna"
FCP_NO_AJUSTE = (FCP_SOMADO, "Usar a alíquota interna sem o FCP")

DIGITOS_DO_CEST = 7
_CASAS_DA_FRACAO = Decimal("0.000001")


class MargemInvalida(ValueError):
	"""Cadastro que não descreve uma margem do ICMS-ST."""


@dataclass(frozen=True)
class MargemSt:
	"""Uma linha do cadastro. A margem é fração: 40% é `0.40`."""

	nome: str
	uf: str
	cest: str
	margem: Decimal
	ajuste: str
	vigente_desde: date
	vigente_ate: date | None = None
	prefixo_ncm: str = ""
	"""Início do NCM a que se aplica. Vazio vale para todos os produtos do CEST."""
	fcp_no_ajuste: str = ""
	"""Os estados divergem. Vazio é "não respondido", e a venda que depende da resposta é recusada."""


def conferir_margem(linha: MargemSt) -> None:
	"""Recusa o cadastro que faria a nota sair com número impossível."""
	if linha.uf not in SIGLAS:
		raise MargemInvalida(f"{linha.uf!r} não é uma UF")

	if not _so_digitos(linha.cest, DIGITOS_DO_CEST, DIGITOS_DO_CEST):
		raise MargemInvalida(f"o CEST tem {DIGITOS_DO_CEST} dígitos, recebido {linha.cest!r}")

	if linha.prefixo_ncm and not _so_digitos(linha.prefixo_ncm, 2, 8):
		raise MargemInvalida(f"o NCM tem de 2 a 8 dígitos, recebido {linha.prefixo_ncm!r}")

	# Sem teto: há margem acima de 100% na lei.
	if linha.margem < 0:
		raise MargemInvalida("a margem não pode ser negativa")

	if linha.ajuste not in FORMAS_DE_AJUSTE:
		raise MargemInvalida("diga se a margem é ajustada na venda para outro estado")

	if linha.fcp_no_ajuste and linha.fcp_no_ajuste not in FCP_NO_AJUSTE:
		raise MargemInvalida(f"resposta desconhecida sobre o FCP no ajuste: {linha.fcp_no_ajuste!r}")

	if linha.vigente_ate and linha.vigente_ate < linha.vigente_desde:
		raise MargemInvalida("a vigência termina antes de começar")


def _so_digitos(texto: str, minimo: int, maximo: int) -> bool:
	return texto.isascii() and texto.isdigit() and minimo <= len(texto) <= maximo


def escolher_margem(
	cadastradas: Sequence[MargemSt], uf: str, cest: str, ncm: str, em: date
) -> MargemSt | None:
	"""A do NCM mais específico e, entre as dele, a de vigência mais recente que já começou.

	Se a escolhida já terminou, o produto saiu do regime no estado: a mais geral não a substitui.
	"""
	candidatas = [
		c
		for c in cadastradas
		if c.uf == uf and c.cest == cest and c.vigente_desde <= em and ncm.startswith(c.prefixo_ncm)
	]
	escolhida = max(candidatas, key=lambda c: (len(c.prefixo_ncm), c.vigente_desde), default=None)

	if escolhida and escolhida.vigente_ate and escolhida.vigente_ate < em:
		return None

	return escolhida


def margem_da_operacao(
	linha: MargemSt,
	*,
	interestadual: bool,
	remetente_do_simples: bool,
	aliquota_interestadual: Decimal,
	aliquota_interna: Decimal,
) -> Decimal:
	"""A margem a aplicar, como fração. `aliquota_interna` é a do destino, ou a carga efetiva quando for menor.

	Para a mesma margem, é a fórmula única do app: `[(1 + margem) x (1 - interestadual) / (1 - interna)] - 1`.
	"""
	for nome, aliquota in (("interestadual", aliquota_interestadual), ("interna", aliquota_interna)):
		if not 0 <= aliquota < 1:
			raise MargemInvalida(f"a alíquota {nome} é fração, de 0 até menos que 1, recebido {aliquota}")

	if not interestadual or remetente_do_simples or linha.ajuste == NAO_AJUSTAR:
		return linha.margem

	if aliquota_interna <= aliquota_interestadual:
		return linha.margem

	ajustada = (1 + linha.margem) * (1 - aliquota_interestadual) / (1 - aliquota_interna) - 1

	return ajustada.quantize(_CASAS_DA_FRACAO, rounding=ROUND_HALF_UP)
