# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Do cadastro à DPS: um serviço por nota, discriminação, carga tributária e os rótulos dos campos.

Teste-âncora: `test_itens_de_servicos_diferentes_nao_viram_uma_nota`.
"""

import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal as D

from erpnext_brasil.fiscal.codigos.tabelas_nfse import TabelaNfse
from erpnext_brasil.fiscal.documento.caminho_nfse import REGIMES
from erpnext_brasil.fiscal.documento.dps_dados import (
	CargaTributaria,
	DpsInvalida,
	RegimeEspecial,
	SimplesNacional,
	TributacaoIss,
)
from erpnext_brasil.fiscal.documento.fatura_de_servico import (
	REGIMES_ESPECIAIS,
	SIMPLES_POR_REGIME,
	TRIBUTACOES_DO_ISS,
	LinhaDeServico,
	carga_da_empresa,
	discriminacao,
	edicao_do_indicador,
	recusa_sem_cobranca,
	servico_unico,
	so_tem_servicos,
)
from erpnext_brasil.fiscal.documento.texto import texto_livre

CONSULTA = LinhaDeServico("CONS", "Consulta", D(1), "040101", "001", "123012200", "030102", "000", "000001")
ZERO = (D(0), D(0), D(0))


class TestServicoUnico(unittest.TestCase):
	def test_itens_do_mesmo_servico_viram_uma_nota(self):
		self.assertEqual(servico_unico([CONSULTA, replace(CONSULTA, item="RET", nome="Retorno")]), CONSULTA)

	def test_itens_de_servicos_diferentes_nao_viram_uma_nota(self):
		for campo, rotulo in (
			("codigo_nacional", "tributação nacional"),
			("codigo_municipal", "tributação municipal"),
			("nbs", "NBS"),
			("indicador_operacao", "indicador"),
			("cst_ibs_cbs", "CST"),
			("classificacao", "cClassTrib"),
		):
			with self.subTest(campo), self.assertRaisesRegex(DpsInvalida, f"CONS e OUTRO.*{rotulo}"):
				servico_unico([CONSULTA, CONSULTA, replace(CONSULTA, item="OUTRO", **{campo: "9"})])

	def test_item_sem_codigo_e_recusado_pelo_nome_mesmo_no_fim(self):
		with self.assertRaisesRegex(DpsInvalida, "SEM não tem o Código de tributação nacional"):
			servico_unico([CONSULTA, replace(CONSULTA, item="SEM", codigo_nacional="")])

	def test_mercadoria_e_fatura_vazia_sao_recusadas(self):
		with self.assertRaisesRegex(DpsInvalida, "CONS é mercadoria"):
			servico_unico([replace(CONSULTA, de_estoque=True)])

		with self.assertRaisesRegex(DpsInvalida, "não tem itens"):
			servico_unico([])


class TestSoTemServicos(unittest.TestCase):
	def test_decide_pelo_cadastro_dos_itens(self):
		for itens, esperado in (
			([(False, "040101")], True),
			([(False, "040101"), (False, "")], True),
			([(False, "")], False),
			([(False, "040101"), (True, "")], False),
			([(True, "040101")], False),
			([], False),
		):
			with self.subTest(itens=itens):
				self.assertIs(so_tem_servicos(itens), esperado)


class TestSemCobranca(unittest.TestCase):
	def test_so_a_fatura_com_valor_a_pagar_gera_nota(self):
		self.assertEqual(recusa_sem_cobranca("F-1", D("0.01")), "")

		for total in (D(0), D("0.00"), D("-5")):
			with self.subTest(total):
				self.assertRegex(
					recusa_sem_cobranca("F-1", total), "F-1 não tem cobrança.*não há operação tributável"
				)


class TestDiscriminacao(unittest.TestCase):
	def test_quantidade_so_quando_nao_e_uma(self):
		linhas = [replace(CONSULTA, quantidade=D(q)) for q in ("1.000", "10", "2.50", "100")]

		self.assertEqual(
			discriminacao(linhas, date(2026, 12, 20)),
			"Consulta; 10 x Consulta; 2,5 x Consulta; 100 x Consulta - Competência 12/2026",
		)

	def test_a_competencia_e_o_mes_e_nao_o_dia_do_atendimento(self):
		self.assertEqual(discriminacao([CONSULTA], date(2027, 1, 5)), "Consulta - Competência 01/2027")

	def test_o_leiaute_nao_junta_um_servico_ao_outro(self):
		"""A montagem da DPS troca quebra de linha por espaço, e a separação não pode depender dela."""
		texto = discriminacao([CONSULTA, replace(CONSULTA, nome="Retorno")], date(2026, 12, 20))

		self.assertEqual(texto_livre(texto), texto)


class TestCarga(unittest.TestCase):
	def test_cada_regime_informa_da_sua_forma(self):
		tres = (D("0.13"), D(0), D("0.03"))

		self.assertEqual(carga_da_empresa(SimplesNacional.MEI, D("0.06"), tres), CargaTributaria())
		self.assertEqual(
			carga_da_empresa(SimplesNacional.ME_EPP, D("0.06"), tres),
			CargaTributaria(percentual_simples=D("0.06")),
		)
		self.assertEqual(
			carga_da_empresa(SimplesNacional.ME_EPP, D(0), tres), CargaTributaria(percentuais=tres)
		)
		self.assertEqual(
			carga_da_empresa(SimplesNacional.NAO_OPTANTE, D("0.06"), tres), CargaTributaria(percentuais=tres)
		)

	def test_tudo_zerado_e_falta_e_nao_carga_zero(self):
		for simples in SimplesNacional:
			with self.subTest(simples):
				self.assertEqual(carga_da_empresa(simples, D(0), ZERO), CargaTributaria())


class TestRotulos(unittest.TestCase):
	def test_todo_regime_do_cadastro_tem_codigo(self):
		self.assertEqual(set(SIMPLES_POR_REGIME), set(REGIMES))
		self.assertIs(SIMPLES_POR_REGIME["Simples Nacional - MEI"], SimplesNacional.MEI)
		self.assertIs(SIMPLES_POR_REGIME["Regime Normal"], SimplesNacional.NAO_OPTANTE)

	def test_so_ficam_de_fora_o_nenhum_e_a_exportacao(self):
		self.assertEqual(set(RegimeEspecial) - set(REGIMES_ESPECIAIS.values()), {RegimeEspecial.NENHUM})
		self.assertEqual(set(TributacaoIss) - set(TRIBUTACOES_DO_ISS.values()), {TributacaoIss.EXPORTACAO})


class TestEdicaoDoIndicador(unittest.TestCase):
	def test_o_anexo_c_vale_enquanto_tiver_o_codigo(self):
		self.assertIs(edicao_do_indicador("030102"), TabelaNfse.INDOP_ANEXO_C)
		self.assertIs(edicao_do_indicador("999999"), TabelaNfse.INDOP_ANEXO_VII)


if __name__ == "__main__":
	unittest.main()
