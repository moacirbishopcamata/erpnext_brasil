# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A nota normal que ficou sem resposta e deu lugar à contingência: descobrir o que houve com ela e resolvê-la.

Se a SEFAZ a autorizou sem conseguir avisar, a venda tem duas notas e o imposto dobra: ela é cancelada por
substituição (110112). Se não consta, o número ficou sem uso e é inutilizado.

Consultar é automático; cancelar e inutilizar são ato de uma pessoa, porque nenhum dos dois se desfaz.
"""

import frappe
from frappe import _

from erpnext_brasil.fiscal.contingencia_nfce import (
	AUTORIZADA,
	CANCELADA,
	SituacaoDaPendencia,
	SituacaoDaPrimeiraNota,
	situacao_da_primeira_nota,
)
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE
from erpnext_brasil.fiscal.documento.porta import RespostaTransmissao, SefazSemResposta
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_CANCELADO,
	SITUACAO_PENDENTE,
	SITUACAO_REJEITADO,
	TIPO_CANCELAMENTO,
)
from erpnext_brasil.integracao.contingencia_nfce import DOCTYPE
from erpnext_brasil.integracao.evento_unico import JA_REGISTRADO
from erpnext_brasil.integracao.eventos_nfe import abrir_transporte
from erpnext_brasil.integracao.inutilizacao_fiscal import inutilizar_faixa
from erpnext_brasil.integracao.registro_de_transmissao import registrar_evento
from erpnext_brasil.integracao.serie_fiscal import numeros_fechados
from erpnext_brasil.integracao.tentativa_fiscal import concluir_tentativa, tentativas_em_aberto

__all__ = ["consultar_primeira_nota", "resolver_primeira_nota"]


def consultar_primeira_nota(name: str) -> tuple[bool, str]:
	"""Pergunta à SEFAZ pela primeira nota. Devolve `(continua, aviso)`, como `fila_nfce._rodada` espera.

	Só depois de a contingência ter desfecho: antes disso não há substituta com que cancelar, e a pergunta gastaria
	requisição durante a queda.
	"""
	pendencia = frappe.get_doc(DOCTYPE, name, for_update=True)
	a_consultar = SituacaoDaPrimeiraNota.A_CONSULTAR.value

	if pendencia.situacao == SituacaoDaPendencia.PENDENTE.value or pendencia.primeira_nota != a_consultar:
		return True, ""

	with abrir_transporte(pendencia.chave_primeira, pendencia.company, pendencia.ambiente) as transporte:
		try:
			consulta = transporte.consultar(pendencia.chave_primeira)
		except SefazSemResposta:
			return False, ""

	situacao = situacao_da_primeira_nota(consulta.codigo)

	if situacao is SituacaoDaPrimeiraNota.A_CONSULTAR:
		return False, ""

	pendencia.update({"primeira_nota": situacao.value, "protocolo_primeira": consulta.protocolo})
	pendencia.save(ignore_permissions=True)
	_concluir_cancelamentos(pendencia, consulta)

	if situacao is SituacaoDaPrimeiraNota.RESOLVIDA:
		return True, ""

	return True, _("Primeira nota sem resposta: {0}").format(_(situacao.value))


def _concluir_cancelamentos(pendencia, consulta) -> None:
	"""Dá desfecho ao cancelamento que ficou sem resposta, quando a consulta mostra se ele foi registrado."""
	if consulta.codigo in CANCELADA:
		situacao, mensagem = SITUACAO_CANCELADO, consulta.mensagem
	elif consulta.codigo in AUTORIZADA:
		situacao = SITUACAO_REJEITADO
		mensagem = _("O cancelamento não consta na consulta à SEFAZ ({0}).").format(consulta.mensagem)
	else:
		return

	venda = frappe._dict(doctype=pendencia.tipo_documento, name=pendencia.documento)

	for aberta in tentativas_em_aberto(venda, TIPO_CANCELAMENTO, chave_acesso=pendencia.chave_primeira):
		concluir_tentativa(aberta, RespostaTransmissao(consulta.codigo, mensagem), situacao)


@frappe.whitelist(methods=["POST"])
def resolver_primeira_nota(name: str, justificativa: str) -> dict:
	"""Cancela ou inutiliza, conforme o que a consulta encontrou. A situação decide o verbo, não quem clica."""
	pendencia = frappe.get_doc(DOCTYPE, name, for_update=True)
	venda = frappe.get_doc(pendencia.tipo_documento, pendencia.documento)
	venda.check_permission("cancel")

	if pendencia.primeira_nota == SituacaoDaPrimeiraNota.CANCELAR.value:
		_cancelar(pendencia, venda, justificativa)
	elif pendencia.primeira_nota == SituacaoDaPrimeiraNota.INUTILIZAR.value:
		_inutilizar(pendencia, justificativa)
	else:
		frappe.throw(
			_("A primeira nota está como {0}: não há ação a fazer por aqui.").format(pendencia.primeira_nota)
		)

	pendencia.primeira_nota = SituacaoDaPrimeiraNota.RESOLVIDA.value
	pendencia.save(ignore_permissions=True)

	return {"primeira_nota": pendencia.primeira_nota}


def _cancelar(pendencia, venda, justificativa: str) -> None:
	if pendencia.situacao != SituacaoDaPendencia.AUTORIZADA.value:
		frappe.throw(
			_("A nota em contingência não foi autorizada, e só uma autorizada pode substituir a primeira.")
		)

	enviado: list[str] = []

	def registrar(resposta, situacao: str) -> str:
		return registrar_evento(
			venda,
			TIPO_CANCELAMENTO,
			resposta,
			pendencia.ambiente,
			pendencia.chave_primeira,
			situacao,
			xml_enviado="".join(enviado),
		)

	with abrir_transporte(pendencia.chave_primeira, pendencia.company, pendencia.ambiente) as transporte:
		transporte.ao_assinar = enviado.append

		try:
			resposta = transporte.cancelar(
				pendencia.chave_primeira,
				pendencia.protocolo_primeira,
				justificativa,
				substituta=pendencia.chave_acesso,
			)
		except SefazSemResposta as falha:
			registrar(RespostaTransmissao("", str(falha)), SITUACAO_PENDENTE)
			_voltar_a_consultar(pendencia, falha)

	if resposta.codigo in JA_REGISTRADO:
		registrar(resposta, SITUACAO_PENDENTE)
		_voltar_a_consultar(pendencia, f"{resposta.codigo} {resposta.mensagem}")

	registro = registrar(resposta, SITUACAO_CANCELADO if resposta.autorizada else SITUACAO_REJEITADO)

	if not resposta.autorizada:
		frappe.db.commit()
		frappe.throw(
			_("A SEFAZ recusou o cancelamento por substituição ({0}): {1}. Detalhes no registro {2}.").format(
				resposta.codigo, resposta.mensagem, registro
			)
		)


def _voltar_a_consultar(pendencia, falha: Exception | str) -> None:
	"""O cancelamento pode ter sido aceito sem que a resposta chegasse: repeti-lo seria recusado como duplicado."""
	pendencia.primeira_nota = SituacaoDaPrimeiraNota.A_CONSULTAR.value
	pendencia.save(ignore_permissions=True)
	frappe.db.commit()
	frappe.throw(
		_(
			"O cancelamento ficou sem resposta conclusiva: {0}. A primeira nota será consultada de novo."
		).format(falha)
	)


def _inutilizar(pendencia, justificativa: str) -> None:
	chave = ler_chave(pendencia.chave_primeira)
	serie, numero = str(int(chave.serie)), int(chave.numero)
	numeracao = frappe.db.get_value(
		"Numeracao Fiscal", {"company": pendencia.company, "modelo": MODELO_NFCE, "serie": serie}
	)

	# Pode já ter sido inutilizado pela tela da série, junto com outros.
	if numero not in numeros_fechados(pendencia.company, MODELO_NFCE, serie, numeracao):
		inutilizar_faixa(numeracao, numero, numero, justificativa)
