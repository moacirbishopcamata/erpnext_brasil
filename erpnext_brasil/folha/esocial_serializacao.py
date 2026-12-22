# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Nome antigo da montagem do S-1200, mantido para quem já o importa.

Havia duas montagens do mesmo evento: esta, com o `Id` e o namespace certos e usada só nos
testes, e `esocial_s1200.montar_evento_s1200`, com os dois errados e usada pela tela. A suíte
ficava verde porque testava a cópia boa. Agora existe uma só.

Funções puras: nenhuma dependência do Frappe.
"""

from erpnext_brasil.folha.esocial_evento import namespace_do_evento
from erpnext_brasil.folha.esocial_s1200 import montar_evento_s1200 as montar_evt_remun

__all__ = ["NAMESPACE_EVT_REMUN", "montar_evt_remun"]

NAMESPACE_EVT_REMUN = namespace_do_evento("evtRemun")
