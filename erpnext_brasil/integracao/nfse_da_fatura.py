# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que acontece com a NFS-e quando a `Sales Invoice` dela é cancelada ou corrigida.

Ligado por `hooks.py` a toda fatura. Não transmite nada, e por isso não importa a emissão nem o cancelamento.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.desfecho_nfse import SITUACAO_AUTORIZADA, SITUACAO_PENDENTE

__all__ = ["avisar_nota_autorizada", "limpar_nota_da_fatura_corrigida"]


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


def limpar_nota_da_fatura_corrigida(doc, method=None) -> None:
	"""`before_insert` da fatura. O "Corrigir" do Frappe copia até os campos `no_copy`, e a nota é da fatura antiga."""
	if doc.get("amended_from"):
		doc.br_numero_dps = ""
		doc.br_chave_nfse = ""
