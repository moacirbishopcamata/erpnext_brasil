# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que aconteceu com cada número de uma série fiscal — lido de `Transmissao Fiscal`.

Dois consumidores: o relatório `Lacunas de Numeracao` e a ação de inutilizar faixa. Ficam aqui, juntos, para que
os dois enxerguem os mesmos números fechados — se divergissem, o relatório apontaria como candidato um número que
a ação recusaria (ou o contrário).

O número vem da **chave de acesso**: a transmissão não tem campo próprio para ele.
"""

import frappe

from erpnext_brasil.fiscal.contingencia_nfce import SituacaoDaPrimeiraNota
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_AUTORIZADO, SITUACAO_PENDENTE
from erpnext_brasil.fiscal.relatorio_numeracao import DESFECHOS_QUE_FECHAM, EM_CONTINGENCIA

__all__ = ["faixas_inutilizadas", "numeros_fechados", "situacoes_por_numero", "situacoes_por_serie"]


def situacoes_por_serie(company: str) -> dict[tuple[str, int], dict[int, set[str]]]:
	"""`{(modelo, série): {número: {situações}}}` das autorizações da empresa, numa leitura só.

	Chave ilegível não entra: o `DocType` já valida a chave."""
	registros = frappe.get_all(
		"Transmissao Fiscal",
		filters={"company": company, "tipo": "Autorização", "chave_acesso": ["is", "set"]},
		fields=["chave_acesso", "situacao"],
		limit_page_length=0,
	)
	registros += _da_contingencia(company)
	resultado: dict[tuple[str, int], dict[int, set[str]]] = {}

	for registro in registros:
		try:
			chave = ler_chave(registro.chave_acesso)
		except ValueError:
			continue

		da_serie = resultado.setdefault((chave.modelo, int(chave.serie)), {})
		da_serie.setdefault(int(chave.numero), set()).add(registro.situacao)

	return resultado


def situacoes_por_numero(company: str, modelo: str, serie: str) -> dict[int, set[str]]:
	"""`{número: {situações}}` das autorizações de uma série."""
	return situacoes_por_serie(company).get((modelo, int(serie)), {})


def _da_contingencia(company: str) -> list:
	"""As duas notas de cada `Pendencia Nfce`: a do cupom e a primeira, quando se soube que ela consta na SEFAZ."""
	consta = (SituacaoDaPrimeiraNota.CANCELAR.value, SituacaoDaPrimeiraNota.RESOLVIDA.value)
	notas = []

	for pendencia in frappe.get_all(
		"Pendencia Nfce",
		filters={"company": company},
		fields=["chave_acesso", "chave_primeira", "primeira_nota"],
		limit_page_length=0,
	):
		notas.append(frappe._dict(chave_acesso=pendencia.chave_acesso, situacao=EM_CONTINGENCIA))

		if pendencia.primeira_nota in consta:
			notas.append(frappe._dict(chave_acesso=pendencia.chave_primeira, situacao="Autorizado"))

	return notas


def faixas_inutilizadas(numeracao: str) -> tuple[tuple[int, int], ...]:
	"""Faixas que a SEFAZ aceitou inutilizar nesta série (`Numeracao Fiscal`)."""
	return _faixas(numeracao, SITUACAO_AUTORIZADO)


def faixas_pendentes(numeracao: str) -> tuple[tuple[int, int], ...]:
	"""Faixas cuja inutilização ficou sem resposta: podem ter sido aceitas, e ninguém sabe."""
	return _faixas(numeracao, SITUACAO_PENDENTE)


def _faixas(numeracao: str, situacao: str) -> tuple[tuple[int, int], ...]:
	registros = frappe.get_all(
		"Transmissao Fiscal",
		filters={
			"documento_tipo": "Numeracao Fiscal",
			"documento": numeracao,
			"tipo": "Inutilização",
			"situacao": situacao,
		},
		fields=["numero_inicial", "numero_final"],
		limit_page_length=0,
	)

	return tuple((r.numero_inicial, r.numero_final) for r in registros)


def numeros_fechados(company: str, modelo: str, serie: str, numeracao: str) -> set[int]:
	"""Números que já têm desfecho (autorizado, denegado, cancelado) ou já foram inutilizados."""
	fechados = {
		numero
		for numero, situacoes in situacoes_por_numero(company, modelo, serie).items()
		if situacoes & DESFECHOS_QUE_FECHAM
	}

	for inicio, fim in faixas_inutilizadas(numeracao):
		fechados.update(range(inicio, fim + 1))

	return fechados
