# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""`validate` do `Item`: recusa código de serviço fora das tabelas da NFS-e e grava o nome oficial do serviço.

A regra está em `fiscal/documento/servico_do_item.py`. Item sem código é aceito: nem todo item emite NFS-e, e quem o
exige é a emissão.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import CADASTRO_CODIGO_DE_SERVICO_INVALIDO, formatar
from erpnext_brasil.fiscal.documento.servico_do_item import (
	conferir_indicador,
	conferir_municipal,
	conferir_nacional,
	conferir_nbs,
	nome_do_servico,
)

__all__ = ["conferir_servico_do_item"]

_CONFERENCIAS = {
	"br_codigo_tributacao_nacional": conferir_nacional,
	"br_codigo_tributacao_municipal": conferir_municipal,
	"br_codigo_nbs": conferir_nbs,
	"br_indicador_operacao": conferir_indicador,
}


def conferir_servico_do_item(doc, method=None) -> None:
	"""Só confere o código que mudou: um erro antigo não pode impedir ninguém de salvar o item por outro motivo."""
	recusas = []

	for campo, conferir in _CONFERENCIAS.items():
		if not doc.get(campo):
			continue

		codigo = str(doc.get(campo)).strip()
		doc.set(campo, codigo)

		if not codigo or not doc.has_value_changed(campo):
			continue

		try:
			conferir(codigo)
		except ValueError as erro:
			# Traz o que o usuário digitou, e é mostrado como HTML.
			recusas.append(frappe.utils.escape_html(str(erro)))

	if recusas:
		frappe.throw(
			formatar(CADASTRO_CODIGO_DE_SERVICO_INVALIDO, "<br>".join(recusas)),
			title=_("Código de serviço da NFS-e"),
		)

	doc.br_servico_nacional = nome_do_servico(doc.get("br_codigo_tributacao_nacional") or "")
