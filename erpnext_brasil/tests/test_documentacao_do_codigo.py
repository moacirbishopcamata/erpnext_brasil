# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a documentação do código promete e dá para conferir lendo o fonte.

Não cobra docstring de toda função: nome claro dispensa comentário. Cobra a do módulo, a do método exposto (é o contrato
de quem chama pela API) e que o arquivo citado exista: citação quebrada manda quem lê procurar o que não há.
"""

import ast
import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
RAIZ = APP.parent
FONTES = [p for p in APP.rglob("*.py") if p.name != "__init__.py" and "__pycache__" not in p.parts]
PRODUCAO = [p for p in FONTES if not {"tests", "tests_bench"} & set(p.relative_to(APP).parts)]
CITACAO = re.compile(
	r"`((?:docs|scripts|tests|tests_bench|integracao|fiscal|contabil|folha|setup)/[\w./-]+\.(?:py|md|js|sh))`"
)
DE_FORA = {"docs/Contingency.md"}
"""Citações de arquivo de outro projeto (nfephp)."""


class TestDocumentacaoDoCodigo(unittest.TestCase):
	def test_todo_modulo_diz_para_que_existe(self):
		mudos = [
			str(p.relative_to(APP))
			for p in PRODUCAO
			if not ast.get_docstring(ast.parse(p.read_text(encoding="utf-8")))
		]

		self.assertEqual(mudos, [])

	def test_todo_metodo_exposto_tem_o_contrato_escrito(self):
		mudos = []

		for caminho in PRODUCAO:
			for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8"))):
				exposto = isinstance(no, ast.FunctionDef) and any(
					"frappe.whitelist" in ast.unparse(d) for d in no.decorator_list
				)

				if exposto and not ast.get_docstring(no):
					mudos.append(f"{caminho.name}:{no.lineno} {no.name}")

		self.assertEqual(mudos, [])

	def test_todo_arquivo_citado_existe(self):
		quebradas = []

		for caminho in FONTES:
			for citado in CITACAO.findall(caminho.read_text(encoding="utf-8")):
				if citado not in DE_FORA and not (APP / citado).exists() and not (RAIZ / citado).exists():
					quebradas.append(f"{caminho.name}: {citado}")

		self.assertEqual(quebradas, [])


if __name__ == "__main__":
	unittest.main()
