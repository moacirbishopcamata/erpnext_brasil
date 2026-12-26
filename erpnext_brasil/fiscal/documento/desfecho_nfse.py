# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que fica registrado de cada envio de DPS, e como se resolve um envio que ficou sem resposta.

| Situação | O que afirma | Emitir de novo? |
|---|---|---|
| Pendente | não se sabe se a nota existe | só depois de `retomar_dps` |
| Autorizada | a NFS-e existe, e o XML dela está guardado | não |
| Cancelada | a NFS-e existiu, e há um evento registrado que a cancela | não: corrija a fatura |
| Rejeitada | a Sefin avaliou a DPS e a recusou | sim, corrigida |
| Não Processada | a DPS não foi avaliada: não saiu daqui, ou a Sefin a barrou | sim |

A nota encontrada pode não ser a nossa
--------------------------------------
O identificador da DPS só tem município, inscrição, série e número (`TSIdDPS`). Se outro sistema usou a mesma série, a
Sefin responde `E0014` e a consulta devolve a nota de **outra** venda. Por isso o conteúdo é comparado antes de adotá-la.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass

from erpnext_brasil.fiscal.documento.dps import NAMESPACE_NFSE
from erpnext_brasil.fiscal.documento.identificador_nfse import (
	IdentificadorInvalido,
	ler_identificador_dps,
)
from erpnext_brasil.fiscal.documento.porta_nfse import (
	DesfechoIncerto,
	ErroSefin,
	NadaEnviado,
	NfseAutorizada,
	RespostaDps,
	SefinRecusou,
	TransporteIndisponivel,
	TransporteNfse,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.xml_seguro import ler_xml
from erpnext_brasil.fiscal.leiaute_nfse import LeiauteNfse

__all__ = [
	"SITUACAO_AUTORIZADA",
	"SITUACAO_CANCELADA",
	"SITUACAO_NAO_PROCESSADA",
	"SITUACAO_PENDENTE",
	"SITUACAO_REJEITADA",
	"Desfecho",
	"RegistroNfseInvalido",
	"enviar_dps",
	"retomar_dps",
	"validar_registro_nfse",
]

SITUACAO_PENDENTE = "Pendente"
SITUACAO_AUTORIZADA = "Autorizada"
SITUACAO_CANCELADA = "Cancelada"
SITUACAO_REJEITADA = "Rejeitada"
SITUACAO_NAO_PROCESSADA = "Não Processada"

_SITUACOES = (
	SITUACAO_PENDENTE,
	SITUACAO_AUTORIZADA,
	SITUACAO_REJEITADA,
	SITUACAO_NAO_PROCESSADA,
	SITUACAO_CANCELADA,
)


_CHAVE = re.compile(r"[0-9A-Z]{50}")
"""Só a forma: recusar aqui a chave que a Sefin gerou deixaria sem registro uma nota que existe."""


@dataclass(frozen=True)
class Desfecho:
	"""O que se pode afirmar de uma DPS. `nota` existe se, e só se, a situação é Autorizada."""

	situacao: str
	mensagem: str
	codigo: str = ""
	nota: NfseAutorizada | None = None


def _juntar(mensagens: tuple[ErroSefin, ...]) -> str:
	return "; ".join(map(str, mensagens))


def _autorizada(nota: NfseAutorizada, alertas: tuple[ErroSefin, ...] = ()) -> Desfecho:
	aviso = f" Alertas: {_juntar(alertas)}" if alertas else ""

	return Desfecho(SITUACAO_AUTORIZADA, f"NFS-e gerada.{aviso}", nota=nota)


def _conteudo(inf_dps) -> list[tuple]:
	"""As folhas em ordem. Prefixo de namespace e espaço entre elementos não contam: não mudam a declaração."""
	return [
		(no.tag, (no.text or "").strip()) for no in inf_dps.iter() if isinstance(no.tag, str) and len(no) == 0
	]


def _e_desta_dps(nota: NfseAutorizada, assinada: dict) -> bool:
	caminho = f"{{{NAMESPACE_NFSE}}}infDPS"
	enviada = ler_xml(para_xml(assinada).encode()).find(caminho)
	devolvida = ler_xml(nota.xml.encode()).find(f".//{caminho}")

	return enviada.get("Id") == devolvida.get("Id") and _conteudo(enviada) == _conteudo(devolvida)


def _id(assinada: dict) -> str:
	return assinada["DPS"]["infDPS"]["@Id"]


def _procurar(transporte: TransporteNfse, assinada: dict) -> Desfecho | None:
	"""O desfecho segundo a consulta, ou `None` se a Sefin afirma que não há NFS-e desta DPS."""
	chave = transporte.consultar_dps(_id(assinada))

	if chave is None:
		return None

	nota = transporte.consultar_nfse(chave)

	if nota is None:
		raise DesfechoIncerto(f"A Sefin indica a NFS-e {chave} para esta DPS, mas não a encontra")

	if _e_desta_dps(nota, assinada):
		return _autorizada(nota)

	return Desfecho(
		SITUACAO_REJEITADA,
		f"O número desta DPS já foi usado pela NFS-e {nota.chave}, com outro conteúdo. Confira a série e a numeração",
	)


def _decidir(transporte: TransporteNfse, assinada: dict, resposta: RespostaDps) -> Desfecho:
	if resposta.autorizada:
		return _autorizada(resposta.nota, resposta.alertas)

	if resposta.dps_ja_usada:
		try:
			achada = _procurar(transporte, assinada)
		except TransporteIndisponivel as falha:
			# Qualquer falha aqui é da consulta, e não do envio: a nota existe, só não se sabe de quem é.
			raise DesfechoIncerto(
				f"A Sefin diz que a DPS já tem NFS-e, e a consulta falhou: {falha}"
			) from falha

		if achada is None:
			raise DesfechoIncerto("A Sefin diz que a DPS já tem NFS-e, mas a consulta não a encontra")

		return achada

	return Desfecho(SITUACAO_REJEITADA, _juntar(resposta.erros), resposta.erros[0].codigo)


def enviar_dps(transporte: TransporteNfse, assinada: dict) -> Desfecho:
	"""O **primeiro** envio desta DPS. Para a que ficou sem resposta, use `retomar_dps`."""
	try:
		return _decidir(transporte, assinada, transporte.enviar_dps(assinada))
	except (NadaEnviado, SefinRecusou) as falha:
		return Desfecho(SITUACAO_NAO_PROCESSADA, str(falha))
	except TransporteIndisponivel as falha:
		return Desfecho(SITUACAO_PENDENTE, str(falha))


def retomar_dps(transporte: TransporteNfse, assinada: dict) -> Desfecho:
	"""Resolve um envio sem resposta: consulta e, se a Sefin afirma que não há nota, reenvia a **mesma** DPS.

	Nenhuma falha daqui vira Não Processada: ela fala desta tentativa, e o envio anterior pode ter chegado.
	"""
	try:
		return _procurar(transporte, assinada) or _decidir(
			transporte, assinada, transporte.enviar_dps(assinada)
		)
	except TransporteIndisponivel as falha:
		return Desfecho(SITUACAO_PENDENTE, str(falha))


class RegistroNfseInvalido(ValueError):
	"""Estado que faria o registro afirmar o que não pode provar."""


def _exigir(condicao: object, mensagem: str) -> None:
	if not condicao:
		raise RegistroNfseInvalido(mensagem)


def validar_registro_nfse(dados: dict, situacao_anterior: str = "") -> None:
	"""As invariantes de `Transmissao Nfse`. `situacao_anterior` é a gravada no banco, vazia num registro novo."""
	situacao = dados.get("situacao") or ""

	_exigir(situacao in _SITUACOES, f"situação deve ser uma de {list(_SITUACOES)}, recebido {situacao!r}")
	anteriores = (
		(SITUACAO_AUTORIZADA, SITUACAO_CANCELADA)
		if situacao == SITUACAO_CANCELADA
		else ("", SITUACAO_PENDENTE, situacao)
	)
	_exigir(
		situacao_anterior in anteriores,
		f"o desfecho {situacao_anterior!r} já foi registrado e não vira {situacao!r}",
	)
	_exigir(dados.get("xml_enviado"), "o registro exige a DPS assinada")
	_exigir(dados.get("mensagem"), "o registro exige a mensagem do desfecho")

	try:
		ler_identificador_dps(dados.get("id_dps") or "", leiaute=LeiauteNfse.V1_02)
	except IdentificadorInvalido as erro:
		raise RegistroNfseInvalido(str(erro)) from erro

	if situacao in (SITUACAO_AUTORIZADA, SITUACAO_CANCELADA):
		_exigir(
			_CHAVE.fullmatch(dados.get("chave_acesso") or ""), "nota autorizada exige a chave de 50 posições"
		)
		_exigir(dados.get("xml_nfse"), "nota autorizada exige o XML da NFS-e, que é a prova dela")
		_exigir(dados.get("autorizada_em"), "nota autorizada exige a data da autorização")
	else:
		_exigir(
			not (dados.get("chave_acesso") or dados.get("xml_nfse") or dados.get("autorizada_em")),
			f"registro {situacao!r} não pode ter chave, XML nem data de NFS-e",
		)

	cancelamento = [dados.get("id_evento_cancelamento"), dados.get("cancelada_em")]

	if situacao == SITUACAO_CANCELADA:
		_exigir(all(cancelamento), "nota cancelada exige o identificador e a data do evento, que são a prova")
	else:
		_exigir(not any(cancelamento), f"registro {situacao!r} não pode ter evento de cancelamento")

	if situacao == SITUACAO_PENDENTE:
		_exigir(dados.get("dps_assinada"), "registro pendente exige a DPS guardada, para reenviar a mesma")
