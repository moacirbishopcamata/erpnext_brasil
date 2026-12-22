# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CNAE e CBO embarcadas: código com zero à esquerda, acento e quantidade sobrevivem ao arquivo."""

import csv
import io
import unittest

from erpnext_brasil.fiscal.codigos.tabelas_oficiais import COLUNA_CODIGO, COLUNA_TITULO, TABELAS_OFICIAIS


def linhas(nome: str) -> list[tuple[str, str]]:
	tabela = next(t for t in TABELAS_OFICIAIS if t.nome == nome)
	leitor = csv.DictReader(io.StringIO(tabela.conteudo()), delimiter=";")

	return [(linha[COLUNA_CODIGO], linha[COLUNA_TITULO]) for linha in leitor]


class TestTabelasOficiais(unittest.TestCase):
	def test_codigos_completos_e_sem_repeticao(self):
		for nome, digitos, quantidade in (("CNAE", 7, 1332), ("CBO", 6, 2694)):
			with self.subTest(nome):
				codigos = [codigo for codigo, _ in linhas(nome)]

				self.assertEqual(len(codigos), quantidade)
				self.assertEqual(len(set(codigos)), quantidade)
				self.assertTrue(all(len(c) == digitos and c.isdigit() for c in codigos))

	def test_titulo_preenchido_legivel_e_dentro_do_limite_do_common_code(self):
		for nome in ("CNAE", "CBO"):
			with self.subTest(nome):
				for codigo, titulo in linhas(nome):
					self.assertTrue(titulo and "\ufffd" not in titulo and len(titulo) <= 300, codigo)

	def test_codigos_conhecidos(self):
		self.assertEqual(dict(linhas("CBO"))["010110"], "Oficial general do exército")
		self.assertIn("RESSERRAGEM", dict(linhas("CNAE"))["1610204"])


if __name__ == "__main__":
	unittest.main()
