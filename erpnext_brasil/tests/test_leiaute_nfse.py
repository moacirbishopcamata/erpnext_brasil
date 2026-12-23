# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""As versões do leiaute da NFS-e nacional: as duas de produção, e nenhuma outra."""

import unittest

from erpnext_brasil.fiscal.leiaute_nfse import (
	ESQUEMAS,
	LEIAUTE_ALVO,
	LeiauteDesconhecido,
	LeiauteNfse,
	ler_leiaute,
)


class TestLeiauteNfse(unittest.TestCase):
	def test_le_as_duas_versoes_em_producao(self):
		self.assertIs(ler_leiaute("1.01"), LeiauteNfse.V1_01)
		self.assertIs(ler_leiaute("1.02"), LeiauteNfse.V1_02)

	def test_recusa_versao_fora_de_producao(self):
		for versao in ("1.00", "1.03", "1.2", "", None):
			with self.subTest(versao), self.assertRaises(LeiauteDesconhecido):
				ler_leiaute(versao)

	def test_cada_leiaute_tem_o_seu_pacote_de_esquemas(self):
		self.assertEqual(set(ESQUEMAS), set(LeiauteNfse))
		self.assertEqual(len({e.sha256 for e in ESQUEMAS.values()}), len(LeiauteNfse))

	def test_o_alvo_e_o_da_nota_tecnica_009(self):
		self.assertEqual(ESQUEMAS[LEIAUTE_ALVO].notas_tecnicas, "NT 009")


if __name__ == "__main__":
	unittest.main()
