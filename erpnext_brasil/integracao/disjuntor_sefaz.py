# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Guarda entre requisições o disjuntor da NFC-e. A regra é de `fiscal/disjuntor.py`.

Um por empresa e ambiente. Fica no cache, ao contrário do bloqueio por consumo indevido: perdê-lo custa só mais uma
espera pela SEFAZ. E não acompanha o `rollback` da venda, o que é certo: a SEFAZ deixou de responder de qualquer jeito.
"""

import frappe

from erpnext_brasil.fiscal.disjuntor import VALIDADE, Disjuntor
from erpnext_brasil.integracao.registro_de_transmissao import ficou_sem_resposta

__all__ = ["anotar_resposta", "esquecer", "vale_tentar"]


def _cache():
	"""O cache do Frappe — função no v15, objeto no v16."""
	return frappe.cache() if callable(frappe.cache) else frappe.cache


def _chave(company: str, ambiente: str) -> str:
	return f"erpnext_brasil:disjuntor_nfce:{company}:{ambiente}"


def _ler(company: str, ambiente: str) -> Disjuntor:
	# `expires`: sem ele o Frappe repetiria, depois da espera pela SEFAZ, o valor lido no começo da requisição.
	guardado = _cache().get_value(_chave(company, ambiente), expires=True)

	return Disjuntor(**guardado) if guardado else Disjuntor()


def _gravar(company: str, ambiente: str, disjuntor: Disjuntor) -> None:
	_cache().set_value(
		_chave(company, ambiente),
		{"falhas": disjuntor.falhas, "ultima": disjuntor.ultima},
		expires_in_sec=int(VALIDADE.total_seconds()),
	)


def vale_tentar(company: str, ambiente: str) -> bool:
	"""A SEFAZ deve ser procurada agora? Se a resposta for sim com o disjuntor aberto, quem chamou é a sonda."""
	agora = frappe.utils.now_datetime()

	try:
		disjuntor = _ler(company, ambiente)

		if disjuntor.bloqueia(agora):
			return False

		if disjuntor.desarmado(agora):
			_gravar(company, ambiente, disjuntor.com_sonda(agora))
	except Exception:
		_registrar_falha_do_cache()

	return True


def anotar_resposta(company: str, ambiente: str, resposta) -> None:
	"""Conta a falta de resposta. Qualquer resposta, mesmo recusa, prova que a SEFAZ atende e fecha o disjuntor.

	Nunca levanta: a nota pode ter acabado de ser autorizada, e o erro desfaria o registro dela.
	"""
	try:
		if ficou_sem_resposta(resposta):
			_gravar(company, ambiente, _ler(company, ambiente).com_falha(frappe.utils.now_datetime()))
		else:
			esquecer(company, ambiente)
	except Exception:
		_registrar_falha_do_cache()


def _registrar_falha_do_cache() -> None:
	"""O Frappe tolera o Redis desligado, mas não os outros erros dele, como o de memória cheia."""
	frappe.log_error(title="Disjuntor da NFC-e: falha no cache")


def esquecer(company: str, ambiente: str) -> None:
	_cache().delete_value(_chave(company, ambiente))
