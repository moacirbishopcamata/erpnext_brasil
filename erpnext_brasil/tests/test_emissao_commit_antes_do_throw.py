# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""`frappe.throw` desfaz a transação: o `Transmissao Fiscal` da rejeição precisa de `commit` antes.

`registro_de_transmissao` importa `frappe`, então a suíte pura não o executa; o que se trava aqui, lendo o
fonte, é a ordem — `frappe.db.commit()` antes do `frappe.throw` — e que toda emissão passa por ele. A
prova de comportamento está em `tests_bench/test_emissao_*.py`.
"""

import ast
import pathlib
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1] / "integracao"


def _chamadas(modulo: str, funcao: str) -> list[tuple[int, str]]:
	arvore = ast.parse((RAIZ / f"{modulo}.py").read_text(encoding="utf-8"))
	alvo = next(n for n in ast.walk(arvore) if isinstance(n, ast.FunctionDef) and n.name == funcao)

	return sorted(
		(no.lineno, ast.unparse(no.func))
		for no in ast.walk(alvo)
		if isinstance(no, ast.Call) and ast.unparse(no.func) in ("frappe.db.commit", "frappe.throw")
	)


class TestCommitAntesDoThrow(unittest.TestCase):
	def test_a_rejeicao_e_commitada_antes_de_virar_erro(self):
		nomes = [nome for _, nome in _chamadas("registro_de_transmissao", "recusar_nao_autorizado")]

		self.assertEqual(nomes, ["frappe.db.commit", "frappe.throw"])

	def test_toda_emissao_usa_o_mesmo_caminho(self):
		"""Três cópias já divergiram: a falta de resposta foi corrigida na NF-e e ficou para trás no CT-e e no MDF-e."""
		for modulo in ("emissao_nfe", "emissao_cte", "emissao_mdfe"):
			fonte = (RAIZ / f"{modulo}.py").read_text(encoding="utf-8")

			for passo in (
				"for_update=True",
				"resposta_da_sefaz(",
				"registrar_autorizacao(",
				"recusar_nao_autorizado(",
			):
				with self.subTest(modulo=modulo, passo=passo):
					self.assertIn(passo, fonte)

	def test_a_tentativa_e_confirmada_antes_do_envio_e_travada_de_novo(self):
		"""Gravada só depois da resposta, uma queda do servidor durante o envio não deixava rastro."""
		fonte = (RAIZ / "tentativa_fiscal.py").read_text(encoding="utf-8")
		abrir = fonte[fonte.index("def abrir_tentativa(") : fonte.index("def _conferir_que_ainda_e_minha(")]
		passos = [abrir.index(p) for p in (".insert(", "frappe.db.commit()", "_conferir_que_ainda_e_minha(")]

		self.assertEqual(passos, sorted(passos))

	def test_todo_evento_usa_o_mesmo_caminho(self):
		"""O cancelamento recusado da NF-e se perdia no `throw`; o do CT-e e o do MDF-e, não."""
		for modulo in ("eventos_nfe", "eventos_cte", "eventos_mdfe"):
			with self.subTest(modulo=modulo):
				fonte = (RAIZ / f"{modulo}.py").read_text(encoding="utf-8")

				self.assertIn("travar_documento(", fonte)
				self.assertIn("registrar_uma_vez(", fonte)
				self.assertNotIn("resposta_da_sefaz(", fonte)
				self.assertNotIn('"Transmissao Fiscal",\n			"documento_tipo"', fonte)

	def test_so_o_contexto_envia_a_sefaz(self):
		"""Quem chama a sessão direto perde a distinção entre queda da SEFAZ e defeito daqui."""
		diretos = [
			caminho.name
			for caminho in RAIZ.glob("*.py")
			if "sessao_http.post(" in caminho.read_text(encoding="utf-8")
		]

		# O eSocial tem contexto e regras próprios.
		self.assertEqual(sorted(diretos), ["contexto_sefaz.py", "transmissao_esocial.py"])
