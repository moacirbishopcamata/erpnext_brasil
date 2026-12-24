# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Encolhe os campos curtos da `Company` antes de a instalação incluir os novos.

O Frappe inclui colunas antes de alterar as que existem (`database/mariadb/schema.py`, `alter`). Sem este patch, o
`after_migrate` tentaria incluir as contas do DIFAL com a linha ainda cheia, e o `migrate` pararia no erro 1118.

⚠️ Não usa `updatedb`: ele também inclui o que falta. Um `migrate` interrompido deixa o campo declarado e sem coluna, e a
segunda tentativa cairia no mesmo erro. Aconteceu no bench.
"""

import frappe
from frappe import _

from erpnext_brasil.setup.larguras import CURTOS_DA_EMPRESA, LARGURA


def execute():
	existentes = [campo for campo in CURTOS_DA_EMPRESA if frappe.db.has_column("Company", campo)]

	# Antes de alterar qualquer coluna: fora do modo estrito, o MariaDB cortaria o valor em silêncio.
	for campo in existentes:
		for empresa, valor in frappe.get_all("Company", fields=["name", campo], as_list=True):
			if len(valor or "") > LARGURA:
				frappe.throw(
					_("{0}: o campo {1} passa de {2} posições. Corrija e rode o migrate de novo.").format(
						empresa, campo, LARGURA
					)
				)

	for campo in existentes:
		frappe.db.set_value(
			"Custom Field", {"dt": "Company", "fieldname": campo}, "length", LARGURA, update_modified=False
		)
		frappe.db.commit()
		frappe.db.change_column_type("Company", campo, f"varchar({LARGURA})", nullable=True)

	frappe.clear_cache(doctype="Company")
