# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os códigos do serviço, conferidos nas tabelas oficiais quando o item é cadastrado.

Teste-âncora: `test_codigo_fora_da_tabela_e_recusado_sem_sugestao`.
"""

import unittest

from erpnext_brasil.fiscal.codigos.tabelas_nfse import TabelaNfse, linhas
from erpnext_brasil.fiscal.documento.servico_do_item import (
	codigo_municipal_valido,
	conferir_indicador,
	conferir_municipal,
	conferir_nacional,
	conferir_nbs,
	nome_do_servico,
)


class TestCodigosDoServico(unittest.TestCase):
	def test_codigo_fora_da_tabela_e_recusado_sem_sugestao(self):
		for codigo in ("40201", "04.02.01", "049999", "Análises"):
			with self.subTest(codigo), self.assertRaises(ValueError) as recusa:
				conferir_nacional(codigo)

			self.assertIn(codigo, str(recusa.exception))
			# `40201` é quase certamente `040201`, e mesmo assim quem diz é o usuário.
			self.assertNotIn("040201", str(recusa.exception))

	def test_codigos_das_tabelas_passam(self):
		conferir_nacional("040201")
		conferir_nbs("123012200")
		conferir_municipal("001")

	def test_indicador_vale_em_qualquer_das_duas_edicoes(self):
		anexo_c = {linha.codigo for linha in linhas(TabelaNfse.INDOP_ANEXO_C)}
		so_no_vii = [
			linha.codigo
			for linha in linhas(TabelaNfse.INDOP_ANEXO_VII)
			if linha.serve_para_nfse and linha.codigo not in anexo_c
		]
		self.assertTrue(so_no_vii)

		for codigo in ("030102", so_no_vii[0]):
			with self.subTest(codigo):
				conferir_indicador(codigo)

	def test_os_outros_codigos_tambem_sao_conferidos(self):
		for conferir, codigo in (
			(conferir_nbs, "999999999"),
			(conferir_indicador, "999999"),
			(conferir_municipal, "000"),
			(conferir_municipal, "12"),
			(conferir_municipal, "١٢٣"),
		):
			with self.subTest(codigo), self.assertRaisesRegex(ValueError, codigo):
				conferir(codigo)

	def test_codigo_municipal(self):
		self.assertTrue(codigo_municipal_valido("001"))
		self.assertFalse(codigo_municipal_valido("0001"))


class TestNomeDoServico(unittest.TestCase):
	def test_e_o_da_tabela_oficial(self):
		"""4.02 e 4.03 se sobrepõem na saúde: só o nome mostra qual dos dois foi escolhido."""
		self.assertEqual(nome_do_servico("040201"), "Análises clínicas e congêneres.")
		self.assertEqual(nome_do_servico("040302"), "Laboratórios e congêneres.")

	def test_codigo_vazio_ou_desconhecido_nao_tem_nome(self):
		for codigo in ("", "049999"):
			with self.subTest(codigo):
				self.assertEqual(nome_do_servico(codigo), "")


if __name__ == "__main__":
	unittest.main()
