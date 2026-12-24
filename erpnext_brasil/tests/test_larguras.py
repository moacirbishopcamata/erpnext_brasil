# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A linha da `Company` precisa caber no MariaDB. Ver `setup/larguras.py`."""

import unittest
from pathlib import Path

from erpnext_brasil.setup.campos import todos_os_campos
from erpnext_brasil.setup.larguras import BYTES_POR_POSICAO, CURTOS_DA_EMPRESA, LARGURA, limitar_larguras

DE_TEXTO = ("Data", "Select", "Link")
ORCAMENTO = 14_000
"""Bytes de texto do app na `Company`. Escolha deste projeto: o limite é 65.535, os outros apps usavam 46.084, e o resto
fica de folga para eles crescerem."""


def _empresa() -> dict[str, dict]:
	"""Um campo pode estar declarado duas vezes (`gaps.md` 5.12): vale a soma, com a última por cima."""
	campos: dict[str, dict] = {}

	for campo in todos_os_campos()["Company"]:
		campos.setdefault(campo["fieldname"], {}).update(campo)

	return campos


class TestLarguras(unittest.TestCase):
	def test_os_campos_do_app_cabem_no_orcamento(self):
		"""Teste-âncora: sem as larguras são 19.580 bytes, e o `migrate` falha."""
		ocupados = sum(
			max(campo.get("length") or 140, LARGURA) * BYTES_POR_POSICAO + 2
			for campo in _empresa().values()
			if campo["fieldtype"] in DE_TEXTO
		)

		self.assertLess(ocupados, ORCAMENTO)

	def test_todo_curto_existe_e_as_opcoes_cabem(self):
		campos = _empresa()

		for nome in CURTOS_DA_EMPRESA:
			with self.subTest(nome):
				self.assertEqual(campos[nome]["length"], LARGURA)
				self.assertLessEqual(max(map(len, campos[nome].get("options", "").split("\n"))), LARGURA)

	def test_so_mexe_na_empresa(self):
		campos = {"Item": [{"fieldname": "br_suframa"}]}

		self.assertEqual(limitar_larguras(campos), campos)

	def test_entrada_vazia_nao_ganha_empresa(self):
		for campos in ({}, {"Company": []}):
			with self.subTest(campos):
				self.assertEqual(limitar_larguras(campos), campos)

	def test_largura_ausente_nula_ou_outra_vira_a_do_projeto(self):
		"""E o campo sem `options` passa do mesmo jeito: `Data` não as tem."""
		for extra in ({}, {"length": None}, {"length": 0}, {"length": 140}):
			with self.subTest(extra):
				original = {"fieldname": "br_suframa", **extra}
				((campo,),) = limitar_larguras({"Company": [original]}).values()

				self.assertEqual(campo, {"fieldname": "br_suframa", "length": LARGURA})
				self.assertEqual(original, {"fieldname": "br_suframa", **extra}, "a definição original mudou")

	def test_campo_longo_da_empresa_fica_como_esta(self):
		campos = {"Company": [{"fieldname": "br_chave_pix"}, {"fieldname": "br_conta_icms", "length": None}]}

		self.assertEqual(limitar_larguras(campos), campos)

	def test_o_patch_esta_registrado(self):
		"""Patch fora do `patches.txt` nunca roda."""
		registro = (Path(__file__).resolve().parent.parent / "patches.txt").read_text(encoding="utf-8")

		self.assertIn("erpnext_brasil.patches.v0_242_encurtar_campos_da_empresa", registro.splitlines())


if __name__ == "__main__":
	unittest.main()
