# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Simulação do split payment (LC 214/2025, arts. 31 a 35)."""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.split_payment import SplitInvalido, simular


def d(v: str) -> Decimal:
	return Decimal(v)


class TestProcedimentoPadrao(unittest.TestCase):
	def test_segrega_o_debito_e_entrega_o_liquido(self):
		s = simular([d("1105.00")], ibs=d("1.00"), cbs=d("104.00"))

		self.assertEqual(s.total_ibs, d("1.00"))
		self.assertEqual(s.total_cbs, d("104.00"))
		self.assertEqual(s.total_fornecedor, d("1000.00"))

	def test_parcela_ja_extinta_nao_e_retida_de_novo(self):
		s = simular([d("1105.00")], ibs=d("1.00"), cbs=d("104.00"), cbs_extinta=d("100.00"))

		self.assertEqual(s.total_cbs, d("4.00"))

	def test_extinto_maior_que_o_debito_nao_vira_valor_negativo(self):
		s = simular([d("1105.00")], ibs=d("1.00"), cbs=d("104.00"), cbs_extinta=d("200.00"))

		self.assertEqual(s.total_cbs, d("0.00"))

	def test_parcelado_e_proporcional_e_fecha_no_centavo(self):
		s = simular([d("100.00"), d("100.00"), d("100.00")], ibs=d("1.00"), cbs=d("10.00"))

		self.assertEqual([p.cbs for p in s.parcelas], [d("3.33"), d("3.34"), d("3.33")])
		self.assertEqual(s.total_cbs, d("10.00"))
		self.assertEqual(s.total_ibs, d("1.00"))
		for p in s.parcelas:
			self.assertEqual(p.fornecedor + p.ibs + p.cbs, p.valor)


class TestProcedimentoSimplificado(unittest.TestCase):
	def test_usa_o_percentual_informado_sobre_o_pagamento(self):
		s = simular(
			[d("1000.00")],
			procedimento="simplificado",
			percentual_ibs=d("0.001"),
			percentual_cbs=d("0.05"),
		)

		self.assertEqual((s.total_ibs, s.total_cbs, s.total_fornecedor), (d("1.00"), d("50.00"), d("949.00")))

	def test_sem_percentual_recusa_em_vez_de_inventar(self):
		with self.assertRaises(SplitInvalido):
			simular([d("1000.00")], procedimento="simplificado")


class TestPrecondicoes(unittest.TestCase):
	def test_recusas(self):
		casos = {
			"sem parcela": {"parcelas": []},
			"parcela negativa": {"parcelas": [d("-1.00")]},
			"debito negativo": {"parcelas": [d("10.00")], "cbs": d("-1.00")},
			"tributo maior que o pagamento": {"parcelas": [d("10.00")], "cbs": d("11.00")},
			"procedimento": {"parcelas": [d("10.00")], "procedimento": "outro"},
			# Infinito zeraria a retenção em silêncio.
			"extinto infinito": {"parcelas": [d("10.00")], "cbs": d("1.00"), "cbs_extinta": d("Infinity")},
		}

		for nome, argumentos in casos.items():
			with self.subTest(nome), self.assertRaises(SplitInvalido):
				simular(argumentos.pop("parcelas"), **argumentos)


if __name__ == "__main__":
	unittest.main()
