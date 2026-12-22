# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Ente público: classificação, retenção, IBS/CBS, grupos da NF-e e estágios da despesa."""

import unittest
from datetime import date
from decimal import Decimal as D

from erpnext_brasil.contabil.despesa_publica import (
	DespesaPublica,
	diferencas_por_natureza,
	natureza_da_informacao,
)
from erpnext_brasil.fiscal.documento.chave_acesso import calcular_dv
from erpnext_brasil.fiscal.documento.compra_publica_xml import (
	grupo_compra,
	grupo_compra_governamental,
	grupo_retencao,
)
from erpnext_brasil.fiscal.documento.ibs_cbs_xml import grupo_ibscbs_item
from erpnext_brasil.fiscal.ente_publico import ESTADO, MUNICIPIO, UNIAO, classificar
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.compra_publica import CompraPublica, redutor_do_ano
from erpnext_brasil.fiscal.impostos.retencao_publica import (
	DISPENSADO,
	NATUREZAS,
	calcular_retencao_publica,
)

BENS, COMBUSTIVEIS, _, _, _, SERVICOS = NATUREZAS
EM_2027 = date(2027, 3, 10)
CNPJ = "12345678000195"


def _apurar(tipo_ente="4", valor="1000.00", ano=2027, **extra):
	item = ItemFiscal(
		valor_produtos=D(valor),
		cst_ibs_cbs="000",
		classificacao_tributaria=extra.pop("classificacao", "000001"),
	)
	compra = CompraPublica(tipo_ente, "1") if tipo_ente else None

	return apurar(item, Operacao(ano=ano, crt="3", compra_publica=compra, **extra)).ibs_cbs


def _chave(cnpj=CNPJ, modelo="55"):
	base = f"352703{cnpj}{modelo}001000000123112345678"

	return base + calcular_dv(base)


class TestClassificacao(unittest.TestCase):
	def test_esfera_pelo_codigo(self):
		for codigo, esfera in (
			("101-5", UNIAO),
			("1236", ESTADO),
			("124-4", MUNICIPIO),
			("112-0", MUNICIPIO),
		):
			with self.subTest(codigo=codigo):
				self.assertEqual(classificar(codigo).esfera, esfera)

	def test_empresa_comum_nao_e_ente_publico(self):
		for codigo in ("206-2", "", None, "abc"):
			with self.subTest(codigo=codigo):
				self.assertIsNone(classificar(codigo))

	def test_tipo_na_nfe(self):
		casos = (("134-1", "", "1"), ("123-6", "SP", "2"), ("123-6", "df", "3"), ("124-4", "", "4"))

		for codigo, uf, esperado in (*casos, ("121-0", "", "5"), ("135-0", "", "6")):
			with self.subTest(codigo=codigo, uf=uf):
				self.assertEqual(classificar(codigo).tipo_na_nfe(uf), esperado)

	def test_estado_sem_uf_nao_e_adivinhado(self):
		with self.assertRaises(ValueError):
			classificar("123-6").tipo_na_nfe()

	def test_direito_privado_fica_fora_da_compra_governamental(self):
		for codigo in ("201-1", "203-8", "122-8", "127-9"):
			with self.subTest(codigo=codigo), self.assertRaises(ValueError):
				classificar(codigo).tipo_na_nfe("SP")

	def test_so_a_estatal_da_uniao_retem(self):
		self.assertTrue(classificar("203-8", UNIAO).retem_ir)
		self.assertFalse(classificar("203-8", MUNICIPIO).retem_ir)
		self.assertFalse(classificar("203-8").retem_ir)


class TestRetencao(unittest.TestCase):
	def test_uniao_retem_ir_e_csll(self):
		r = calcular_retencao_publica(classificar("101-5"), SERVICOS, D("1000"), EM_2027)

		self.assertEqual((r.ir, r.csll, r.liquido), (D("48.00"), D("10.00"), D("942.00")))
		self.assertEqual(r.codigo_receita, "5190")

	def test_municipio_retem_so_ir_e_fica_com_ele(self):
		r = calcular_retencao_publica(classificar("124-4"), BENS, D("1000"), EM_2027)

		self.assertEqual((r.ir, r.csll, r.codigo_receita), (D("12.00"), D("0.00"), ""))

	def test_dispensa_de_dez_reais_so_vale_para_a_uniao(self):
		uniao = calcular_retencao_publica(classificar("101-5"), BENS, D("400"), EM_2027)
		municipio = calcular_retencao_publica(classificar("124-4"), BENS, D("400"), EM_2027)

		self.assertEqual(uniao.total, 0)
		self.assertIn("135", uniao.motivo)
		self.assertEqual(municipio.ir, D("4.80"))

	def test_dispensados(self):
		for natureza, simples in ((DISPENSADO, False), (BENS, True)):
			with self.subTest(natureza=natureza):
				r = calcular_retencao_publica(classificar("101-5"), natureza, D("1000"), EM_2027, simples)
				self.assertEqual((r.total, r.liquido), (0, D("1000.00")))
				self.assertTrue(r.motivo)

	def test_federal_antes_de_2027_e_recusado_e_municipal_nao(self):
		em_2026 = date(2026, 12, 22)

		with self.assertRaisesRegex(ValueError, "1.234/2012"):
			calcular_retencao_publica(classificar("101-5"), BENS, D("1000"), em_2026)

		self.assertEqual(
			calcular_retencao_publica(classificar("124-4"), BENS, D("1000"), em_2026).ir, D("12.00")
		)

	def test_estatal_sem_esfera_pede_o_dado(self):
		with self.assertRaisesRegex(ValueError, "estatal"):
			calcular_retencao_publica(classificar("201-1"), BENS, D("1000"), EM_2027)

	def test_devolucao_estorna(self):
		r = calcular_retencao_publica(classificar("101-5"), SERVICOS, D("-1000"), EM_2027)

		self.assertEqual(r.total, D("-58.00"))


class TestIbsCbs(unittest.TestCase):
	def test_destinacao_de_2027_alcanca_so_o_ibs(self):
		"""LC 214/2025, art. 372, e regras UB18-20, UB37-20 e UB56-20."""
		esperado = {
			"1": ("0", "0", "0.105"),
			"2": ("0.001", "0", "0.104"),
			"3": ("0.001", "0", "0.104"),
			"4": ("0", "0.001", "0.104"),
			"5": ("0.0005", "0.0005", "0.104"),
			"6": ("0.0005", "0.0005", "0.104"),
		}

		for tipo, aliquotas in esperado.items():
			with self.subTest(tipo=tipo):
				r = _apurar(tipo)
				self.assertEqual(
					(r.aliquota_ibs_uf, r.aliquota_ibs_mun, r.aliquota_cbs), tuple(D(a) for a in aliquotas)
				)

	def test_redutor_de_2027(self):
		r = _apurar("4")

		self.assertEqual(r.cbs, D("62.71"))  # 1000 x 10,4% x (1 - 39,7%)
		self.assertEqual(r.ibs_mun, D("0.60"))

	def test_antes_da_cobranca_nada_muda(self):
		self.assertEqual(_apurar("4", ano=2026), _apurar(None, ano=2026))

	def test_redutor_nao_publicado_e_recusado(self):
		self.assertEqual(redutor_do_ano(2027), D("0.397"))

		with self.assertRaisesRegex(ValueError, "2028"):
			redutor_do_ano(2028)

	def test_ano_sem_regra_e_classificacao_sem_suporte_sao_recusados(self):
		with self.assertRaises(ValueError):
			_apurar("4", ano=2028)

		with self.assertRaisesRegex(ValueError, "cClassTrib"):
			item = ItemFiscal(D("10"), aliquota_ibs_uf=D(0), aliquota_ibs_mun=D(0), aliquota_cbs=D("0.05"))
			apurar(item, Operacao(ano=2027, crt="3", compra_publica=CompraPublica("4", "1")))

	def test_composicao_soma_o_cobrado_em_qualquer_valor(self):
		"""UB82a-20 tolera só R$ 0,04, e nota pública costuma ser grande."""
		for tipo in "123456":
			for valor in ("0.05", "1000.00", "98765432.10"):
				with self.subTest(tipo=tipo, valor=valor):
					r = _apurar(tipo, valor)
					self.assertEqual(sum(r.valores_originais), r.total)

	def test_devolucao_inverte_valores_e_composicao(self):
		venda, devolucao = _apurar("1"), _apurar("1", "-1000.00", devolucao=True)

		self.assertEqual(devolucao.total, -venda.total)
		self.assertEqual(devolucao.valores_originais, tuple(-v for v in venda.valores_originais))


class TestXml(unittest.TestCase):
	def test_item_na_ordem_do_leiaute(self):
		grupo = grupo_ibscbs_item(_apurar("4"), "000", "000001")["IBSCBS"]["gIBSCBS"]

		self.assertEqual(list(grupo), ["vBC", "gIBSUF", "gIBSMun", "vIBS", "gCBS", "gTribCompraGov"])
		self.assertEqual(list(grupo["gCBS"]), ["pCBS", "gRed", "vCBS"])
		self.assertEqual(grupo["gCBS"]["gRed"], {"pRedAliq": "0.0000", "pAliqEfet": "6.2712"})
		self.assertEqual(
			list(grupo["gTribCompraGov"]),
			["pAliqIBSUF", "vTribIBSUF", "pAliqIBSMun", "vTribIBSMun", "pAliqCBS", "vTribCBS"],
		)

	def test_venda_comum_nao_ganha_grupo_de_compra_publica(self):
		grupo = grupo_ibscbs_item(_apurar(None), "000", "000001")["IBSCBS"]["gIBSCBS"]

		self.assertNotIn("gTribCompraGov", grupo)
		self.assertNotIn("gRed", grupo["gCBS"])

	def test_grupo_do_ide(self):
		chave = _chave()
		pago = CompraPublica("4", "3", (chave,))

		self.assertEqual(
			grupo_compra_governamental(CompraPublica("1", "1"), D("0.397"), CNPJ),
			{"tpEnteGov": "1", "pRedutor": "39.7000", "tpOperGov": "1"},
		)
		self.assertEqual(grupo_compra_governamental(pago, D("0.397"), CNPJ)["refDFeAnt"], [chave])

	def test_chave_anterior_ruim_e_recusada(self):
		boa = _chave()
		ruins = (
			boa[:-1],
			boa[:-1] + str((int(boa[-1]) + 1) % 10),
			_chave(modelo="65"),
			_chave("99999999000191"),
		)

		for chaves in (*((ruim,) for ruim in ruins), (boa, boa)):
			with self.subTest(chaves=chaves), self.assertRaises(ValueError):
				grupo_compra_governamental(CompraPublica("4", "3", chaves), D("0.397"), CNPJ)

	def test_pagamento_e_referencia_coerentes(self):
		for operacao, chaves in (("3", ()), ("1", (_chave(),)), ("2", ())):
			with self.subTest(operacao=operacao), self.assertRaises(ValueError):
				CompraPublica("4", operacao, chaves)

	def test_empenho_e_retencao(self):
		self.assertEqual(grupo_compra("2027NE000123", "", " C-1 "), {"xNEmp": "2027NE000123", "xCont": "C-1"})
		self.assertIsNone(grupo_compra())
		self.assertIsNone(grupo_retencao(D("100"), D(0), D(0)))
		self.assertEqual(
			grupo_retencao(D("1000"), D("48"), D("10")),
			{"vRetCSLL": "10.00", "vBCIRRF": "1000.00", "vIRRF": "48.00"},
		)

		with self.assertRaises(ValueError):
			grupo_compra("N" * 23)


class TestDespesa(unittest.TestCase):
	def test_estagios_e_restos_a_pagar(self):
		despesa = DespesaPublica.empenhar(D("100"), D("150")).liquidar(D("70")).pagar(D("50"))
		restos = despesa.restos_a_pagar()

		self.assertEqual((restos.processados, restos.nao_processados), (D("20"), D("30")))

	def test_nenhum_estagio_passa_do_anterior(self):
		despesa = DespesaPublica.empenhar(D("100"), D("100"))

		for acao in (
			lambda: DespesaPublica.empenhar(D("101"), D("100")),
			lambda: despesa.liquidar(D("101")),
			lambda: despesa.pagar(D("1")),
			lambda: despesa.liquidar(D("0")),
			lambda: DespesaPublica(D("10"), D("5"), D("6")),
		):
			with self.subTest(acao=acao), self.assertRaises(ValueError):
				acao()

	def test_natureza_fecha_sozinha(self):
		certo = [
			("3.1", D("10"), D(0)),
			("2.1", D(0), D("10")),
			("6.2", D("10"), D(0)),
			("6.3", D(0), D("10")),
		]
		misturado = [("1.1", D("10"), D(0)), ("8.1", D(0), D("10"))]

		self.assertEqual(diferencas_por_natureza(certo), {})
		self.assertEqual(diferencas_por_natureza(misturado), {"patrimonial": D("10"), "controle": D("-10")})

	def test_conta_fora_do_pcasp(self):
		for conta in ("9.1", "", None, "X"):
			with self.subTest(conta=conta), self.assertRaises(ValueError):
				natureza_da_informacao(conta)
