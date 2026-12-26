# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Grava cada envio de DPS em `Transmissao Nfse` e garante uma só NFS-e por documento em cada ambiente.

A decisão é de `fiscal/documento/desfecho_nfse.py`; aqui ficam a trava, a ordem das gravações e a releitura.

A ordem é a garantia: gravar como Pendente, `commit`, travar de novo, enviar, gravar o desfecho, `commit`. O segundo
`commit` também importa: um erro posterior de quem chama desfaria a transação, e a nota autorizada sumiria daqui.

Homologação e produção não se misturam: a nota da Produção Restrita não tem valor fiscal, e devolvê-la como se fosse a
nota da venda seria mentira.

Quem chama é `emissao_nfse.py`. O cancelamento, que muda a Autorizada para Cancelada, é de `cancelamento_nfse.py`.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.desfecho_nfse import (
	SITUACAO_AUTORIZADA,
	SITUACAO_PENDENTE,
	Desfecho,
	enviar_dps,
	retomar_dps,
)
from erpnext_brasil.fiscal.documento.porta_nfse import TransporteNfse
from erpnext_brasil.fiscal.documento.sefin_nacional import HOMOLOGACAO, PRODUCAO
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_json, para_xml
from erpnext_brasil.integracao.configuracao_fiscal import no_fuso_do_site
from erpnext_brasil.integracao.registro_de_transmissao import AMBIENTE_POR_CHAVE
from erpnext_brasil.integracao.tentativa_fiscal import conferir_que_ainda_e_minha, travar_documento

__all__ = ["TP_AMB", "emitir_dps_uma_vez", "registro_da_nota"]

DOCTYPE = "Transmissao Nfse"

TP_AMB = {"producao": PRODUCAO, "homologacao": HOMOLOGACAO}


def emitir_dps_uma_vez(
	doc,
	ambiente: str,
	abrir_transporte: Callable[[], AbstractContextManager[TransporteNfse]],
	montar: Callable[[], dict],
):
	"""O registro `Transmissao Nfse` com o desfecho. Rejeição e falha **não** viram erro: isso é de quem chama.

	`doc` vem de `travar_documento`, e `montar` devolve a DPS assinada. Nenhum dos dois `Callable` é chamado se a nota
	já está autorizada; `montar` também não é chamado enquanto houver um envio sem desfecho.
	"""
	while True:
		autorizada = registro_da_nota(doc, ambiente, SITUACAO_AUTORIZADA)

		if autorizada:
			return autorizada

		pendente = registro_da_nota(doc, ambiente, SITUACAO_PENDENTE)

		if not pendente:
			break

		with abrir_transporte() as transporte:
			_concluir(pendente, retomar_dps(transporte, de_json(pendente.dps_assinada)))

		if pendente.situacao == SITUACAO_PENDENTE:
			return pendente

		# O `commit` soltou a trava. Com ela de volta, os registros são relidos: outra requisição pode ter emitido.
		travar_documento(doc.doctype, doc.name)

	assinada = montar()

	# Conexão antes do registro: certificado vencido é erro certo, e não pode virar uma pendência de nota.
	with abrir_transporte() as transporte:
		registro = _abrir(doc, ambiente, assinada)
		_concluir(registro, enviar_dps(transporte, assinada))

	return registro


def registro_da_nota(doc, ambiente: str, situacao: str):
	"""O registro deste documento nesta situação, ou `None`. Cada ambiente tem a sua nota."""
	nome = frappe.db.get_value(
		DOCTYPE,
		{
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"ambiente": AMBIENTE_POR_CHAVE[ambiente],
			"situacao": situacao,
		},
		"name",
	)

	return frappe.get_doc(DOCTYPE, nome) if nome else None


def _abrir(doc, ambiente: str, assinada: dict):
	"""Confirma no banco, antes do envio, que esta DPS pode vir a existir na Sefin."""
	informacoes = assinada["DPS"]["infDPS"]

	if informacoes["tpAmb"] != TP_AMB[ambiente]:
		frappe.throw(_("A DPS foi montada para um ambiente diferente do pedido ({0}).").format(ambiente))

	registro = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"id_dps": informacoes["@Id"],
			"ambiente": AMBIENTE_POR_CHAVE[ambiente],
			"company": doc.company,
			"situacao": SITUACAO_PENDENTE,
			"mensagem": _("Envio aberto: ainda não há resposta da Sefin."),
			# Igual ao que o transporte envia.
			"xml_enviado": para_xml(assinada, declaracao=True),
			"dps_assinada": para_json(assinada),
		}
	)
	registro.insert(ignore_permissions=True)
	frappe.db.commit()
	conferir_que_ainda_e_minha(doc, registro)

	return registro


def _concluir(registro, desfecho: Desfecho) -> None:
	nota = desfecho.nota
	registro.update(
		{
			"situacao": desfecho.situacao,
			"codigo": desfecho.codigo,
			"mensagem": desfecho.mensagem,
			"chave_acesso": nota.chave if nota else "",
			"autorizada_em": no_fuso_do_site(nota.processada_em) if nota else None,
			"xml_nfse": nota.xml if nota else "",
		}
	)

	if desfecho.situacao != SITUACAO_PENDENTE:
		registro.dps_assinada = ""

	registro.flags.ignore_version = True
	registro.save(ignore_permissions=True)
	frappe.db.commit()
