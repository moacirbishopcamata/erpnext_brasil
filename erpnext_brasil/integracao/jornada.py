# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Avisa, ao salvar o empregado, quando a jornada contratual excede o limite legal."""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from erpnext_brasil.folha.jornada import aviso_de_jornada


def avisar_jornada(doc, method=None):
	"""Só avisa: contrato anterior à emenda precisa continuar salvável."""
	if doc.get("status") == "Left":
		return

	empresa = doc.get("company")

	if not empresa or frappe.get_cached_value("Company", empresa, "country") != "Brazil":
		return

	aviso = aviso_de_jornada(
		getdate(),
		# O Frappe não converte tipos antes do `validate`: por formulário chega texto.
		flt(doc.get("br_horas_semanais")),
		cint(doc.get("br_dias_de_descanso")),
		fora_da_regra=bool(cint(doc.get("br_fora_da_regra_de_jornada"))),
	)

	if aviso:
		frappe.msgprint(_(aviso), title=_("Jornada de trabalho"), indicator="orange")
