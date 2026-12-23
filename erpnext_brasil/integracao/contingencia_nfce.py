# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Emite a NFC-e em contingência off-line quando a SEFAZ não respondeu à emissão normal.

Quem decide se cabe contingência é `fiscal/contingencia_nfce.py`; quem autoriza depois é `fila_nfce.py`. Aqui fica o
meio: número novo, nota remontada e assinada com `tpEmis=9`, QR Code off-line e a `Pendencia Nfce` que a guarda.

A pendência é gravada **junto** com a nota, e se ela falhar a emissão falha. É o contrário do que a tarefa 5.2 previa,
de propósito: um cupom entregue sem registro nunca seria transmitido, e ninguém saberia. A venda já está gravada, e
só a emissão precisa ser repetida.
"""

from decimal import Decimal

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import (
	DOCUMENTO_CONTINGENCIA_INDISPONIVEL_PARA_PESSOA_FISICA,
	formatar,
)
from erpnext_brasil.fiscal.contingencia_nfce import Acao, Resultado, SituacaoDaPrimeiraNota, decidir
from erpnext_brasil.fiscal.documento.consulta_nfce import url_chave, url_qrcode
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE
from erpnext_brasil.fiscal.documento.qrcode_nfce import (
	anexar_infnfesupl,
	montar_infnfesupl,
	montar_qrcode_offline,
)
from erpnext_brasil.fiscal.documento.serializacao import para_json
from erpnext_brasil.fiscal.validators import limpar
from erpnext_brasil.integracao.emissao_nfe import assinar_nota
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.nfce_documento import CAMPO_DO_NUMERO, montar_nfce_do_documento
from erpnext_brasil.integracao.numeracao_fiscal import numero_do_documento

__all__ = [
	"DOCTYPE",
	"JUSTIFICATIVA",
	"SITUACAO_CONTINGENCIA",
	"assinar_em_contingencia",
	"contingencia_atende",
	"contingencia_habilitada",
	"emitir_em_contingencia",
]

DOCTYPE = "Pendencia Nfce"
SITUACAO_CONTINGENCIA = "Em contingência"
JUSTIFICATIVA = "SEFAZ sem resposta na transmissão da NFC-e"
JUSTIFICATIVA_SEM_TENTAR = "SEFAZ sem resposta nas transmissões anteriores da NFC-e"

_PONTO_DE_VOLTA = "contingencia_nfce"
_DIGITOS_DO_CPF = 11


def contingencia_habilitada(company: str) -> bool:
	"""A empresa ligou a contingência? Desligada de fábrica: só se liga com alguém para acompanhar as pendências."""
	return bool(frappe.get_cached_value("Company", company, "br_contingencia_nfce"))


def contingencia_atende(company: str) -> bool:
	"""A contingência não serve ao emitente com CPF."""
	cpf = len(limpar(frappe.get_cached_value("Company", company, "tax_id") or "")) == _DIGITOS_DO_CPF

	return decidir(Resultado.SEM_RESPOSTA, emitente_pessoa_fisica=cpf) is Acao.CONTINGENCIAR


def _recusar_pessoa_fisica(company: str) -> None:
	if not contingencia_atende(company):
		frappe.throw(
			formatar(
				DOCUMENTO_CONTINGENCIA_INDISPONIVEL_PARA_PESSOA_FISICA,
				_("A SEFAZ não respondeu, e a contingência da NFC-e não atende emitente com CPF."),
			)
		)


def emitir_em_contingencia(
	doc, serie: str, ambiente: str, csc: tuple[str, str], chave_primeira: str, resposta
) -> dict:
	"""Emite a venda `doc` em contingência.

	`chave_primeira` é a da nota normal que ficou sem resposta; vazia, a SEFAZ nem foi procurada (disjuntor aberto).
	"""
	frappe.db.savepoint(_PONTO_DE_VOLTA)

	try:
		_recusar_pessoa_fisica(doc.company)
		pendencia = _emitir(doc, serie, ambiente, csc, chave_primeira, resposta)
	except Exception:
		# Só a contingência se desfaz. O registro da primeira nota fica: ela pode ter chegado à SEFAZ.
		frappe.db.rollback(save_point=_PONTO_DE_VOLTA)
		frappe.db.commit()
		raise

	# Antes de responder ao caixa: a partir daqui o cupom pode ser entregue.
	frappe.db.commit()

	return {
		"situacao": SITUACAO_CONTINGENCIA,
		"chave_acesso": pendencia.chave_acesso,
		"protocolo": "",
		"registro": pendencia.name,
	}


def _emitir(doc, serie: str, ambiente: str, csc: tuple[str, str], chave_primeira: str, resposta):
	instante = instante_de_emissao()
	justificativa = JUSTIFICATIVA if chave_primeira else JUSTIFICATIVA_SEM_TENTAR
	primeira_nota = SituacaoDaPrimeiraNota.A_CONSULTAR if chave_primeira else SituacaoDaPrimeiraNota.NAO_HOUVE

	# Número novo: o Ajuste SINIEF 19/16 (cl. 11ª, § 2º, I) veda reusar em contingência o já transmitido como normal.
	doc.db_set(CAMPO_DO_NUMERO, "", update_modified=False)
	numero_do_documento(doc, MODELO_NFCE, serie, campo=CAMPO_DO_NUMERO)

	arvore = montar_nfce_do_documento(
		doc, serie=serie, ambiente=ambiente, agora=instante.momento, contingencia=justificativa
	)
	chave = arvore["NFe"]["infNFe"]["@Id"].removeprefix("NFe")
	nota = assinar_em_contingencia(arvore, doc.company, ambiente, csc, instante.momento)
	pendencia = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"chave_acesso": chave,
			"tipo_documento": doc.doctype,
			"documento": doc.name,
			"company": doc.company,
			"ambiente": ambiente,
			"emitida_em": instante.momento.replace(tzinfo=None, microsecond=0),
			"nota": para_json(nota),
			"chave_primeira": chave_primeira,
			"primeira_nota": primeira_nota.value,
			"codigo_status": resposta.codigo,
			"mensagem": resposta.mensagem,
		}
	)
	pendencia.insert(ignore_permissions=True)
	doc.db_set("br_chave_acesso", chave)

	return pendencia


def assinar_em_contingencia(arvore: dict, company: str, ambiente: str, csc: tuple[str, str], emissao) -> dict:
	"""A nota off-line pronta para guardar: assinada e com o QR Code, que leva o resumo da assinatura."""
	assinada, _pfx, _senha = assinar_nota(arvore, company)
	inf = arvore["NFe"]["infNFe"]
	uf = inf["emit"]["enderEmit"]["UF"]
	qrcode = montar_qrcode_offline(
		inf["@Id"].removeprefix("NFe"),
		inf["ide"]["tpAmb"],
		*csc,
		url_qrcode(uf, ambiente),
		emissao,
		Decimal(inf["total"]["ICMSTot"]["vNF"]),
		assinada["NFe"]["Signature"]["SignedInfo"]["Reference"]["DigestValue"],
	)

	return anexar_infnfesupl(assinada, montar_infnfesupl(qrcode, url_chave(uf, ambiente)))
