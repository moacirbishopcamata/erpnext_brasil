# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Controller de `Transmissao Nfse`: entrega os campos à regra de `fiscal/documento/desfecho_nfse.py`.

É separado de `Transmissao Fiscal` porque a NFS-e não tem protocolo e a chave dela tem 50 posições. Juntos, uma fatura com
NFS-e autorizada também passaria por fatura com NF-e emitida.

Os papéis só leem: o registro é a prova do que a Sefin respondeu, e quem o grava é a integração.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_brasil.fiscal.documento.desfecho_nfse import RegistroNfseInvalido, validar_registro_nfse


class TransmissaoNfse(Document):
	def validate(self):
		anterior = self.get_doc_before_save()

		try:
			validar_registro_nfse(self.as_dict(), anterior.situacao if anterior else "")
		except RegistroNfseInvalido as erro:
			frappe.throw(str(erro), title=_("Transmissão de NFS-e inconsistente"))
