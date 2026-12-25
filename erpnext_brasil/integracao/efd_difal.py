# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva o DIFAL gravado nas faturas à EFD: o `C101` de cada nota e a apuração por UF no Bloco E.

O leiaute e a direção (débito ou crédito) são de `contabil/efd_icms_difal.py`. Os dois blocos leem o documento pela mesma
função, porque o validador soma os `C101` e compara com o `E310`.

A UF vem do cadastro de alíquota que a venda usou, e não do endereço do cliente: ele pode mudar de estado depois, e a UF
do cadastro não se edita.
"""

from decimal import Decimal
from itertools import pairwise

import frappe
from frappe import _

from erpnext_brasil.contabil.efd_bloco_c import MODELO_NFCE, OPERACAO_SAIDA, operacao_pelo_cfop
from erpnext_brasil.contabil.efd_icms_difal import ComplementoDifal
from erpnext_brasil.integracao.leitura_em_lote import documentos_do_periodo

__all__ = ["CAMPOS_DO_DIFAL", "aviso_do_difal", "complemento_do_documento", "complementos_do_periodo"]

CAMPOS_DO_DIFAL = ("br_regra_difal", "br_valor_difal", "br_valor_fcp_destino")

# A compra não entra: quem deve o DIFAL desta regra é o vendedor.
_DOCTYPES = ("Sales Invoice", "POS Invoice")


def _somar(linhas, campo: str) -> Decimal:
	# A devolução grava negativo, e a EFD a distingue pela operação, não pelo sinal.
	return sum((abs(Decimal(str(linha.get(campo) or 0))) for linha in linhas), Decimal("0.00"))


def complemento_do_documento(doc) -> ComplementoDifal | None:
	"""O DIFAL da nota, ou `None` quando ela não o tem. A NFC-e fica fora: o `C101` é só do modelo 55."""
	linhas = doc.get("items", [])
	difal, fcp = _somar(linhas, "br_valor_difal"), _somar(linhas, "br_valor_fcp_destino")

	if not (difal or fcp) or str(doc.get("br_chave_acesso") or "")[20:22] == MODELO_NFCE:
		return None

	regra = next((linha.br_regra_difal for linha in linhas if linha.get("br_regra_difal")), None)

	if not regra:
		# Sem ela não há UF, e declarar o imposto ao estado errado é pior que parar.
		frappe.throw(
			_("{0}: há valor de DIFAL sem a alíquota interna que o originou.").format(doc.name),
			title=_("DIFAL sem estado de destino"),
		)

	return ComplementoDifal(
		uf=frappe.get_cached_value("Aliquota Interna ICMS", regra, "uf"),
		operacao=operacao_pelo_cfop((linha.get("br_cfop_sugerido") for linha in linhas), OPERACAO_SAIDA),
		difal=difal,
		fcp=fcp,
	)


def complementos_do_periodo(company: str, data_inicial, data_final) -> list[ComplementoDifal]:
	"""O DIFAL de cada nota do período. A cancelada não entra: o `C100` dela não tem registro filho."""
	documentos = (
		doc
		for doctype in _DOCTYPES
		for doc in documentos_do_periodo(
			doctype,
			company,
			data_inicial,
			data_final,
			situacoes=(1,),
			campos=("br_chave_acesso",),
			tabelas={"items": ("br_cfop_sugerido", *CAMPOS_DO_DIFAL)},
		)
	)

	return [c for doc in documentos if (c := complemento_do_documento(doc))]


def aviso_do_difal(bloco_e: list[dict]) -> str:
	"""O que o usuário precisa completar no validador, com o valor de cada estado. Vazio sem DIFAL no período."""
	pares = [(e300, e310) for e300, e310 in pairwise(bloco_e) if e300["REG"] == "E300"]

	if not pares:
		return ""

	devidos = "; ".join(
		f"{e300['UF']} {frappe.utils.fmt_money(e310['VL_RECOL_DIFAL'] + e310['VL_RECOL_FCP'], currency='BRL')}"
		for e300, e310 in pares
	)

	return _(
		"DIFAL e FCP a recolher por estado: {0}. O registro E316, que discrimina esse recolhimento, não é gerado: "
		"informe-o no PVA, com o código e o vencimento de cada estado. O saldo credor do período anterior sai zerado."
	).format(devidos)
