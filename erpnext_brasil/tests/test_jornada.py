# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Limite legal de jornada por data. Fonte: EC 141/2026, arts. 6º e 10."""

import unittest
from datetime import date

from erpnext_brasil.folha.jornada import aviso_de_jornada, limite_legal


class TestLimiteLegal(unittest.TestCase):
	def test_datas_de_fronteira(self):
		casos = {
			date(2026, 12, 15): (44, 1),
			date(2026, 12, 16): (42, 2),
			date(2027, 12, 15): (42, 2),
			date(2027, 12, 16): (40, 2),
		}
		for data, (horas, descansos) in casos.items():
			with self.subTest(data=data):
				limite = limite_legal(data)

				self.assertEqual((limite.horas_semanais, limite.dias_de_descanso), (horas, descansos))


class TestAviso(unittest.TestCase):
	def test_escala_6x1_em_2027(self):
		aviso = aviso_de_jornada(date(2027, 1, 4), 44, 1)

		self.assertIn("42 horas", aviso)
		self.assertIn("2 dias", aviso)

	def test_so_o_descanso_ou_so_as_horas(self):
		self.assertIsNotNone(aviso_de_jornada(date(2027, 1, 4), 36, 1))
		self.assertIsNotNone(aviso_de_jornada(date(2027, 1, 4), 44, 2))

	def test_dentro_do_limite(self):
		self.assertIsNone(aviso_de_jornada(date(2027, 1, 4), 42, 2))
		self.assertIsNone(aviso_de_jornada(date(2026, 12, 15), 44, 1))

	def test_nao_informado_ou_excepcionado_nao_e_julgado(self):
		self.assertIsNone(aviso_de_jornada(date(2027, 1, 4), 0, 0))
		self.assertIsNone(aviso_de_jornada(date(2027, 1, 4), None, None))
		self.assertIsNone(aviso_de_jornada(date(2027, 1, 4), 44, 1, fora_da_regra=True))


if __name__ == "__main__":
	unittest.main()
