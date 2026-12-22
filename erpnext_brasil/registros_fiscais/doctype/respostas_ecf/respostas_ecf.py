# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Controller do DocType `Respostas ECF` — fino: a regra mora em `contabil/ecf_respostas.py`.

A ficha guarda as declarações da empresa para o `0010`, `0020` e `0021` de um ano-calendário. Rascunho aceita
resposta incompleta (é assim que se preenche aos poucos); ao **confirmar**, o conjunto é validado contra as
regras do manual e o que falta é dito pelo nome do campo. O nome é `ECF-<empresa>-<ano>`: uma ficha por
empresa e ano, garantido pelo próprio nome.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_brasil.contabil.ecf_campos import EcfInvalida
from erpnext_brasil.contabil.ecf_respostas import respostas_de, validar_respostas


class RespostasECF(Document):
	def validate(self):
		if not self.confirmado:
			return

		try:
			validar_respostas(respostas_de(self.as_dict()))
		except EcfInvalida as e:
			titulo = _("Falta responder") if e.ausente else _("Resposta inconsistente com o manual da ECF")
			frappe.throw(str(e), title=titulo)
