# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A situação da NFS-e de uma `Sales Invoice`, para a tela decidir o botão. Só lê.

A regra é de `fiscal/documento/situacao_nfse.py`. Só o ambiente atual da empresa conta, como na emissão: a nota de
homologação não é a nota da venda.
"""

import frappe

from erpnext_brasil.fiscal.documento.cancelamento_nfse import SITUACAO_PENDENTE
from erpnext_brasil.fiscal.documento.dps_dados import DpsInvalida
from erpnext_brasil.fiscal.documento.evento_nfse import MOTIVOS_DE_CANCELAMENTO
from erpnext_brasil.fiscal.documento.situacao_nfse import (
	SITUACAO_NAO_EMITIDA,
	AcaoNfse,
	acao_da_nfse,
	registro_atual,
)
from erpnext_brasil.integracao.certificado_a1 import ambiente_sefaz_da_empresa
from erpnext_brasil.integracao.documento_corrigido import impedimento_da_nfse
from erpnext_brasil.integracao.nfse_da_fatura import e_de_servico, falta_de_cobranca
from erpnext_brasil.integracao.registro_de_transmissao import AMBIENTE_POR_CHAVE
from erpnext_brasil.integracao.tomador_da_nfse import cliente_que_paga

__all__ = ["situacao_nfse"]

FATURA = "Sales Invoice"


@frappe.whitelist()
def situacao_nfse(name: str) -> dict:
	"""`situacao`, `acao` (um valor de `AcaoNfse`), `ambiente`, `registro`, `chave_acesso`, `mensagem`, `impedimento`,
	`tomador` (só quando cabe emitir), `motivos` de cancelamento e `cancelamento_pendente`. Fatura sem nada a mostrar volta
	sem `registro`, `acao` nem `impedimento`."""
	frappe.has_permission(FATURA, "read", doc=name, throw=True)

	doc = frappe.get_doc(FATURA, name)
	ambiente = ambiente_sefaz_da_empresa(doc.company)
	registro = registro_atual(_registros(doc, AMBIENTE_POR_CHAVE[ambiente])) or frappe._dict()
	situacao = registro.situacao or SITUACAO_NAO_EMITIDA
	# A chave de outro documento, até cancelado, também impede: `emitir_nfse` a recusa.
	emissivel = e_de_servico(name) and not doc.get("br_chave_acesso")
	acao = acao_da_nfse(situacao, doc.docstatus, emissivel)
	impedimento = ""
	tomador = ""

	if acao is AcaoNfse.EMITIR:
		impedimento = impedimento_da_nfse(doc, ambiente) or falta_de_cobranca(doc)

	if acao is AcaoNfse.EMITIR and not impedimento:
		try:
			tomador = frappe.get_cached_value("Customer", cliente_que_paga(doc), "customer_name")
		except DpsInvalida as recusa:
			impedimento = str(recusa)

	return {
		"situacao": situacao,
		"acao": "" if impedimento else acao.value,
		"ambiente": AMBIENTE_POR_CHAVE[ambiente],
		"registro": registro.name or "",
		"chave_acesso": registro.chave_acesso or "",
		"mensagem": registro.mensagem or "",
		"impedimento": impedimento,
		"tomador": tomador,
		"motivos": [{"value": codigo, "label": rotulo} for codigo, rotulo in MOTIVOS_DE_CANCELAMENTO.items()],
		"cancelamento_pendente": _cancelamento_pendente(registro.name) if acao is AcaoNfse.CANCELAR else None,
	}


def _registros(doc, ambiente: str) -> list:
	return frappe.get_all(
		"Transmissao Nfse",
		{"documento_tipo": doc.doctype, "documento": doc.name, "ambiente": ambiente},
		["name", "situacao", "chave_acesso", "mensagem"],
		order_by="creation asc, name asc",
	)


def _cancelamento_pendente(transmissao: str) -> dict | None:
	"""O pedido que ficou sem resposta, com o motivo em código, para a tela o repetir como estava."""
	evento = frappe.db.get_value(
		"Evento Nfse",
		{"transmissao": transmissao, "situacao": SITUACAO_PENDENTE},
		["motivo", "justificativa"],
		as_dict=True,
	)

	if not evento:
		return None

	codigos = {rotulo: codigo for codigo, rotulo in MOTIVOS_DE_CANCELAMENTO.items()}

	return {"motivo": codigos.get(evento.motivo, ""), "justificativa": evento.justificativa}
