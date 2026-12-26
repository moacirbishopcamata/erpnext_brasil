# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os dados do transporte ferroviário: da `Sales Invoice`, para o CT-e, e do `Shipment`, para o MDF-e.

Só traduz. O que falta ou é inválido segue como está, e a montagem o recusa nomeando o dado (`fiscal/cte_ferroviario.py` e
`fiscal/mdfe_ferroviario.py`). A exceção é o endereço da ferrovia envolvida, que sai do cadastro do fornecedor: a falta dele
é recusada aqui, com o nome do cadastro a corrigir.

Os dados do tráfego mútuo só são lidos nesse tráfego: trocado o tipo, os campos somem da tela e continuam preenchidos.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import frappe

from erpnext_brasil.fiscal.cte_ferroviario import (
	TRAFEGO_MUTUO,
	FerroviaEnvolvida,
	FerroviarioCte,
	TrafegoMutuo,
)
from erpnext_brasil.fiscal.mdfe_ferroviario import FerroviarioMdfe, Vagao
from erpnext_brasil.integracao.leitura_do_modal import codigo, decimal, texto
from erpnext_brasil.integracao.partes_da_nota import _grupo_endereco, endereco_vinculado
from erpnext_brasil.setup.campos_ferroviario import FERROVIA_POR_ROTULO, TRAFEGO_POR_ROTULO

__all__ = ["ferroviario_do_cte", "ferroviario_do_mdfe"]


def ferroviario_do_cte(doc) -> FerroviarioCte:
	tipo = codigo(doc.get("br_tipo_trafego"), TRAFEGO_POR_ROTULO)

	return FerroviarioCte(
		tipo_trafego=tipo,
		fluxo=texto(doc.get("br_fluxo_ferroviario")),
		trafego_mutuo=_trafego_mutuo(doc) if tipo == TRAFEGO_MUTUO else None,
	)


def ferroviario_do_mdfe(shipment) -> FerroviarioMdfe:
	return FerroviarioMdfe(
		prefixo=texto(shipment.get("br_prefixo_trem")),
		liberacao=_no_fuso(shipment.get("br_liberacao_trem")),
		estacao_origem=texto(shipment.get("br_estacao_origem")),
		estacao_destino=texto(shipment.get("br_estacao_destino")),
		vagoes=tuple(
			Vagao(
				serie=texto(linha.serie),
				numero=texto(linha.numero),
				tipo=texto(linha.tipo),
				posicao=linha.posicao or "",
				peso_base_calculo=decimal(linha.peso_base_calculo),
				peso_real=decimal(linha.peso_real),
				tonelada_util=decimal(linha.tonelada_util),
			)
			for linha in shipment.get("br_vagoes") or ()
		),
	)


def _trafego_mutuo(doc) -> TrafegoMutuo:
	return TrafegoMutuo(
		responsavel_faturamento=codigo(doc.get("br_responsavel_faturamento"), FERROVIA_POR_ROTULO),
		ferrovia_emitente=codigo(doc.get("br_ferrovia_emitente"), FERROVIA_POR_ROTULO),
		valor_frete=decimal(doc.get("br_frete_trafego_mutuo")),
		chave_cte_origem=texto(doc.get("br_chave_cte_origem")),
		ferrovias=tuple(_ferrovia(linha) for linha in doc.get("br_ferrovias") or ()),
	)


def _ferrovia(linha) -> FerroviaEnvolvida:
	fornecedor = frappe.get_cached_doc("Supplier", linha.ferrovia)

	return FerroviaEnvolvida(
		nome=texto(fornecedor.supplier_name),
		endereco=_grupo_endereco(
			endereco_vinculado("Supplier", fornecedor.name), f"endereço do Supplier {fornecedor.name}"
		),
		cnpj=texto(fornecedor.get("tax_id")),
		sem_cnpj=bool(linha.sem_cnpj),
		codigo_interno=texto(linha.codigo_interno),
		inscricao_estadual=texto(fornecedor.get("br_inscricao_estadual")),
	)


def _no_fuso(momento) -> datetime | None:
	"""O Frappe guarda a data e hora sem fuso, na hora do site; o leiaute exige o deslocamento."""
	if not momento:
		return None

	return frappe.utils.get_datetime(momento).replace(
		microsecond=0, tzinfo=ZoneInfo(frappe.utils.get_system_timezone())
	)
