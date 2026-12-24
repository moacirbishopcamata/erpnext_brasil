# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a consulta da chave diz sobre uma nota cuja resposta se perdeu. Sem rede e sem Frappe.

Só quatro respostas decidem: autorizada, cancelada, denegada e "não consta". Qualquer outra fala da própria consulta
(consumo indevido, serviço parado, pedido recusado) e deixa a nota como estava: tratá-la como recusa da nota permitiria
emitir outra por cima de uma autorizada.

Códigos: 217 e 204 já eram usados na contingência da NFC-e. O 562 e o 613 dizem que o número consta com **outra** chave,
logo esta não está lá; o 132 é o MDF-e encerrado, que segue autorizado. Os três vêm de fonte secundária (tabelas de
rejeição em bibliotecas de terceiros). Um engano no 562 ou no 613 não duplica nota: leva a reenviar a mesma, e a SEFAZ
responde 204 ou 539.
"""

from datetime import datetime

from erpnext_brasil.fiscal.contingencia_nfce import AUTORIZADA, CANCELADA, DENEGADA, NAO_CONSTA
from erpnext_brasil.fiscal.documento.porta import Autorizacao, RespostaTransmissao, ResultadoConsulta

__all__ = ["DUPLICIDADE", "desfecho_da_consulta"]

DUPLICIDADE = "204"
ESTA_CHAVE_NAO_CONSTA = frozenset({NAO_CONSTA, "562", "613"})
MDFE_ENCERRADO = "132"


def desfecho_da_consulta(consulta: ResultadoConsulta, chave: str) -> RespostaTransmissao | None:
	"""A resposta que a nota teve, `None` se ela não consta, ou uma sem código se a consulta não esclarece."""
	if consulta.codigo in ESTA_CHAVE_NAO_CONSTA:
		return None

	bruto = {"origem": "consulta", "cStat": consulta.codigo, "nProt": consulta.protocolo}

	if consulta.codigo in DENEGADA:
		return RespostaTransmissao(consulta.codigo, consulta.mensagem, denegado=True, bruto=bruto)

	if consulta.codigo in AUTORIZADA | CANCELADA | {MDFE_ENCERRADO} and consulta.protocolo:
		autorizacao = Autorizacao(
			protocolo=consulta.protocolo,
			recebido_em=consulta.recebido_em or datetime.now().astimezone(),
			chave_acesso=chave,
		)

		return RespostaTransmissao(consulta.codigo, consulta.mensagem, autorizacao, bruto=bruto)

	return RespostaTransmissao(
		"", f"A consulta da chave não esclareceu: {consulta.codigo} {consulta.mensagem}", bruto=bruto
	)
