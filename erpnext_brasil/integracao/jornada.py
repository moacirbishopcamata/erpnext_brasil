# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Avisa, ao salvar o empregado, quando a jornada contratual excede o limite legal."""

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext_brasil.folha.jornada import aviso_de_jornada


def avisar_jornada(doc, method=None):
	"""Só avisa: contrato anterior à emenda precisa continuar salvável."""
	empresa = doc.get("company")

	if not empresa or frappe.get_cached_value("Company", empresa, "country") != "Brazil":
		return

	aviso = aviso_de_jornada(
		getdate(),
		doc.get("br_horas_semanais"),
		doc.get("br_dias_de_descanso"),
		fora_da_regra=bool(doc.get("br_fora_da_regra_de_jornada")),
	)

	if aviso:
		frappe.msgprint(_(aviso), title=_("Jornada de trabalho"), indicator="orange")
