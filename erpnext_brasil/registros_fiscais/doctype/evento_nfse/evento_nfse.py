# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Controller de `Evento Nfse`: entrega os campos à regra de `fiscal/documento/cancelamento_nfse.py`.

É separado de `Transmissao Nfse` porque uma nota pode ter vários pedidos: o recusado e o que veio depois ficam os dois.

Os papéis só leem: o registro é a prova do que a Sefin respondeu, e quem o grava é a integração.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_brasil.fiscal.documento.cancelamento_nfse import (
	RegistroDeEventoInvalido,
	validar_registro_de_evento,
)


class EventoNfse(Document):
	def validate(self):
		anterior = self.get_doc_before_save()

		try:
			validar_registro_de_evento(self.as_dict(), anterior.situacao if anterior else "")
		except RegistroDeEventoInvalido as erro:
			frappe.throw(str(erro), title=_("Evento de NFS-e inconsistente"))
