# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Envia ao Google Analytics 4 quais telas do Desk foram usadas. Desligado até o site ser configurado.

Liga-se com duas chaves no `site_config.json`: `br_ga4_measurement_id` (`G-…`) e `br_ga4_api_secret`.

Sai do servidor, e não de um script do Google na tela: um script de terceiro no Desk leria nota, cliente e certificado
na sessão de quem está logado. A fonte é o `Route History`, que o próprio Frappe já grava.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import get_datetime, get_system_timezone, now_datetime

from erpnext_brasil.sistema.ga4 import corpos_dos_acessos

__all__ = ["enviar_acessos"]

ENDPOINT = "https://www.google-analytics.com/mp/collect"
TEMPO_LIMITE = 10
MAXIMO_POR_RODADA = 2500

ESPERA = timedelta(hours=4)
"""A janela fecha antes de agora, para não perder a rota que chega atrasada: o Frappe a grava de 15 em 15 minutos, e na
hora do fuso do **usuário** — no Brasil, até três horas atrás do fuso do site."""

ALCANCE = timedelta(hours=70)
"""O Google recusa evento de mais de 72 horas."""

CHAVE_DO_PONTO = "br_ga4_enviado_ate"


def enviar_acessos() -> int:
	"""Tarefa horária: envia os acessos desde a última rodada e devolve quantos pedidos foram aceitos."""
	medicao, segredo = frappe.conf.get("br_ga4_measurement_id"), frappe.conf.get("br_ga4_api_secret")

	if not medicao or not segredo:
		return 0

	fim = now_datetime() - ESPERA
	anterior = frappe.db.get_global(CHAVE_DO_PONTO)

	# Avança antes de enviar: se a rede falhar, perde-se uma hora de estatística, em vez de contá-la duas vezes.
	frappe.db.set_global(CHAVE_DO_PONTO, str(fim))

	if not anterior:
		# Primeira rodada: o que aconteceu antes de alguém ligar a análise não é enviado.
		return 0

	acessos = _acessos_entre(max(get_datetime(anterior), fim - ALCANCE), fim)

	return _enviar(corpos_dos_acessos(acessos, segredo), medicao, segredo)


def _acessos_entre(inicio, fim) -> list[tuple[str, str, float]]:
	fuso = ZoneInfo(get_system_timezone())
	linhas = frappe.get_all(
		"Route History",
		filters=[["creation", ">", inicio], ["creation", "<=", fim]],
		fields=["user", "route", "creation"],
		order_by="creation asc",
		limit=MAXIMO_POR_RODADA,
	)

	return [(linha.user, linha.route, linha.creation.replace(tzinfo=fuso).timestamp()) for linha in linhas]


def _enviar(corpos, medicao: str, segredo: str) -> int:
	import requests

	aceitos = 0

	for corpo in corpos:
		try:
			resposta = requests.post(
				ENDPOINT,
				params={"measurement_id": medicao, "api_secret": segredo},
				json=corpo,
				timeout=TEMPO_LIMITE,
			)
			falha = None if resposta.ok else f"HTTP {resposta.status_code}"
		except requests.RequestException as erro:
			# Só o tipo: a mensagem do `requests` traz o endereço inteiro, com o segredo.
			falha = type(erro).__name__

		if falha:
			frappe.log_error(title="Google Analytics: envio interrompido", message=falha)
			break

		aceitos += 1

	return aceitos
