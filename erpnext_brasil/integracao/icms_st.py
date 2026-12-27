# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva à linha da venda os números do ICMS-ST, para a apuração calculá-lo e somá-lo ao total cobrado.

A regra é de `fiscal/impostos/st_devido.py`. A linha guarda o cadastro usado e a **cópia** dos números: mudar o cadastro
depois não muda a venda que já saiu.

O rascunho calcula; o **envio é recusado** enquanto a NF-e não levar o ICMS-ST (`NOTA_LEVA_O_ST`). Enviar cobraria do cliente
um imposto que a nota não mostra.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.situacao_icms import origem_da_mercadoria
from erpnext_brasil.fiscal.impostos.difal import escolher_aliquota
from erpnext_brasil.fiscal.impostos.margem_st import MargemSt, escolher_margem
from erpnext_brasil.fiscal.impostos.st_devido import (
	StIncompleto,
	VendaSt,
	margem_sem_uso,
	parametros_do_st,
	pede_st,
)
from erpnext_brasil.integracao.difal import aliquotas_cadastradas
from erpnext_brasil.integracao.documento import contas_dos_retidos, crt_da_empresa
from erpnext_brasil.integracao.mapeamento import campos_do_st, fracao
from erpnext_brasil.integracao.partes_da_nota import uf_da_parte
from erpnext_brasil.integracao.tabela_de_impostos import FCP_ST, ICMS_ST
from erpnext_brasil.setup.custom_fields import INDICADOR_IE_POR_ROTULO

__all__ = ["preencher_icms_st"]

NOTA_LEVA_O_ST = False
"""Passa a verdadeiro na parte 3 da proposta `icms-st-na-propria-operacao`, junto com os grupos do XML."""


CAMPOS_DA_MARGEM = [
	"name",
	"uf",
	"cest",
	"margem",
	"ajuste",
	"vigente_desde",
	"vigente_ate",
	"prefixo_ncm",
	"fcp_no_ajuste",
]


def _margens(company: str, uf: str) -> list[MargemSt]:
	# `get_all` sem permissão de propósito: quem vende não precisa enxergar o cadastro para a nota sair certa.
	return [
		MargemSt(
			nome=m.name,
			uf=m.uf,
			cest=m.cest,
			margem=fracao(m.margem),
			ajuste=m.ajuste,
			vigente_desde=m.vigente_desde,
			vigente_ate=m.vigente_ate,
			prefixo_ncm=m.prefixo_ncm or "",
			fcp_no_ajuste=m.fcp_no_ajuste or "",
		)
		for m in frappe.get_all(
			"Margem ICMS ST", filters={"company": company, "uf": uf}, fields=CAMPOS_DA_MARGEM
		)
	]


def _venda(doc) -> VendaSt:
	return VendaSt(
		uf_origem=uf_da_parte("Company", doc.company) or "",
		uf_destino=uf_da_parte("Customer", doc.customer) or "",
		contribuinte=INDICADOR_IE_POR_ROTULO.get(doc.get("br_indicador_ie")) == "1",
		revenda=bool(doc.get("br_destinado_a_revenda", True)),
		crt=crt_da_empresa(doc.company),
	)


def preencher_icms_st(doc, method=None) -> None:
	"""Antes da apuração. No rascunho avisa o que falta; no envio, recusa: depois dele a linha não muda mais."""
	if frappe.get_cached_value("Company", doc.company, "country") != "Brazil" or not doc.get("items"):
		return

	# A devolução repete a venda, e o documento importado traz os tributos do emitente.
	if doc.get("is_return") or not doc.get("br_apurar_impostos", True):
		return

	faltas, sem_uso, retidas = _preencher_linhas(doc, _venda(doc))

	if retidas:
		faltas += _contas_que_faltam(doc.company, retidas)

	if doc.docstatus == 1:
		_recusar_envio(faltas, bool(retidas))
		return

	if faltas:
		frappe.msgprint("<br>".join(faltas), title=_("ICMS-ST incompleto"), indicator="orange")

	if sem_uso:
		frappe.msgprint(
			_(
				"Linhas {0}: o produto tem margem de ICMS-ST neste estado, e a situação tributária da linha não o calcula. "
				"Se a venda for sujeita a ele, use o CST 10 ou 70, ou o CSOSN 201 ou 202."
			).format(", ".join(sem_uso)),
			indicator="orange",
			alert=True,
		)


def _preencher_linhas(doc, venda: VendaSt) -> tuple[list[str], list[str], list]:
	"""As faltas, as linhas com margem sem uso e as que retêm o imposto."""
	margens = _margens(doc.company, venda.uf_destino) if venda.uf_destino else []
	internas = aliquotas_cadastradas(doc.company, venda.uf_destino) if venda.uf_destino else []
	data = frappe.utils.getdate(doc.get("posting_date"))
	faltas, sem_uso, retidas = [], [], []

	for linha in doc.items:
		linha.update(campos_do_st(None, "", None))
		item = frappe.get_cached_doc("Item", linha.item_code).as_dict() if linha.item_code else {}
		ncm, cest = str(item.get("br_ncm") or ""), str(item.get("br_cest") or "").replace(".", "").strip()
		cst, csosn = str(linha.get("br_cst_icms") or "").strip(), str(linha.get("br_csosn") or "").strip()
		margem = escolher_margem(margens, venda.uf_destino, cest, ncm, data)

		if not pede_st(cst, csosn):
			if margem_sem_uso(venda, cst, csosn, margem):
				sem_uso.append(str(linha.idx))

			continue

		try:
			parametros = parametros_do_st(
				venda,
				margem,
				escolher_aliquota(internas, venda.uf_destino, ncm, data),
				fracao(linha.get("br_aliquota_icms")),
				origem_da_mercadoria(linha.as_dict(), item),
			)
		except StIncompleto as falta:
			faltas.append(f"Linha {linha.idx} ({linha.item_code}): {falta}")
			continue

		linha.update(campos_do_st(parametros, margem.nome, None))
		retidas.append(parametros)

	return faltas, sem_uso, retidas


def _contas_que_faltam(company: str, retidas: list) -> list[str]:
	"""Sem a conta, a linha do imposto não entra na fatura, e o total sairia a menor."""
	precisa = [ICMS_ST] + ([FCP_ST] if any(p.aliquota_fcp for p in retidas) else [])
	contas = contas_dos_retidos(company)

	return [
		_("Falta a conta do {0}, ou há mais de uma: confira os tributos retidos na empresa.").format(tributo)
		for tributo in precisa
		if tributo not in contas
	]


def _recusar_envio(faltas: list[str], retem: bool) -> None:
	if faltas:
		frappe.throw("<br>".join(faltas), title=_("ICMS-ST incompleto"))

	if retem and not NOTA_LEVA_O_ST:
		frappe.throw(
			_(
				"O app calcula o ICMS-ST, mas a NF-e ainda não o leva. Mantenha o documento em rascunho: enviado, ele cobraria "
				"do cliente um imposto que a nota não mostra."
			),
			title=_("Nota com ICMS-ST ainda não é emitida"),
		)
