# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Emite a NFS-e de uma `Sales Invoice` de serviços pelo emissor nacional.

A montagem é de `dps_documento.py`; a garantia de uma nota só, de `transmissao_nfse.py`. Aqui ficam a permissão, a ordem
e o que o usuário lê.

- **Permissão antes de qualquer leitura**, inclusive a do relógio e a trava.
- **As recusas ficam dentro da montagem.** Assim uma fatura já autorizada devolve a nota, e um envio sem desfecho é
  consultado, mesmo que o cadastro tenha mudado desde então.
- **O número é alocado por último**, e uma recusa o devolve no `rollback`. Depois do envio ele é da fatura, e a
  repetição o reaproveita: DPS rejeitada não existe na Sefin.
- **Rejeição e falta de resposta viram erro só depois** de o registro estar confirmado no banco.

Estado de verificação: exercitada por `tests_bench/test_emissao_nfse.py`, com a Sefin trocada por um duplo. **Não**
testada contra a Sefin: depende do certificado do cliente.
"""

from collections.abc import Callable

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_NFSE_NAO_EMITE, formatar
from erpnext_brasil.fiscal.documento.desfecho_nfse import (
	SITUACAO_AUTORIZADA,
	SITUACAO_CANCELADA,
	SITUACAO_PENDENTE,
)
from erpnext_brasil.fiscal.documento.dps import assinar_dps, montar_dps
from erpnext_brasil.fiscal.documento.numeracao import MODELO_DPS
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.integracao.certificado_a1 import (
	ambiente_sefaz_da_empresa,
	carregar_certificado_da_empresa,
)
from erpnext_brasil.integracao.dps_documento import dados_da_dps
from erpnext_brasil.integracao.emissao_nfe import recusar_consolidada
from erpnext_brasil.integracao.guarda_de_relogio import garantir_relogio_confiavel
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.numeracao_fiscal import numero_do_documento
from erpnext_brasil.integracao.tentativa_fiscal import travar_documento
from erpnext_brasil.integracao.transmissao_nfse import TP_AMB, emitir_dps_uma_vez, registro_da_nota
from erpnext_brasil.integracao.transporte_nfse import TransporteSefinNacional

__all__ = ["abrir_sefin", "com_certificado", "emitir_nfse"]

DOCTYPE = "Sales Invoice"


@frappe.whitelist(methods=["POST"])
def emitir_nfse(name: str) -> dict:
	"""Emite, ou devolve a que já existe: `{"situacao", "chave_acesso", "ambiente", "registro"}`."""
	frappe.has_permission(DOCTYPE, "submit", doc=name, throw=True)
	garantir_relogio_confiavel()

	doc = travar_documento(DOCTYPE, name)
	ambiente = ambiente_sefaz_da_empresa(doc.company)
	registro = emitir_dps_uma_vez(
		doc,
		ambiente,
		lambda: abrir_sefin(doc.company, ambiente, _nao_emite),
		lambda: _montar_assinada(doc, ambiente),
	)

	if registro.situacao != SITUACAO_AUTORIZADA:
		_recusar(registro)

	doc.db_set("br_chave_nfse", registro.chave_acesso)

	return {
		"situacao": registro.situacao,
		"chave_acesso": registro.chave_acesso,
		"ambiente": registro.ambiente,
		"registro": registro.name,
	}


def com_certificado(company: str, criar: Callable, recusar: Callable[[str], None]):
	"""`criar(pfx, senha)`. Certificado ausente, vencido ou ilegível vira recusa, também ao retomar um envio pendente.

	`recusar` recebe o texto e levanta o erro: a emissão e o cancelamento têm códigos diferentes.
	"""
	try:
		return criar(*carregar_certificado_da_empresa(company))
	except ValueError as erro:
		recusar(str(erro))
	except OSError as erro:
		# O texto do erro traz o caminho no servidor: fica no log, e não na tela.
		frappe.logger("erpnext_brasil").error(f"certificado A1 de {company}: {erro}")
		recusar(
			_("O arquivo do certificado A1 de {0} não pôde ser lido. Anexe-o de novo na empresa.").format(
				company
			)
		)


def abrir_sefin(company: str, ambiente: str, recusar: Callable[[str], None]) -> TransporteSefinNacional:
	return com_certificado(
		company, lambda pfx, senha: TransporteSefinNacional(pfx, senha, TP_AMB[ambiente]), recusar
	)


def _montar_assinada(doc, ambiente: str) -> dict:
	_conferir_fatura(doc)
	_recusar_segunda_nota(doc, ambiente)

	assinador = com_certificado(doc.company, AssinadorLocal, _nao_emite)

	# As recusas da montagem e do cadastro são todas `ValueError`, com texto para o usuário.
	try:
		dados = dados_da_dps(doc, TP_AMB[ambiente], instante_de_emissao().momento)
		numero = numero_do_documento(doc, MODELO_DPS, dados.serie, campo="br_numero_dps")
		dps, _identificador = montar_dps(dados, numero)

		return assinar_dps(dps, assinador)
	except ValueError as erro:
		_nao_emite(str(erro))


def _conferir_fatura(doc) -> None:
	recusar_consolidada(doc)

	if doc.docstatus != 1:
		_nao_emite(_("A fatura {0} precisa estar enviada e não cancelada.").format(doc.name))

	if doc.get("is_return"):
		_nao_emite(
			_("{0} é devolução: a NFS-e se cancela por evento, e não por outra nota.").format(doc.name)
		)

	if doc.get("br_natureza_transporte"):
		_nao_emite(_("{0} é fatura de transporte, que emite CT-e.").format(doc.name))

	if doc.get("br_chave_acesso"):
		_nao_emite(
			_("{0} já tem outro documento fiscal, com a chave {1}.").format(doc.name, doc.br_chave_acesso)
		)


def _recusar_segunda_nota(doc, ambiente: str) -> None:
	"""A nota cancelada não é refeita na mesma fatura, e a corrigida espera o cancelamento da nota da original."""
	if registro_da_nota(doc, ambiente, SITUACAO_CANCELADA):
		_nao_emite(
			_("A NFS-e de {0} foi cancelada. Cancele a fatura, corrija-a e emita pela nova.").format(doc.name)
		)

	original = doc.get("amended_from")

	while original:
		anterior = frappe.get_doc(DOCTYPE, original)

		if registro_da_nota(anterior, ambiente, SITUACAO_AUTORIZADA) or registro_da_nota(
			anterior, ambiente, SITUACAO_PENDENTE
		):
			_nao_emite(
				_("{0} corrige {1}, cuja NFS-e não foi cancelada. Cancele a nota de {1} antes.").format(
					doc.name, original
				)
			)

		original = anterior.get("amended_from")


def _nao_emite(mensagem: str) -> None:
	frappe.throw(formatar(DOCUMENTO_NFSE_NAO_EMITE, mensagem), title=_("NFS-e não emitida"))


def _recusar(registro) -> None:
	"""O registro já está confirmado no banco: o erro não o desfaz."""
	mensagem = _("NFS-e: {0} ({1}). Detalhes no registro {2}.")

	if registro.situacao == SITUACAO_PENDENTE:
		mensagem = _(
			"NFS-e sem desfecho: {0} ({1}). A nota pode ter sido autorizada. Repita a operação: antes de enviar de novo, "
			"o sistema consulta a Sefin pelo registro {2}."
		)

	# O texto vem do servidor da Sefin e é mostrado como HTML.
	texto = frappe.utils.escape_html(registro.mensagem or "")
	frappe.throw(
		mensagem.format(texto, registro.codigo or registro.situacao, registro.name),
		title=_("NFS-e não autorizada"),
	)
