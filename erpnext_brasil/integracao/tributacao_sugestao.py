# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva à venda a tributação padrão do cadastro do item (`fiscal/tributacao_padrao.py`).

Roda antes da apuração, que precisa da alíquota. Só preenche lacuna, e só na venda comum dentro do estado: na
interestadual a alíquota é outra, e transferência e devolução seguem regras próprias. Nesses casos a linha continua
vazia e a emissão recusa, em vez de sair com a tributação errada.

Empresa do Simples ou MEI recebe o CSOSN do cadastro no lugar do CST e, no CSOSN 101, a alíquota do crédito da
empresa, que muda todo mês e por isso fica gravada na linha. O mesmo vale para IBS e CBS dentro do DAS.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_CLASSIFICACAO_INCOMPATIVEL, formatar
from erpnext_brasil.fiscal.documento.imposto_item import CSOSN_COM_CREDITO
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN
from erpnext_brasil.fiscal.tributacao_padrao import problemas_do_padrao, sugestao_para_linha
from erpnext_brasil.integracao.cfop_sugestao import venda_dentro_do_estado
from erpnext_brasil.integracao.documento import crt_da_empresa
from erpnext_brasil.integracao.regime_ibs_cbs import completar_aliquotas_do_simples
from erpnext_brasil.setup.custom_fields import INDICADOR_IE_POR_ROTULO

__all__ = ["conferir_tributacao_do_item", "sugerir_tributacao"]


def conferir_tributacao_do_item(doc, method=None):
	"""`validate` do `Item`: recusa padrão pela metade no cadastro, e não com o cliente esperando no caixa."""
	problemas = problemas_do_padrao(doc.as_dict())

	if problemas:
		frappe.throw(
			formatar(DOCUMENTO_CLASSIFICACAO_INCOMPATIVEL, "<br>".join(problemas)),
			title=_("Tributação padrão na venda"),
		)


def _completar_credito(doc) -> None:
	"""Alíquota do crédito nas linhas com CSOSN 101. Vale também para outro estado, onde o 101 é comum."""
	aliquota = frappe.get_cached_value("Company", doc.company, "br_aliquota_credito_sn")

	for linha in doc.get("items", []):
		if linha.get("br_csosn") == CSOSN_COM_CREDITO and not linha.get("br_aliquota_credito_sn"):
			linha.br_aliquota_credito_sn = aliquota


def sugerir_tributacao(doc, method=None):
	"""`validate` da venda: preenche as linhas sem tributação a partir do cadastro do item."""
	if doc.get("is_return") or not doc.get("br_apurar_impostos", True):
		return

	simples = crt_da_empresa(doc.company) in CRT_COM_CSOSN

	if venda_dentro_do_estado(doc):
		_preencher_pelo_item(doc, simples)

	if simples:
		_completar_credito(doc)

	completar_aliquotas_do_simples(doc)


def _preencher_pelo_item(doc, simples: bool) -> None:
	nao_contribuinte = INDICADOR_IE_POR_ROTULO.get(doc.get("br_indicador_ie"), "9") == "9"
	preenchidas = []

	for linha in doc.get("items", []):
		if not linha.get("item_code"):
			continue

		item = frappe.get_cached_doc("Item", linha.item_code)
		sugestao = sugestao_para_linha(linha.as_dict(), item.as_dict(), simples, nao_contribuinte)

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
