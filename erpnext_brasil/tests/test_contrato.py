# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A conferência de contrato tem de rodar sempre, inclusive com `python -O`."""

import ast
import subprocess
import sys
import unittest
from pathlib import Path

from erpnext_brasil.fiscal.contrato import ContratoViolado, garantir

APP = Path(__file__).resolve().parents[1]


class TestContrato(unittest.TestCase):
	def test_garantir_levanta_so_quando_a_promessa_falha(self):
		garantir(True, "não levanta")

		with self.assertRaisesRegex(ContratoViolado, "não fecha"):
			garantir(False, "não fecha")

	def test_vale_mesmo_com_o_python_otimizado(self):
		codigo = "from erpnext_brasil.fiscal.contrato import garantir; garantir(False, 'x')"
		processo = subprocess.run([sys.executable, "-O", "-c", codigo], cwd=APP.parent, capture_output=True)

		self.assertNotEqual(processo.returncode, 0)
		self.assertIn(b"ContratoViolado", processo.stderr)

	def test_nenhum_assert_em_producao(self):
		achados = [
			f"{caminho.relative_to(APP)}:{no.lineno}"
			for caminho in APP.rglob("*.py")
			if not {"tests", "tests_bench"} & set(caminho.relative_to(APP).parts)
			for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8")))
			if isinstance(no, ast.Assert)
		]

		self.assertEqual(achados, [], "use fiscal/contrato.py: `assert` some com `python -O`")


if __name__ == "__main__":
	unittest.main()
