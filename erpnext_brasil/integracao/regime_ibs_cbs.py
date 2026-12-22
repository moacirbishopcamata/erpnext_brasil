# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O regime de IBS e CBS da empresa, do cadastro à venda e à nota. A regra está em `ibs_cbs_do_simples.py`."""

from dataclasses import replace
from datetime import date

import frappe
from frappe.utils import getdate

from erpnext_brasil.fiscal.documento.nfe import Emitente
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import (
	ATIVIDADES_DO_ANEXO_I,
	Composicao,
	composicao_do_regime,
)
from erpnext_brasil.fiscal.impostos.transicao_reforma import ano_de_regime
from erpnext_brasil.setup.custom_fields import CRT_POR_REGIME, TIPO_DO_REGIME_IBS_CBS

__all__ = [
	"completar_aliquotas_do_simples",
	"composicao_da_empresa",
	"emitente_com_regime_ibs_cbs",
	"tipo_do_regime_ibs_cbs",
]

ALIQUOTAS_DO_SIMPLES = ("br_aliquota_ibs_sn", "br_aliquota_cbs_sn")


def tipo_do_regime_ibs_cbs(company: str) -> str:
	"""`tpRegimeIBSCBS`, ou vazio na empresa que não o informa."""
	return TIPO_DO_REGIME_IBS_CBS.get(frappe.get_cached_value("Company", company, "br_regime_ibs_cbs"), "")


def composicao_da_empresa(company: str, data: date) -> Composicao:
	"""Os grupos de IBS e CBS que a nota da empresa leva na data."""
	crt = CRT_POR_REGIME.get(frappe.get_cached_value("Company", company, "br_regime_tributario"), "")

	return composicao_do_regime(crt, tipo_do_regime_ibs_cbs(company), ano_de_regime(data))


def emitente_com_regime_ibs_cbs(emitente: Emitente, company: str, data: date) -> Emitente:
	"""O emitente com `tpRegimeIBSCBS`, que só existe na nota depois do início da cobrança."""
	if not composicao_da_empresa(company, data).atividade:
		return emitente

	return replace(emitente, regime_ibs_cbs=tipo_do_regime_ibs_cbs(company))


def completar_aliquotas_do_simples(doc) -> None:
	"""Alíquotas efetivas do mês nas linhas que não têm nenhuma, para ficarem gravadas na venda.

	As da empresa são do Anexo I. Atividade do Anexo II tem outra repartição e precisa ser informada na linha.
	"""
	if not composicao_da_empresa(doc.company, getdate(doc.get("posting_date"))).simples:
		return

	aliquotas = frappe.get_cached_value("Company", doc.company, ALIQUOTAS_DO_SIMPLES, as_dict=True)

	for linha in doc.get("items", []):
		atividade = str(linha.get("br_atividade_sn") or ATIVIDADES_DO_ANEXO_I[0])[:2]

		if atividade in ATIVIDADES_DO_ANEXO_I and not any(linha.get(campo) for campo in ALIQUOTAS_DO_SIMPLES):
			linha.update(aliquotas)
