# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A empresa dos relatórios fiscais: obrigatória e conferida contra a permissão de quem consulta.

O Frappe confere se o usuário pode abrir o relatório, e só filtra linhas por colunas do tipo `Link`. Um relatório que
lê com `get_all` e não mostra a empresa entregaria os números de uma filial a quem só pode ver outra.
"""

import frappe
from frappe import _


def empresa_do_relatorio(filtros: dict) -> str:
	"""A `Company` do filtro. Falha se faltar ou se o usuário não puder lê-la."""
	company = filtros.get("company")

	if not company:
		frappe.throw(_("Informe a empresa."))

	frappe.has_permission("Company", "read", company, throw=True)

	return company
