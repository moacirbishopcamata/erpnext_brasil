# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que fica registrado de cada pedido de cancelamento de NFS-e, e quando se pode dizer que a nota está cancelada.

| Situação | O que afirma | A nota |
|---|---|---|
| Pendente | não se sabe se o cancelamento foi registrado | segue Autorizada aqui, até a consulta |
| Registrado | há um evento que cancela a nota, e o XML dele está guardado | Cancelada |
| Rejeitado | a Sefin avaliou o pedido e o recusou | Autorizada |
| Não Processado | o pedido não foi avaliado: não saiu daqui, ou a Sefin o barrou | Autorizada |

A nota só passa a Cancelada com o evento em mãos. A recusa não basta, e a consulta vazia também não prova o contrário:

- `E0840` ("o evento já está vinculado") vale para a nota cancelada **e** para a que só tem pedido de análise fiscal.
- Logo depois do registro, a consulta pode ainda não achar o evento.

Os dois fatos foram medidos por bibliotecas abertas contra a Sefin (`Gomes343/PyNFSeNacional` e
`mendesalexandre/php-nfse-nacional`, lidas em 2026-12-26). Confiança média: falta a homologação.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass, replace

from erpnext_brasil.fiscal.documento.evento_nfse import EVENTO_CANCELAMENTO
from erpnext_brasil.fiscal.documento.porta_nfse import (
	DesfechoIncerto,
	EventoRegistrado,
	NadaEnviado,
	RespostaEvento,
	SefinRecusou,
	TransporteIndisponivel,
	TransporteNfse,
)

__all__ = [
	"EVENTOS_QUE_CANCELAM",
	"SITUACAO_NAO_PROCESSADO",
	"SITUACAO_PENDENTE",
	"SITUACAO_REGISTRADO",
	"SITUACAO_REJEITADO",
	"DesfechoDoEvento",
	"RegistroDeEventoInvalido",
	"enviar_cancelamento",
	"retomar_cancelamento",
	"validar_registro_de_evento",
]

SITUACAO_PENDENTE = "Pendente"
SITUACAO_REGISTRADO = "Registrado"
SITUACAO_REJEITADO = "Rejeitado"
SITUACAO_NAO_PROCESSADO = "Não Processado"

_SITUACOES = (SITUACAO_PENDENTE, SITUACAO_REGISTRADO, SITUACAO_REJEITADO, SITUACAO_NAO_PROCESSADO)

EVENTOS_QUE_CANCELAM = (EVENTO_CANCELAMENTO, "105102", "105104", "305101")
"""Direto, por substituição, deferido em análise fiscal e de ofício (Manual Integrado v1.00.02, item 7.4)."""

_PEDIDO_DE_ANALISE = "101103"
_JA_VINCULADO = "E0840"


@dataclass(frozen=True)
class DesfechoDoEvento:
	"""O que se pode afirmar de um pedido. `evento` existe se, e só se, a situação é Registrado."""

	situacao: str
	mensagem: str
	codigo: str = ""
	evento: EventoRegistrado | None = None


def _procurar(transporte: TransporteNfse, chave: str) -> DesfechoDoEvento | None:
	"""O evento que cancela a nota, de quem quer que seja, ou `None` se a consulta não acha nenhum."""
	for tipo in EVENTOS_QUE_CANCELAM:
		evento = transporte.consultar_evento(chave, tipo)

		if evento:
			return DesfechoDoEvento(
				SITUACAO_REGISTRADO,
				f"A consulta à Sefin encontrou o evento {evento.identificador}, que cancela a nota.",
				evento=evento,
			)

	return None


def _explicar_recusa(transporte: TransporteNfse, chave: str, recusa: DesfechoDoEvento) -> DesfechoDoEvento:
	"""O desfecho de uma recusa `E0840`: cancelada, em análise, ou ainda sem como saber."""
	achado = _procurar(transporte, chave)

	if achado:
		return achado

	if transporte.consultar_evento(chave, _PEDIDO_DE_ANALISE):
		return replace(
			recusa,
			mensagem=f"{recusa.mensagem}. A nota tem um pedido de análise fiscal, e a decisão é do município",
		)

	raise DesfechoIncerto(
		"A Sefin diz que a nota já tem evento de cancelamento, mas a consulta ainda não o encontra. "
		"Aguarde alguns minutos"
	)


def _decidir(
	transporte: TransporteNfse, chave: str, resposta: RespostaEvento, *, reenvio: bool
) -> DesfechoDoEvento:
	if resposta.registrado:
		return DesfechoDoEvento(SITUACAO_REGISTRADO, "Cancelamento registrado.", evento=resposta.evento)

	recusa = DesfechoDoEvento(
		SITUACAO_REJEITADO, "; ".join(map(str, resposta.erros)), resposta.erros[0].codigo
	)
	ja_vinculado = any(erro.codigo == _JA_VINCULADO for erro in resposta.erros)

	try:
		if ja_vinculado:
			return _explicar_recusa(transporte, chave, recusa)

		# A nota pode ter sido cancelada por fora, e a Sefin citar outro motivo primeiro.
		return _procurar(transporte, chave) or recusa
	except TransporteIndisponivel as falha:
		# No reenvio, o pedido anterior pode ter cancelado a nota: sem a consulta, a recusa não diz nada sobre ele.
		if ja_vinculado or reenvio:
			raise DesfechoIncerto(
				f"A Sefin recusou o pedido ({recusa.mensagem}), e não se sabe se a nota já está cancelada: {falha}"
			) from falha

		return replace(
			recusa, mensagem=f"{recusa.mensagem}. Não foi possível conferir os eventos da nota: {falha}"
		)


def enviar_cancelamento(transporte: TransporteNfse, chave: str, pedido: dict) -> DesfechoDoEvento:
	"""O **primeiro** envio deste pedido assinado. Para o que ficou sem resposta, use `retomar_cancelamento`."""
	try:
		return _decidir(transporte, chave, transporte.enviar_evento(chave, pedido), reenvio=False)
	except (NadaEnviado, SefinRecusou) as falha:
		return DesfechoDoEvento(SITUACAO_NAO_PROCESSADO, str(falha))
	except TransporteIndisponivel as falha:
		return DesfechoDoEvento(SITUACAO_PENDENTE, str(falha))


def retomar_cancelamento(transporte: TransporteNfse, chave: str, pedido: dict) -> DesfechoDoEvento:
	"""Resolve um pedido sem resposta: consulta e, se nada é achado, reenvia o **mesmo**.

	Reenviar é seguro: a nota só se cancela uma vez. Nenhuma falha daqui encerra a pendência.
	"""
	try:
		return _procurar(transporte, chave) or _decidir(
			transporte, chave, transporte.enviar_evento(chave, pedido), reenvio=True
		)
	except TransporteIndisponivel as falha:
		return DesfechoDoEvento(SITUACAO_PENDENTE, str(falha))


class RegistroDeEventoInvalido(ValueError):
	"""Estado que faria o registro afirmar o que não pode provar."""


def _exigir(condicao: object, mensagem: str) -> None:
	if not condicao:
		raise RegistroDeEventoInvalido(mensagem)


def validar_registro_de_evento(dados: dict, situacao_anterior: str = "") -> None:
	"""As invariantes de `Evento Nfse`. `situacao_anterior` é a gravada no banco, vazia num registro novo."""
	situacao = dados.get("situacao") or ""
	prova = [dados.get(campo) for campo in ("id_evento", "registrado_em", "xml_evento")]

	_exigir(situacao in _SITUACOES, f"situação deve ser uma de {list(_SITUACOES)}, recebido {situacao!r}")
	_exigir(
		situacao_anterior in ("", SITUACAO_PENDENTE, situacao),
		f"o desfecho {situacao_anterior!r} já foi registrado e não vira {situacao!r}",
	)
	_exigir(re.fullmatch(r"[0-9A-Z]{50}", dados.get("chave_acesso") or ""), "o evento exige a chave da NFS-e")
	_exigir(dados.get("xml_enviado"), "o registro exige o pedido assinado")
	_exigir(dados.get("mensagem"), "o registro exige a mensagem do desfecho")

	if situacao == SITUACAO_REGISTRADO:
		_exigir(all(prova), "evento registrado exige o identificador, a data e o XML, que são a prova dele")
	else:
		_exigir(not any(prova), f"registro {situacao!r} não pode ter identificador, data nem XML do evento")

	if situacao == SITUACAO_PENDENTE:
		_exigir(
			dados.get("pedido_assinado"), "registro pendente exige o pedido guardado, para reenviar o mesmo"
		)
