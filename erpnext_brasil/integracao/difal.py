# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva a alíquota interna do destino à linha da venda, para a apuração calcular o DIFAL.

A regra é de `fiscal/impostos/difal.py`. A linha guarda o cadastro usado e a **cópia** das alíquotas: mudar o cadastro
depois não muda a nota que já saiu.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.impostos.difal import AliquotaInterna, difal_devido, escolher_aliquota, pendencia
from erpnext_brasil.integracao.documento import crt_da_empresa
from erpnext_brasil.integracao.mapeamento import fracao
from erpnext_brasil.integracao.partes_da_nota import uf_da_parte
from erpnext_brasil.setup.custom_fields import INDICADOR_IE_POR_ROTULO

__all__ = ["aviso_da_efd", "pendencias_do_difal", "preencher_aliquota_interna"]

DOCTYPE = "Aliquota Interna ICMS"
_CAMPOS_DA_LINHA = ("br_regra_difal", "br_aliquota_interna_destino", "br_aliquota_fcp_destino")


def _uf_do_difal(doc) -> str:
	"""A UF do cliente quando a venda deve DIFAL; vazia quando não deve."""
	origem, destino = uf_da_parte("Company", doc.company), uf_da_parte("Customer", doc.customer)
	nao_contribuinte = INDICADOR_IE_POR_ROTULO.get(doc.get("br_indicador_ie")) == "9"

	return destino if difal_devido(origem, destino, nao_contribuinte, crt_da_empresa(doc.company)) else ""


def _cadastradas(company: str, uf: str) -> list[AliquotaInterna]:
	campos = ["name", "uf", "prefixo_ncm", "vigente_desde", "aliquota", "aliquota_fcp"]

	# `get_all` sem permissão de propósito: quem vende não precisa enxergar o cadastro para a nota sair certa.
	return [
		AliquotaInterna(
			nome=c.name,
			uf=c.uf,
			vigente_desde=c.vigente_desde,
			aliquota=fracao(c.aliquota),
			fcp=fracao(c.aliquota_fcp),
			prefixo_ncm=c.prefixo_ncm or "",
		)
		for c in frappe.get_all(DOCTYPE, filters={"company": company, "uf": uf}, fields=campos)
	]


def _limpar(linha) -> None:
	linha.update({"br_regra_difal": None, "br_aliquota_interna_destino": 0, "br_aliquota_fcp_destino": 0})


def preencher_aliquota_interna(doc, method=None) -> None:
	"""Antes da apuração. No rascunho avisa o que falta; no envio, recusa: depois dele a linha não muda mais."""
	if frappe.get_cached_value("Company", doc.company, "country") != "Brazil" or not doc.get("items"):
		return

	# A devolução repete a venda (rejeições 567 e 581), e a importada traz os tributos do emitente.
	if doc.get("is_return") or not doc.get("br_apurar_impostos", True):
		return

	uf = _uf_do_difal(doc)
	cadastradas = _cadastradas(doc.company, uf) if uf else []
	data = frappe.utils.getdate(doc.get("posting_date"))

	for linha in doc.items:
		ncm = str(frappe.get_cached_value("Item", linha.item_code, "br_ncm") or "") if linha.item_code else ""
		regra = escolher_aliquota(cadastradas, uf, ncm, data)
		_limpar(linha)

		if regra:
			linha.update(
				dict(zip(_CAMPOS_DA_LINHA, (regra.nome, regra.aliquota * 100, regra.fcp * 100), strict=True))
			)

	faltas = pendencias_do_difal(doc)

	if faltas and doc.docstatus == 1:
		frappe.throw("<br>".join(faltas), title=_("DIFAL sem alíquota"))

	if faltas:
		frappe.msgprint("<br>".join(faltas), title=_("DIFAL sem alíquota"), indicator="orange")


def pendencias_do_difal(doc) -> list[str]:
	"""O que falta em cada linha para a nota levar o DIFAL. Vazio quando ele não é devido."""
	uf = _uf_do_difal(doc)

	if not uf:
		return []

	faltas = (
		(
			linha,
			pendencia(
				str(linha.get("br_cst_icms") or "").strip(),
				fracao(linha.get("br_aliquota_icms")),
				bool(linha.get("br_regra_difal")),
				uf,
			),
		)
		for linha in doc.items
	)

	return [f"Linha {linha.idx} ({linha.item_code}): {falta}" for linha, falta in faltas if falta]


def aviso_da_efd(company: str, data_inicial, data_final) -> str:
	"""O arquivo ainda não leva os registros do DIFAL (C101, E300 e E310); com venda que o deve, quem gera precisa saber."""
	fatura, linha = frappe.qb.DocType("Sales Invoice"), frappe.qb.DocType("Sales Invoice Item")
	devidas = (
		frappe.qb.from_(fatura)
		.inner_join(linha)
		.on(linha.parent == fatura.name)
		.select(fatura.name)
		.where((fatura.company == company) & (fatura.docstatus == 1))
		.where(fatura.posting_date[data_inicial:data_final])
		.where((linha.br_valor_difal != 0) | (linha.br_valor_fcp_destino != 0))
		.limit(1)
		.run()
	)

	if not devidas:
		return ""

	return _("Há vendas com DIFAL no período, e o arquivo ainda não leva os registros C101, E300 e E310.")
