# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A extinção de PIS/COFINS em 2027, vista na apuração, no XML, nos totais e no razão.

Fonte: LC 214/2025 (CBS substitui PIS e COFINS a partir de 01/01/2027).
"""

import unittest
from decimal import Decimal

from erpnext_brasil.contabil.lancamento import gerar_lancamentos_venda
from erpnext_brasil.fiscal.documento.imposto_item import montar_imposto_item
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar, apurar_documento
from erpnext_brasil.integracao.mapeamento import resultado_para_campos
from erpnext_brasil.integracao.tabela_de_impostos import linhas_de_imposto


def d(v: str) -> Decimal:
	return Decimal(v)


def item() -> ItemFiscal:
	return ItemFiscal(
		valor_produtos=d("1000.00"),
		aliquota_icms=d("0.18"),
		aliquota_ibs_uf=d("0.0005"),
		aliquota_ibs_mun=d("0.0005"),
		aliquota_cbs=d("0.104"),
		cst_ibs_cbs="000",
		classificacao_tributaria="000001",
	)


class TestApuracaoNaVirada(unittest.TestCase):
	def test_2027_nao_tem_pis_nem_cofins_em_nenhum_regime(self):
		for regime in ("cumulativo", "nao_cumulativo"):
			with self.subTest(regime=regime):
				a = apurar(item(), Operacao(ano=2027, regime_pis_cofins=regime))

				self.assertTrue(a.pis_cofins.extinto)
				self.assertEqual(a.pis_cofins.base, d("0.00"))
				self.assertEqual(a.pis_cofins.total, d("0.00"))

	def test_2026_continua_calculando(self):
		a = apurar(item(), Operacao(ano=2026))

		self.assertFalse(a.pis_cofins.extinto)
		self.assertEqual(a.pis_cofins.base, d("820.00"))
		self.assertEqual(a.pis_cofins.total, d("29.93"))

	def test_so_a_base_de_ibs_e_cbs_muda_com_a_extincao(self):
		"""PIS e COFINS deixam de ser excluídos da base porque deixam de existir."""
		antes = apurar(item(), Operacao(ano=2026))
		depois = apurar(item(), Operacao(ano=2027))

		self.assertEqual(depois.ibs_cbs.base - antes.ibs_cbs.base, antes.pis_cofins.total)
		self.assertEqual(depois.base_icms, antes.base_icms)
		self.assertEqual(depois.icms.valor, antes.icms.valor)


class TestSaidasDe2027(unittest.TestCase):
	def test_xml_do_item_omite_os_grupos(self):
		grupo = montar_imposto_item(apurar(item(), Operacao(ano=2027)), cst_icms="00")["imposto"]

		self.assertNotIn("PIS", grupo)
		self.assertNotIn("COFINS", grupo)

	def test_xml_do_item_de_2026_mantem_os_grupos(self):
		grupo = montar_imposto_item(apurar(item(), Operacao(ano=2026)), cst_icms="00")["imposto"]

		self.assertIn("PIS", grupo)
		self.assertIn("COFINS", grupo)

	def test_razao_nao_tem_partida_de_pis_cofins(self):
		partidas = gerar_lancamentos_venda(apurar_documento([item()], Operacao(ano=2027)))
		contas = {p.conta_credito for p in partidas}

		self.assertNotIn("PIS a Recolher", contas)
		self.assertNotIn("COFINS a Recolher", contas)
		self.assertIn("CBS a Recolher", contas)

	def test_campos_da_linha_e_tabela_de_impostos_ficam_sem_pis_cofins(self):
		apuracao = apurar(item(), Operacao(ano=2027))
		campos = resultado_para_campos(apuracao)
		contas = {"PIS": "PIS - X", "COFINS": "COFINS - X", "CBS": "CBS - X"}

		self.assertEqual(campos["br_base_pis_cofins"], d("0.00"))
		self.assertEqual(campos["br_valor_pis"], d("0.00"))
		self.assertEqual(campos["br_valor_cofins"], d("0.00"))
		self.assertEqual([linha["description"] for linha in linhas_de_imposto([apuracao], contas)], ["CBS"])


if __name__ == "__main__":
	unittest.main()
