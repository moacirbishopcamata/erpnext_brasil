# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes do grupo `infAdic`.

O teste que guarda a decisão de design é `test_vazio_devolve_none`: o grupo inteiro é
opcional no layout, e um `infAdic` com todas as chaves vazias não deveria existir no
documento — devolver `None` em vez de `{"infAdic": {}}` é o que permite ao chamador
testar com `if resultado:` sem lógica extra.
"""

import unittest

from erpnext_brasil.fiscal.documento.informacoes_adicionais import InformacaoAdicionalInvalida, montar_infadic


class TestCamposIndividuais(unittest.TestCase):
	def test_informacoes_complementares(self):
		grupo = montar_infadic(informacoes_complementares="Venda à vista")["infAdic"]

		self.assertEqual(grupo["infCpl"], "Venda à vista")

	def test_informacoes_ao_fisco(self):
		grupo = montar_infadic(informacoes_ao_fisco="Isenção conforme convênio X")["infAdic"]

		self.assertEqual(grupo["infAdFisco"], "Isenção conforme convênio X")

	def test_os_dois_juntos(self):
		grupo = montar_infadic(informacoes_complementares="A", informacoes_ao_fisco="B")["infAdic"]

		self.assertEqual(grupo["infCpl"], "A")
		self.assertEqual(grupo["infAdFisco"], "B")


class TestObservacoesEstruturadas(unittest.TestCase):
	def test_observacao_do_contribuinte(self):
		grupo = montar_infadic(observacoes_contribuinte={"Pedido": "12345"})["infAdic"]

		self.assertEqual(grupo["obsCont"], [{"@xCampo": "Pedido", "xTexto": "12345"}])

	def test_observacao_do_fisco(self):
		grupo = montar_infadic(observacoes_fisco={"Regime": "Especial"})["infAdic"]

		self.assertEqual(grupo["obsFisco"], [{"@xCampo": "Regime", "xTexto": "Especial"}])

	def test_varias_observacoes_viram_lista(self):
		grupo = montar_infadic(observacoes_contribuinte={"Pedido": "1", "Vendedor": "João"})["infAdic"]

		self.assertEqual(len(grupo["obsCont"]), 2)

	def test_xcampo_e_atributo_nao_elemento(self):
		"""A identificação da observação é atributo (@xCampo), não filho."""
		grupo = montar_infadic(observacoes_contribuinte={"Pedido": "12345"})["infAdic"]
		obs = grupo["obsCont"][0]

		self.assertTrue(any(chave.startswith("@") for chave in obs))
		self.assertIn("xTexto", obs)


class TestLimitesDoLeiaute(unittest.TestCase):
	"""Os números estão escritos aqui, e não lidos das constantes: trocá-las tem de quebrar o teste."""

	def test_no_limite_passa_e_um_acima_e_recusado_com_os_dois_tamanhos(self):
		for argumento, tag, limite in (
			("informacoes_complementares", "infCpl", 5000),
			("informacoes_ao_fisco", "infAdFisco", 2000),
		):
			with self.subTest(campo=tag):
				self.assertEqual(montar_infadic(**{argumento: "ã" * limite})["infAdic"][tag], "ã" * limite)

				with self.assertRaisesRegex(
					InformacaoAdicionalInvalida, f"{limite} caracteres.*{limite + 1}"
				) as recusa:
					montar_infadic(**{argumento: "a" * (limite + 1)})

				self.assertEqual(recusa.exception.campo, tag)

	def test_observacao_estruturada_tem_limite_no_nome_no_texto_e_na_quantidade(self):
		for argumento in ("observacoes_contribuinte", "observacoes_fisco"):
			with self.subTest(campo=argumento):
				montar_infadic(**{argumento: {"c" * 20: "t" * 60}})
				montar_infadic(**{argumento: {str(i): "x" for i in range(10)}})

				for demais in (
					{"c" * 21: "t"},
					{"c": "t" * 61},
					{"": "t"},
					{"c": "  "},
					{str(i): "x" for i in range(11)},
				):
					with self.assertRaises(InformacaoAdicionalInvalida):
						montar_infadic(**{argumento: demais})

	def test_quebra_de_linha_e_travessao_sao_escritos_como_o_leiaute_aceita(self):
		"""Quem digita usa várias linhas e cola do Word. Nada do que foi escrito se perde."""
		digitado = " Contrato 12 –\r\n“lote\u00a0A”\n\n fim "
		grupo = montar_infadic(informacoes_complementares=digitado)["infAdic"]

		self.assertEqual(grupo["infCpl"], 'Contrato 12 - "lote A" fim')

	def test_caractere_fora_do_leiaute_e_recusado_e_nao_apagado(self):
		for texto, caractere in (("Preço em €", "€"), ("Obrigado 😀", "😀"), ("a\x07b", "\\x07")):
			with self.subTest(caractere=caractere), self.assertRaises(InformacaoAdicionalInvalida) as recusa:
				montar_infadic(informacoes_complementares=texto)

			self.assertIn(caractere, str(recusa.exception))

	def test_o_tamanho_e_o_do_texto_que_vai_na_nota(self):
		montar_infadic(informacoes_complementares="a" * 5000 + "\n\n  ")

		with self.assertRaisesRegex(InformacaoAdicionalInvalida, "5002"):
			montar_infadic(informacoes_complementares="a" * 4999 + "…")


class TestVazio(unittest.TestCase):
	def test_vazio_devolve_none(self):
		"""O grupo é opcional; um infAdic sem conteúdo não deveria existir no documento."""
		self.assertIsNone(montar_infadic())

	def test_observacoes_vazias_tambem_devolvem_none(self):
		self.assertIsNone(montar_infadic(observacoes_contribuinte={}, observacoes_fisco={}))

	def test_so_quebras_de_linha_e_espacos_nao_contam_como_preenchido(self):
		self.assertIsNone(montar_infadic(" \n\t\u00a0 ", None))

	def test_string_vazia_nao_conta_como_preenchida(self):
		self.assertIsNone(montar_infadic(informacoes_complementares="", informacoes_ao_fisco="  "))


if __name__ == "__main__":
	unittest.main()
