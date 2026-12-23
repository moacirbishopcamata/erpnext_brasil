# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a emissão e os eventos de NF-e, NFC-e, CT-e e MDF-e têm em comum: um desfecho, um registro.

Cada documento tinha a sua cópia deste trecho, e a correção da falta de resposta entrou só na da NF-e: um CT-e que a
SEFAZ autorizasse sem conseguir responder sumia do sistema, com o número e a chave. Nos eventos foi o contrário: o
cancelamento recusado ficava registrado no CT-e e no MDF-e, e se perdia na NF-e. Por isso há um caminho só.

A ordem é a garantia: o `Transmissao Fiscal` é gravado em **todo** desfecho, e o `commit` vem antes do `throw`, que
desfaria a transação e levaria o registro junto.
"""

from collections.abc import Callable

import frappe
from frappe import _

from erpnext_brasil.fiscal.contingencia_nfce import Resultado, classificar_codigo
from erpnext_brasil.fiscal.documento.porta import RespostaTransmissao, SefazSemResposta
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_AUTORIZADO,
	SITUACAO_DENEGADO,
	SITUACAO_PENDENTE,
	SITUACAO_REJEITADO,
	TIPO_AUTORIZACAO,
)
from erpnext_brasil.integracao.configuracao_fiscal import no_fuso_do_site

__all__ = [
	"AMBIENTE_POR_CHAVE",
	"concluir_evento",
	"ficou_sem_resposta",
	"recusar_ja_autorizado",
	"recusar_nao_autorizado",
	"registrar_autorizacao",
	"registrar_evento",
	"resposta_da_sefaz",
	"situacao_da_resposta",
]

AMBIENTE_POR_CHAVE = {"producao": "Produção", "homologacao": "Homologação"}
"""Chave interna (`certificado_a1`) → rótulo do DocType `Transmissao Fiscal`."""


def recusar_ja_autorizado(doc, modelo: str, documento_fiscal: str) -> None:
	"""Autorizar de novo o mesmo número volta como duplicidade e esconderia que o documento já foi emitido.

	A chave do próprio documento vem primeiro: ela foi lida com trava, e a consulta aos registros pode enxergar o banco
	como estava antes de a outra requisição terminar.
	"""
	chave = doc.get("br_chave_acesso") or ""
	existente = chave if chave[20:22] == modelo else None

	if not existente:
		existente = frappe.db.get_value(
			"Transmissao Fiscal",
			{
				"documento_tipo": doc.doctype,
				"documento": doc.name,
				"tipo": TIPO_AUTORIZACAO,
				"situacao": SITUACAO_AUTORIZADO,
			},
			"name",
		)

	if existente:
		frappe.throw(
			_("{0} {1} já tem {2} autorizado ({3}). Para desfazer, cancele o {2}.").format(
				doc.doctype, doc.name, documento_fiscal, existente
			)
		)


def resposta_da_sefaz(transmitir: Callable[[], RespostaTransmissao]) -> RespostaTransmissao:
	"""A resposta, ou uma sem código quando a SEFAZ não respondeu: o documento pode ter sido autorizado."""
	try:
		return transmitir()
	except SefazSemResposta as falha:
		return RespostaTransmissao(codigo="", mensagem=str(falha))


def ficou_sem_resposta(resposta) -> bool:
	return classificar_codigo(resposta.codigo) is Resultado.SEM_RESPOSTA


def situacao_da_resposta(resposta) -> str:
	"""Traduz a resposta da SEFAZ para o domínio de `Transmissao Fiscal`.

	Denegação **não** é rejeição: a SEFAZ recebeu e recusou por irregularidade do
	destinatário, e o documento passa a existir com número consumido. Tratar as duas como
	a mesma coisa esconderia essa diferença de quem precisa reemitir.
	"""
	if resposta.autorizada:
		return SITUACAO_AUTORIZADO

	if resposta.denegado:
		return SITUACAO_DENEGADO

	# Sem resposta não é recusa: a nota pode ter sido autorizada, e só a consulta dirá.
	return SITUACAO_PENDENTE if ficou_sem_resposta(resposta) else SITUACAO_REJEITADO


def registrar_autorizacao(
	doc,
	arvore: dict,
	resposta,
	ambiente: str,
	chave: str,
	deslocamento_ms: float | None = None,
	company: str | None = None,
) -> str:
	"""Grava o `Transmissao Fiscal` em qualquer desfecho. Devolve o nome do registro.

	`company` só é passada pelo MDF-e: o `Shipment` não tem o campo.
	"""
	autorizacao = resposta.autorizacao

	registro = frappe.get_doc(
		{
			"doctype": "Transmissao Fiscal",
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"chave_acesso": chave,
			"tipo": TIPO_AUTORIZACAO,
			"ambiente": AMBIENTE_POR_CHAVE[ambiente],
			"company": company or doc.company,
			"situacao": situacao_da_resposta(resposta),
			"codigo_status": resposta.codigo,
			"mensagem": resposta.mensagem,
			"protocolo": autorizacao.protocolo if autorizacao else "",
			"recebido_em": no_fuso_do_site(autorizacao.recebido_em) if autorizacao else None,
			"xml_enviado": para_xml(arvore),
			"xml_retorno": frappe.as_json(resposta.bruto),
			"deslocamento_relogio_ms": deslocamento_ms,
			"instante_corrigido": 0 if deslocamento_ms is None else 1,
		}
	)
	registro.insert(ignore_permissions=True)

	return registro.name


def recusar_nao_autorizado(resposta, registro: str, documento_fiscal: str) -> None:
	"""Vira erro para quem clicou o que a SEFAZ não aceitou, com o registro já confirmado no banco."""
	if resposta.autorizada:
		return

	# `commit` explícito: `throw` desfaz a transação do request/worker e levaria o registro
	# junto, deixando a rejeição sem rastro. Mesmo motivo de `consumo_indevido.registrar_resposta`.
	frappe.db.commit()
	mensagem = _("{3}: a SEFAZ recusou ({0}): {1}. Detalhes no registro {2}.")

	if ficou_sem_resposta(resposta):
		mensagem = _(
			"{3}: ficou sem resposta da SEFAZ {0}: {1}. Pode ter sido aceito: antes de repetir, consulte no portal a "
			"chave guardada no registro {2}."
		)

	frappe.throw(mensagem.format(resposta.codigo, resposta.mensagem, registro, documento_fiscal))


def registrar_evento(
	doc, tipo: str, resposta, ambiente: str, chave: str, situacao: str, company: str | None = None
) -> str:
	"""Grava o `Transmissao Fiscal` do evento em qualquer desfecho. Devolve o nome do registro.

	`xml_enviado` fica vazio de propósito: o evento é montado e assinado dentro do transporte, que não o devolve.
	"""
	autorizacao = resposta.autorizacao

	registro = frappe.get_doc(
		{
			"doctype": "Transmissao Fiscal",
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"chave_acesso": chave,
			"tipo": tipo,
			"ambiente": AMBIENTE_POR_CHAVE[ambiente],
			"company": company or doc.company,
			"situacao": situacao,
			"codigo_status": resposta.codigo,
			"mensagem": resposta.mensagem,
			"protocolo": autorizacao.protocolo if autorizacao else "",
			"xml_retorno": frappe.as_json(resposta.bruto),
		}
	)
	registro.insert(ignore_permissions=True)

	return registro.name


def concluir_evento(
	doc,
	tipo: str,
	resposta,
	ambiente: str,
	chave: str,
	situacao_aceita: str,
	evento: str,
	company: str | None = None,
) -> dict:
	"""Registra o desfecho do evento e devolve o que a tela mostra; o que não foi aceito vira erro.

	`autorizada` aqui significa **evento homologado**: quem traduziu o retorno já aplicou os `cStat` de sucesso de cada
	evento, e repetir a tabela de códigos aqui a faria divergir ao primeiro ajuste.
	"""
	situacao = situacao_aceita if resposta.autorizada else situacao_da_resposta(resposta)
	registro = registrar_evento(doc, tipo, resposta, ambiente, chave, situacao, company)
	recusar_nao_autorizado(resposta, registro, evento)

	return {
		"situacao": situacao_aceita,
		"chave_acesso": chave,
		"protocolo": resposta.autorizacao.protocolo,
		"registro": registro,
	}
