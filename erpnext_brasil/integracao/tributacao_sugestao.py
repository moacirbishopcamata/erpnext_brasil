# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva à venda a tributação padrão do cadastro do item (`fiscal/tributacao_padrao.py`).

Roda antes da apuração, que precisa da alíquota. Só preenche lacuna, e só na venda comum dentro do estado: na
interestadual a alíquota é outra, e transferência e devolução seguem regras próprias. Nesses casos a linha continua
vazia e a emissão recusa, em vez de sair com a tributação errada.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_CLASSIFICACAO_INCOMPATIVEL, formatar
from erpnext_brasil.fiscal.tributacao_padrao import problemas_do_padrao, sugestao_para_linha
from erpnext_brasil.integracao.cfop_sugestao import venda_dentro_do_estado
from erpnext_brasil.integracao.documento import crt_da_empresa

__all__ = ["conferir_tributacao_do_item", "sugerir_tributacao"]

CRT_COM_CSOSN = ("1", "4")
"""Simples Nacional e MEI informam CSOSN; sugerir CST a eles produziria nota errada."""


def conferir_tributacao_do_item(doc, method=None):
	"""`validate` do `Item`: recusa padrão pela metade no cadastro, e não com o cliente esperando no caixa."""
	problemas = problemas_do_padrao(doc.as_dict())

	if problemas:
		frappe.throw(
			formatar(DOCUMENTO_CLASSIFICACAO_INCOMPATIVEL, "<br>".join(problemas)),
			title=_("Tributação padrão na venda"),
		)


def sugerir_tributacao(doc, method=None):
	"""`validate` da venda: preenche as linhas sem tributação a partir do cadastro do item."""
	if doc.get("is_return") or not doc.get("br_apurar_impostos", True) or not venda_dentro_do_estado(doc):
		return

	if crt_da_empresa(doc.company) in CRT_COM_CSOSN:
		return

	preenchidas = []

	for linha in doc.get("items", []):
		if not linha.get("item_code"):
			continue

		item = frappe.get_cached_doc("Item", linha.item_code)
		sugestao = sugestao_para_linha(linha.as_dict(), item.as_dict())

		if sugestao:
			linha.update(sugestao)
			preenchidas.append(str(linha.idx))

	# No caixa o aviso apareceria a cada venda, e ninguém ali confere tributação.
	if preenchidas and not doc.get("is_pos"):
		frappe.msgprint(
			_("Tributação preenchida pelo cadastro do item nas linhas {0}. Confira antes de enviar.").format(
				", ".join(preenchidas)
			),
			indicator="blue",
			alert=True,
		)
