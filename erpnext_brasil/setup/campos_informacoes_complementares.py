# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O campo de informações complementares da venda. Ver `integracao/informacoes_complementares.py`.

Só onde a nota é da venda: `Sales Invoice` e `POS Invoice`. Fica junto da natureza da operação e do indicador de IE: depois
da transportadora, cairia na seção recolhida do ICMS do CT-e.
"""

from erpnext_brasil.fiscal.documento.informacoes_adicionais import MAXIMO_COMPLEMENTARES

__all__ = ["get_custom_fields"]


def get_custom_fields() -> dict[str, list[dict]]:
	"""O campo por DocType, no formato de `create_custom_fields`."""
	campo = {
		"fieldname": "br_informacoes_complementares",
		"label": "Informações complementares da nota",
		"fieldtype": "Small Text",
		"insert_after": "br_indicador_ie",
		"no_copy": 1,
		"description": (
			f"Sai na NF-e e na NFC-e, no campo do contribuinte. Até {MAXIMO_COMPLEMENTARES} caracteres, sem emoji nem "
			"símbolos como €. Quebra de linha vira espaço."
		),
	}

	return {doctype: [dict(campo)] for doctype in ("Sales Invoice", "POS Invoice")}
