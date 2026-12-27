# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Venda do caixa → árvore `NFe` modelo 65. Irmão de `nfe_documento`, de quem reusa emitente e itens.

Atende o `Sales Invoice` com `is_pos`, que é o que o caixa do ERPNext 16 gera de fábrica, e o `POS Invoice`, do modo
opcional. Os dois têm os mesmos campos, nativos e do app.

O que a NF-e exige do usuário e aqui é **fato da operação**: venda presencial no balcão não tem frete (`modFrete=9`),
é interna e a consumidor final. Por isso o caixa não precisa preencher esses campos. Se o documento afirmar o
contrário (frete informado, cliente contribuinte), a emissão recusa em vez de contrariá-lo.
"""

from datetime import datetime
from decimal import Decimal

import frappe

from erpnext_brasil.fiscal.codigos.uf import codigo_da_uf
from erpnext_brasil.fiscal.documento.nfce import NAO_CONTRIBUINTE, SEM_FRETE, conferir_nfce
from erpnext_brasil.fiscal.documento.nfe import (
	MODELO_NFCE,
	TIPO_EMISSAO_NORMAL,
	TIPO_EMISSAO_OFFLINE,
	Destinatario,
	Identificacao,
	NFeInvalida,
	montar_infnfe,
	montar_nfe,
	sortear_codigo_numerico,
)
from erpnext_brasil.fiscal.documento.pagamento import montar_pag
from erpnext_brasil.fiscal.documento.produto import montar_totais
from erpnext_brasil.fiscal.documento.transporte import montar_transp
from erpnext_brasil.integracao.informacoes_complementares import infadic_do_documento
from erpnext_brasil.integracao.itens_da_nota import itens_do_documento
from erpnext_brasil.integracao.nfe_documento import emitente_da_empresa
from erpnext_brasil.integracao.regime_ibs_cbs import emitente_com_regime_ibs_cbs
from erpnext_brasil.integracao.transporte_pagamento import pagamento_do_modo
from erpnext_brasil.setup.custom_fields import INDICADOR_IE_POR_ROTULO, MODALIDADES_FRETE

__all__ = ["CAMPO_DO_NUMERO", "montar_nfce_do_documento", "pag_do_caixa"]

CAMPO_DO_NUMERO = "br_numero_nfce"
"""Separado de `br_numero_nfe`: as séries são contadores diferentes, e uma NFC-e recusada seguida de NF-e da mesma
venda levaria o número de uma série para a outra."""

NATUREZA_PADRAO = "Venda ao consumidor"

CARTOES = ("03", "04")


def pag_do_caixa(doc) -> dict:
	"""O grupo `pag` com o que o caixa **recebeu** (tabela `payments`) e o troco.

	Cartão leva `card` com `tpIntegra=2` (não integrado), exigido pela rejeição 391: este app não fala com a
	maquininha, então a resposta é sempre essa.
	"""
	pagamentos = []

	for linha in doc.get("payments") or []:
		valor = Decimal(str(linha.get("amount") or 0))

		if not valor:
			continue  # O caixa lista todas as formas do perfil, inclusive as não usadas.

		pagamento = pagamento_do_modo(linha.get("mode_of_payment"), valor)

		if pagamento["forma"] in CARTOES:
			pagamento["cartao"] = {}

		pagamentos.append(pagamento)

	if not pagamentos:
		raise NFeInvalida(f"{doc.doctype} {doc.name} não tem pagamento recebido no caixa", "payments")

	return montar_pag(pagamentos, troco=Decimal(str(doc.get("change_amount") or 0)))


def _consumidor(doc) -> Destinatario | None:
	"""O consumidor, se o cadastro tiver CPF ou CNPJ. Cliente de balcão sem documento é não identificado.

	Sem endereço, de propósito: ele só é exigido fora da venda presencial.
	"""
	indicador = INDICADOR_IE_POR_ROTULO.get(doc.get("br_indicador_ie") or "", NAO_CONTRIBUINTE)
	parte = frappe.get_cached_doc("Customer", doc.customer)
	documento = "".join(c for c in str(parte.get("tax_id") or "") if c.isalnum())

	if not documento and indicador == NAO_CONTRIBUINTE:
		return None

	return Destinatario(
		nome=parte.get("customer_name"),
		indicador_ie=indicador,
		cnpj_cpf=documento,
		inscricao_estadual=str(parte.get("br_inscricao_estadual") or "").strip(),
	)


def montar_nfce_do_documento(
	doc, serie: str, ambiente: str, agora: datetime, contingencia: str = "", codigo_numerico: str = ""
) -> dict:
	"""A árvore `NFe` modelo 65, conferida e **ainda não assinada**. O QR Code entra depois da assinatura.

	`contingencia` é a justificativa da emissão off-line; vazia, a emissão é a normal. `codigo_numerico` só é passado para
	repetir a chave de uma nota já emitida; vazio, é sorteado.
	"""
	emitente, endereco = emitente_da_empresa(doc.company)
	emitente = emitente_com_regime_ibs_cbs(emitente, doc.company, agora.date())
	itens, produtos, apuracao = itens_do_documento(doc, agora, MODELO_NFCE)
	numero = str(doc.get(CAMPO_DO_NUMERO) or "")

	arvore = montar_nfe(
		montar_infnfe(
			identificacao=Identificacao(
				uf=codigo_da_uf(endereco["UF"]),
				municipio_fato_gerador=endereco["cMun"],
				natureza_operacao=doc.get("br_natureza_operacao") or NATUREZA_PADRAO,
				serie=serie,
				numero=numero,
				codigo_numerico=codigo_numerico or sortear_codigo_numerico(numero),
				emissao=agora,
				modelo=MODELO_NFCE,
				ambiente="1" if ambiente == "producao" else "2",
				consumidor_final="1",
				tipo_emissao=TIPO_EMISSAO_OFFLINE if contingencia else TIPO_EMISSAO_NORMAL,
				contingencia_desde=agora if contingencia else None,
				justificativa_contingencia=contingencia,
			),
			emitente=emitente,
			destinatario=_consumidor(doc),
			itens=itens,
			totais=montar_totais(apuracao.itens, produtos),
			transp=montar_transp(MODALIDADES_FRETE.get(doc.get("br_modalidade_frete") or "", SEM_FRETE)),
			pag=pag_do_caixa(doc),
			infadic=infadic_do_documento(doc),
		)
	)
	conferir_nfce(arvore)

	return arvore
