# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A tentativa é gravada **antes** de a requisição sair, e concluída com o que a SEFAZ respondeu.

Gravar só depois da resposta deixava um buraco: um servidor que caísse durante o envio perdia a chave e o número, e
ninguém saberia que a nota podia existir na SEFAZ.

A ordem é a garantia: inserir como Pendente, `commit`, **travar o documento de novo**, enviar, concluir. O `commit` solta
a trava, e nesse instante outra requisição pode assumir a tentativa; por isso ela é relida depois da nova trava, e quem
perdeu a vez para antes de enviar.

Uma tentativa Pendente não afirma que houve envio: afirma que não se sabe. Quando há **certeza** de que nada saiu
(`NADA_SAIU`), ela é apagada, para o registro não sugerir uma nota que não pode existir.
"""

from collections.abc import Callable

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.evento import EventoInvalido
from erpnext_brasil.fiscal.documento.inutilizacao import InutilizacaoInvalida
from erpnext_brasil.fiscal.documento.porta import NadaEnviado, RespostaTransmissao
from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_PENDENTE
from erpnext_brasil.integracao.configuracao_fiscal import no_fuso_do_site
from erpnext_brasil.integracao.consumo_indevido import BloqueadoPorConsumoIndevido
from erpnext_brasil.integracao.registro_de_transmissao import (
	AMBIENTE_POR_CHAVE,
	resposta_da_sefaz,
	situacao_da_resposta,
)

__all__ = [
	"abrir_tentativa",
	"concluir_tentativa",
	"conferir_que_ainda_e_minha",
	"guardar_enviado",
	"tentativas_em_aberto",
	"transmitir_tentativa",
	"travar_documento",
]

DOCTYPE = "Transmissao Fiscal"

NADA_SAIU = (NadaEnviado, EventoInvalido, InutilizacaoInvalida, BloqueadoPorConsumoIndevido)
"""Recusas que acontecem antes da rede. Qualquer outra falha deixa a tentativa Pendente, e a repetição a consulta."""


def travar_documento(doctype: str, name: str):
	"""O documento travado, com o resto do banco lido como está **depois** da espera.

	Quem espera pela trava já tinha a sua fotografia do banco, tirada antes: leria os registros sem o que a requisição da
	frente acabou de gravar, e repetiria a operação dela. O `commit` descarta a fotografia, e a segunda trava tira outra.
	"""
	frappe.db.get_value(doctype, name, "name", for_update=True)
	frappe.db.commit()

	return frappe.get_doc(doctype, name, for_update=True)


def tentativas_em_aberto(doc, tipo: str, **filtros) -> list:
	"""As tentativas deste documento que ficaram sem desfecho, da mais antiga para a mais nova."""
	nomes = frappe.get_all(
		DOCTYPE,
		{
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"tipo": tipo,
			"situacao": SITUACAO_PENDENTE,
			**filtros,
		},
		order_by="creation asc, name asc",
		pluck="name",
	)

	return [frappe.get_doc(DOCTYPE, nome) for nome in nomes]


def abrir_tentativa(doc, tipo: str, ambiente: str, chave: str = "", company: str | None = None, **campos):
	"""Grava a tentativa, confirma no banco e volta com o documento travado. Devolve o registro.

	`company` só é passada por quem não tem o campo (`Shipment`).
	"""
	registro = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"chave_acesso": chave,
			"tipo": tipo,
			"ambiente": AMBIENTE_POR_CHAVE[ambiente],
			"company": company or doc.company,
			"situacao": SITUACAO_PENDENTE,
			"mensagem": _("Tentativa aberta: ainda não há resposta da SEFAZ."),
			**campos,
		}
	)
	registro.insert(ignore_permissions=True)
	frappe.db.commit()
	conferir_que_ainda_e_minha(doc, registro)

	return registro


def conferir_que_ainda_e_minha(doc, registro) -> None:
	"""Trava o documento e o registro, e para quem perdeu a vez enquanto a trava esteve solta."""
	frappe.db.get_value(doc.doctype, doc.name, "name", for_update=True)
	atual = frappe.db.get_value(
		registro.doctype, registro.name, ["situacao", "modified"], as_dict=True, for_update=True
	)

	if not atual or atual.situacao != SITUACAO_PENDENTE or str(atual.modified) != str(registro.modified):
		frappe.throw(
			_(
				"Outra requisição assumiu esta operação de {0}. Recarregue a página para ver o resultado."
			).format(doc.name)
		)


def guardar_enviado(doc, registro, xml: str) -> None:
	"""Confirma na tentativa o XML assinado, já no fim da montagem e antes de a requisição sair.

	O `commit` solta a trava do documento: ela é retomada, e quem perdeu a vez nesse instante para antes de enviar.
	"""
	registro.db_set("xml_enviado", xml)
	frappe.db.commit()
	conferir_que_ainda_e_minha(doc, registro)


def transmitir_tentativa(registro, enviar: Callable[[], RespostaTransmissao]):
	"""Envia. A falta de resposta vira resposta sem código; a recusa anterior à rede apaga a tentativa."""
	try:
		return resposta_da_sefaz(enviar)
	except NADA_SAIU:
		frappe.db.delete(DOCTYPE, {"name": registro.name})
		# Antes de o erro subir: ele desfaz a transação, e a tentativa já confirmada voltaria.
		frappe.db.commit()
		raise


def concluir_tentativa(registro, resposta, situacao: str | None = None) -> None:
	"""Grava o desfecho na própria tentativa. Sem `situacao`, vale a que a resposta diz."""
	autorizacao = resposta.autorizacao
	registro.update(
		{
			"situacao": situacao or situacao_da_resposta(resposta),
			"codigo_status": resposta.codigo,
			"mensagem": resposta.mensagem,
			"protocolo": autorizacao.protocolo if autorizacao else "",
			"recebido_em": no_fuso_do_site(autorizacao.recebido_em) if autorizacao else None,
			"xml_retorno": frappe.as_json(resposta.bruto),
		}
	)

	if registro.situacao != SITUACAO_PENDENTE:
		# Só serve para reenviar a mesma nota; o XML enviado continua guardado.
		registro.arvore_enviada = ""

	registro.flags.ignore_version = True
	registro.save(ignore_permissions=True)
