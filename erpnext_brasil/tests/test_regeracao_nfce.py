# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NFC-e gerada de novo depois da rejeição só muda o que o Ajuste SINIEF 19/16 deixa.

Teste-âncora: `test_o_que_determina_o_imposto_nao_muda`. O consumidor já levou o cupom: outro valor é outra venda.
"""

import unittest
from copy import deepcopy

from erpnext_brasil.fiscal.documento.regeracao_nfce import mudancas_proibidas
from erpnext_brasil.tests.test_nfce import nfce

IMPOSTO = {
	"ICMS": {"ICMS00": {"orig": "0", "CST": "00", "vBC": "50.00", "pICMS": "19.50", "vICMS": "9.75"}},
	"PIS": {"PISAliq": {"CST": "01", "vBC": "40.25", "pPIS": "0.65", "vPIS": "0.26"}},
}


class TestMudancasProibidas(unittest.TestCase):
	def setUp(self):
		self.emitida = nfce()

		for item in self.emitida["NFe"]["infNFe"]["det"]:
			item["imposto"] = deepcopy(IMPOSTO)
			item["prod"].update(qCom="2.0000", vProd="50.00")

		self.nova = deepcopy(self.emitida)
		self.inf = self.nova["NFe"]["infNFe"]
		self.item = self.inf["det"][0]

	def _proibidas(self) -> str:
		return "; ".join(mudancas_proibidas(self.emitida, self.nova))

	def test_corrigir_o_cadastro_e_permitido(self):
		self.item["prod"].update(NCM="22030000", xProd="Descrição corrigida")
		self.inf["emit"]["IE"] = "123456789"

		self.assertEqual(self._proibidas(), "")

	def test_o_que_determina_o_imposto_nao_muda(self):
		casos = (("ICMS", "ICMS00", "pICMS"), ("ICMS", "ICMS00", "vBC"), ("PIS", "PISAliq", "vBC"))

		for tributo, grupo, tag in casos:
			with self.subTest(tributo=tributo, tag=tag):
				valores = self.item["imposto"][tributo][grupo]
				original, valores[tag] = valores[tag], "1.23"
				self.assertEqual(self._proibidas(), "o imposto do item 1")
				valores[tag] = original

		self.item["prod"]["qCom"] = "3.0000"
		self.assertIn("a quantidade ou o valor do item 1", self._proibidas())

	def test_trocar_o_cst_sem_mudar_numero_nenhum_e_permitido(self):
		self.item["imposto"]["ICMS"] = {"ICMS90": {**IMPOSTO["ICMS"]["ICMS00"], "CST": "90"}}

		self.assertEqual(self._proibidas(), "")

	def test_data_chave_e_partes_nao_mudam(self):
		self.inf["ide"]["dhEmi"] = "2020-01-01T00:00:00-03:00"
		self.inf["@Id"] = "NFe" + "0" * 44
		self.inf["emit"]["CNPJ"] = "0" * 14
		self.inf["dest"] = {"CPF": "0" * 11}
		self.inf["det"].append(deepcopy(self.item))

		for fato in ("a data de emissão", "a chave", "o emitente", "o destinatário", "a quantidade de itens"):
			with self.subTest(fato=fato):
				self.assertIn(fato, self._proibidas())


if __name__ == "__main__":
	unittest.main()
