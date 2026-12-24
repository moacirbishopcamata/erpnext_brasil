# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Caminho de emissão da NFS-e: a data de corte, cada regime, e a dúvida que não vira palpite."""

import unittest
from datetime import date, datetime

from erpnext_brasil.fiscal.codigos.municipio import MunicipioInvalido
from erpnext_brasil.fiscal.documento.caminho_nfse import (
	ESCOLHAS,
	REGIMES,
	CaminhoIncoerente,
	CaminhoNfse,
	caminho_com_escolha,
	decidir_caminho,
)
from erpnext_brasil.setup.campos import todos_os_campos
from erpnext_brasil.setup.custom_fields import REGIMES_TRIBUTARIOS

PORTO_VELHO = "1100205"
SAO_PAULO = "3550308"

SIMPLES = "Simples Nacional"
EXCESSO = "Simples Nacional - excesso de sublimite de receita bruta"
MEI = "Simples Nacional - MEI"
NORMAL = "Regime Normal"

VESPERA = date(2026, 10, 31)
INICIO = date(2026, 11, 1)


def caminho(municipio, regime, competencia) -> CaminhoNfse:
	return decidir_caminho(municipio, regime, competencia).caminho


class TestSimples(unittest.TestCase):
	def test_a_partir_de_novembro_de_2026_e_nacional_em_qualquer_municipio(self):
		for municipio in (PORTO_VELHO, SAO_PAULO):
			for regime in (SIMPLES, EXCESSO):
				with self.subTest(municipio=municipio, regime=regime):
					self.assertIs(caminho(municipio, regime, INICIO), CaminhoNfse.NACIONAL)

	def test_na_vespera_segue_no_municipio_que_tem_emissor_proprio(self):
		self.assertIs(caminho(PORTO_VELHO, SIMPLES, VESPERA), CaminhoNfse.MUNICIPAL)

	def test_na_vespera_em_municipio_sem_fonte_e_desconhecido(self):
		self.assertIs(caminho(SAO_PAULO, SIMPLES, VESPERA), CaminhoNfse.DESCONHECIDO)


class TestMei(unittest.TestCase):
	def test_e_nacional_antes_da_obrigacao_das_demais(self):
		self.assertIs(caminho(PORTO_VELHO, MEI, VESPERA), CaminhoNfse.NACIONAL)
		self.assertIs(caminho(PORTO_VELHO, MEI, date(2023, 9, 1)), CaminhoNfse.NACIONAL)

	def test_antes_de_setembro_de_2023_e_desconhecido(self):
		"""Era facultativo: nem o emissor próprio de Porto Velho responde pelo MEI."""
		self.assertIs(caminho(PORTO_VELHO, MEI, date(2023, 8, 31)), CaminhoNfse.DESCONHECIDO)


class TestRegimeNormal(unittest.TestCase):
	def test_a_resolucao_do_simples_nao_o_alcanca(self):
		self.assertIs(caminho(PORTO_VELHO, NORMAL, INICIO), CaminhoNfse.MUNICIPAL)

	def test_em_municipio_sem_fonte_e_desconhecido_e_diz_o_que_falta(self):
		decisao = decidir_caminho(SAO_PAULO, NORMAL, INICIO)

		self.assertIs(decisao.caminho, CaminhoNfse.DESCONHECIDO)
		self.assertIn(SAO_PAULO, decisao.motivo)
		self.assertIn("11/2026", decisao.motivo)


class TestEntradas(unittest.TestCase):
	def test_regime_vazio_ou_estranho_e_desconhecido(self):
		for regime in ("", None, "Lucro Presumido"):
			with self.subTest(regime):
				self.assertIs(caminho(PORTO_VELHO, regime, INICIO), CaminhoNfse.DESCONHECIDO)

	def test_municipio_invalido_e_erro_de_cadastro(self):
		for codigo in ("", "110020", "1100206", "9900205"):
			with self.subTest(codigo), self.assertRaises(MunicipioInvalido):
				decidir_caminho(codigo, SIMPLES, INICIO)

	def test_competencia_com_hora_vale_pelo_dia(self):
		self.assertIs(caminho(PORTO_VELHO, SIMPLES, datetime(2026, 10, 31, 23, 59)), CaminhoNfse.MUNICIPAL)
		self.assertIs(caminho(PORTO_VELHO, SIMPLES, datetime(2026, 11, 1)), CaminhoNfse.NACIONAL)

	def test_competencia_em_texto_e_recusada(self):
		with self.assertRaises(TypeError):
			decidir_caminho(PORTO_VELHO, SIMPLES, "2026-11-01")

	def test_todo_regime_da_tela_e_conhecido(self):
		"""Um regime novo no cadastro da empresa cairia em `DESCONHECIDO` sem ninguém notar."""
		self.assertEqual(set(REGIMES), {r for r in REGIMES_TRIBUTARIOS.split("\n") if r})

	def test_toda_decisao_explica_o_motivo(self):
		for regime in REGIMES:
			for dia in (VESPERA, INICIO):
				with self.subTest(regime=regime, dia=dia):
					self.assertTrue(decidir_caminho(PORTO_VELHO, regime, dia).motivo)


class TestEscolhaDaEmpresa(unittest.TestCase):
	NACIONAL = "Emissor nacional"
	MUNICIPAL = "Emissor do município"

	def test_a_tela_oferece_exatamente_as_escolhas_da_regra(self):
		campo = next(c for c in todos_os_campos()["Company"] if c["fieldname"] == "br_caminho_nfse")

		self.assertEqual(campo["options"].split("\n"), ["", *ESCOLHAS])

	def test_em_branco_vale_a_regra(self):
		for municipio in (PORTO_VELHO, SAO_PAULO):
			for regime in (*REGIMES, ""):
				with self.subTest(municipio=municipio, regime=regime):
					self.assertEqual(
						caminho_com_escolha(municipio, regime, INICIO),
						decidir_caminho(municipio, regime, INICIO),
					)

	def test_responde_o_que_a_regra_nao_sabe(self):
		for escolha, esperado in ESCOLHAS.items():
			with self.subTest(escolha):
				decisao = caminho_com_escolha(SAO_PAULO, NORMAL, INICIO, escolha)

				self.assertIs(decisao.caminho, esperado)
				self.assertIn("cadastro da empresa", decisao.motivo)

	def test_contradizer_a_regra_e_recusado(self):
		for municipio, regime, escolha in (
			(SAO_PAULO, SIMPLES, self.MUNICIPAL),
			(PORTO_VELHO, MEI, self.MUNICIPAL),
			(PORTO_VELHO, NORMAL, self.NACIONAL),
		):
			with self.subTest(regime), self.assertRaisesRegex(CaminhoIncoerente, "em branco"):
				caminho_com_escolha(municipio, regime, INICIO, escolha)

	def test_concordar_com_a_regra_e_aceito(self):
		decisao = caminho_com_escolha(SAO_PAULO, SIMPLES, INICIO, self.NACIONAL)

		self.assertIn("191/2026", decisao.motivo)

	def test_sem_regime_a_escolha_nao_vale(self):
		"""A empresa pode ser do Simples, e a escolha municipal seria o caminho errado."""
		decisao = caminho_com_escolha(SAO_PAULO, "", INICIO, self.MUNICIPAL)

		self.assertIs(decisao.caminho, CaminhoNfse.DESCONHECIDO)
		self.assertIn("regime", decisao.motivo)

	def test_escolha_que_nao_existe_e_erro(self):
		with self.assertRaises(ValueError):
			caminho_com_escolha(SAO_PAULO, NORMAL, INICIO, "Emissor estadual")


if __name__ == "__main__":
	unittest.main()
