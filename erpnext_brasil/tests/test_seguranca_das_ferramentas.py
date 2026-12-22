# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Varredura de padrões proibidos no código das ferramentas de operação (Cherry, Soda, Chantilly).

Cada exceção tem motivo escrito e precisa continuar necessária: se o código deixar de usar o padrão, o teste cobra a
retirada da exceção.
"""

import ast
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PASTAS = (
	"scripts/cherry",
	"scripts/soda",
	"scripts/chantilly",
	"erpnext_brasil/persistencia",
	"erpnext_brasil/sistema",
	"erpnext_brasil/bancos",
	"erpnext_brasil/soda",
	"erpnext_brasil/chantilly",
)

EXCECOES = {
	("erpnext_brasil/sistema/execucao.py", "subprocess"): "é o executor único",
	("erpnext_brasil/persistencia/arquivos.py", "escrita direta"): "é a escrita atômica",
	("scripts/cherry/config.py", "escrita direta"): "é a escrita atômica do Cherry",
}


def _nome(no: ast.AST) -> str:
	if isinstance(no, ast.Attribute):
		return f"{_nome(no.value)}.{no.attr}"

	return no.id if isinstance(no, ast.Name) else ""


def _abre_para_escrita(chamada: ast.Call) -> bool:
	nome = _nome(chamada.func)

	if nome.endswith((".write_text", ".write_bytes")):
		return True

	posicao = {"open": 1, "io.open": 1, "os.fdopen": 1}.get(nome, 0 if nome.endswith(".open") else None)

	if posicao is None or nome == "os.open":
		return False

	modos = list(chamada.args[posicao : posicao + 1])
	modos += [k.value for k in chamada.keywords if k.arg == "mode"]

	return any(isinstance(m, ast.Constant) and "w" in str(m.value) for m in modos)


def proibidos(fonte: str) -> list[tuple[int, str]]:
	"""`(linha, padrão)` de cada uso proibido no texto do módulo."""
	achados = []

	for no in ast.walk(ast.parse(fonte)):
		if isinstance(no, ast.ExceptHandler) and no.type is None:
			achados.append((no.lineno, "except sem tipo"))
		elif isinstance(no, ast.Import | ast.ImportFrom):
			modulos = [no.module or ""] if isinstance(no, ast.ImportFrom) else [a.name for a in no.names]
			achados += [(no.lineno, m) for m in modulos if m in ("subprocess", "pickle", "marshal", "shelve")]
		elif isinstance(no, ast.Call):
			if _nome(no.func) in ("eval", "exec", "os.system", "os.popen"):
				achados.append((no.lineno, _nome(no.func)))

			if any(k.arg == "shell" and getattr(k.value, "value", True) for k in no.keywords):
				achados.append((no.lineno, "shell=True"))

			if _abre_para_escrita(no):
				achados.append((no.lineno, "escrita direta"))

	return achados


def _achados_do_projeto() -> dict[tuple[str, str], list[int]]:
	achados: dict[tuple[str, str], list[int]] = {}

	for pasta in PASTAS:
		for caminho in sorted((RAIZ / pasta).rglob("*.py")):
			if caminho.name.startswith("test_"):
				continue

			for linha, padrao in proibidos(caminho.read_text(encoding="utf-8")):
				achados.setdefault((caminho.relative_to(RAIZ).as_posix(), padrao), []).append(linha)

	return achados


class TestVarredura(unittest.TestCase):
	def test_nenhum_padrao_proibido_fora_das_excecoes(self):
		violacoes = [
			f"{arquivo}:{linhas[0]} usa {padrao}"
			for (arquivo, padrao), linhas in _achados_do_projeto().items()
			if (arquivo, padrao) not in EXCECOES
		]

		self.assertEqual(violacoes, [])

	def test_cada_excecao_ainda_e_necessaria(self):
		self.assertEqual(sorted(set(EXCECOES) - set(_achados_do_projeto())), [])

	def test_a_varredura_enxerga_cada_padrao(self):
		"""Sem isto, uma varredura cega passaria sempre."""
		# Estes textos só são analisados por `ast`; nenhum é executado.
		casos = {
			"import subprocess": "subprocess",
			"from subprocess import run": "subprocess",
			"import pickle": "pickle",
			"eval('1')": "eval",
			"exec('1')": "exec",
			"import os\nos.system('x')": "os.system",
			"f(['x'], shell=True)": "shell=True",
			"try:\n\tpass\nexcept:\n\tpass": "except sem tipo",
			"open('x', 'w')": "escrita direta",
			"p.open(mode='wb')": "escrita direta",
			"p.write_text('x')": "escrita direta",
		}

		for fonte, padrao in casos.items():
			with self.subTest(fonte=fonte):
				self.assertIn(padrao, [achado for _, achado in proibidos(fonte)])

	def test_a_varredura_nao_acusa_o_permitido(self):
		for fonte in ("open('x')", "open('x', 'r')", "p.open('rb')", "f(x, shell=False)", "'shell=True'"):
			with self.subTest(fonte=fonte):
				self.assertEqual(proibidos(fonte), [])
