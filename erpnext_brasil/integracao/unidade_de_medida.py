# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O código da unidade de medida nos documentos: 6 posições na NF-e (`uCom`) e na EFD (`UNID`).

Um lugar só para os dois: a unidade declarada no estoque tem de ser a mesma que saiu na nota.

Estado de verificação: exercitada em site real por `tests_bench/test_emissao_nfe.py` e `test_efd_cadastros.py`.
"""

import frappe

from erpnext_brasil.fiscal.documento.produto import MAXIMO_DA_UNIDADE
from erpnext_brasil.fiscal.documento.texto import texto_do_leiaute

__all__ = ["codigo_da_unidade"]


def codigo_da_unidade(nome: str) -> str:
	"""O nome, se couber; se não, o símbolo cadastrado na unidade; sem símbolo, o começo do nome."""
	if len(nome) > MAXIMO_DA_UNIDADE:
		nome = frappe.get_cached_value("UOM", nome, "symbol") or nome

	return texto_do_leiaute(nome, MAXIMO_DA_UNIDADE)
