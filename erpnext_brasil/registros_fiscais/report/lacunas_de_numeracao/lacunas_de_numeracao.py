# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Script Report "Lacunas de Numeracao": cruza `Numeracao Fiscal` (até onde se consumiu) com `Transmissao Fiscal`
(o que aconteceu com cada número) e delega ao cálculo puro. O número vem da **chave de acesso** da transmissão."""

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.numeracao import MODELO_DPS
from erpnext_brasil.fiscal.relatorio_numeracao import faixas_sem_desfecho
from erpnext_brasil.integracao.filtro_de_relatorio import empresa_do_relatorio
from erpnext_brasil.integracao.serie_fiscal import faixas_inutilizadas, faixas_pendentes, situacoes_por_serie


def _colunas() -> list[dict]:
	return [
		{"fieldname": "modelo", "label": _("Modelo"), "fieldtype": "Data", "width": 70},
		{"fieldname": "serie", "label": _("Série"), "fieldtype": "Data", "width": 70},
		{"fieldname": "inicio", "label": _("De"), "fieldtype": "Int", "width": 100},
		{"fieldname": "fim", "label": _("Até"), "fieldtype": "Int", "width": 100},
		{"fieldname": "quantidade", "label": _("Quantidade"), "fieldtype": "Int", "width": 100},
		{"fieldname": "motivo", "label": _("Motivo"), "fieldtype": "Data", "width": 170},
	]


def execute(filters=None):
	"""Entrada do Script Report: colunas, faixas sem desfecho e o aviso de como ler o resultado."""
	filtros = frappe._dict(filters or {})

	company = empresa_do_relatorio(filtros)
	primeiro = max(frappe.utils.cint(filtros.get("primeiro_numero")), 1)
	series = frappe.get_all(
		"Numeracao Fiscal",
		# A inutilização de faixa é da SEFAZ. O desfecho da DPS está em `Transmissao Nfse`, que este relatório não lê, e
		# toda NFS-e apareceria como número perdido.
		filters={"company": company, "modelo": ["!=", MODELO_DPS]},
		fields=["name", "modelo", "serie", "ultimo_numero"],
		order_by="modelo, serie",
		limit_page_length=0,
	)
	situacoes = situacoes_por_serie(company)
	linhas = []

	for serie in series:
		ultimo = int(serie.ultimo_numero or 0)

		for faixa in faixas_sem_desfecho(
			ultimo,
			situacoes.get((serie.modelo, int(serie.serie)), {}),
			primeiro,
			inutilizadas=faixas_inutilizadas(serie.name),
			pendentes=faixas_pendentes(serie.name),
		):
			linhas.append({"modelo": serie.modelo, "serie": serie.serie, **faixa})

	aviso = _(
		"Candidatas à inutilização: faixas já inutilizadas pelo app não aparecem. Inutilização pendente "
		"ficou sem resposta da SEFAZ: repita a mesma faixa na tela da série. Número usado em outro sistema aparece "
		"como sem registro: use o filtro do primeiro número para deixá-lo de fora."
	)

	return _colunas(), linhas, aviso
