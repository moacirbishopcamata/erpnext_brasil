# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tabela filha `Balsa do Comboio`, da fatura e do embarque aquaviários. A regra é de `fiscal/*_aquaviario.py`."""

from frappe.model.document import Document


class BalsadoComboio(Document):
	"""O nome vem do DocType sem os espaços, com a caixa original: outro nome faz o `migrate` apagar o DocType."""
