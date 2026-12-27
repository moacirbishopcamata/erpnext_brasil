# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tabela filha `Conta do Tributo Retido`, da empresa: onde lançar o ICMS-ST e o FCP retidos do comprador.

É tabela, e não um campo por conta na `Company`, porque a linha dela está perto do limite do MariaDB (`setup/larguras.py`).
"""

from frappe.model.document import Document


class ContadoTributoRetido(Document):
	"""O nome vem do DocType sem os espaços, com a caixa original: outro nome faz o `migrate` apagar o DocType."""
