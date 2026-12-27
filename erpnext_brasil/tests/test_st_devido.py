# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `fiscal/impostos/st_devido.py` e do ICMS-ST dentro da apuração do item."""

import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal as d

from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.difal import AliquotaInterna
from erpnext_brasil.fiscal.impostos.margem_st import (
	AJUSTAR,
	FCP_NO_AJUSTE,
	FCP_SOMADO,
	NAO_AJUSTAR,
	MargemSt,
)
from erpnext_brasil.fiscal.impostos.st_devido import (
	CSOSN_COM_ST,
	CST_COM_ST,
	ParametrosSt,
	StIncompleto,
	VendaSt,
	margem_sem_uso,
	parametros_do_st,
	pede_st,
)
from erpnext_brasil.integracao.mapeamento import campos_do_st, item_fiscal_de_linha, resultado_para_campos
from erpnext_brasil.integracao.tabela_de_impostos import FCP_ST, ICMS_ST, linhas_de_imposto
from erpnext_brasil.setup.campos import todos_os_campos

INICIO = date(2026, 1, 1)
PARA_FORA = VendaSt("SP", "PE", contribuinte=True, revenda=True, crt="3")
NO_ESTADO = replace(PARA_FORA, uf_origem="PE")
MARGEM = MargemSt("PE-0100100", "PE", "0100100", d("0.40"), AJUSTAR, INICIO)
INTERNA = AliquotaInterna("PE", "PE", INICIO, d("0.17"))
COM_FCP = replace(INTERNA, fcp=d("0.02"))
NACIONAL = "0"


def _parametros(venda=PARA_FORA, margem=MARGEM, interna=INTERNA, aliquota=d("0.07"), origem=NACIONAL):
	return parametros_do_st(venda, margem, interna, aliquota, origem)


class TestQuandoCalcula(unittest.TestCase):
	def test_quem_pede_e_a_situacao_tributaria(self):
		self.assertTrue(all((pede_st("10", ""), pede_st("70", ""), pede_st("", "201"), pede_st("", "202"))))
		self.assertFalse(any((pede_st("00", ""), pede_st("60", ""), pede_st("", "102"), pede_st("", ""))))

	def test_avisa_so_quando_a_margem_ficaria_sem_uso(self):
		self.assertTrue(margem_sem_uso(PARA_FORA, "00", "", MARGEM))
		self.assertTrue(margem_sem_uso(PARA_FORA, "", "102", MARGEM))

		sem_aviso = {
			"já calcula": (PARA_FORA, "10", "", MARGEM),
			"já retido por outro": (PARA_FORA, "60", "", MARGEM),
			"sem margem": (PARA_FORA, "00", "", None),
			"linha ainda sem CST": (PARA_FORA, "", "", MARGEM),
			"consumidor": (replace(PARA_FORA, contribuinte=False), "00", "", MARGEM),
			"uso e consumo": (replace(PARA_FORA, revenda=False), "00", "", MARGEM),
		}

		for caso, dados in sem_aviso.items():
			with self.subTest(caso):
				self.assertFalse(margem_sem_uso(*dados))


class TestParametros(unittest.TestCase):
	def test_regime_normal_para_outro_estado(self):
		self.assertEqual(_parametros(), ParametrosSt(d("0.568675"), d("0.17"), d("0"), d("0.07")))

	def test_dentro_do_estado_a_margem_e_a_original(self):
		self.assertEqual(
			_parametros(NO_ESTADO, aliquota=d("0.17")), ParametrosSt(d("0.40"), d("0.17"), d("0"), d("0.17"))
		)

	def test_o_simples_usa_a_margem_original_e_deduz_a_aliquota_de_quem_nao_e_optante(self):
		"""Convênio ICMS 142/2018, cl. 11ª, § 1º, e 13ª, § 1º. De SP para PE são 7%, ou 4% no importado."""
		simples = {"crt": "1"}
		casos = (
			(replace(PARA_FORA, **simples), NACIONAL, d("0.07")),
			(replace(PARA_FORA, **simples), "1", d("0.04")),
			(replace(NO_ESTADO, **simples), NACIONAL, d("0.17")),
		)

		for venda, origem, deduzida in casos:
			with self.subTest(venda=venda, origem=origem):
				parametros = _parametros(venda, aliquota=d("0"), origem=origem)
				self.assertEqual((parametros.margem, parametros.aliquota_propria), (d("0.40"), deduzida))

	def test_o_fcp_entra_no_ajuste_conforme_o_cadastro(self):
		somado = _parametros(margem=replace(MARGEM, fcp_no_ajuste=FCP_SOMADO), interna=COM_FCP)
		sem = _parametros(margem=replace(MARGEM, fcp_no_ajuste=FCP_NO_AJUSTE[1]), interna=COM_FCP)

		# 1,40 x 0,93 / 0,81 - 1 e 1,40 x 0,93 / 0,83 - 1
		self.assertEqual((somado.margem, sem.margem), (d("0.607407"), d("0.568675")))
		self.assertEqual((somado.aliquota_interna, somado.aliquota_fcp), (d("0.17"), d("0.02")))

	def test_o_fcp_so_e_perguntado_quando_muda_a_conta(self):
		with self.assertRaisesRegex(StIncompleto, "entra no ajuste"):
			_parametros(interna=COM_FCP)

		self.assertEqual(
			_parametros(margem=replace(MARGEM, ajuste=NAO_AJUSTAR), interna=COM_FCP).margem, d("0.40")
		)
		self.assertEqual(_parametros(replace(PARA_FORA, crt="1"), interna=COM_FCP).margem, d("0.40"))

	def test_o_que_falta_e_dito(self):
		casos = {
			"estado da empresa": {"venda": replace(PARA_FORA, uf_destino="")},
			"só na venda a contribuinte": {"venda": replace(PARA_FORA, contribuinte=False)},
			"uso, consumo ou ativo": {"venda": replace(PARA_FORA, revenda=False)},
			"margem do produto em PE": {"margem": None},
			"alíquota interna de PE": {"interna": None},
			"operação própria": {"aliquota": d("0")},
			"4%, 7% ou 12%.*18%": {"aliquota": d("0.18")},
			"não destaca o FCP": {"venda": NO_ESTADO, "interna": COM_FCP, "aliquota": d("0.17")},
			"origem da mercadoria": {"venda": replace(PARA_FORA, crt="1"), "origem": ""},
		}

		for motivo, dados in casos.items():
			with self.subTest(motivo), self.assertRaisesRegex(StIncompleto, motivo):
				_parametros(**dados)


class TestNaApuracao(unittest.TestCase):
	ITEM = ItemFiscal(
		valor_produtos=d("1000.00"), aliquota_icms=d("0.07"), aliquota_ipi=d("0.10"), st=_parametros()
	)
	VENDA = Operacao(crt="3", ano=2026)

	def test_base_com_ipi_e_deducao_do_proprio(self):
		"""(1.000 + 100 de IPI) x 1,568675 = 1.725,54; x 17% = 293,34; menos 70,00."""
		apurado = apurar(self.ITEM, self.VENDA)

		self.assertEqual(
			(apurado.st.base, apurado.st.valor, apurado.st.fcp), (d("1725.54"), d("223.34"), d("0.00"))
		)
		self.assertEqual(apurado.icms.valor, d("70.00"))

	def test_soma_ao_total_e_nao_mexe_nos_outros_tributos(self):
		com, sem = apurar(self.ITEM, self.VENDA), apurar(replace(self.ITEM, st=None), self.VENDA)

		self.assertEqual(com.total_item - sem.total_item, d("223.34"))
		self.assertEqual(
			(com.icms, com.ipi, com.pis_cofins, com.ibs_cbs), (sem.icms, sem.ipi, sem.pis_cofins, sem.ibs_cbs)
		)

	def test_o_fcp_retido_incide_sobre_a_base_do_st(self):
		item = replace(self.ITEM, st=replace(self.ITEM.st, aliquota_fcp=d("0.02")))
		com, sem = apurar(item, self.VENDA), apurar(self.ITEM, self.VENDA)

		self.assertEqual(com.st.fcp, d("34.51"))
		self.assertEqual(com.total_item - sem.total_item, d("34.51"))

	def test_o_simples_deduz_o_que_nao_destaca(self):
		"""1.000 x 1,40 x 17% = 238,00; menos 70,00 de 7%, com ICMS próprio zero na nota."""
		item = ItemFiscal(
			valor_produtos=d("1000.00"), st=_parametros(replace(PARA_FORA, crt="1"), aliquota=d("0"))
		)
		apurado = apurar(item, Operacao(crt="1", ano=2026))

		self.assertEqual((apurado.icms.valor, apurado.st.valor), (d("0.00"), d("168.00")))

	def test_a_reducao_do_proprio_diminui_a_deducao(self):
		apurado = apurar(replace(self.ITEM, reducao_icms=d("0.50")), self.VENDA)

		self.assertEqual((apurado.icms.valor, apurado.st.valor), (d("35.00"), d("258.34")))

	def test_a_devolucao_estorna(self):
		volta = apurar(replace(self.ITEM, valor_produtos=d("-1000.00")), replace(self.VENDA, devolucao=True))

		self.assertEqual((volta.st.base, volta.st.valor), (d("-1725.54"), d("-223.34")))
		self.assertEqual(volta.total_item, -apurar(self.ITEM, self.VENDA).total_item)


class TestNaLinhaDaFatura(unittest.TestCase):
	"""A costura: o que a linha guarda, a apuração lê de volta igual."""

	PARAMETROS = ParametrosSt(d("0.568675"), d("0.17"), d("0.02"), d("0.07"))

	def _linha(self, **outros) -> dict:
		return {
			"net_amount": 1000,
			"br_aliquota_icms": 7,
			**campos_do_st(self.PARAMETROS, "PE-1", None),
			**outros,
		}

	def test_os_parametros_voltam_iguais(self):
		self.assertEqual(item_fiscal_de_linha(self._linha()).st, self.PARAMETROS)

	def test_sem_a_regra_gravada_nao_ha_st(self):
		self.assertIsNone(item_fiscal_de_linha(self._linha(br_regra_st=None)).st)
		self.assertEqual(set(campos_do_st(None, "", None).values()), {None, d("0")})

	def test_a_tabela_de_impostos_soma_o_retido_ao_total(self):
		apurado = apurar(item_fiscal_de_linha(self._linha()), Operacao(crt="3", ano=2026))
		campos = resultado_para_campos(apurado)
		linhas = linhas_de_imposto([apurado], {ICMS_ST: "ST - X", FCP_ST: "FCP - X"})

		# 1.568,68 x 17% - 70,00 e 1.568,68 x 2%
		self.assertEqual((campos["br_base_st"], campos["br_valor_st"]), (d("1568.68"), d("196.68")))
		self.assertEqual(
			[(linha["account_head"], linha["tax_amount"]) for linha in linhas],
			[("ST - X", d("196.68")), ("FCP - X", d("31.37"))],
		)

	def test_so_a_venda_oferece_a_situacao_com_st(self):
		campos = todos_os_campos()

		for doctype in ("Sales Invoice Item", "POS Invoice Item", "Purchase Invoice Item", "Item"):
			opcoes = {
				opcao
				for campo in campos[doctype]
				if campo["fieldname"].startswith(("br_cst_icms", "br_csosn"))
				for opcao in campo["options"].split("\n")
			}

			with self.subTest(doctype):
				esperado = {*CST_COM_ST, *CSOSN_COM_ST} if doctype == "Sales Invoice Item" else set()
				self.assertEqual(opcoes & {*CST_COM_ST, *CSOSN_COM_ST}, esperado)


if __name__ == "__main__":
	unittest.main()
