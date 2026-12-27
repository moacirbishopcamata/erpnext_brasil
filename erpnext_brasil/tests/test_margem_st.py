# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `fiscal/impostos/margem_st.py` e da costura dele com o DocType `Margem ICMS ST`."""

import json
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal as d
from pathlib import Path

from erpnext_brasil.fiscal.impostos.icms import calcular_icms_st
from erpnext_brasil.fiscal.impostos.margem_st import (
	AJUSTAR,
	FCP_NO_AJUSTE,
	FORMAS_DE_AJUSTE,
	NAO_AJUSTAR,
	MargemInvalida,
	MargemSt,
	conferir_margem,
	escolher_margem,
	margem_da_operacao,
)
from erpnext_brasil.fiscal.ufs import SIGLAS

TABELA = (
	Path(__file__).resolve().parent.parent / "registros_fiscais/doctype/margem_icms_st/margem_icms_st.json"
)
GERAL = MargemSt("geral", "PE", "0100100", d("0.40"), AJUSTAR, date(2026, 1, 1))
HOJE = date(2026, 6, 1)


def _aplicar(linha: MargemSt = GERAL, **outros) -> d:
	operacao = {
		"interestadual": True,
		"remetente_do_simples": False,
		"aliquota_interestadual": d("0.07"),
		"aliquota_interna": d("0.17"),
	}

	return margem_da_operacao(linha, **{**operacao, **outros})


class TestMargemDaOperacao(unittest.TestCase):
	def test_exemplo_publicado_pela_sefaz_pe(self):
		"""40% de margem, 7% interestadual e 17% interna: a página mostra 56,9%."""
		self.assertEqual(_aplicar(), d("0.568675"))

	def test_quando_vale_a_margem_original(self):
		casos = {
			"operação interna": {"interestadual": False},
			"remetente do Simples": {"remetente_do_simples": True},
			"alíquotas iguais": {"aliquota_interna": d("0.07")},
			"interna menor que a interestadual": {"aliquota_interna": d("0.04")},
			"cadastro sem ajuste": {"linha": replace(GERAL, ajuste=NAO_AJUSTAR)},
		}

		for caso, outros in casos.items():
			with self.subTest(caso):
				self.assertEqual(_aplicar(**outros), d("0.40"))

	def test_percentual_no_lugar_de_fracao_e_recusado(self):
		for outros in ({"aliquota_interna": d("17")}, {"aliquota_interestadual": d("-0.07")}):
			with self.subTest(outros), self.assertRaises(MargemInvalida):
				_aplicar(**outros)

	def test_o_ajuste_iguala_a_compra_de_fora_a_compra_do_estado(self):
		"""A finalidade da fórmula: o mesmo preço sem ICMS dá a mesma base, venha de onde vier."""
		sem_icms = d("830.00")
		de_dentro = calcular_icms_st(sem_icms / d("0.83"), d("0.17"), d("0.17"), d("0.40"))
		de_fora = calcular_icms_st(sem_icms / d("0.93"), d("0.07"), d("0.17"), _aplicar())

		self.assertAlmostEqual(de_dentro.base_st, de_fora.base_st, delta=d("0.01"))


class TestEscolherMargem(unittest.TestCase):
	def _escolher(self, *linhas, uf="PE", cest="0100100", ncm="87083090", em=HOJE):
		escolhida = escolher_margem(linhas, uf, cest, ncm, em)

		return escolhida and escolhida.nome

	def test_o_ncm_mais_especifico_vence_a_vigencia_mais_nova(self):
		especifica = replace(GERAL, nome="especifica", prefixo_ncm="8708", vigente_desde=date(2025, 1, 1))

		self.assertEqual(self._escolher(GERAL, especifica), "especifica")
		self.assertEqual(self._escolher(GERAL, especifica, ncm="40111000"), "geral")

	def test_a_mudanca_vale_a_partir_do_dia_dela(self):
		nova = replace(GERAL, nome="nova", vigente_desde=HOJE)

		self.assertEqual(self._escolher(GERAL, nova), "nova")
		self.assertEqual(self._escolher(GERAL, nova, em=date(2026, 5, 31)), "geral")

	def test_outro_estado_ou_outro_cest_nao_serve(self):
		self.assertIsNone(self._escolher(GERAL, uf="SP"))
		self.assertIsNone(self._escolher(GERAL, cest="0100200"))
		self.assertIsNone(self._escolher(GERAL, cest=""))

	def test_a_encerrada_tira_o_produto_do_regime_mesmo_com_uma_geral_em_vigor(self):
		encerrada = replace(GERAL, nome="encerrada", prefixo_ncm="8708", vigente_ate=date(2026, 5, 31))

		self.assertIsNone(self._escolher(GERAL, encerrada))
		self.assertEqual(self._escolher(GERAL, encerrada, em=date(2026, 5, 31)), "encerrada")


class TestCadastro(unittest.TestCase):
	def test_o_impossivel_e_recusado_com_o_motivo(self):
		casos = {
			"UF": {"uf": "XX"},
			"CEST": {"cest": "01001"},
			"NCM": {"prefixo_ncm": "8"},
			"negativa": {"margem": d("-0.01")},
			"ajustada": {"ajuste": ""},
			"FCP": {"fcp_no_ajuste": "talvez"},
			"antes de começar": {"vigente_ate": date(2025, 12, 31)},
		}

		for motivo, mudanca in casos.items():
			with self.subTest(motivo), self.assertRaisesRegex(MargemInvalida, motivo):
				conferir_margem(replace(GERAL, **mudanca))

	def test_margem_acima_de_cem_por_cento_e_vigencia_de_um_dia_passam(self):
		conferir_margem(replace(GERAL, margem=d("2.50"), vigente_ate=GERAL.vigente_desde))

	def test_a_tela_oferece_o_que_a_regra_aceita(self):
		tabela = json.loads(TABELA.read_text(encoding="utf-8"))
		campos = {campo["fieldname"]: campo for campo in tabela["fields"]}

		self.assertEqual(tabela["field_order"], list(campos))
		self.assertEqual(campos["uf"]["options"].split("\n"), ["", *sorted(SIGLAS)])
		self.assertEqual(campos["ajuste"]["options"].split("\n"), ["", *FORMAS_DE_AJUSTE])
		self.assertEqual(campos["fcp_no_ajuste"]["options"].split("\n"), ["", *FCP_NO_AJUSTE])
		self.assertNotIn("default", campos["fcp_no_ajuste"], "os estados divergem: vazio é não respondido")
		self.assertNotIn("default", campos["ajuste"], "o ajuste é resposta de quem cadastra")


if __name__ == "__main__":
	unittest.main()
