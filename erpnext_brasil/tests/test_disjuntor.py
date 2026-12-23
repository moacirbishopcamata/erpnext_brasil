# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O disjuntor da SEFAZ: quando abre, quando deixa uma sonda passar e quando esquece."""

import unittest
from datetime import datetime, timedelta

from erpnext_brasil.fiscal.disjuntor import FALHAS_PARA_ABRIR, PAUSA, VALIDADE, Disjuntor

AGORA = datetime(2026, 12, 23, 10, 0)
INSTANTE = timedelta(seconds=1)


def _aberto() -> Disjuntor:
	disjuntor = Disjuntor()

	for _ in range(FALHAS_PARA_ABRIR):
		disjuntor = disjuntor.com_falha(AGORA)

	return disjuntor


class TestDisjuntor(unittest.TestCase):
	def test_novo_deixa_passar(self):
		self.assertFalse(Disjuntor().bloqueia(AGORA))

	def test_abre_so_na_falha_que_completa_a_conta(self):
		disjuntor = Disjuntor()

		for _ in range(FALHAS_PARA_ABRIR - 1):
			disjuntor = disjuntor.com_falha(AGORA)
			self.assertFalse(disjuntor.bloqueia(AGORA))

		self.assertTrue(disjuntor.com_falha(AGORA).bloqueia(AGORA))

	def test_acabada_a_pausa_a_sonda_passa_e_as_outras_esperam(self):
		aberto = _aberto()
		depois = AGORA + PAUSA

		self.assertTrue(aberto.bloqueia(depois - INSTANTE))
		self.assertFalse(aberto.bloqueia(depois))
		self.assertTrue(aberto.desarmado(depois))
		self.assertTrue(aberto.com_sonda(depois).bloqueia(depois + INSTANTE))

	def test_sonda_que_falha_reabre_com_uma_falha_so(self):
		depois = AGORA + PAUSA

		self.assertTrue(_aberto().com_sonda(depois).com_falha(depois).bloqueia(depois + INSTANTE))

	def test_falha_antiga_nao_soma_com_a_de_agora(self):
		uma = Disjuntor().com_falha(AGORA)

		self.assertEqual(uma.com_falha(AGORA + VALIDADE).falhas, 1)
		self.assertFalse(_aberto().desarmado(AGORA + VALIDADE))

	def test_relogio_que_voltou_nao_prende_o_caixa(self):
		self.assertFalse(_aberto().bloqueia(AGORA - INSTANTE))


if __name__ == "__main__":
	unittest.main()
