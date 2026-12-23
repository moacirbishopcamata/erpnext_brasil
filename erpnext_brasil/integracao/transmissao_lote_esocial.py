# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Transmite um `Lote eSocial` do site e grava o que voltou.

Transmite um lote **já montado e assinado**. Montar é outra fronteira
(`montagem_lote_esocial.py`): erro de cadastro e queda de rede não podem parecer a mesma falha.

O eSocial responde em dois níveis
---------------------------------
O `cdResposta` do **lote** diz se ele foi recebido e processado; cada **evento** tem recibo e
erros próprios. Um lote processado com sucesso pode conter evento rejeitado, e por isso o
resumo devolvido à tela conta os dois. Quem grava os dois níveis é
`LoteeSocial.registrar_retorno`.

O protocolo é gravado antes da primeira consulta
------------------------------------------------
Recebido o lote, ele está no eSocial, aconteça o que acontecer depois. O protocolo é gravado e
confirmado no banco (`commit`) na hora: se a consulta falhar, o lote fica "Em processamento" e
a tela oferece consultar, nunca reenviar.
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

from erpnext_brasil.folha.esocial_lote_registro import SITUACAO_EM_PROCESSAMENTO, SITUACAO_REJEITADO
from erpnext_brasil.integracao.certificado_a1 import carregar_certificado_da_empresa
from erpnext_brasil.integracao.empregador_esocial import AMBIENTE_POR_CODIGO
from erpnext_brasil.integracao.transmissao_esocial import LoteRecusado
from erpnext_brasil.integracao.transporte_esocial import TransporteEsocial

__all__ = ["consultar_lote_esocial", "transmitir_lote_esocial"]

_CODIGO_POR_AMBIENTE = {rotulo: codigo for codigo, rotulo in AMBIENTE_POR_CODIGO.items()}


def _transporte(lote) -> TransporteEsocial:
	"""No ambiente **do lote**, não no da empresa.

	O ambiente está dentro de cada evento assinado. Se a empresa mudou depois da montagem,
	usar o dela mandaria evento de um ambiente ao endereço do outro."""
	pfx, senha = carregar_certificado_da_empresa(lote.company)

	return TransporteEsocial(pfx=pfx, senha=senha, ambiente=_CODIGO_POR_AMBIENTE[lote.ambiente])


def _gravar_retorno(lote, resultado) -> None:
	"""Grava o retorno e confirma no banco.

	`commit` explícito: um `throw` depois disto desfaria a transação e levaria junto a única
	prova do que o eSocial respondeu. Mesmo motivo de `emissao_nfe`."""
	lote.registrar_retorno(resultado)
	lote.processado_em = now_datetime()
	lote.save(ignore_permissions=True)
	frappe.db.commit()


def _gravar_recusa(lote, status) -> None:
	"""O lote não foi recebido: grava o motivo. Sem protocolo, a tela deixa transmitir de novo."""
	lote.situacao = SITUACAO_REJEITADO
	lote.codigo_resposta = status.cd_resposta
	lote.descricao_resposta = "\n".join(
		[status.desc_resposta] + [f"{o.codigo}: {o.descricao}" for o in status.ocorrencias]
	)
	lote.save(ignore_permissions=True)
	frappe.db.commit()


def _resumo(lote) -> dict:
	"""O que a tela mostra, contando os eventos aceitos e os recusados."""
	return {
		"situacao": lote.situacao,
		"protocolo": lote.protocolo_envio,
		"codigo": lote.codigo_resposta,
		"descricao": lote.descricao_resposta,
		"eventos": len(lote.eventos),
		"aceitos": sum(1 for linha in lote.eventos if linha.nr_recibo),
		"recusados": sum(1 for linha in lote.eventos if linha.codigo_resposta and not linha.nr_recibo),
	}


@frappe.whitelist(methods=["POST"])
def transmitir_lote_esocial(name: str) -> dict:
	"""Envia ao eSocial o lote `name`, já montado e assinado, e grava o retorno.

	Devolve o resumo do lote. Se o eSocial receber e não decidir a tempo, devolve "Em
	processamento": não é erro, e o caminho é consultar depois."""
	# `for_update`: dois cliques ao mesmo tempo enviariam o lote duas vezes.
	lote = frappe.get_doc("Lote eSocial", name, for_update=True)
	lote.check_permission("write")

	if (lote.get("protocolo_envio") or "").strip():
		frappe.throw(_("O lote {0} já foi transmitido. Consulte o processamento.").format(name))

	xml = (lote.get("xml_enviado") or "").strip()

	if not xml:
		frappe.throw(_("O lote {0} não tem XML montado — não há o que transmitir.").format(name))

	def ao_receber(protocolo: str) -> None:
		lote.protocolo_envio = protocolo
		lote.enviado_em = now_datetime()
		lote.situacao = SITUACAO_EM_PROCESSAMENTO
		lote.save(ignore_permissions=True)
		frappe.db.commit()

	with _transporte(lote) as transporte:
		try:
			resultado = transporte.enviar(xml, ao_receber=ao_receber)
		except LoteRecusado as e:
			_gravar_recusa(lote, e.status)
			frappe.throw(
				_("O eSocial recusou o lote ({0}): {1}").format(lote.codigo_resposta, lote.descricao_resposta)
			)
		except Exception:
			if not lote.protocolo_envio:
				raise

			# Recebido, mas a consulta falhou ou o eSocial não decidiu a tempo.
			frappe.log_error(title=f"eSocial: consulta do lote {name}")

			return _resumo(lote)

	_gravar_retorno(lote, resultado)

	return _resumo(lote)


@frappe.whitelist(methods=["POST"])
def consultar_lote_esocial(name: str) -> dict:
	"""Consulta o processamento de um lote já enviado, **sem** reenviá-lo."""
	lote = frappe.get_doc("Lote eSocial", name)
	lote.check_permission("write")

	protocolo = (lote.get("protocolo_envio") or "").strip()

	if not protocolo:
		frappe.throw(_("O lote {0} não tem protocolo de envio — não foi transmitido ainda.").format(name))

	with _transporte(lote) as transporte:
		resultado = transporte.consultar(protocolo)

	lote.tentativas_de_consulta = (lote.get("tentativas_de_consulta") or 0) + 1
	_gravar_retorno(lote, resultado)

	return _resumo(lote)
