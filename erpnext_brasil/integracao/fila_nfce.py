# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Autoriza depois as NFC-e emitidas em contingência. Roda pelo agendador, e também pelo botão da pendência.

Cada rodada, por empresa: transmite as pendentes, consulta a primeira nota das já resolvidas e avisa o que precisa de
alguém. A ordem das perguntas à SEFAZ está em `fiscal/autorizacao_posterior.py`.

A rodada de uma empresa **para** quando a SEFAZ segue sem atender ou o CNPJ está bloqueado (656): cada nota a mais
seria outra espera de 30 segundos, ou mais uma hora de bloqueio.

O aviso é um por empresa e por rodada, e não um por nota: uma queda num sábado de loja cheia geraria centenas.
"""

from collections import Counter, defaultdict
from datetime import datetime
from time import monotonic

import frappe
from frappe import _
from rq.timeouts import JobTimeoutException

from erpnext_brasil.fiscal.autorizacao_posterior import Desfecho, autorizar_depois
from erpnext_brasil.fiscal.contingencia_nfce import (
	PRAZO_TRANSMISSAO,
	SituacaoDaPendencia,
	SituacaoDaPrimeiraNota,
	deve_tentar_autorizar,
	exige_tratamento_humano,
	venceu_o_prazo,
)
from erpnext_brasil.fiscal.documento.porta import Autorizacao, RespostaTransmissao
from erpnext_brasil.fiscal.documento.serializacao import de_json
from erpnext_brasil.integracao.configuracao_fiscal import agora_da_emissao
from erpnext_brasil.integracao.consumo_indevido import BloqueadoPorConsumoIndevido
from erpnext_brasil.integracao.contingencia_nfce import DOCTYPE
from erpnext_brasil.integracao.eventos_nfe import abrir_transporte
from erpnext_brasil.integracao.notificacao import notificar_responsaveis
from erpnext_brasil.integracao.primeira_nota_nfce import consultar_primeira_nota
from erpnext_brasil.integracao.registro_de_transmissao import registrar_autorizacao

__all__ = ["autorizar_pendencia", "processar_pendencias", "resumo_de_pendencias", "transmitir_agora"]

LIMITE_POR_RODADA = 30

TEMPO_DA_RODADA = 180
"""Segundos em que ainda se começa a tratar outra nota; o que sobrar vai na próxima rodada, dez minutos depois.

A tarefa agendada tem 300, e uma nota pode gastar 90 (três chamadas de 30). A folga garante os avisos do fim.
"""

FALHAS_ATE_DESISTIR = 3
"""Erros seguidos do próprio app (certificado vencido, por exemplo) que encerram a rodada da empresa."""

PENDENTE = SituacaoDaPendencia.PENDENTE.value


def processar_pendencias(agora: datetime | None = None) -> None:
	"""A rodada do agendador. `agora` é injetável para teste."""
	parar_em = monotonic() + TEMPO_DA_RODADA

	_rodada({"situacao": PENDENTE}, autorizar_pendencia, parar_em)
	_rodada(
		{"situacao": ["!=", PENDENTE], "primeira_nota": SituacaoDaPrimeiraNota.A_CONSULTAR.value},
		consultar_primeira_nota,
		parar_em,
	)

	try:
		_avisar_responsaveis(agora or frappe.utils.now_datetime())
	except Exception:
		# Desfeitos, os avisos voltam na próxima rodada. O registro é daqui: o Frappe não grava falha de tarefa `cron`.
		frappe.db.rollback()
		frappe.log_error(title="NFC-e em contingência: falha ao avisar os responsáveis")
		frappe.db.commit()
		raise


def _avisar_responsaveis(agora: datetime) -> None:
	"""Um aviso por empresa, com o que foi recusado e o que venceu. Só grava que avisou depois de avisar."""
	avisos: dict[str, Counter] = defaultdict(Counter)
	_recolher_avisos(avisos)
	_marcar_vencidas(agora, avisos)

	for company, contagem in avisos.items():
		linhas = "".join(f"<li>{motivo}: {quantas}</li>" for motivo, quantas in contagem.items())
		notificar_responsaveis(
			company,
			_("NFC-e em contingência precisa de atenção — {0}").format(company),
			_("Abra a lista Pendencia Nfce.") + f"<ul>{linhas}</ul>",
		)

	frappe.db.commit()


def _rodada(filtros: dict, tratar, parar_em: float) -> None:
	"""Aplica `tratar` a cada pendência. Ele devolve `(continua, aviso)`; `continua` falso encerra a empresa."""
	falhas: Counter = Counter()
	encerradas: set[str] = set()
	fila = frappe.get_all(
		DOCTYPE, filtros, ["name", "company"], order_by="emitida_em asc", limit_page_length=LIMITE_POR_RODADA
	)

	for pendencia in fila:
		if monotonic() >= parar_em:
			return

		if pendencia.company in encerradas:
			continue

		try:
			continua, aviso = tratar(pendencia.name)
		except BloqueadoPorConsumoIndevido:
			frappe.db.rollback()
			continua, aviso = False, ""
		except JobTimeoutException:
			# O RQ avisa uma vez só: engolido, a tarefa seguiria até ser morta. O registro é daqui porque o Frappe não
			# grava falha de tarefa `cron`.
			frappe.db.rollback()
			frappe.log_error(title=f"NFC-e em contingência: tempo esgotado em {pendencia.name}")
			frappe.db.commit()
			raise
		except Exception:
			# Uma pendência com defeito não pode segurar as outras, que têm prazo.
			frappe.db.rollback()
			frappe.log_error(title=f"NFC-e em contingência: {pendencia.name}")
			falhas[pendencia.company] += 1
			continua, aviso = falhas[pendencia.company] < FALHAS_ATE_DESISTIR, ""

		if aviso:
			_anotar_aviso(pendencia.name, aviso)

		# Uma transação por nota: o que a SEFAZ já respondeu não se perde se a próxima falhar.
		frappe.db.commit()

		if not continua:
			encerradas.add(pendencia.company)


def _anotar_aviso(name: str, aviso: str) -> None:
	"""Grava o aviso junto com o desfecho: a nota já sai da fila, e um envio que falhasse não teria segunda chance."""
	anterior = frappe.db.get_value(DOCTYPE, name, "aviso_a_enviar")
	texto = f"{anterior}\n{aviso}" if anterior else aviso
	frappe.db.set_value(DOCTYPE, name, "aviso_a_enviar", texto, update_modified=False)


def _recolher_avisos(avisos) -> None:
	"""Junta os avisos por empresa e os apaga. Sem `commit`: se o envio falhar, voltam na próxima rodada."""
	anotados = frappe.get_all(
		DOCTYPE,
		{"aviso_a_enviar": ["is", "set"]},
		["name", "company", "aviso_a_enviar"],
		limit_page_length=0,
	)

	for pendencia in anotados:
		avisos[pendencia.company].update(pendencia.aviso_a_enviar.splitlines())
		frappe.db.set_value(DOCTYPE, pendencia.name, "aviso_a_enviar", "", update_modified=False)


def autorizar_pendencia(name: str) -> tuple[bool, str]:
	"""Uma tentativa de autorizar a pendência `name`. Rodar duas vezes não emite duas: ver `autorizacao_posterior`."""
	# Com trava: o botão e o agendador podem chegar juntos.
	pendencia = frappe.get_doc(DOCTYPE, name, for_update=True)

	if not deve_tentar_autorizar(SituacaoDaPendencia(pendencia.situacao)):
		return True, ""

	nota = de_json(pendencia.nota)

	with abrir_transporte(pendencia.chave_acesso, pendencia.company, pendencia.ambiente) as transporte:
		desfecho = autorizar_depois(transporte, pendencia.chave_acesso, nota, pendencia.tentativas)

	pendencia.update(
		{
			"situacao": desfecho.situacao.value,
			"tentativas": pendencia.tentativas + 1,
			"ultima_tentativa_em": frappe.utils.now_datetime(),
			"codigo_status": desfecho.codigo,
			"mensagem": desfecho.mensagem,
			"protocolo": desfecho.protocolo,
		}
	)
	pendencia.save(ignore_permissions=True)

	if desfecho.interrompe_a_rodada:
		return False, ""

	_registrar(pendencia, nota, desfecho)

	return True, _("Recusadas, com o cupom já entregue") if exige_tratamento_humano(desfecho.situacao) else ""


def _registrar(pendencia, nota: dict, desfecho: Desfecho) -> None:
	"""O desfecho vira `Transmissao Fiscal`: é de lá que a tela, o cancelamento e a numeração leem."""
	autorizacao = None

	if desfecho.situacao is SituacaoDaPendencia.AUTORIZADA:
		autorizacao = Autorizacao(
			protocolo=desfecho.protocolo,
			recebido_em=desfecho.recebido_em or agora_da_emissao(),
			chave_acesso=pendencia.chave_acesso,
		)

	resposta = RespostaTransmissao(
		codigo=desfecho.codigo,
		mensagem=desfecho.mensagem,
		autorizacao=autorizacao,
		denegado=desfecho.situacao is SituacaoDaPendencia.DENEGADA,
	)
	venda = frappe._dict(
		doctype=pendencia.tipo_documento, name=pendencia.documento, company=pendencia.company
	)
	registrar_autorizacao(venda, nota, resposta, pendencia.ambiente, pendencia.chave_acesso)


def _marcar_vencidas(agora: datetime, avisos) -> None:
	"""Avisa **uma vez** cada pendência que passou do prazo. Ela continua na fila: transmitir com atraso ainda vale."""
	vencidas = frappe.get_all(
		DOCTYPE,
		{"situacao": PENDENTE, "prazo_avisado": 0, "emitida_em": ["<=", agora - PRAZO_TRANSMISSAO]},
		["name", "company"],
		limit_page_length=0,
	)

	for pendencia in vencidas:
		frappe.db.set_value(DOCTYPE, pendencia.name, "prazo_avisado", 1, update_modified=False)
		avisos[pendencia.company][_("Não transmitidas no prazo de 24 horas")] += 1


@frappe.whitelist(methods=["POST"])
def transmitir_agora(name: str) -> dict:
	"""O botão da pendência: a mesma tentativa do agendador, sem esperar por ele."""
	pendencia = frappe.get_doc(DOCTYPE, name)
	frappe.get_doc(pendencia.tipo_documento, pendencia.documento).check_permission("submit")
	autorizar_pendencia(name)
	frappe.db.commit()
	consultar_primeira_nota(name)

	return frappe.db.get_value(
		DOCTYPE, name, ["situacao", "codigo_status", "mensagem", "primeira_nota"], as_dict=True
	)


@frappe.whitelist()
def resumo_de_pendencias() -> dict:
	"""Quantas NFC-e estão pendentes e há quanto tempo, entre as que o usuário pode ver."""
	frappe.has_permission(DOCTYPE, "read", throw=True)

	pendencias = frappe.get_list(
		DOCTYPE,
		filters={"situacao": PENDENTE},
		fields=["emitida_em"],
		order_by="emitida_em asc",
		limit_page_length=0,
	)
	agora = frappe.utils.now_datetime()

	return {
		"pendentes": len(pendencias),
		"mais_antiga": pendencias[0].emitida_em if pendencias else None,
		"vencidas": sum(venceu_o_prazo(p.emitida_em, agora) for p in pendencias),
	}
