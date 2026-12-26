# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O documento que corrige outro (o "Corrigir" do Frappe) e a nota fiscal que a operação já tem.

Três garantias:

- a corrigida não herda o número nem a chave da original. A tela copia até os campos `no_copy`
  (`frappe/public/js/frappe/model/create_new.js`, `copy_doc` com `from_amend`);
- a corrigida só emite quando nenhuma nota da original puder valer. Cancelar o documento no ERPNext não cancela a nota, e
  as duas juntas tributariam a mesma operação duas vezes;
- NF-e ou NFC-e e NFS-e não saem do mesmo documento, nem quando a primeira ainda está sem resposta e não gravou a chave.

O número da original não é reaproveitado, nem quando a SEFAZ recusou a nota: ele pode já ter sido inutilizado. Isso é uma
escolha deste app, e o número que sobra aparece no relatório `Lacunas de Numeracao`.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.contingencia_nfce import (
	SituacaoDaPendencia,
	SituacaoDaPrimeiraNota,
	contingencia_ocupa_a_venda,
)
from erpnext_brasil.fiscal.documento.desfecho_nfse import SITUACAO_AUTORIZADA as NFSE_AUTORIZADA
from erpnext_brasil.fiscal.documento.desfecho_nfse import SITUACAO_PENDENTE as NFSE_PENDENTE
from erpnext_brasil.fiscal.documento.situacao_fiscal import (
	FAMILIA_NFE,
	da_familia,
	sem_as_substituidas,
	situacao_do_documento,
)
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_AUTORIZADO,
	TIPO_AUTORIZACAO,
	TIPO_ENCERRAMENTO,
)
from erpnext_brasil.integracao.registro_de_transmissao import AMBIENTE_POR_CHAVE
from erpnext_brasil.integracao.situacao_fiscal import registros_do_documento

__all__ = ["impedimento_da_nfse", "limpar_nota_da_original", "recusar_segunda_nota"]

SO_DESTE_APP = ("br_numero_nfce", "br_numero_cte", "br_numero_mdfe", "br_numero_dps", "br_chave_nfse")
"""Só a emissão os preenche: na corrigida, são sempre da nota antiga."""

DA_CHAVE = ("br_chave_acesso", "br_protocolo_autorizacao", "br_numero_nfe")
"""Também descrevem a nota de um terceiro, digitada ou importada: essa continua valendo na corrigida."""


def limpar_nota_da_original(doc, method=None) -> None:
	"""`before_insert` dos documentos que emitem nota."""
	if not doc.get("amended_from"):
		return

	campos = SO_DESTE_APP if _tem_nota_de_fora(doc) else (*SO_DESTE_APP, *DA_CHAVE)

	for campo in campos:
		if doc.get(campo):
			doc.set(campo, "")


def recusar_segunda_nota(doc, familia: str, ambiente: str) -> None:
	"""Chamada depois de resolver a tentativa pendente de `doc` e antes de alocar número."""
	if doc.docstatus == 2:
		frappe.throw(_("{0} está cancelado: não emite nota nova.").format(doc.name))

	impedimento = _nfse_impede(doc, doc.name, ambiente) if familia == FAMILIA_NFE else ""
	impedimento = impedimento or _impedimento_da_original(doc, familia, ambiente)

	if impedimento:
		frappe.throw(impedimento)


def impedimento_da_nfse(doc, ambiente: str) -> str:
	"""Por que a fatura ainda não pode emitir NFS-e, com o que fazer; vazio quando pode."""
	return _nota_impede(doc, doc.name, FAMILIA_NFE, ambiente) or _impedimento_da_original(
		doc, FAMILIA_NFE, ambiente
	)


def _impedimento_da_original(doc, familia: str, ambiente: str) -> str:
	for original in _originais(doc):
		impedimento = _nfse_impede(doc, original, ambiente) if familia == FAMILIA_NFE else ""
		impedimento = impedimento or _nota_impede(doc, original, familia, ambiente)

		if impedimento:
			return impedimento

	return ""


def _originais(doc) -> list[str]:
	"""Do mais recente ao mais antigo: a corrigida pode ser, ela mesma, corrigida."""
	originais = []
	anterior = doc.get("amended_from")

	while anterior:
		originais.append(anterior)
		anterior = frappe.db.get_value(doc.doctype, anterior, "amended_from")

	return originais


def _tem_nota_de_fora(doc) -> bool:
	if doc.doctype == "Purchase Invoice" and not doc.get("is_return"):
		return True

	chave = doc.get("br_chave_acesso")

	if not chave:
		return False

	originais = ["in", _originais(doc)]
	transmitida = {"documento_tipo": doc.doctype, "documento": originais, "tipo": TIPO_AUTORIZACAO}
	em_contingencia = {"tipo_documento": doc.doctype, "documento": originais}

	return not (
		frappe.db.exists("Transmissao Fiscal", {**transmitida, "chave_acesso": chave})
		or frappe.db.exists("Pendencia Nfce", {**em_contingencia, "chave_acesso": chave})
	)


def _nfse_impede(doc, nome: str, ambiente: str) -> str:
	"""`nome` é o próprio `doc` ou um dos que ele corrige."""
	situacoes = frappe.get_all(
		"Transmissao Nfse",
		{
			"documento_tipo": doc.doctype,
			"documento": nome,
			"ambiente": AMBIENTE_POR_CHAVE[ambiente],
			"situacao": ["in", [NFSE_AUTORIZADA, NFSE_PENDENTE]],
		},
		pluck="situacao",
	)

	if not situacoes:
		return ""

	return _sem_resposta(doc, nome) if NFSE_PENDENTE in situacoes else _nao_cancelada(doc, nome)


def _nota_impede(doc, nome: str, familia: str, ambiente: str) -> str:
	"""`nome` é o próprio `doc` ou um dos que ele corrige."""
	pendencias = frappe.get_all(
		"Pendencia Nfce",
		{"tipo_documento": doc.doctype, "documento": nome, "ambiente": ambiente},
		["name", "situacao", "primeira_nota", "chave_primeira"],
	)

	for pendencia in pendencias:
		if contingencia_ocupa_a_venda(
			SituacaoDaPendencia(pendencia.situacao), SituacaoDaPrimeiraNota(pendencia.primeira_nota)
		):
			return _em_contingencia(doc, nome, pendencia.name)

	registros = da_familia(registros_do_documento(doc.doctype, nome, AMBIENTE_POR_CHAVE[ambiente]), familia)
	situacao = situacao_do_documento(sem_as_substituidas(registros, [p.chave_primeira for p in pendencias]))

	if situacao.sem_desfecho:
		return _sem_resposta(doc, nome)

	# O manifesto encerrado cumpriu a viagem dele, e a SEFAZ não aceita mais cancelá-lo.
	if not situacao.vale or _encerrado(doc.doctype, nome):
		return ""

	return _nao_cancelada(doc, nome)


def _encerrado(doctype: str, nome: str) -> bool:
	encerramento = {"tipo": TIPO_ENCERRAMENTO, "situacao": SITUACAO_AUTORIZADO}

	return bool(
		frappe.db.exists("Transmissao Fiscal", {"documento_tipo": doctype, "documento": nome, **encerramento})
	)


def _em_contingencia(doc, nome: str, pendencia: str) -> str:
	if nome == doc.name:
		return _("{0} tem NFC-e em contingência por resolver. Resolva antes a Pendencia Nfce {1}.").format(
			nome, pendencia
		)

	return _(
		"{0} corrige {1}, que tem NFC-e em contingência por resolver. Resolva antes a Pendencia Nfce {2}."
	).format(doc.name, nome, pendencia)


def _nao_cancelada(doc, nome: str) -> str:
	if nome == doc.name:
		return _("{0} já tem uma nota fiscal autorizada, de outro tipo.").format(nome)

	return _("{0} corrige {1}, cuja nota fiscal não foi cancelada. Cancele antes a nota, em {1}.").format(
		doc.name, nome
	)


def _sem_resposta(doc, nome: str) -> str:
	if nome == doc.name:
		return _(
			"{0} tem uma nota de outro tipo sem resposta, que pode ter sido autorizada. Retome antes a emissão dela."
		).format(nome)

	return _(
		"{0} corrige {1}, cuja nota ficou sem resposta e pode ter sido autorizada. Retome antes a emissão, em {1}."
	).format(doc.name, nome)
