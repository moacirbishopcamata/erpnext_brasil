# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Toda biblioteca de terceiros que o app importa é declarada por ele, ou é dependência direta do Frappe.

O `lxml` chegava por dependência indireta: bastaria o Frappe trocar uma biblioteca de e-mail para o app parar de assinar
notas, sem erro nenhum na instalação.
"""

import ast
import re
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
PYPROJECT = APP.parent / "pyproject.toml"

DO_FRAPPE = {"cryptography", "pyqrcode", "requests", "rq"}
"""Dependências diretas do Frappe (`apps/frappe/pyproject.toml`), conferidas na 16.68.0 em 2026-12-23."""

DO_BENCH = {"erpnext", "erpnext_brasil", "frappe", "hrms"}


def _importadas() -> set[str]:
	pacotes = set()

	for arquivo in APP.rglob("*.py"):
		if arquivo.relative_to(APP).parts[0] in ("tests", "tests_bench"):
			continue

		for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
			if isinstance(no, ast.Import):
				pacotes.update(nome.name.split(".")[0] for nome in no.names)
			elif isinstance(no, ast.ImportFrom) and not no.level:
				pacotes.add(no.module.split(".")[0])

	return pacotes - set(sys.stdlib_module_names) - DO_BENCH


def _declaradas() -> set[str]:
	# Sem `tomllib`: o piso do app é o Python 3.10, que não o tem.
	lista = re.search(r"^dependencies = \[(.*?)\]", PYPROJECT.read_text(encoding="utf-8"), re.M | re.S)

	return {re.match(r"[\w-]+", item).group().lower() for item in re.findall(r'"([^"]+)"', lista.group(1))}


class TestDependencias(unittest.TestCase):
	def test_o_app_declara_o_que_o_frappe_nao_garante(self):
		self.assertEqual(_importadas() - DO_FRAPPE, _declaradas())


if __name__ == "__main__":
	unittest.main()
