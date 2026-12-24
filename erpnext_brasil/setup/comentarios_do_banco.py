# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Grava a descrição de cada campo do app como comentário da coluna, no PostgreSQL.

O Frappe guarda rótulo e descrição em `Custom Field` e `DocField`, longe da tabela. Quem consulta o banco por fora (pgAdmin,
relatório, BI) só via `br_cclasstrib`. O comentário fica no catálogo do PostgreSQL e não altera dado nem estrutura.

Só no PostgreSQL: no MariaDB o comentário exige redeclarar a coluna inteira, e errar o tipo ali mudaria a tabela.
"""

import frappe

from erpnext_brasil.setup.descricoes import comentario_da_coluna

__all__ = ["comentar_colunas"]

MODULO = "Registros Fiscais"


def comentar_colunas() -> int:
	"""Comenta as colunas dos DocTypes do app e as `br_*` dos demais. Devolve quantas. Repetir só regrava o texto."""
	if frappe.db.db_type != "postgres":
		return 0

	comentadas = 0

	for doctype, campos in _campos_por_doctype().items():
		colunas = set(frappe.db.get_table_columns(doctype)) if frappe.db.table_exists(doctype) else set()

		for campo in campos:
			texto = comentario_da_coluna(campo.label, campo.description)

			# Seção, tabela filha e DocType único não têm coluna.
			if campo.fieldname not in colunas or not texto:
				continue

			# O nome foi conferido acima contra as colunas reais; o texto vai como parâmetro.
			frappe.db.sql(f'COMMENT ON COLUMN "tab{doctype}"."{campo.fieldname}" IS %s', (texto,))
			comentadas += 1

	return comentadas


def _campos_por_doctype() -> dict[str, list]:
	proprios = frappe.get_all("DocType", {"module": MODULO}, pluck="name")
	campos: dict[str, list] = {}

	for origem, filtro, dono in (
		("DocField", {"parent": ("in", proprios)}, "parent"),
		("Custom Field", {"fieldname": ("like", "br\\_%")}, "dt"),
	):
		for campo in frappe.get_all(origem, filtro, [dono, "fieldname", "label", "description"]):
			campos.setdefault(campo[dono], []).append(campo)

	return campos
