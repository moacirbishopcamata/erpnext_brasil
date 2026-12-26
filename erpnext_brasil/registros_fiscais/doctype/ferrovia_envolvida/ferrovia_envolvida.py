# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tabela filha `Ferrovia Envolvida`, do tráfego mútuo na fatura. A regra é de `fiscal/cte_ferroviario.py`."""

from frappe.model.document import Document


class FerroviaEnvolvida(Document):
	"""O nome vem do DocType sem os espaços, com a caixa original: outro nome faz o `migrate` apagar o DocType."""
