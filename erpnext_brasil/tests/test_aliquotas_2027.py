# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Alíquotas-padrão de CBS e IBS de 2027 e o aviso de IPI.

Fonte: Resolução do Senado nº 61/2026 (CBS de referência de 10,5%) e LC 214/2025,
arts. 344 (IBS de 0,05% + 0,05%) e 347 (CBS reduzida em 0,1 ponto).
"""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.ipi import aviso_de_ipi
from erpnext_brasil.integracao.mapeamento import operacao_de_documento


def d(v: str) -> Decimal:
	return Decimal(v)


def item(**extra) -> ItemFiscal:
	dados = {"valor_produtos": d("1000.00"), "classificacao_tributaria": "000001"}
	return ItemFiscal(**{**dados, **extra})


NORMAL_2027 = Operacao(ano=2027, crt="3")


class TestAliquotasPadraoDe2027(unittest.TestCase):
	def test_tributacao_integral_sem_aliquota_informada(self):
		r = apurar(item(), NORMAL_2027).ibs_cbs

		self.assertEqual((r.ibs_uf, r.ibs_mun, r.cbs), (d("0.50"), d("0.50"), d("104.00")))
		self.assertFalse(r.informativo)

	def test_zero_na_tributacao_integral_e_campo_vazio_do_frappe(self):
		"""No Frappe real, `as_dict()` entrega campo de percentual vazio como zero."""
		zerado = {"aliquota_ibs_uf": d("0"), "aliquota_ibs_mun": d("0"), "aliquota_cbs": d("0")}

		self.assertEqual(apurar(item(**zerado), NORMAL_2027).ibs_cbs.cbs, d("104.00"))

	def test_zero_em_outra_classificacao_continua_zero(self):
		zerado = {"aliquota_ibs_uf": d("0"), "aliquota_ibs_mun": d("0"), "aliquota_cbs": d("0")}
		linha = item(classificacao_tributaria="200001", **zerado)

		self.assertEqual(apurar(linha, NORMAL_2027).ibs_cbs.total, d("0.00"))

	def test_aliquota_informada_prevalece(self):
		r = apurar(item(aliquota_cbs=d("0.08")), NORMAL_2027).ibs_cbs

		self.assertEqual(r.cbs, d("80.00"))
		self.assertEqual(r.ibs, d("1.00"))

	def test_outra_classificacao_ou_outro_regime_e_recusado(self):
		casos = {
			"outra classificação": (item(classificacao_tributaria="200001"), NORMAL_2027),
			"sem classificação": (item(classificacao_tributaria=""), NORMAL_2027),
			"Simples": (item(), Operacao(ano=2027, crt="1")),
			"regime não informado": (item(), Operacao(ano=2027)),
		}
		for nome, (linha, operacao) in casos.items():
			with self.subTest(nome), self.assertRaisesRegex(ValueError, "2027.*alíquotas vigentes"):
				apurar(linha, operacao)

	def test_2028_continua_sem_aliquota_embutida(self):
		with self.assertRaisesRegex(ValueError, "2028"):
			apurar(item(), Operacao(ano=2028, crt="3"))


class TestCrtNaOperacao(unittest.TestCase):
	def test_crt_vem_do_cabecalho(self):
		self.assertEqual(operacao_de_documento({"crt_empresa": "3"}).crt, "3")
		self.assertEqual(operacao_de_documento({}).crt, "")


class TestAvisoDeIpi(unittest.TestCase):
	def test_avisa_de_2027_em_diante_com_aliquota(self):
		self.assertIn("Zona Franca", aviso_de_ipi(2027, d("0.05")))

	def test_silencia_antes_de_2027_ou_sem_aliquota(self):
		self.assertIsNone(aviso_de_ipi(2026, d("0.05")))
		self.assertIsNone(aviso_de_ipi(2027, d("0")))

	def test_nao_muda_o_valor(self):
		self.assertEqual(apurar(item(aliquota_ipi=d("0.05")), NORMAL_2027).ipi.valor, d("50.00"))


if __name__ == "__main__":
	unittest.main()
