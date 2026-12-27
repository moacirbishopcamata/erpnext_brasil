# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva as informações complementares da venda à NF-e e à NFC-e. A regra é de `fiscal/documento/informacoes_adicionais.py`.

A conferência roda duas vezes. Ao gravar a venda, porque depois do envio a fatura não se edita, e um texto recusado só na
emissão a deixaria sem nota e sem conserto. E antes de reservar o número da nota, para a venda que não passou por ela.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.informacoes_adicionais import InformacaoAdicionalInvalida, montar_infadic

__all__ = ["CAMPO", "conferir_informacoes_complementares", "infadic_do_documento"]

CAMPO = "br_informacoes_complementares"


def infadic_do_documento(doc) -> dict | None:
	"""O conteúdo do grupo `infAdic`, ou `None` se a venda não tem texto."""
	grupo = montar_infadic(informacoes_complementares=doc.get(CAMPO) or "")

	return grupo["infAdic"] if grupo else None


def conferir_informacoes_complementares(doc, method=None) -> None:
	"""Recusa, com o motivo, o texto que o leiaute da nota não aceita."""
	try:
		infadic_do_documento(doc)
	except InformacaoAdicionalInvalida as erro:
		frappe.throw(str(erro), title=_("Informações complementares"))
