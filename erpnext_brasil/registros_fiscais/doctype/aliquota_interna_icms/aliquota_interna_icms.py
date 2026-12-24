# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Controller do DocType `Aliquota Interna ICMS`: só a invariante. Quem escolhe a linha é `fiscal/impostos/difal.py`."""

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_brasil.fiscal.impostos.difal import DifalInvalido, conferir_cadastro
from erpnext_brasil.integracao.mapeamento import fracao


class AliquotaInternaICMS(Document):
	def autoname(self):
		"""O nome é a chave: o mesmo produto não tem duas alíquotas na mesma data."""
		self.prefixo_ncm = "".join(c for c in str(self.prefixo_ncm or "") if c not in ". ")
		chave = "-".join(filter(None, (self.uf, self.prefixo_ncm, str(self.vigente_desde))))
		self.name = f"{chave} - {frappe.get_cached_value('Company', self.company, 'abbr')}"

	def validate(self):
		try:
			conferir_cadastro(
				self.uf, self.prefixo_ncm or "", fracao(self.aliquota), fracao(self.aliquota_fcp)
			)
		except DifalInvalido as erro:
			frappe.throw(str(erro), title=_("Alíquota inválida"))
