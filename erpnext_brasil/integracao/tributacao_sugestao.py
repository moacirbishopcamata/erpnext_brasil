# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva à venda a tributação padrão do cadastro do item (`fiscal/tributacao_padrao.py`).

Roda antes da apuração, que precisa da alíquota. Só preenche lacuna. O cadastro do item vale na venda comum dentro do
estado. Na interestadual do regime normal, quem vende informa o CST e a alíquota vem da regra do Senado
(`fiscal/impostos/aliquota_interestadual.py`). Transferência e devolução seguem regras próprias: a linha continua vazia e
a emissão recusa, em vez de sair com a tributação errada.

Empresa do Simples ou MEI recebe o CSOSN do cadastro no lugar do CST e, no CSOSN 101, a alíquota do crédito da
empresa, que muda todo mês e por isso fica gravada na linha. O mesmo vale para IBS e CBS dentro do DAS.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_CLASSIFICACAO_INCOMPATIVEL, formatar
from erpnext_brasil.fiscal.documento.imposto_item import CSOSN_COM_CREDITO
from erpnext_brasil.fiscal.documento.situacao_icms import origem_da_mercadoria
from erpnext_brasil.fiscal.impostos.aliquota_interestadual import (
	OrigemDaMercadoriaInvalida,
	aliquota_por_origem_da_mercadoria,
)
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN
from erpnext_brasil.fiscal.tributacao_padrao import (
	falta_a_aliquota_do_icms,
	problemas_do_padrao,
	sugestao_para_linha,
)
from erpnext_brasil.integracao.cfop_sugestao import ufs_da_venda_interestadual, venda_dentro_do_estado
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
	"""`validate` da venda: preenche a tributação que falta, pelo cadastro do item ou, entre estados, pela regra do Senado."""
	if doc.get("is_return") or not doc.get("br_apurar_impostos", True):
		return

	simples = crt_da_empresa(doc.company) in CRT_COM_CSOSN

	if venda_dentro_do_estado(doc):
		_preencher_pelo_item(doc, simples)
	elif not simples and (ufs := ufs_da_venda_interestadual(doc)):
		_preencher_aliquota_interestadual(doc, *ufs)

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

	_avisar(
		doc,
		preenchidas,
		_("Tributação preenchida pelo cadastro do item nas linhas {0}. Confira antes de enviar."),
	)


def _preencher_aliquota_interestadual(doc, uf_empresa: str, uf_cliente: str) -> None:
	"""Só a alíquota, e só onde o CST já informado a exige: o CST da venda interestadual é escolha de quem vende."""
	preenchidas, sem_origem = [], []

	for linha in doc.get("items", []):
		if not falta_a_aliquota_do_icms(linha.as_dict()):
			continue

		item = frappe.get_cached_doc("Item", linha.item_code).as_dict() if linha.get("item_code") else {}

		try:
			aliquota = aliquota_por_origem_da_mercadoria(
				uf_empresa, uf_cliente, origem_da_mercadoria(linha.as_dict(), item)
			)
		except OrigemDaMercadoriaInvalida:
			sem_origem.append(str(linha.idx))
			continue

		linha.br_aliquota_icms = float(aliquota * 100)
		preenchidas.append(str(linha.idx))

	_avisar(
		doc,
		preenchidas,
		_("Alíquota interestadual do ICMS preenchida nas linhas {0}. Confira antes de enviar."),
	)
	_avisar(
		doc,
		sem_origem,
		_("Linhas {0} sem a origem da mercadoria: a alíquota interestadual do ICMS ficou em branco."),
		"orange",
	)


def _avisar(doc, linhas: list[str], mensagem: str, cor: str = "blue") -> None:
	# No caixa o aviso apareceria a cada venda, e ninguém ali confere tributação.
	if linhas and not doc.get("is_pos"):
		frappe.msgprint(mensagem.format(", ".join(linhas)), indicator=cor, alert=True)
