# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Controller do DocType `Contabilista`: quem responde pela escrituração fiscal, registro `0100` da EFD.

A validação é a do próprio registro (`contabil/efd_bloco_0.py`): o que a tela aceita, o arquivo aceita.

Um por empresa (`company` é único): o guia pede o CRC da UF do estabelecimento, e sem o campo o CPF ficaria à vista de quem
só pode ver outra empresa do site.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido
from erpnext_brasil.integracao.efd_dados_cadastrais import contabilista_do_cadastro


class Contabilista(Document):
	def validate(self):
		try:
			contabilista_do_cadastro(self)
		except EfdInvalido as erro:
			frappe.throw(str(erro), title=_("Contabilista incompleto"))
