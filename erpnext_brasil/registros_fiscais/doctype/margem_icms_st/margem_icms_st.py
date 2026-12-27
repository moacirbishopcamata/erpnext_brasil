# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Controller do DocType `Margem ICMS ST`: só a invariante. Quem escolhe a linha é `fiscal/impostos/margem_st.py`."""

import frappe
from frappe import _
from frappe.model.document import Document

from erpnext_brasil.fiscal.impostos.margem_st import MargemInvalida, MargemSt, conferir_margem
from erpnext_brasil.integracao.mapeamento import fracao


class MargemICMSST(Document):
	"""O nome vem do DocType sem os espaços, com a caixa original: outro nome faz o `migrate` apagar o DocType."""

	def autoname(self):
		"""O nome é a chave: o mesmo produto não tem duas margens a partir da mesma data."""
		self.cest, self.prefixo_ncm = _sem_mascara(self.cest), _sem_mascara(self.prefixo_ncm)
		chave = "-".join(filter(None, (self.uf, self.cest, self.prefixo_ncm, str(self.vigente_desde))))
		self.name = f"{chave} - {frappe.get_cached_value('Company', self.company, 'abbr')}"

	def validate(self):
		linha = MargemSt(
			nome=self.name,
			uf=self.uf,
			cest=self.cest or "",
			margem=fracao(self.margem),
			ajuste=self.ajuste or "",
			vigente_desde=frappe.utils.getdate(self.vigente_desde),
			vigente_ate=frappe.utils.getdate(self.vigente_ate) if self.vigente_ate else None,
			prefixo_ncm=self.prefixo_ncm or "",
			fcp_no_ajuste=self.fcp_no_ajuste or "",
		)

		try:
			conferir_margem(linha)
		except MargemInvalida as erro:
			frappe.throw(str(erro), title=_("Margem inválida"))


def _sem_mascara(codigo) -> str:
	return "".join(c for c in str(codigo or "") if c not in ". ")
