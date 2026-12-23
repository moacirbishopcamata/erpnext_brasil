# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva ao modelo de impressão "Cupom NFC-e" a nota desta venda. O conteúdo é de `fiscal/documento/danfe_nfce.py`.

**Por que um `Print Format` do Frappe, e não a impressão do caixa** (tarefa 7.1): o caixa do ERPNext imprime pelo
`Print Format` escolhido no `POS Profile`. Um modelo só atende o caixa, o botão da venda e o PDF por e-mail.

O caixa pode imprimir assim que a venda é enviada, antes de a NFC-e existir. Por isso a falta de nota não é erro: o
papel sai com um aviso de que não é documento fiscal, e nunca com um cupom sem nota por trás.
"""

from io import BytesIO

import frappe
from frappe import _
from pyqrcode import create

from erpnext_brasil.fiscal.contingencia_nfce import SituacaoDaPendencia
from erpnext_brasil.fiscal.documento.danfe_nfce import CupomNfce, ler_cupom
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_xml
from erpnext_brasil.integracao.contingencia_nfce import DOCTYPE
from erpnext_brasil.integracao.situacao_fiscal import ler_situacao

__all__ = ["cupom_da_venda"]


def cupom_da_venda(doc):
	"""`{"cupom", "qrcode"}` da venda `doc`, ou `{"aviso"}` se não há NFC-e que valha. Chamada pelo modelo (`jinja`).

	Não confere permissão: quem a tem é o documento, e o Frappe já a conferiu antes de renderizar o modelo.
	"""
	situacao, contingencia = ler_situacao(doc.doctype, doc.name)

	if situacao.vale:
		if situacao.chave_acesso[20:22] != MODELO_NFCE:
			return _aviso(_("O documento fiscal desta venda é a NF-e, e não a NFC-e."))

		campos = ["xml_enviado", "protocolo", "recebido_em"]
		registro = frappe.db.get_value("Transmissao Fiscal", situacao.registro, campos, as_dict=True)

		return _impresso(ler_cupom(registro.xml_enviado, registro.protocolo, registro.recebido_em))

	if contingencia and contingencia.situacao == SituacaoDaPendencia.PENDENTE.value:
		# A mesma nota que a fila vai transmitir, relida de onde ela está guardada.
		nota = de_json(frappe.db.get_value(DOCTYPE, contingencia.name, "nota"))

		return _impresso(ler_cupom(para_xml(nota)))

	if situacao.emitido or contingencia:
		estado = situacao.situacao if situacao.emitido else contingencia.situacao

		return _aviso(_("A NFC-e desta venda não vale: {0}.").format(_(estado)))

	return _aviso(_("Esta venda ainda não tem NFC-e autorizada."))


def _aviso(texto: str):
	return frappe._dict(aviso=texto)


def _impresso(cupom: CupomNfce):
	return frappe._dict(cupom=cupom, qrcode=_desenhar_qrcode(cupom.qrcode))


def _desenhar_qrcode(url: str) -> str:
	"""SVG sem tamanho nem margem, que o modelo define. Correção de erro M e UTF-8: manual, seções 4.7.2 e 4.7.3."""
	desenho = BytesIO()
	create(url, error="M", encoding="utf-8").svg(desenho, xmldecl=False, quiet_zone=0, omithw=True)

	return desenho.getvalue().decode("utf-8")
