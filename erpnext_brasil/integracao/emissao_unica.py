# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Um documento fiscal autorizado uma vez só, mesmo que a emissão se repita: NF-e, NFC-e, CT-e e MDF-e.

O que impede a duplicata é a própria SEFAZ, desde que receba **a mesma nota**: a chave leva a data e um código sorteado,
então montar de novo produz outra chave. Por isso a nota assinada fica guardada na tentativa, e o que se repete é ela.

Ao emitir, se há tentativa sem desfecho (`retomar`):

- consta autorizada na SEFAZ → adota a chave e o protocolo, e nada é enviado;
- não consta → reenvia a mesma nota; se a SEFAZ a recusar, a emissão segue com uma nota nova, já com os dados de hoje;
- a consulta não esclarece → continua pendente, e nada é enviado.

A tentativa anterior a esta versão não guardou a nota. Se ela não consta, é encerrada, e a emissão segue: o número é o
mesmo, e a SEFAZ recusaria o segundo uso dele (539).
"""

from collections.abc import Callable
from dataclasses import dataclass

import frappe
from frappe import _

from erpnext_brasil.fiscal.contingencia_nfce import CANCELADA, Resultado, classificar_codigo
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.porta import RespostaTransmissao, SefazSemResposta
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_json, para_xml
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_CANCELADO,
	SITUACAO_REJEITADO,
	TIPO_AUTORIZACAO,
	TIPO_CANCELAMENTO,
)
from erpnext_brasil.fiscal.retomada import DUPLICIDADE, desfecho_da_consulta
from erpnext_brasil.integracao.registro_de_transmissao import (
	AMBIENTE_POR_CHAVE,
	registrar_evento,
	resposta_da_sefaz,
)
from erpnext_brasil.integracao.tentativa_fiscal import (
	abrir_tentativa,
	concluir_tentativa,
	tentativas_em_aberto,
	transmitir_tentativa,
)

__all__ = ["Emissao", "Transmitida", "retomar", "transmitir_uma_vez"]


@dataclass(frozen=True)
class Emissao:
	"""O que uma emissão tem de seu: o documento, o modelo e como falar com a SEFAZ."""

	doc: object
	modelo: str
	sigla: str
	ambiente: str
	company: str
	enviar: Callable
	"""Recebe `(transporte, nota assinada)`: cada modelo tem o seu serviço."""


@dataclass(frozen=True)
class Transmitida:
	"""O desfecho de uma nota: a chave, o que a SEFAZ respondeu e o registro que guarda isso."""

	chave: str
	resposta: RespostaTransmissao
	registro: str


def transmitir_uma_vez(
	emissao: Emissao, transporte, assinada: dict, chave: str, deslocamento_ms: float | None = None
) -> Transmitida:
	"""Grava a tentativa com a nota, envia e grava o desfecho. A recusa **não** vira erro aqui: isso é de quem chama."""
	registro = abrir_tentativa(
		emissao.doc,
		TIPO_AUTORIZACAO,
		emissao.ambiente,
		chave,
		emissao.company,
		xml_enviado=para_xml(assinada),
		arvore_enviada=para_json(assinada),
		deslocamento_relogio_ms=deslocamento_ms,
		instante_corrigido=0 if deslocamento_ms is None else 1,
	)
	resposta = transmitir_tentativa(registro, lambda: emissao.enviar(transporte, assinada))

	if resposta.codigo == DUPLICIDADE:
		resposta = _depois_da_duplicidade(transporte, chave)

	concluir_tentativa(registro, resposta)

	return Transmitida(chave, resposta, registro.name)


def retomar(emissao: Emissao, abrir_transporte: Callable) -> Transmitida | None:
	"""O desfecho da tentativa anterior, ou `None` se o documento pode ser emitido.

	`abrir_transporte` recebe a chave: a UF e o CNPJ são os da nota já enviada, e não os do cadastro de hoje.
	"""
	for registro in _em_aberto(emissao):
		transporte = abrir_transporte(registro.chave_acesso)
		resposta = _consultar(transporte, registro.chave_acesso)

		if resposta is None and registro.arvore_enviada:
			resposta = _reenviar(emissao, transporte, registro)

		if resposta is None:
			nao_consta = _("Não consta na SEFAZ, segundo a consulta da chave.")
			concluir_tentativa(registro, RespostaTransmissao("217", nao_consta), SITUACAO_REJEITADO)
			continue

		concluir_tentativa(registro, resposta)

		if resposta.codigo in CANCELADA:
			_recusar_cancelada(emissao, registro, resposta)

		if classificar_codigo(resposta.codigo) is not Resultado.REJEITADA or resposta.denegado:
			return Transmitida(registro.chave_acesso, resposta, registro.name)

	return None


def _em_aberto(emissao: Emissao) -> list:
	"""As tentativas a retomar. A que deu lugar à contingência não entra: quem a resolve é a `Pendencia Nfce`."""
	doc = emissao.doc
	substituidas = frappe.get_all(
		"Pendencia Nfce", {"tipo_documento": doc.doctype, "documento": doc.name}, pluck="chave_primeira"
	)
	da_nota, nota = [], ("55", "65")

	for registro in tentativas_em_aberto(
		doc, TIPO_AUTORIZACAO, ambiente=AMBIENTE_POR_CHAVE[emissao.ambiente], chave_acesso=["is", "set"]
	):
		modelo = ler_chave(registro.chave_acesso).modelo

		if registro.chave_acesso in substituidas:
			continue

		if modelo == emissao.modelo:
			da_nota.append(registro)
		elif modelo in nota and emissao.modelo in nota:
			frappe.throw(
				_(
					"{0} tem uma nota de modelo {1} sem resposta da SEFAZ ({2}). Emita por ela de novo antes de trocar "
					"de modelo: as duas juntas tributariam a venda duas vezes."
				).format(doc.name, modelo, registro.name)
			)

	return da_nota


def _consultar(transporte, chave: str) -> RespostaTransmissao | None:
	"""O que a SEFAZ sabe da chave, ou `None` se ela não consta."""
	try:
		return desfecho_da_consulta(transporte.consultar(chave), chave)
	except SefazSemResposta as falha:
		return RespostaTransmissao(codigo="", mensagem=str(falha))


def _reenviar(emissao: Emissao, transporte, registro) -> RespostaTransmissao:
	"""Envia de novo a nota guardada. Sem apagar a tentativa se este envio nem sair: o anterior pode ter chegado."""
	nota = de_json(registro.arvore_enviada)
	resposta = resposta_da_sefaz(lambda: emissao.enviar(transporte, nota))

	if resposta.codigo == DUPLICIDADE:
		return _depois_da_duplicidade(transporte, registro.chave_acesso)

	return resposta


def _depois_da_duplicidade(transporte, chave: str) -> RespostaTransmissao:
	"""A SEFAZ disse que já tem esta nota (204). Se a consulta a negar, as duas respostas se contradizem: não se decide."""
	contradicao = _("A SEFAZ acusou duplicidade, mas a consulta não encontrou a chave.")

	return _consultar(transporte, chave) or RespostaTransmissao(codigo="", mensagem=contradicao)


def _recusar_cancelada(emissao: Emissao, registro, resposta) -> None:
	"""A nota foi autorizada e depois cancelada por fora: os dois fatos ficam registrados, e nada é emitido."""
	cancelamento = RespostaTransmissao(resposta.codigo, resposta.mensagem)
	registrar_evento(
		emissao.doc,
		TIPO_CANCELAMENTO,
		cancelamento,
		emissao.ambiente,
		registro.chave_acesso,
		SITUACAO_CANCELADO,
		emissao.company,
	)
	frappe.db.commit()
	frappe.throw(
		_("{0}: a nota {1} foi autorizada e já está cancelada na SEFAZ. Detalhes no registro {2}.").format(
			emissao.sigla, registro.chave_acesso, registro.name
		)
	)
