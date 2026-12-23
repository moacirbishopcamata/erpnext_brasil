# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Autorizar depois a NFC-e emitida em contingência: a ordem das perguntas à SEFAZ, sem rede e sem Frappe.

A armadilha: a nota pode já estar autorizada sem que o app saiba, porque a resposta de uma rodada anterior se perdeu.
Por isso, havendo tentativa anterior, consulta-se a chave **antes** de enviar de novo; e a duplicidade (204) na
transmissão também vira consulta, em vez de rejeição.

Na primeira tentativa não se consulta: a nota nunca saiu daqui, e pergunta inútil é o caminho do consumo indevido (656).
"""

from dataclasses import dataclass
from datetime import datetime

from erpnext_brasil.fiscal.contingencia_nfce import (
	DENEGADA,
	NAO_CONSTA,
	Resultado,
	SituacaoDaPendencia,
	classificar_codigo,
	classificar_resposta,
)
from erpnext_brasil.fiscal.documento.porta import SefazSemResposta

__all__ = ["Desfecho", "autorizar_depois"]

DUPLICIDADE = "204"


@dataclass(frozen=True)
class Desfecho:
	"""O que a tentativa de autorizar a nota off-line decidiu sobre a pendência."""

	situacao: SituacaoDaPendencia
	codigo: str = ""
	mensagem: str = ""
	protocolo: str = ""
	recebido_em: datetime | None = None

	@property
	def interrompe_a_rodada(self) -> bool:
		"""Continua pendente porque a SEFAZ não atende: insistir com as outras notas só gastaria requisições."""
		return self.situacao is SituacaoDaPendencia.PENDENTE


def _desfecho(
	codigo: str, mensagem: str, protocolo: str = "", recebido_em: datetime | None = None
) -> Desfecho:
	if codigo in DENEGADA:
		return Desfecho(SituacaoDaPendencia.DENEGADA, codigo, mensagem, protocolo)

	if classificar_codigo(codigo) is Resultado.AUTORIZADA and not protocolo:
		# Autorizada sem protocolo não se comprova; fica pendente e a próxima rodada consulta de novo.
		return Desfecho(SituacaoDaPendencia.PENDENTE, codigo, mensagem)

	situacao = classificar_resposta(classificar_codigo(codigo))

	return Desfecho(situacao, codigo, mensagem, protocolo, recebido_em)


def _consultar(transporte, chave: str) -> Desfecho | None:
	"""O desfecho segundo a consulta, ou `None` se a nota não consta e deve ser enviada."""
	consulta = transporte.consultar(chave)

	if consulta.codigo == NAO_CONSTA:
		return None

	return _desfecho(consulta.codigo, consulta.mensagem, consulta.protocolo, consulta.recebido_em)


def autorizar_depois(transporte, chave: str, nota: dict, tentativas_anteriores: int) -> Desfecho:
	"""Uma tentativa de autorizar `nota`, que é a mesma árvore assinada na emissão."""
	try:
		if tentativas_anteriores:
			ja_consta = _consultar(transporte, chave)

			if ja_consta:
				return ja_consta

		resposta = transporte.transmitir(nota)

		if resposta.codigo == DUPLICIDADE:
			ja_consta = _consultar(transporte, chave)

			if ja_consta:
				return ja_consta

	except SefazSemResposta as falha:
		return Desfecho(SituacaoDaPendencia.PENDENTE, mensagem=str(falha))

	if not resposta.autorizacao:
		return _desfecho(resposta.codigo, resposta.mensagem)

	return _desfecho(
		resposta.codigo,
		resposta.mensagem,
		resposta.autorizacao.protocolo,
		resposta.autorizacao.recebido_em,
	)
