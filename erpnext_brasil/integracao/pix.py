# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Pix "Copia e Cola" da fatura em aberto. A regra do código está em `contabil/pix.py`; aqui só a leitura do cadastro.

O valor é sempre o saldo lido da fatura, e nunca o que a tela mandar. Nada é gravado: gerar o código não é receber.
"""

from decimal import Decimal

import frappe
from frappe import _
from frappe.contacts.doctype.address.address import get_default_address
from frappe.utils import flt

from erpnext_brasil.contabil.pix import (
	PixInvalido,
	chave_no_formato_do_dict,
	montar_payload,
	txid_do_documento,
)

REAL = "BRL"


@frappe.whitelist()
def dados_do_pix(fatura: str) -> dict:
	"""O saldo a cobrar e a cidade sugerida, para a tela. Recusa já aqui a fatura ou a empresa que não pode gerar."""
	doc = _fatura_a_receber(fatura)
	_recebedor(doc.company)

	return {"valor": flt(doc.outstanding_amount), "cidade": _cidade_sugerida(doc)}


@frappe.whitelist()
def gerar_pix(fatura: str, cidade: str | None = None) -> dict:
	"""O código Pix do saldo da fatura. `cidade` é a que o usuário conferiu; sem ela, nenhum código sai."""
	doc = _fatura_a_receber(fatura)
	chave, nome = _recebedor(doc.company)

	if not (cidade or "").strip():
		frappe.throw(_("Informe a cidade da empresa para gerar o Pix."), title=_("Pix sem cidade"))

	try:
		codigo = montar_payload(
			chave_pix=chave,
			nome_recebedor=nome,
			cidade_recebedor=cidade,
			valor=Decimal(str(doc.outstanding_amount)),
			txid=txid_do_documento(doc.name),
		)
	except PixInvalido as erro:
		frappe.throw(str(erro), title=_("Pix inválido"))

	return {"codigo": codigo, "valor": flt(doc.outstanding_amount)}


def _fatura_a_receber(fatura: str):
	frappe.has_permission("Sales Invoice", "read", fatura, throw=True)
	doc = frappe.get_doc("Sales Invoice", fatura)
	frappe.has_permission("Company", "read", doc.company, throw=True)

	if doc.docstatus != 1:
		motivo = _("ela não está enviada")
	elif doc.is_return:
		motivo = _("ela é uma devolução")
	elif {doc.currency, doc.party_account_currency} != {REAL}:
		motivo = _("o Pix só recebe em reais")
	elif flt(doc.outstanding_amount) <= 0:
		motivo = _("ela não tem saldo a receber")
	else:
		return doc

	frappe.throw(_("A fatura {0} não gera Pix: {1}.").format(doc.name, motivo), title=_("Pix indisponível"))


def _recebedor(empresa: str) -> tuple[str, str]:
	chave, nome = frappe.db.get_value("Company", empresa, ["br_chave_pix", "company_name"])

	if not (chave or "").strip():
		frappe.throw(
			_("Preencha o campo Chave Pix no cadastro da empresa {0}.").format(empresa),
			title=_("Pix não configurado"),
		)

	try:
		return chave_no_formato_do_dict(chave), nome
	except PixInvalido as erro:
		frappe.throw(
			_("Corrija o campo Chave Pix no cadastro da empresa {0}. {1}.").format(empresa, erro),
			title=_("Chave Pix inválida"),
		)


def _cidade_sugerida(doc) -> str:
	"""A cidade do endereço da empresa escolhido na fatura ou, sem ele, do endereço principal dela."""
	endereco = doc.company_address or get_default_address("Company", doc.company)

	return (endereco and frappe.db.get_value("Address", endereco, "city")) or ""
