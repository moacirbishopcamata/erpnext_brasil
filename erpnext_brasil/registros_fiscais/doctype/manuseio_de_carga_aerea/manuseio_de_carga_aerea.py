# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tabela filha `Manuseio de Carga Aerea`, da fatura de transporte aéreo. A regra é de `fiscal/cte_aereo.py`."""

from frappe.model.document import Document


class ManuseiodeCargaAerea(Document):
	"""O nome vem do DocType sem os espaços, com a caixa original: outro nome faz o `migrate` apagar o DocType."""
