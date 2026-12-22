# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/ecf_aplicabilidade.py` — quem entrega a ECF (Manual do Leiaute 12, seção 1.1)."""

import unittest

from erpnext_brasil.contabil.ecf_aplicabilidade import (
	EcfDispensada,
	exigir_aplicavel,
	exigir_suportada,
	optante_do_simples,
	verificar_aplicabilidade,
)
from erpnext_brasil.contabil.ecf_campos import EcfInvalida


class TestVerificarAplicabilidade(unittest.TestCase):
	def test_empresa_comum_entrega(self):
		self.assertTrue(verificar_aplicabilidade(False, False, False).obrigada)

	def test_optante_do_simples_esta_dispensada(self):
		resultado = verificar_aplicabilidade(True, False, False)

		self.assertFalse(resultado.obrigada)
		self.assertIn("Simples Nacional", resultado.motivo)

	def test_orgao_publico_autarquia_e_fundacao_estao_dispensados(self):
		resultado = verificar_aplicabilidade(False, True, False)

		self.assertFalse(resultado.obrigada)
		self.assertIn("órgão público", resultado.motivo)

	def test_inativa_o_ano_todo_esta_dispensada(self):
		resultado = verificar_aplicabilidade(False, False, True)

		self.assertFalse(resultado.obrigada)
		self.assertIn("inativa", resultado.motivo)
		self.assertIn("anual", resultado.motivo)

	def test_o_simples_prevalece_sobre_as_outras_hipoteses(self):
		self.assertIn("Simples", verificar_aplicabilidade(True, True, True).motivo)

	def test_nao_ha_hipotese_de_dispensa_por_imunidade(self):
		"""A função não recebe imune/isenta: o manual (seção 1.4) as mantém obrigadas desde 2015."""
		parametros = verificar_aplicabilidade.__code__.co_varnames[
			: verificar_aplicabilidade.__code__.co_argcount
		]

		self.assertEqual(parametros, ("optante_simples", "orgao_publico", "inativa_o_ano_todo"))

	def test_resposta_faltando_recusa_em_vez_de_dispensar(self):
		for argumentos, campo in (
			((None, False, False), "optante_simples"),
			((False, None, False), "orgao_publico"),
			((False, False, None), "inativa_o_ano_todo"),
		):
			with self.subTest(campo=campo), self.assertRaises(EcfInvalida) as erro:
				verificar_aplicabilidade(*argumentos)

			self.assertEqual(erro.exception.campo, campo)
			self.assertTrue(erro.exception.ausente)


class TestExigirAplicavel(unittest.TestCase):
	def test_dispensada_levanta_com_o_motivo(self):
		with self.assertRaises(EcfDispensada) as erro:
			exigir_aplicavel(False, True, False)

		self.assertIn("A ECF não se aplica", str(erro.exception))
		self.assertIn("órgão público", erro.exception.motivo)

	def test_obrigada_nao_levanta(self):
		self.assertIsNone(exigir_aplicavel(False, False, False))


class TestOptanteDoSimples(unittest.TestCase):
	def test_regimes_do_simples(self):
		for regime in (
			"Simples Nacional",
			"Simples Nacional - excesso de sublimite de receita bruta",
			"Simples Nacional - MEI",
		):
			with self.subTest(regime=regime):
				self.assertTrue(optante_do_simples(regime))

	def test_regime_normal(self):
		self.assertFalse(optante_do_simples("Regime Normal"))

	def test_vazio_ou_desconhecido_nao_decide(self):
		for regime in ("", None, "  ", "Lucro Presumido"):
			with self.subTest(regime=regime):
				self.assertIsNone(optante_do_simples(regime))


class TestExigirSuportada(unittest.TestCase):
	def test_empresa_comum_e_suportada(self):
		self.assertIsNone(exigir_suportada("0", "1"))

	def test_scp_nao_e_gerada(self):
		for tipo in ("1", "2"):
			with self.subTest(tipo=tipo), self.assertRaises(EcfInvalida) as erro:
				exigir_suportada(tipo, "5")

			self.assertEqual(erro.exception.campo, "tipo_ecf")
			self.assertIn("0035", str(erro.exception))

	def test_futebol_nao_e_gerado(self):
		with self.assertRaises(EcfInvalida) as erro:
			exigir_suportada("0", "10")

		self.assertIn("Bloco S", str(erro.exception))


if __name__ == "__main__":
	unittest.main()
