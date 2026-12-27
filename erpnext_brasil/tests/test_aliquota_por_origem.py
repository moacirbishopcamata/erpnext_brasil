# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A alíquota interestadual decidida pela origem da mercadoria (Tabela A do CST).

Trocar uma origem de lado muda a nota em 3 ou 8 pontos percentuais, e a SEFAZ aceita as duas. Por isso as nove estão
escritas aqui, uma a uma, e não derivadas da constante do módulo.
"""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.codigos.tabelas import ORIGEM_MERCADORIA
from erpnext_brasil.fiscal.impostos.aliquota_interestadual import (
	OrigemDaMercadoriaInvalida,
	UfInvalida,
	aliquota_por_origem_da_mercadoria,
)
from erpnext_brasil.fiscal.tributacao_padrao import falta_a_aliquota_do_icms

LEVA_4 = {
	"0": False,
	"1": True,
	"2": True,
	"3": True,
	"4": False,
	"5": False,
	"6": False,
	"7": False,
	"8": True,
}
DO_PAR = {("RO", "SP"): "0.12", ("SP", "RO"): "0.07", ("SP", "ES"): "0.07", ("ES", "RO"): "0.12"}


class TestAliquotaPorOrigem(unittest.TestCase):
	def test_as_nove_origens_em_cada_par(self):
		self.assertEqual(set(LEVA_4), set(ORIGEM_MERCADORIA.codigos))

		for par, do_par in DO_PAR.items():
			for origem, importada in LEVA_4.items():
				with self.subTest(par=par, origem=origem):
					self.assertEqual(
						aliquota_por_origem_da_mercadoria(*par, origem),
						Decimal("0.04") if importada else Decimal(do_par),
					)

	def test_origem_vazia_ou_fora_da_tabela_e_recusada(self):
		"""Assumir nacional daria 12% a uma importada, sem ninguém ver."""
		for origem in ("", None, " ", "9", "12", "x"):
			with self.subTest(origem=origem), self.assertRaises(OrigemDaMercadoriaInvalida):
				aliquota_por_origem_da_mercadoria("RO", "SP", origem)

	def test_importada_dentro_do_estado_continua_sem_aliquota_interestadual(self):
		with self.assertRaises(UfInvalida):
			aliquota_por_origem_da_mercadoria("RO", "RO", "1")


class TestLacunaDaAliquota(unittest.TestCase):
	def test_so_falta_quando_o_cst_pede_e_nao_ha_valor(self):
		for cst, aliquota, falta in (
			("00", None, True),
			("00", 0, True),
			("20", 0.0, True),
			("00", 12, False),
			("20", 4, False),
			("40", 0, False),
			("", 0, False),
			(None, None, False),
		):
			with self.subTest(cst=cst, aliquota=aliquota):
				self.assertIs(
					falta_a_aliquota_do_icms({"br_cst_icms": cst, "br_aliquota_icms": aliquota}), falta
				)


if __name__ == "__main__":
	unittest.main()
