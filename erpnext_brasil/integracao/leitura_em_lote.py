# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os documentos de um período com poucas consultas, para a escrituração.

`frappe.get_doc` carrega **todas** as tabelas filhas de cada documento: numa fatura são mais de dez consultas, e a
EFD usa duas dessas tabelas. Num mês com milhares de notas, isso é a maior parte do tempo de geração do arquivo.
Aqui saem uma consulta para os documentos e uma por tabela filha a cada `TAMANHO_DO_BLOCO` documentos.

A fatura que o fechamento do caixa consolida fica de fora: ela repete vendas que já têm documento fiscal, cada uma no
seu `POS Invoice`. Lê-la declararia as mesmas vendas de novo, como uma NF-e que não existe.

Como `get_doc`, não filtra por permissão: quem chama confere antes (`geracao_efd.gerar_efd`).
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator

import frappe

TAMANHO_DO_BLOCO = 500
"""Documentos por consulta às tabelas filhas: limita o tamanho do `IN` e o que fica em memória."""

SEMPRE = ("name", "docstatus")


def _existentes(doctype: str, campos: tuple[str, ...]) -> list[str]:
	"""Só os campos que o DocType tem: `doc.get` de campo ausente devolve `None`, e a consulta daria erro."""
	meta = frappe.get_meta(doctype)

	return [campo for campo in campos if meta.has_field(campo)]


def documentos_do_periodo(
	doctype: str,
	company: str,
	data_inicial: str,
	data_final: str,
	*,
	situacoes: tuple[int, ...],
	campos: tuple[str, ...],
	tabelas: dict[str, tuple[str, ...]],
) -> Iterator[frappe._dict]:
	"""Os documentos por data e nome, com `tabelas` (campo da tabela filha → campos dela) preenchidas."""
	filtros = {
		"company": company,
		"posting_date": ["between", [data_inicial, data_final]],
		"docstatus": ["in", situacoes],
	}

	if frappe.get_meta(doctype).has_field("is_consolidated"):
		filtros["is_consolidated"] = 0

	documentos = frappe.get_all(
		doctype,
		filters=filtros,
		fields=[*SEMPRE, *_existentes(doctype, campos)],
		order_by="posting_date, name",
	)

	for inicio in range(0, len(documentos), TAMANHO_DO_BLOCO):
		bloco = documentos[inicio : inicio + TAMANHO_DO_BLOCO]
		nomes = [documento.name for documento in bloco]

		for tabela, campos_da_tabela in tabelas.items():
			filhas = _linhas_por_documento(doctype, tabela, campos_da_tabela, nomes)

			for documento in bloco:
				documento[tabela] = filhas[documento.name]

		yield from bloco


def e_cte(doc) -> bool:
	"""Se a fatura é de transporte: ela vai no Bloco D, e as outras, no C.

	A chave decide. Sem chave, a fatura marcada como de transporte ainda é uma, e o Bloco D cobra o CT-e dela.
	"""
	chave = str(doc.get("br_chave_acesso") or "").strip()

	return chave[20:22] == "57" if chave else bool(doc.get("br_natureza_transporte"))


def ler_por_nome(doctype: str, nomes: Iterable[str], campos: tuple[str, ...]) -> dict[str, frappe._dict]:
	"""`{nome: registro}` de cadastros já conhecidos pelo nome, em ordem de nome. Nome inexistente fica de fora."""
	ordenados = sorted(set(nomes))
	lidos: dict[str, frappe._dict] = {}

	for inicio in range(0, len(ordenados), TAMANHO_DO_BLOCO):
		registros = frappe.get_all(
			doctype,
			filters={"name": ["in", ordenados[inicio : inicio + TAMANHO_DO_BLOCO]]},
			fields=["name", *_existentes(doctype, campos)],
			order_by="name",
		)
		lidos.update((registro.name, registro) for registro in registros)

	return lidos


def _linhas_por_documento(doctype: str, tabela: str, campos: tuple[str, ...], nomes: list[str]) -> dict:
	filha = frappe.get_meta(doctype).get_field(tabela).options
	linhas = frappe.get_all(
		filha,
		filters={"parenttype": doctype, "parentfield": tabela, "parent": ["in", nomes]},
		fields=["parent", *_existentes(filha, campos)],
		order_by="parent, idx",
	)
	por_documento = defaultdict(list)

	for linha in linhas:
		por_documento[linha.parent].append(linha)

	return por_documento
