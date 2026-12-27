# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Emissão on-line da NFC-e de uma venda do caixa.

Não é um segundo caminho de emissão: assinatura, envio, registro e tratamento da recusa são os de `emissao_nfe`
(`concluir_emissao`). Aqui fica só o que é da NFC-e: quem pode emitir, a série própria e o QR Code.

Síncrona, e não pela fila como a NF-e: o consumidor espera o cupom na frente do caixa.

Se a SEFAZ não responder e a empresa tiver ligado a contingência, a nota sai off-line por `contingencia_nfce`. Desligada
(o padrão), a venda continua gravada e a emissão falha com erro. Depois de falhas seguidas, o disjuntor manda a venda
direto para a contingência, sem esperar pela SEFAZ. O cupom impresso é de `cupom_nfce`.
"""

from functools import partial

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.consulta_nfce import url_chave, url_qrcode
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE
from erpnext_brasil.fiscal.documento.porta import RespostaTransmissao
from erpnext_brasil.fiscal.documento.qrcode_nfce import (
	anexar_infnfesupl,
	montar_infnfesupl,
	montar_qrcode_online,
)
from erpnext_brasil.fiscal.documento.situacao_fiscal import FAMILIA_NFE
from erpnext_brasil.integracao.certificado_a1 import ambiente_sefaz_da_empresa
from erpnext_brasil.integracao.configuracao_fiscal import csc_da_empresa, serie_padrao
from erpnext_brasil.integracao.contingencia_nfce import (
	contingencia_atende,
	contingencia_habilitada,
	emitir_em_contingencia,
)
from erpnext_brasil.integracao.disjuntor_sefaz import anotar_resposta, vale_tentar
from erpnext_brasil.integracao.documento_corrigido import recusar_segunda_nota
from erpnext_brasil.integracao.emissao_nfe import (
	concluir_emissao,
	gravar_desfecho,
	recusar_consolidada,
	recusar_fatura_de_transporte,
	recusar_ja_emitido,
	retomar_nota,
)
from erpnext_brasil.integracao.fila_fiscal import esta_na_fila
from erpnext_brasil.integracao.guarda_de_relogio import garantir_relogio_confiavel
from erpnext_brasil.integracao.informacoes_complementares import conferir_informacoes_complementares
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.nfce_documento import CAMPO_DO_NUMERO, montar_nfce_do_documento
from erpnext_brasil.integracao.numeracao_fiscal import numero_do_documento
from erpnext_brasil.integracao.tentativa_fiscal import travar_documento

__all__ = ["emitir_nfce"]

VENDAS_DO_CAIXA = ("Sales Invoice", "POS Invoice")
"""O que o caixa grava: `Sales Invoice` de fábrica, ou `POS Invoice` conforme `POS Settings`."""

SEM_TENTAR = "A SEFAZ não respondeu às emissões anteriores, e esta saiu direto em contingência."


def _conferir_venda(doc) -> None:
	"""As recusas que dependem do documento do ERPNext, antes de consumir número."""
	# A cancelada passa: a nota dela pode ter ficado sem resposta. Nota nova, `recusar_segunda_nota` não deixa.
	if doc.docstatus == 0:
		frappe.throw(_("A venda {0} precisa estar enviada para emitir a NFC-e.").format(doc.name))

	if not doc.get("is_pos") or doc.get("is_return"):
		frappe.throw(_("A NFC-e é só da venda feita no caixa. Para {0}, emita NF-e.").format(doc.name))

	# Compra pública leva empenho e, em 2027, o redutor de IBS/CBS: grupos que só a NF-e deste app monta.
	if doc.get("br_ente_publico"):
		frappe.throw(_("A venda {0} é para ente público: emita NF-e.").format(doc.name))

	recusar_consolidada(doc)
	recusar_ja_emitido(doc)

	if esta_na_fila(doc.doctype, doc.name):
		frappe.throw(_("A venda {0} já tem uma NF-e na fila de transmissão.").format(doc.name))


def _dispensa_a_tentativa(doc, ambiente: str) -> bool:
	"""O disjuntor está aberto e esta venda pode ir direto para a contingência?

	A que já tem número foi transmitida antes: a contingência lhe daria outro, e o primeiro ficaria sem desfecho.
	"""
	return (
		not doc.get(CAMPO_DO_NUMERO)
		and contingencia_atende(doc.company)
		and not vale_tentar(doc.company, ambiente)
	)


@frappe.whitelist(methods=["POST"])
def emitir_nfce(name: str, doctype: str = "Sales Invoice") -> dict:
	"""Monta, assina, transmite e registra a NFC-e da venda `name`, feita no caixa.

	`doctype` é um de `VENDAS_DO_CAIXA`. O `POS Invoice` pode ser emitido antes ou depois do fechamento do caixa.

	Devolve `{"situacao", "chave_acesso", "protocolo", "registro"}`, como `emitir_nfe`. Em contingência, `situacao` é
	"Em contingência", o protocolo vem vazio e `registro` é a `Pendencia Nfce`.
	"""
	garantir_relogio_confiavel()

	if doctype not in VENDAS_DO_CAIXA:
		frappe.throw(_("A NFC-e não sai de {0}.").format(_(doctype)))

	# Com trava: dois cliques no caixa são duas requisições. A segunda espera e já encontra a chave gravada.
	doc = travar_documento(doctype, name)
	doc.check_permission("submit")
	_conferir_venda(doc)

	ambiente = ambiente_sefaz_da_empresa(doc.company)
	serie = serie_padrao(doc.company, MODELO_NFCE)
	# Lido antes de alocar número: sem CSC não há QR Code, e sem QR Code a SEFAZ recusa.
	csc_id, csc = csc_da_empresa(doc.company)
	contingencia = None

	if contingencia_habilitada(doc.company):
		contingencia = partial(emitir_em_contingencia, doc, serie, ambiente, (csc_id, csc))

	anotar = partial(anotar_resposta, doc.company, ambiente)
	anterior = retomar_nota(doc, MODELO_NFCE, ambiente, "NFC-e")

	if anterior:
		return gravar_desfecho(doc, anterior, "NFC-e", contingencia, anotar)

	recusar_segunda_nota(doc, FAMILIA_NFE, ambiente)
	recusar_fatura_de_transporte(doc)
	conferir_informacoes_complementares(doc)

	if contingencia and _dispensa_a_tentativa(doc, ambiente):
		return contingencia("", RespostaTransmissao(codigo="", mensagem=_(SEM_TENTAR)))

	instante = instante_de_emissao()
	numero_do_documento(doc, MODELO_NFCE, serie, campo=CAMPO_DO_NUMERO)

	arvore = montar_nfce_do_documento(doc, serie=serie, ambiente=ambiente, agora=instante.momento)
	inf = arvore["NFe"]["infNFe"]
	uf = inf["emit"]["enderEmit"]["UF"]
	qrcode = montar_qrcode_online(
		inf["@Id"].removeprefix("NFe"), inf["ide"]["tpAmb"], csc_id, csc, url_qrcode(uf, ambiente)
	)
	suplemento = montar_infnfesupl(qrcode, url_chave(uf, ambiente))

	return concluir_emissao(
		doc,
		arvore,
		ambiente,
		instante,
		# Depois de assinar: `infNFeSupl` fica fora do que a assinatura cobre.
		ao_assinar=lambda assinada: anexar_infnfesupl(assinada, suplemento),
		sigla="NFC-e",
		ao_faltar_resposta=contingencia,
		ao_responder=anotar,
	)
