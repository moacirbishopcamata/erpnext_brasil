# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""DIFAL da venda interestadual a consumidor final não contribuinte: quando é devido e com que alíquota.

A conta é de `icms.calcular_difal`. Aqui ficam as decisões em volta dela.

A alíquota interna **não vem embutida**: ela é da lei de cada UF, varia por produto e muda no meio do ano. Quem emite a
cadastra com o fundamento legal (DocType `Aliquota Interna ICMS`), e a nota sem ela é recusada.

Fontes
------
- LC 87/1996, art. 13, X e §§ 3º e 7º (redação da LC 190/2022), no Planalto, e Convênio ICMS 236/2021, cláusula segunda,
  § 1º, no CONFAZ, lidos em 2026-12-24: a base é **única**, o valor da operação.
- Convênio ICMS 153/2015, cláusula primeira, §§ 1º e 2º, no CONFAZ: a redução dada pela origem não diminui o DIFAL; o
  benefício da operação interna do destino, sim. Ele entra no cadastro como a alíquota já reduzida.
- NT 2025.002, regra NA01-20 (rejeição 694): quando o grupo é exigido. A exceção 12 dispensa o Simples e o MEI, e a 10, os
  CST 40 e 41.

Funções puras: nenhuma dependência do Frappe.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.aliquota_interestadual import (
	ALIQUOTA_GERAL,
	ALIQUOTA_IMPORTADO,
	ALIQUOTA_REDUZIDA,
)
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN
from erpnext_brasil.fiscal.ufs import SIGLAS

__all__ = [
	"AliquotaInterna",
	"DifalInvalido",
	"conferir_cadastro",
	"difal_devido",
	"escolher_aliquota",
	"pendencia",
]

_INTERESTADUAIS = (ALIQUOTA_IMPORTADO, ALIQUOTA_REDUZIDA, ALIQUOTA_GERAL)
_CST_SEM_DIFAL = ("40", "41")


class DifalInvalido(ValueError):
	"""Cadastro que não descreve uma alíquota interna."""


@dataclass(frozen=True)
class AliquotaInterna:
	"""Uma linha do cadastro. Alíquotas como fração."""

	nome: str
	uf: str
	vigente_desde: date
	aliquota: Decimal
	fcp: Decimal = Decimal(0)
	prefixo_ncm: str = ""
	"""Início do NCM a que se aplica. Vazio vale para todos os produtos da UF."""


def conferir_cadastro(uf: str, ncm: str, aliquota: Decimal, fcp: Decimal) -> None:
	"""Recusa o cadastro que faria a nota sair com número impossível."""
	if uf not in SIGLAS:
		raise DifalInvalido(f"{uf!r} não é uma UF")

	if ncm and not (ncm.isdigit() and 2 <= len(ncm) <= 8):
		raise DifalInvalido(f"o NCM tem de 2 a 8 dígitos, recebido {ncm!r}")

	# As duas incidem por dentro da mesma base: juntas não podem consumir o valor todo.
	if aliquota < 0 or fcp < 0 or aliquota + fcp >= 1:
		raise DifalInvalido("a alíquota interna e o FCP não podem ser negativos nem somar 100% ou mais")


def difal_devido(uf_origem: str, uf_destino: str, nao_contribuinte: bool, crt: str) -> bool:
	"""Se a venda cai na regra. UF desconhecida não cai: a emissão já recusa a nota sem endereço."""
	return bool(
		uf_origem and uf_destino and uf_origem != uf_destino and nao_contribuinte and crt not in CRT_COM_CSOSN
	)


def escolher_aliquota(
	cadastradas: Sequence[AliquotaInterna], uf: str, ncm: str, em: date
) -> AliquotaInterna | None:
	"""A do NCM mais específico e, entre as dele, a de vigência mais recente que já começou."""
	candidatas = [
		c for c in cadastradas if c.uf == uf and c.vigente_desde <= em and ncm.startswith(c.prefixo_ncm)
	]

	return max(candidatas, key=lambda c: (len(c.prefixo_ncm), c.vigente_desde), default=None)


def pendencia(cst: str, aliquota_icms: Decimal, tem_aliquota_interna: bool, uf_destino: str) -> str:
	"""O que falta para a linha sair com o DIFAL, ou vazio. Só para a venda em que ele é devido."""
	if cst in _CST_SEM_DIFAL:
		return ""

	if aliquota_icms not in _INTERESTADUAIS:
		return (
			f"a venda para {uf_destino} a não contribuinte precisa da alíquota interestadual do ICMS "
			"(4%, 7% ou 12%), e a linha tem "
			f"{(aliquota_icms * 100).normalize():f}%"
		)

	if not tem_aliquota_interna:
		return (
			f"falta a alíquota interna de {uf_destino} para calcular o DIFAL. "
			"Cadastre-a em Aliquota Interna ICMS e salve o documento de novo"
		)

	return ""
