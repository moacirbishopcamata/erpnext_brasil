# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Cancela a NFS-e autorizada de uma `Sales Invoice` e grava cada pedido em `Evento Nfse`.

A decisão é de `fiscal/documento/cancelamento_nfse.py`; aqui ficam a permissão, a trava, a ordem das gravações e o que o
usuário lê.

- **Permissão antes de qualquer leitura**, a de cancelar a fatura.
- **A mesma ordem da emissão**: gravar como Pendente, `commit`, travar de novo, enviar, gravar o desfecho, `commit`.
- **O evento e a nota mudam no mesmo `commit`**: não há evento registrado com nota ainda Autorizada, nem o contrário.
- **Um pedido sem desfecho é resolvido antes de aceitar outro**, com o motivo e a justificativa que já tinham saído.

Cancelar a nota e cancelar a fatura são atos separados, em qualquer ordem. O aviso é de `nfse_da_fatura.py`.

Estado de verificação: exercitada por `tests_bench/test_cancelamento_nfse.py`, com a Sefin trocada por um duplo. **Não**
testada contra a Sefin: depende do certificado do cliente.
"""

import frappe
from frappe import _

from erpnext_brasil import __version__
from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_NFSE_NAO_CANCELA, formatar
from erpnext_brasil.fiscal.documento.cancelamento_nfse import (
	SITUACAO_PENDENTE,
	SITUACAO_REGISTRADO,
	DesfechoDoEvento,
	enviar_cancelamento,
	retomar_cancelamento,
)
from erpnext_brasil.fiscal.documento.desfecho_nfse import SITUACAO_AUTORIZADA, SITUACAO_CANCELADA
from erpnext_brasil.fiscal.documento.desfecho_nfse import SITUACAO_PENDENTE as EMISSAO_PENDENTE
from erpnext_brasil.fiscal.documento.evento_nfse import (
	MOTIVOS_DE_CANCELAMENTO,
	DadosCancelamento,
	assinar_evento,
	montar_cancelamento,
)
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_json, para_xml
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.integracao.certificado_a1 import ambiente_sefaz_da_empresa
from erpnext_brasil.integracao.configuracao_fiscal import no_fuso_do_site
from erpnext_brasil.integracao.emissao_nfse import abrir_sefin, com_certificado
from erpnext_brasil.integracao.guarda_de_relogio import garantir_relogio_confiavel
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.registro_de_transmissao import AMBIENTE_POR_CHAVE
from erpnext_brasil.integracao.tentativa_fiscal import conferir_que_ainda_e_minha, travar_documento
from erpnext_brasil.integracao.transmissao_nfse import TP_AMB, registro_da_nota

__all__ = ["cancelar_nfse"]

DOCTYPE = "Evento Nfse"
FATURA = "Sales Invoice"


@frappe.whitelist(methods=["POST"])
def cancelar_nfse(name: str, motivo: str, justificativa: str) -> dict:
	"""`motivo`: 1 erro na emissão, 2 serviço não prestado, 9 outros. Devolve `{"situacao", "chave_acesso", "id_evento",
	"ambiente", "registro"}`."""
	frappe.has_permission(FATURA, "cancel", doc=name, throw=True)
	garantir_relogio_confiavel()

	doc = travar_documento(FATURA, name)
	ambiente = ambiente_sefaz_da_empresa(doc.company)
	evento = _cancelar_uma_vez(doc, ambiente, motivo, justificativa)

	if evento.situacao != SITUACAO_REGISTRADO:
		_recusar(evento)

	return {
		"situacao": SITUACAO_CANCELADA,
		"chave_acesso": evento.chave_acesso,
		"id_evento": evento.id_evento,
		"ambiente": evento.ambiente,
		"registro": evento.name,
	}


def _cancelar_uma_vez(doc, ambiente: str, motivo: str, justificativa: str):
	while True:
		nota = _nota_a_cancelar(doc, ambiente)
		pendente = frappe.db.get_value(DOCTYPE, {"transmissao": nota.name, "situacao": SITUACAO_PENDENTE})

		if not pendente:
			break

		evento = frappe.get_doc(DOCTYPE, pendente)

		with abrir_sefin(doc.company, ambiente, _nao_cancela) as transporte:
			_concluir(
				evento,
				nota,
				retomar_cancelamento(transporte, nota.chave_acesso, de_json(evento.pedido_assinado)),
			)

		if evento.situacao in (SITUACAO_PENDENTE, SITUACAO_REGISTRADO):
			return evento

		# O `commit` soltou a trava. Com ela de volta, a nota é relida: outra requisição pode ter cancelado.
		travar_documento(doc.doctype, doc.name)

	pedido = _montar_assinado(doc, nota, ambiente, motivo, justificativa)

	# Conexão antes do registro: certificado vencido é erro certo, e não pode virar uma pendência.
	with abrir_sefin(doc.company, ambiente, _nao_cancela) as transporte:
		evento = _abrir(doc, nota, pedido, motivo)
		_concluir(evento, nota, enviar_cancelamento(transporte, nota.chave_acesso, pedido))

	return evento


def _nota_a_cancelar(doc, ambiente: str):
	nota = registro_da_nota(doc, ambiente, SITUACAO_AUTORIZADA)

	if nota:
		return nota

	cancelada = registro_da_nota(doc, ambiente, SITUACAO_CANCELADA)

	if cancelada:
		_nao_cancela(
			_("A NFS-e {0} já foi cancelada em {1}.").format(
				cancelada.chave_acesso, frappe.format(cancelada.cancelada_em, "Datetime")
			)
		)

	if registro_da_nota(doc, ambiente, EMISSAO_PENDENTE):
		_nao_cancela(
			_(
				"A emissão da NFS-e de {0} está sem desfecho. Repita a emissão para saber se a nota existe."
			).format(doc.name)
		)

	_nao_cancela(
		_("{0} não tem NFS-e autorizada em {1}: não há o que cancelar.").format(
			doc.name, AMBIENTE_POR_CHAVE[ambiente]
		)
	)


def _montar_assinado(doc, nota, ambiente: str, motivo: str, justificativa: str) -> dict:
	assinador = com_certificado(doc.company, AssinadorLocal, _nao_cancela)

	try:
		return assinar_evento(
			montar_cancelamento(
				DadosCancelamento(
					ambiente=TP_AMB[ambiente],
					chave=nota.chave_acesso,
					id_dps=nota.id_dps,
					momento=instante_de_emissao().momento,
					versao_aplicativo=f"erpnext_br {__version__}",
					motivo=motivo,
					justificativa=justificativa,
				)
			),
			assinador,
		)
	except ValueError as erro:
		_nao_cancela(str(erro))


def _abrir(doc, nota, pedido: dict, motivo: str):
	"""Confirma no banco, antes do envio, que esta nota pode vir a ser cancelada."""
	informacoes = pedido["pedRegEvento"]["infPedReg"]
	evento = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"transmissao": nota.name,
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"chave_acesso": nota.chave_acesso,
			"ambiente": nota.ambiente,
			"company": nota.company,
			"motivo": MOTIVOS_DE_CANCELAMENTO[motivo],
			# Como foi enviada, e não como foi digitada.
			"justificativa": informacoes["e101101"]["xMotivo"],
			"situacao": SITUACAO_PENDENTE,
			"mensagem": _("Pedido aberto: ainda não há resposta da Sefin."),
			"xml_enviado": para_xml(pedido, declaracao=True),
			"pedido_assinado": para_json(pedido),
		}
	)
	evento.insert(ignore_permissions=True)
	frappe.db.commit()
	conferir_que_ainda_e_minha(doc, evento)

	return evento


def _concluir(evento, nota, desfecho: DesfechoDoEvento) -> None:
	registrado = desfecho.evento
	evento.update(
		{
			"situacao": desfecho.situacao,
			"codigo": desfecho.codigo,
			"mensagem": desfecho.mensagem,
			"id_evento": registrado.identificador if registrado else "",
			"registrado_em": no_fuso_do_site(registrado.registrado_em) if registrado else None,
			"xml_evento": registrado.xml if registrado else "",
		}
	)

	if desfecho.situacao != SITUACAO_PENDENTE:
		evento.pedido_assinado = ""

	evento.flags.ignore_version = True
	evento.save(ignore_permissions=True)

	if registrado:
		nota.update(
			{
				"situacao": SITUACAO_CANCELADA,
				"id_evento_cancelamento": evento.id_evento,
				"cancelada_em": evento.registrado_em,
			}
		)
		nota.save(ignore_permissions=True)

	frappe.db.commit()


def _nao_cancela(mensagem: str) -> None:
	frappe.throw(formatar(DOCUMENTO_NFSE_NAO_CANCELA, mensagem), title=_("NFS-e não cancelada"))


def _recusar(evento) -> None:
	"""O registro já está confirmado no banco: o erro não o desfaz."""
	mensagem = _("Cancelamento da NFS-e: {0} ({1}). A nota continua autorizada. Detalhes no registro {2}.")

	if evento.situacao == SITUACAO_PENDENTE:
		mensagem = _(
			"Cancelamento da NFS-e sem desfecho: {0} ({1}). A nota pode ter sido cancelada. Repita a operação: antes de "
			"enviar de novo, o sistema consulta a Sefin pelo registro {2}."
		)

	# O texto vem do servidor da Sefin e é mostrado como HTML.
	texto = frappe.utils.escape_html(evento.mensagem or "")
	frappe.throw(
		mensagem.format(texto, evento.codigo or evento.situacao, evento.name), title=_("NFS-e não cancelada")
	)
