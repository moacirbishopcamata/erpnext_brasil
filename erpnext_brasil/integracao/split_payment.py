# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê a nota de venda e devolve a simulação do split payment. Não grava nada."""

from decimal import Decimal

import frappe
from frappe import _

from erpnext_brasil.fiscal.impostos.split_payment import SplitInvalido, pagamentos_da_nota, simular


def _decimal(valor) -> Decimal:
	return Decimal(str(valor or 0))


def _percentual(valor) -> Decimal | None:
	return None if valor in (None, "") else _decimal(valor) / 100


@frappe.whitelist()
def simular_split(
	nota: str,
	procedimento: str = "padrao",
	percentual_ibs: str | float | None = None,
	percentual_cbs: str | float | None = None,
	ibs_extinto: str | float = 0,
	cbs_extinta: str | float = 0,
) -> dict:
	"""Simula o split payment das parcelas de uma nota, para a tela. Só lê: não grava nada nem altera a nota.

	Os percentuais chegam como a pessoa digita (`12.5` é 12,5%). Sem `payment_schedule`, a parcela única é o total menos o
	adiantamento, que já foi pago fora da simulação.
	"""
	doc = frappe.get_doc("Sales Invoice", nota)
	doc.check_permission("read")

	parcelas = [_decimal(p.payment_amount) for p in doc.get("payment_schedule") or []]
	adiantamento = _decimal(doc.get("total_advance"))
	parcelas = parcelas or [_decimal(doc.rounded_total or doc.grand_total) - adiantamento]

	try:
		resultado = simular(
			pagamentos_da_nota(adiantamento, parcelas),
			procedimento=procedimento,
			ibs=sum((_decimal(i.get("br_valor_ibs")) for i in doc.items), Decimal(0)),
			cbs=sum((_decimal(i.get("br_valor_cbs")) for i in doc.items), Decimal(0)),
			ibs_extinto=_decimal(ibs_extinto),
			cbs_extinta=_decimal(cbs_extinta),
			percentual_ibs=_percentual(percentual_ibs),
			percentual_cbs=_percentual(percentual_cbs),
		)
	except SplitInvalido as erro:
		frappe.throw(str(erro), title=_("Simulação de split payment"))
	except ArithmeticError:
		# Texto, NaN ou infinito vindos de chamada direta à API: `Decimal` recusa com erro próprio.
		frappe.throw(_("Informe apenas números válidos."), title=_("Simulação de split payment"))

	return {
		"tem_adiantamento": bool(adiantamento),
		"parcelas": [
			{
				"numero": p.numero,
				"valor": float(p.valor),
				"ibs": float(p.ibs),
				"cbs": float(p.cbs),
				"fornecedor": float(p.fornecedor),
			}
			for p in resultado.parcelas
		],
		"total_pago": float(resultado.total_pago),
		"total_ibs": float(resultado.total_ibs),
		"total_cbs": float(resultado.total_cbs),
		"total_fornecedor": float(resultado.total_fornecedor),
	}
