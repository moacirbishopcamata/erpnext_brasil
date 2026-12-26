# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tabela filha `Vagao do Trem`, do embarque ferroviário. A regra é de `fiscal/mdfe_ferroviario.py`."""

from frappe.model.document import Document


class VagaodoTrem(Document):
	"""O nome vem do DocType sem os espaços, com a caixa original: outro nome faz o `migrate` apagar o DocType."""
