# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a `Sales Invoice` diz da NFS-e: se é de serviços, se tem cobrança, e o aviso quando é cancelada com nota valendo.

O aviso é ligado por `hooks.py` a toda fatura. A corrigida é de `documento_corrigido`. Não transmite nada, e por isso não
importa a emissão nem o cancelamento.
"""

from decimal import Decimal

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.desfecho_nfse import SITUACAO_AUTORIZADA, SITUACAO_PENDENTE
from erpnext_brasil.fiscal.documento.fatura_de_servico import recusa_sem_cobranca, so_tem_servicos

__all__ = ["avisar_nota_autorizada", "e_de_servico", "falta_de_cobranca"]

_NAO_EMITEM_NFSE = ("is_return", "is_consolidated", "br_natureza_transporte")


def e_de_servico(name: str) -> bool:
	"""A fatura sai em NFS-e, e não em NF-e? Só escolhe o botão; quem recusa é a emissão."""
	fatura = frappe.db.get_value("Sales Invoice", name, _NAO_EMITEM_NFSE, as_dict=True)

	if not fatura or any(fatura.values()):
		return False

	itens = frappe.get_all(
		"Sales Invoice Item",
		{"parenttype": "Sales Invoice", "parent": name},
		pluck="item_code",
		distinct=True,
	)
	cadastros = [
		frappe.get_cached_value("Item", item, ("is_stock_item", "br_codigo_tributacao_nacional"))
		for item in itens
	]

	return so_tem_servicos([(bool(estoque), codigo or "") for estoque, codigo in filter(None, cadastros)])


def falta_de_cobranca(doc) -> str:
	"""O motivo de a fatura gratuita não gerar NFS-e, para a emissão e para a tela. Vazio se há o que cobrar."""
	return recusa_sem_cobranca(doc.name, Decimal(str(doc.base_grand_total or 0)))


def avisar_nota_autorizada(doc, method=None) -> None:
	"""`on_cancel` da fatura. Só avisa: o cancelamento da nota tem prazo e motivo, e é decisão de quem emite."""
	avisos = {
		SITUACAO_AUTORIZADA: _(
			"A fatura foi cancelada, mas a NFS-e dela em {0} não: a nota continua valendo até ser cancelada na Sefin."
		),
		SITUACAO_PENDENTE: _(
			"A fatura foi cancelada, mas a emissão da NFS-e dela em {0} ficou sem desfecho: a nota pode existir na Sefin."
		),
	}

	for registro in frappe.get_all(
		"Transmissao Nfse",
		{"documento_tipo": doc.doctype, "documento": doc.name, "situacao": ["in", list(avisos)]},
		["situacao", "ambiente"],
	):
		frappe.msgprint(
			avisos[registro.situacao].format(registro.ambiente),
			title=_("NFS-e não cancelada"),
			indicator="orange",
		)
