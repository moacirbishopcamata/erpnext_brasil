# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `fiscal/modal_comum.py` — os tipos simples do XSD que os modais compartilham."""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.modal_comum import ModalInvalido, decimal, opcao, padrao, texto


class TestTexto(unittest.TestCase):
	def test_tira_espaco_das_pontas(self):
		self.assertEqual(texto("  Navio Aurora  ", "navio", "o navio", 1, 60), "Navio Aurora")

	def test_acento_latino_passa(self):
		"""O limite do `TString` é U+00FF: `ç` e `ã` valem."""
		self.assertEqual(texto("Cabotagem São João", "navio", "o navio"), "Cabotagem São João")

	def test_travessao_e_recusado_em_vez_de_trocado(self):
		"""O XSD recusa caractere acima de U+00FF; trocar em silêncio esconderia o dado errado."""
		with self.assertRaises(ModalInvalido) as erro:
			texto("Navio – Aurora", "navio", "o navio")

		self.assertEqual(erro.exception.campo, "navio")
		self.assertIn("–", str(erro.exception))

	def test_vazio_e_recusado_com_o_nome_do_dado(self):
		with self.assertRaises(ModalInvalido) as erro:
			texto("   ", "irin", "o IRIN", 1, 10)

		self.assertIn("o IRIN", str(erro.exception))
		self.assertEqual(erro.exception.campo, "irin")

	def test_acima_do_maximo(self):
		with self.assertRaises(ModalInvalido):
			texto("x" * 11, "irin", "o IRIN", 1, 10)

	def test_none_e_vazio(self):
		with self.assertRaises(ModalInvalido):
			texto(None, "irin", "o IRIN", 1, 10)


class TestDecimal(unittest.TestCase):
	def test_zero_tem_duas_casas(self):
		self.assertEqual(decimal(0, "v", "o valor", 13, 2), "0.00")

	def test_arredonda_meio_para_cima(self):
		self.assertEqual(decimal(Decimal("10.005"), "v", "o valor", 13, 2), "10.01")

	def test_nunca_vira_notacao_cientifica(self):
		self.assertEqual(decimal(Decimal("1E+3"), "v", "o valor", 13, 2), "1000.00")

	def test_treze_inteiros_passam_e_quatorze_nao(self):
		self.assertEqual(decimal("1234567890123.45", "v", "o valor", 13, 2), "1234567890123.45")

		with self.assertRaises(ModalInvalido):
			decimal("12345678901234.00", "v", "o valor", 13, 2)

	def test_negativo_e_recusado(self):
		with self.assertRaises(ModalInvalido):
			decimal("-1", "v", "o valor", 13, 2)

	def test_texto_nao_numerico(self):
		with self.assertRaises(ModalInvalido):
			decimal("abc", "v", "o valor", 13, 2)

	def test_nan_e_infinito_sao_recusados(self):
		for ruim in ("NaN", "Infinity"):
			with self.subTest(ruim=ruim), self.assertRaises(ModalInvalido):
				decimal(ruim, "v", "o valor", 13, 2)

	def test_casas_abaixo_de_um_do_mdfe(self):
		"""`TDec_0303` do MDF-e: `0.NN` abaixo de 1 e `N.NNN` a partir de 1."""
		self.assertEqual(decimal("0.5", "p", "o peso", 3, 3, casas_abaixo_de_um=2), "0.50")
		self.assertEqual(decimal("12.5", "p", "o peso", 3, 3, casas_abaixo_de_um=2), "12.500")

	def test_o_que_arredonda_para_um_sai_com_todas_as_casas(self):
		"""O `TDec_0303` do MDF-e recusa `1.00`."""
		self.assertEqual(decimal("0.996", "p", "o peso", 3, 3, casas_abaixo_de_um=2), "1.000")
		self.assertEqual(decimal("0.994", "p", "o peso", 3, 3, casas_abaixo_de_um=2), "0.99")

	def test_sem_casas_abaixo_de_um_segue_o_cte(self):
		self.assertEqual(decimal("0.5", "p", "o peso", 3, 3), "0.500")


class TestPadraoEOpcao(unittest.TestCase):
	def test_padrao_casa_por_inteiro(self):
		self.assertEqual(padrao("123456789", "n", "a minuta", r"[0-9]{9}", "9 dígitos"), "123456789")

		with self.assertRaises(ModalInvalido):
			padrao("1234567890", "n", "a minuta", r"[0-9]{9}", "9 dígitos")

	def test_padrao_com_maiusculas(self):
		self.assertEqual(
			padrao("abc12", "n", "o contêiner", r"[A-Z0-9]{1,20}", "x", maiusculas=True), "ABC12"
		)

	def test_opcao_com_dicionario_lista_o_significado(self):
		with self.assertRaises(ModalInvalido) as erro:
			opcao("X", "direc", "a direção", {"N": "norte", "S": "sul"})

		self.assertIn("N (norte)", str(erro.exception))

	def test_opcao_valida(self):
		self.assertEqual(opcao("N", "direc", "a direção", {"N": "norte"}), "N")


if __name__ == "__main__":
	unittest.main()
