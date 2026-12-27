# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""DIFAL da venda a não contribuinte: a decisão, o cálculo e o que chega à nota, à linha e ao razão."""

import unittest
from datetime import date
from decimal import Decimal as D

from erpnext_brasil.fiscal.documento.imposto_item import grupo_do_difal
from erpnext_brasil.fiscal.documento.produto import montar_icmstot
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.difal import (
	AliquotaInterna,
	DifalInvalido,
	conferir_cadastro,
	difal_devido,
	escolher_aliquota,
	pendencia,
)
from erpnext_brasil.integracao.mapeamento import item_fiscal_de_linha
from erpnext_brasil.integracao.tabela_de_impostos import linhas_de_imposto

VENDA = Operacao(destinatario_contribuinte=False, ano=2026, crt="3")


def item(**campos) -> ItemFiscal:
	padrao = {
		"valor_produtos": D("1000.00"),
		"aliquota_icms": D("0.12"),
		"aliquota_interna_destino": D("0.18"),
		"cst_ibs_cbs": "000",
		"classificacao_tributaria": "000001",
	}

	return ItemFiscal(**{**padrao, **campos})


class TestQuandoEDevido(unittest.TestCase):
	def test_so_na_venda_interestadual_a_nao_contribuinte_do_regime_normal(self):
		self.assertTrue(difal_devido("SP", "BA", True, "3"))
		# O excesso de sublimite apura o ICMS fora do DAS, como o regime normal.
		self.assertTrue(difal_devido("SP", "BA", True, "2"))

	def test_fora_dela_nao_e(self):
		for motivo, caso in {
			"interna": ("SP", "SP", True, "3"),
			"contribuinte": ("SP", "BA", False, "3"),
			"Simples": ("SP", "BA", True, "1"),
			"MEI": ("SP", "BA", True, "4"),
			"sem endereço do cliente": ("SP", "", True, "3"),
			"sem endereço da empresa": ("", "BA", True, "3"),
		}.items():
			with self.subTest(motivo):
				self.assertFalse(difal_devido(*caso))


class TestEscolhaDaAliquota(unittest.TestCase):
	CADASTRO = (
		AliquotaInterna("geral", "BA", date(2024, 1, 1), D("0.19")),
		AliquotaInterna("nova", "BA", date(2026, 3, 1), D("0.205")),
		AliquotaInterna("cerveja", "BA", date(2024, 1, 1), D("0.25"), D("0.02"), "2203"),
		AliquotaInterna("outra", "RJ", date(2024, 1, 1), D("0.20")),
	)

	def _nome(self, uf: str, ncm: str, em: date) -> str:
		regra = escolher_aliquota(self.CADASTRO, uf, ncm, em)

		return regra.nome if regra else ""

	def test_a_vigencia_comeca_no_proprio_dia(self):
		self.assertEqual(self._nome("BA", "84713012", date(2026, 2, 28)), "geral")
		self.assertEqual(self._nome("BA", "84713012", date(2026, 3, 1)), "nova")

	def test_o_ncm_especifico_vence_o_geral_mais_novo(self):
		self.assertEqual(self._nome("BA", "22030000", date(2026, 12, 1)), "cerveja")

	def test_sem_cadastro_nao_se_inventa(self):
		self.assertEqual(self._nome("AM", "84713012", date(2026, 12, 1)), "")
		self.assertEqual(self._nome("BA", "84713012", date(2023, 12, 31)), "")

	def test_produto_sem_ncm_usa_a_geral(self):
		self.assertEqual(self._nome("RJ", "", date(2026, 12, 1)), "outra")


class TestCadastro(unittest.TestCase):
	def test_aceita_a_isencao_e_o_ncm_parcial(self):
		conferir_cadastro("BA", "", D(0), D(0))
		conferir_cadastro("BA", "22", D("0.25"), D("0.02"))

	def test_recusa_o_que_daria_numero_impossivel(self):
		for caso in (
			("XX", "", D("0.18"), D(0)),
			("BA", "2", D("0.18"), D(0)),
			("BA", "220300001", D("0.18"), D(0)),
			("BA", "22O3", D("0.18"), D(0)),
			("BA", "", D("-0.18"), D(0)),
			("BA", "", D("0.98"), D("0.02")),
		):
			with self.subTest(caso), self.assertRaises(DifalInvalido):
				conferir_cadastro(*caso)


class TestPendencia(unittest.TestCase):
	def test_linha_completa_nao_tem(self):
		for aliquota in ("0.04", "0.07", "0.12"):
			self.assertEqual(pendencia("00", D(aliquota), True, "BA"), "")

	def test_isenta_e_nao_tributada_dispensam(self):
		for cst in ("40", "41"):
			self.assertEqual(pendencia(cst, D(0), False, "BA"), "")

	def test_diz_o_que_falta(self):
		self.assertIn("alíquota interna de BA", pendencia("00", D("0.12"), False, "BA"))
		self.assertIn("19.5%", pendencia("00", D("0.195"), True, "BA"))
		self.assertIn("0%", pendencia("60", D(0), True, "BA"))


class TestApuracao(unittest.TestCase):
	def test_a_base_e_unica(self):
		"""Convênio ICMS 236/2021, cl. 2ª, § 1º. Com base dupla o DIFAL daria 73,17."""
		self.assertEqual(apurar(item(), VENDA).valor_difal, D("60.00"))

	def test_o_fcp_vai_a_parte(self):
		apuracao = apurar(item(aliquota_fcp_destino=D("0.02")), VENDA)

		self.assertEqual((apuracao.valor_difal, apuracao.valor_fcp_destino), (D("60.00"), D("20.00")))

	def test_o_ipi_entra_na_base(self):
		"""Quem compra é consumidor final: o IPI compõe a base do ICMS, e a do destino é a mesma."""
		self.assertEqual(apurar(item(aliquota_ipi=D("0.10")), VENDA).valor_difal, D("66.00"))

	def test_a_reducao_da_origem_nao_diminui_o_do_destino(self):
		"""Convênio ICMS 153/2015, cl. 1ª, § 2º."""
		apuracao = apurar(item(reducao_icms=D("0.5")), VENDA)

		self.assertEqual((apuracao.icms.valor, apuracao.valor_difal), (D("60.00"), D("60.00")))

	def test_carga_interna_menor_nao_vira_credito(self):
		apuracao = apurar(item(aliquota_interna_destino=D(0)), VENDA)

		self.assertEqual(apuracao.valor_difal, D("0.00"))
		self.assertEqual(grupo_do_difal(apuracao)["pICMSUFDest"], "0.0000")

	def test_sai_da_base_do_pis_cofins_e_do_ibs_e_cbs(self):
		sem, com = apurar(item(aliquota_interna_destino=None), VENDA), apurar(item(), VENDA)

		self.assertEqual(sem.pis_cofins.base - com.pis_cofins.base, D("60.00"))
		self.assertEqual(
			sem.ibs_cbs.base - com.ibs_cbs.base, D("60.00") - (sem.pis_cofins.total - com.pis_cofins.total)
		)

	def test_nao_se_soma_ao_total_da_nota(self):
		apuracao = apurar(item(aliquota_fcp_destino=D("0.02")), VENDA)

		self.assertEqual(apuracao.total_item - apuracao.ibs_cbs.total, D("1000.00"))

	def test_a_devolucao_estorna(self):
		apuracao = apurar(
			item(valor_produtos=D("-1000.00"), aliquota_fcp_destino=D("0.02")),
			Operacao(destinatario_contribuinte=False, ano=2026, crt="3", devolucao=True),
		)

		self.assertEqual((apuracao.valor_difal, apuracao.valor_fcp_destino), (D("-60.00"), D("-20.00")))

	def test_sem_regra_nao_ha_grupo_nem_total(self):
		apuracao = apurar(item(aliquota_interna_destino=None), VENDA)

		self.assertIsNone(grupo_do_difal(apuracao))
		self.assertNotIn("vICMSUFDest", montar_icmstot([apuracao])["ICMSTot"])


class TestNotaELinha(unittest.TestCase):
	def test_o_total_soma_os_itens_na_ordem_do_esquema(self):
		apuracoes = [apurar(item(aliquota_fcp_destino=D("0.02")), VENDA)] * 2
		total = montar_icmstot(apuracoes)["ICMSTot"]

		self.assertEqual((total["vFCPUFDest"], total["vICMSUFDest"]), ("40.00", "120.00"))
		self.assertEqual(
			list(total)[2:7], ["vICMSDeson", "vFCPUFDest", "vICMSUFDest", "vICMSUFRemet", "vFCP"]
		)

	def test_a_regra_gravada_decide_e_zero_e_aliquota(self):
		linha = {"net_amount": 100, "br_aliquota_interna_destino": 0}

		self.assertIsNone(item_fiscal_de_linha(linha).aliquota_interna_destino)
		self.assertEqual(
			item_fiscal_de_linha({**linha, "br_regra_difal": "BA-2024-01-01"}).aliquota_interna_destino, 0
		)

	def test_no_razao_sai_da_receita_sem_mudar_o_total(self):
		contas = {"DIFAL": "DIFAL - T", "FCP do destino": "FCP - T"}
		linhas = linhas_de_imposto(
			[apurar(item(aliquota_fcp_destino=D("0.02")), VENDA)], contas, "Dedução - T"
		)

		self.assertEqual([linha["tax_amount"] for linha in linhas], [60, -60, 20, -20])


if __name__ == "__main__":
	unittest.main()
