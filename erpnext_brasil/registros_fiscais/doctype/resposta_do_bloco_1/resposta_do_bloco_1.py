# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tabela filha `Resposta do Bloco 1`, da empresa. A regra é de `contabil/efd_bloco_1.py`.

É tabela, e não treze campos na `Company`, porque a linha dela está perto do limite do MariaDB (ver `setup/larguras.py`).
"""

from frappe.model.document import Document


class RespostadoBloco1(Document):
	"""O nome vem do DocType sem os espaços, com a caixa original: outro nome faz o `migrate` apagar o DocType."""
