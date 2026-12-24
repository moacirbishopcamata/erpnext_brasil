# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Um evento (cancelamento, carta de correção, encerramento) registrado uma vez só, mesmo que a operação se repita.

O caminho de todos, em ordem:

1. Se uma tentativa anterior ficou sem resposta, **consulta a chave** antes de enviar. O evento que consta lá é adotado,
   com o protocolo que a SEFAZ devolver; o que não consta é dado por não registrado.
2. Grava a tentativa e só então envia (`tentativa_fiscal`).
3. "Evento duplicado" não é recusa: o evento existe. O cancelamento e o encerramento são adotados pela consulta; a carta,
   cujo texto pode ser outro, sai de novo com a sequência seguinte.

Quem chama já travou o documento (`for_update`) e conferiu a permissão.

Os códigos 573 (duplicidade de evento), 218 (documento já cancelado) e 609 (MDF-e já encerrado) vêm das tabelas de
rejeição reproduzidas por bibliotecas de terceiros: fonte secundária. Um código errado aqui custa uma consulta, e não um
registro falso, porque é a consulta que decide.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

import frappe
from frappe import _

from erpnext_brasil.fiscal.contingencia_nfce import AUTORIZADA, CANCELADA
from erpnext_brasil.fiscal.documento.porta import (
	Autorizacao,
	EventoNaSefaz,
	RespostaTransmissao,
	ResultadoConsulta,
	SefazSemResposta,
)
from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_CANCELADO, SITUACAO_REJEITADO
from erpnext_brasil.integracao.configuracao_fiscal import agora_da_emissao
from erpnext_brasil.integracao.registro_de_transmissao import recusar_nao_autorizado, situacao_da_resposta
from erpnext_brasil.integracao.tentativa_fiscal import (
	DOCTYPE,
	abrir_tentativa,
	concluir_tentativa,
	guardar_enviado,
	tentativas_em_aberto,
	transmitir_tentativa,
)

__all__ = ["JA_REGISTRADO", "EventoFiscal", "registrar_uma_vez"]

JA_REGISTRADO = frozenset({"573", "218", "609"})
MDFE_ENCERRADO = "132"
"""Situação do MDF-e encerrado, na consulta: ele continua autorizado."""
CONSULTA_CONCLUSIVA = AUTORIZADA | CANCELADA | {MDFE_ENCERRADO}
SEQUENCIA_MAXIMA = 20
"""`nSeqEvento` vai de 1 a 20: são 20 cartas por documento."""


@dataclass(frozen=True)
class EventoFiscal:
	"""O que distingue um evento do outro no registro."""

	tipo: str
	codigo: str
	"""O `tpEvento`."""
	aceita: str
	"""A situação do registro quando a SEFAZ aceita."""
	rotulo: str
	repete: bool = False
	"""A carta de correção pode haver mais de uma; o cancelamento e o encerramento, não."""


@dataclass(frozen=True)
class _Alvo:
	"""O documento, a chave e o transporte de uma operação: o que todo passo precisa."""

	doc: object
	evento: EventoFiscal
	chave: str
	ambiente: str
	transporte: object
	company: str | None

	def aceitos(self) -> list:
		return frappe.get_all(
			DOCTYPE,
			{
				"documento_tipo": self.doc.doctype,
				"documento": self.doc.name,
				"chave_acesso": self.chave,
				"tipo": self.evento.tipo,
				"situacao": self.evento.aceita,
			},
			["protocolo", "justificativa"],
			order_by="creation asc, name asc",
			limit_page_length=0,
		)


def registrar_uma_vez(
	doc,
	evento: EventoFiscal,
	chave: str,
	ambiente: str,
	transporte,
	enviar: Callable[[int], RespostaTransmissao],
	texto: str,
	company: str | None = None,
) -> dict:
	"""Envia o evento, se ele ainda não consta. Devolve `{"situacao", "chave_acesso", "protocolo", "registro"}`.

	`enviar` recebe a sequência do evento. `texto` é a justificativa ou a correção, guardada no registro.
	"""
	alvo = _Alvo(doc, evento, chave, ambiente, transporte, company)
	maior = 0
	abertas = tentativas_em_aberto(doc, evento.tipo, chave_acesso=chave)

	if abertas:
		consulta = _consultar(alvo)
		adotada = _conciliar(alvo, abertas, consulta)

		if adotada and not evento.repete:
			return adotada

		maior = _maior_sequencia(evento, consulta)

	aceitos = alvo.aceitos()

	if aceitos and not evento.repete:
		frappe.throw(_("{0}: {1} já tem este evento registrado na SEFAZ.").format(evento.rotulo, doc.name))

	if aceitos and aceitos[-1].justificativa == texto:
		frappe.throw(_("{0}: a última registrada já traz este mesmo texto.").format(evento.rotulo))

	sequencia = max(maior, len(aceitos)) + 1
	registro, resposta = _enviar(alvo, enviar, sequencia, texto)

	if resposta.codigo in JA_REGISTRADO:
		consulta = _consultar(alvo, registro, resposta)

		if not evento.repete:
			return _conciliar(alvo, [registro], consulta) or _concluir(alvo, registro, resposta)

		# A sequência já foi usada, talvez por outro sistema. O texto de agora ainda não saiu.
		concluir_tentativa(registro, resposta, SITUACAO_REJEITADO)
		sequencia = max(_maior_sequencia(evento, consulta), sequencia) + 1
		registro, resposta = _enviar(alvo, enviar, sequencia, texto)

	return _concluir(alvo, registro, resposta)


def _enviar(alvo: _Alvo, enviar, sequencia: int, texto: str):
	if sequencia > SEQUENCIA_MAXIMA:
		frappe.throw(
			_("{0}: {1} já tem {2} cartas de correção — o limite do leiaute.").format(
				alvo.evento.rotulo, alvo.doc.name, SEQUENCIA_MAXIMA
			)
		)

	registro = abrir_tentativa(
		alvo.doc, alvo.evento.tipo, alvo.ambiente, alvo.chave, alvo.company, justificativa=texto
	)

	alvo.transporte.ao_assinar = partial(guardar_enviado, alvo.doc, registro)

	return registro, transmitir_tentativa(registro, lambda: enviar(sequencia))


def _maior_sequencia(evento: EventoFiscal, consulta: ResultadoConsulta) -> int:
	return max((e.sequencia for e in consulta.eventos if e.tipo == evento.codigo), default=0)


def _consultar(alvo: _Alvo, registro=None, resposta=None) -> ResultadoConsulta:
	"""A situação da chave, ou erro: sem saber o que houve com a tentativa anterior, não se envia outra."""
	try:
		consulta = alvo.transporte.consultar(alvo.chave)
	except SefazSemResposta as falha:
		consulta = ResultadoConsulta(codigo="", mensagem=str(falha))

	if consulta.codigo in CONSULTA_CONCLUSIVA:
		return consulta

	if registro:
		# A tentativa desta vez teve resposta: ela fica guardada, e a tentativa segue em aberto.
		concluir_tentativa(registro, RespostaTransmissao("", f"{resposta.codigo}: {resposta.mensagem}"))
		frappe.db.commit()

	frappe.throw(
		_(
			"{0}: há uma tentativa sem desfecho, e a consulta à SEFAZ não o esclareceu ({1} {2}). Nada mais foi "
			"enviado. Tente de novo em alguns minutos."
		).format(alvo.evento.rotulo, consulta.codigo, consulta.mensagem)
	)


def _conciliar(alvo: _Alvo, abertas: list, consulta: ResultadoConsulta) -> dict | None:
	"""Dá a cada tentativa em aberto o desfecho que a consulta mostra. Devolve a última adotada, se houve."""
	conhecidos = {aceito.protocolo for aceito in alvo.aceitos()}
	novos = [e for e in consulta.eventos if e.tipo == alvo.evento.codigo and e.protocolo not in conhecidos]
	adotada = None

	for registro in abertas:
		if novos:
			adotada = _concluir(alvo, registro, _resposta_do_evento(novos.pop(0), alvo.chave))
		elif alvo.evento.aceita == SITUACAO_CANCELADO and consulta.codigo in CANCELADA:
			# Cancelada, sem o evento na resposta: o fato é certo, e o protocolo fica vazio por não ser conhecido.
			resposta = RespostaTransmissao(consulta.codigo, consulta.mensagem)
			concluir_tentativa(registro, resposta, SITUACAO_CANCELADO)
			adotada = _resultado(alvo, registro)
		else:
			mensagem = _("Não consta entre os eventos do documento na consulta à SEFAZ ({0}).")
			resposta = RespostaTransmissao(consulta.codigo, mensagem.format(consulta.mensagem))
			concluir_tentativa(registro, resposta, SITUACAO_REJEITADO)

	return adotada


def _resposta_do_evento(evento: EventoNaSefaz, chave: str) -> RespostaTransmissao:
	return RespostaTransmissao(
		codigo=evento.codigo,
		mensagem=evento.mensagem,
		autorizacao=Autorizacao(
			protocolo=evento.protocolo,
			recebido_em=evento.registrado_em or agora_da_emissao(),
			chave_acesso=chave,
		),
		bruto={"origem": "consulta", "cStat": evento.codigo, "nProt": evento.protocolo},
	)


def _concluir(alvo: _Alvo, registro, resposta) -> dict:
	"""`autorizada` significa **evento homologado**: quem traduziu o retorno já aplicou os códigos de cada evento."""
	situacao = alvo.evento.aceita if resposta.autorizada else situacao_da_resposta(resposta)
	concluir_tentativa(registro, resposta, situacao)
	recusar_nao_autorizado(resposta, registro.name, alvo.evento.rotulo)

	return _resultado(alvo, registro)


def _resultado(alvo: _Alvo, registro) -> dict:
	return {
		"situacao": registro.situacao,
		"chave_acesso": alvo.chave,
		"protocolo": registro.protocolo,
		"registro": registro.name,
	}
