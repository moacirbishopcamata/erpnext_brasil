# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Devolução de venda do ERPNext (`is_return`) → o que a emissão da NF-e precisa para montá-la.

As regras estão em `fiscal/documento/devolucao.py`. Aqui se lê a fatura original e se prepara a cópia em valores positivos.

Só a devolução de **venda**. A de compra é nota de saída do comprador, e a `Purchase Invoice` não tem número nem emissão
própria neste app (`docs/gaps.md`, 5.9).

Estado de verificação: exercitada em site real por `tests_bench/test_devolucao_nfe.py`, sem transmitir à SEFAZ.
"""

from decimal import Decimal

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_DEVOLUCAO_NAO_EMITE, formatar
from erpnext_brasil.fiscal.documento.chave_acesso import validar_chave
from erpnext_brasil.fiscal.documento.devolucao import (
	DevolucaoInvalida,
	LinhaDaNota,
	conferir_cfop,
	conferir_espelho,
	conferir_quem_emite,
)
from erpnext_brasil.fiscal.documento.situacao_icms import origem_da_mercadoria
from erpnext_brasil.integracao.documento import crt_da_empresa
from erpnext_brasil.integracao.situacao_fiscal import ler_situacao
from erpnext_brasil.setup.custom_fields import INDICADOR_IE_POR_ROTULO

__all__ = ["em_valores_positivos", "nota_devolvida"]

# O que a devolução repete da venda. Os valores do imposto ficam de fora: na devolução parcial são menores.
_TRIBUTACAO = {
	"CST do ICMS": "br_cst_icms",
	"CSOSN": "br_csosn",
	"alíquota do ICMS": "br_aliquota_icms",
	"redução da base do ICMS": "br_reducao_icms",
	"alíquota do IPI": "br_aliquota_ipi",
	"CST do IBS e da CBS": "br_cst_ibs_cbs",
	"cClassTrib": "br_cclasstrib",
	"alíquota estadual do IBS": "br_aliquota_ibs_uf",
	"alíquota municipal do IBS": "br_aliquota_ibs_mun",
	"alíquota da CBS": "br_aliquota_cbs",
}

_ACESSORIOS = ("br_frete", "br_seguro", "br_outras_despesas")

# O ERPNext inverte o sinal da quantidade e do que deriva dela; o resto copia da venda, já positivo.
_COM_SINAL = (
	"qty",
	"stock_qty",
	"amount",
	"net_amount",
	*_ACESSORIOS,
	"br_desconto_incondicional",
	"br_imposto_seletivo",
)


def _positivo(valor) -> Decimal:
	return abs(Decimal(str(valor or 0)))


def _linha(linha, item) -> LinhaDaNota:
	return LinhaDaNota(
		onde=_("Linha {0} ({1})").format(linha.idx, linha.item_code),
		# Na unidade de estoque: a devolução pode ser em unidade diferente da venda.
		quantidade=_positivo(linha.get("stock_qty") or linha.get("qty")),
		valor=sum((_positivo(linha.get(campo)) for campo in ("net_amount", *_ACESSORIOS)), Decimal(0)),
		tributacao={
			**{rotulo: linha.get(campo) for rotulo, campo in _TRIBUTACAO.items()},
			"origem da mercadoria": origem_da_mercadoria(linha, item),
		},
	)


def _conferir_linhas(doc, original) -> None:
	vendidas = {linha.name: linha for linha in original.items}
	ligacao = f"{frappe.scrub(doc.doctype)}_item"
	crt = crt_da_empresa(doc.company)

	for linha in doc.items:
		vendida = vendidas.get(linha.get(ligacao))

		if not vendida:
			raise DevolucaoInvalida(
				f"a linha {linha.idx} não está ligada a uma linha de {original.name}. "
				"Crie a devolução pelo botão Criar da fatura original"
			)

		item = frappe.get_cached_doc("Item", linha.item_code)
		devolvida = _linha(linha, item)
		conferir_cfop(str(linha.get("br_cfop_sugerido") or "").strip(), crt, devolvida.onde)
		conferir_espelho(devolvida, _linha(vendida, item))


def _chave_da_original(doc) -> str:
	chave = str(frappe.db.get_value(doc.doctype, doc.return_against, "br_chave_acesso") or "").strip()

	if not chave:
		raise DevolucaoInvalida(
			f"{doc.return_against} não tem chave de acesso, e a nota precisa referenciá-la"
		)

	situacao, _contingencia = ler_situacao(doc.doctype, doc.return_against)

	# Sem registro de transmissão (nota de outro sistema) não há o que afirmar: a SEFAZ confere.
	if situacao.emitido and not situacao.vale:
		raise DevolucaoInvalida(
			f"a nota de {doc.return_against} está com situação {situacao.situacao}, e não há o que devolver"
		)

	return validar_chave(chave)


def nota_devolvida(doc) -> str:
	"""A chave da nota que `doc` devolve; vazio quando `doc` é venda. Recusa **antes** de consumir número da série."""
	if not doc.get("is_return"):
		return ""

	try:
		if not doc.get("return_against"):
			raise DevolucaoInvalida("falta a fatura original (Devolução contra)")

		if doc.get("br_ente_publico"):
			raise DevolucaoInvalida("a devolução de venda a ente público ainda não é montada")

		conferir_quem_emite(INDICADOR_IE_POR_ROTULO.get(doc.get("br_indicador_ie"), ""))
		chave = _chave_da_original(doc)
		_conferir_linhas(doc, frappe.get_doc(doc.doctype, doc.return_against))
	except ValueError as erro:
		frappe.throw(
			formatar(
				DOCUMENTO_DEVOLUCAO_NAO_EMITE,
				_("{0} não pode virar NF-e de devolução: {1}.").format(doc.name, str(erro)),
			)
		)

	return chave


def em_valores_positivos(doc):
	"""Uma **cópia** da devolução como a nota a declara. O documento do ERPNext segue negativo e intocado.

	A data vira a da venda porque o imposto devolvido é o que foi cobrado: em 2027 ainda se devolvem PIS e COFINS de 2026.
	"""
	copia = frappe.get_doc(doc.as_dict())
	copia.posting_date = frappe.db.get_value(doc.doctype, doc.return_against, "posting_date")

	for linha in copia.items:
		for campo in _COM_SINAL:
			if linha.get(campo):
				linha.set(campo, abs(linha.get(campo)))

	return copia
