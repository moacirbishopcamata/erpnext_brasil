# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/ecf_parametros.py` — registros `0010`, `0020` e `0021` da ECF.

O oráculo são os exemplos literais do Manual do Leiaute 12 (`docs/ecf-bloco-0.md`): `|0010||N|1|T|01|RRRR||||||1|`
e o prefixo de 29 valores de `|0020|1|0|N|N|S|…|`. Os testes de recusa seguem as `REGRA_*` do manual.
"""

import unittest
from datetime import date

from erpnext_brasil.contabil.ecf_campos import EcfInvalida
from erpnext_brasil.contabil.ecf_parametros import (
	INDICADORES_0020,
	INDICADORES_0021,
	Parametros0010,
	Parametros0020,
	Programas0021,
	montar_0010,
	montar_0020,
	montar_0021,
	montar_parametros,
)
from erpnext_brasil.contabil.sped_texto import montar_linha

ANO = (date(2025, 1, 1), date(2025, 12, 31))


def _real(**mudancas) -> Parametros0010:
	base = dict(
		optante_refis="N",
		forma_tributacao="1",
		forma_apuracao="T",
		qualificacao_pj="01",
		forma_tributacao_periodo="RRRR",
		criterio_receita="1",
	)

	return Parametros0010(**{**base, **mudancas})


def _presumido(**mudancas) -> Parametros0010:
	base = dict(
		optante_refis="N",
		forma_tributacao="5",
		forma_apuracao="T",
		qualificacao_pj="01",
		forma_tributacao_periodo="PPPP",
		tipo_escrituracao="C",
		criterio_receita="2",
	)

	return Parametros0010(**{**base, **mudancas})


def _imune(**mudancas) -> Parametros0010:
	base = dict(
		optante_refis="N",
		forma_tributacao="8",
		tipo_escrituracao="L",
		tipo_entidade="16",
		forma_apuracao_imune="A",
		apuracao_csll_imune="D",
	)

	return Parametros0010(**{**base, **mudancas})


def _todos(valor: str = "N", **mudancas) -> dict[str, str]:
	return {nome: valor for nome in INDICADORES_0020} | mudancas


def _recusa(funcao, *args, **kwargs) -> EcfInvalida:
	with unittest.TestCase().assertRaises(EcfInvalida) as erro:
		funcao(*args, **kwargs)

	return erro.exception


class TestZeroZeroUmZeroContraOManual(unittest.TestCase):
	def test_exemplo_literal_do_manual(self):
		linha = montar_linha(montar_0010(_real(), *ANO))

		self.assertEqual(linha, "|0010||N|1|T|01|RRRR||||||1|")

	def test_treze_campos_na_ordem_do_manual(self):
		self.assertEqual(
			list(montar_0010(_real(), *ANO)),
			[
				"REG", "HASH_ECF_ANTERIOR", "OPT_REFIS", "FORMA_TRIB", "FORMA_APUR", "COD_QUALIF_PJ",
				"FORMA_TRIB_PER", "MES_BAL_RED", "TIP_ESC_PRE", "TIP_ENT", "FORMA_APUR_I", "APUR_CSLL",
				"IND_REC_RECEITA",
			],
		)  # fmt: skip

	def test_pergunta_sem_resposta_e_ausente(self):
		erro = _recusa(montar_0010, Parametros0010(optante_refis="", forma_tributacao="1"))

		self.assertEqual(erro.campo, "optante_refis")
		self.assertTrue(erro.ausente)

	def test_forma_de_tributacao_nao_e_escolhida_pelo_sistema(self):
		erro = _recusa(montar_0010, _real(forma_tributacao=""))

		self.assertEqual(erro.campo, "forma_tributacao")
		self.assertTrue(erro.ausente)

	def test_tributacao_do_futebol_nao_e_suportada(self):
		erro = _recusa(montar_0010, _real(forma_tributacao="10"))

		self.assertIn("Bloco S", str(erro))


class TestLucroReal(unittest.TestCase):
	def test_apuracao_anual_exige_as_estimativas_mensais(self):
		erro = _recusa(montar_0010, _real(forma_apuracao="A"), *ANO)

		self.assertEqual(erro.campo, "meses_balanco_reducao")
		self.assertTrue(erro.ausente)

	def test_apuracao_anual_com_estimativas(self):
		linha = montar_0010(_real(forma_apuracao="A", meses_balanco_reducao="E" * 12), *ANO)

		self.assertEqual(linha["MES_BAL_RED"], "E" * 12)

	def test_apuracao_trimestral_proibe_as_estimativas(self):
		erro = _recusa(montar_0010, _real(meses_balanco_reducao="E" * 12), *ANO)

		self.assertEqual(erro.campo, "meses_balanco_reducao")

	def test_mes_de_trimestre_real_nao_pode_ser_zero(self):
		erro = _recusa(montar_0010, _real(forma_apuracao="A", meses_balanco_reducao="0EEEEEEEEEEE"), *ANO)

		self.assertIn("mês 1", str(erro))

	def test_tipo_de_escrituracao_nao_vale_para_lucro_real(self):
		self.assertEqual(_recusa(montar_0010, _real(tipo_escrituracao="C"), *ANO).campo, "tipo_escrituracao")

	def test_real_nao_admite_presumido_no_periodo(self):
		self.assertEqual(
			_recusa(montar_0010, _real(forma_tributacao_periodo="PRRR"), *ANO).campo,
			"forma_tributacao_periodo",
		)

	def test_qualificacao_e_obrigatoria(self):
		erro = _recusa(montar_0010, _real(qualificacao_pj=""), *ANO)

		self.assertEqual(erro.campo, "qualificacao_pj")
		self.assertTrue(erro.ausente)

	def test_forma_de_apuracao_e_obrigatoria(self):
		self.assertEqual(_recusa(montar_0010, _real(forma_apuracao=""), *ANO).campo, "forma_apuracao")


class TestFormaDeTributacaoPorTrimestre(unittest.TestCase):
	def test_tamanho_e_alfabeto(self):
		for ruim in ("RRR", "RRRRR", "RRRX", ""):
			with self.subTest(per=ruim):
				self.assertEqual(
					_recusa(montar_0010, _real(forma_tributacao_periodo=ruim), *ANO).campo,
					"forma_tributacao_periodo",
				)

	def test_real_e_estimativa_nao_aparecem_juntos(self):
		erro = _recusa(montar_0010, _real(forma_tributacao="3", forma_tributacao_periodo="PREP"), *ANO)

		self.assertIn("R e E", str(erro))

	def test_presumido_vem_antes_do_real(self):
		erro = _recusa(montar_0010, _real(forma_tributacao="3", forma_tributacao_periodo="RRPP"), *ANO)

		self.assertIn("antes", str(erro))

	def test_presumido_real_aceita_pprr(self):
		linha = montar_0010(
			_real(
				forma_tributacao="3",
				forma_tributacao_periodo="PPRR",
				tipo_escrituracao="C",
				criterio_receita="2",
			),
			*ANO,
		)

		self.assertEqual(linha["FORMA_TRIB_PER"], "PPRR")

	def test_presumido_real_precisa_ter_os_dois(self):
		erro = _recusa(
			montar_0010,
			_real(
				forma_tributacao="3",
				forma_tributacao_periodo="PPPP",
				tipo_escrituracao="C",
				criterio_receita="2",
			),
			*ANO,
		)

		self.assertIn("R", str(erro))

	def test_lucro_real_arbitrado_precisa_ter_os_dois(self):
		erro = _recusa(montar_0010, _real(forma_tributacao="2", forma_tributacao_periodo="RRRR"), *ANO)

		self.assertIn("A", str(erro))

	def test_trimestre_fora_do_periodo_deve_ser_zero(self):
		erro = _recusa(montar_0010, _real(), date(2025, 7, 1), date(2025, 12, 31))

		self.assertIn("1º trimestre", str(erro))

	def test_trimestre_dentro_do_periodo_nao_pode_ser_zero(self):
		erro = _recusa(montar_0010, _real(forma_tributacao_periodo="RR0R"), *ANO)

		self.assertIn("3º trimestre", str(erro))

	def test_periodo_parcial_com_zeros_nos_trimestres_fora(self):
		linha = montar_0010(_real(forma_tributacao_periodo="00RR"), date(2025, 7, 1), date(2025, 12, 31))

		self.assertEqual(linha["FORMA_TRIB_PER"], "00RR")


class TestLucroPresumido(unittest.TestCase):
	def test_presumido_com_ecd(self):
		linha = montar_0010(_presumido(), *ANO)

		self.assertEqual(linha["TIP_ESC_PRE"], "C")
		self.assertEqual(linha["IND_REC_RECEITA"], "2")

	def test_competencia_exige_ecd(self):
		erro = _recusa(montar_0010, _presumido(tipo_escrituracao="L"), *ANO)

		self.assertEqual(erro.campo, "tipo_escrituracao")
		self.assertIn("competência", str(erro))

	def test_caixa_pode_ser_sem_ecd(self):
		linha = montar_0010(_presumido(tipo_escrituracao="L", criterio_receita="1"), *ANO)

		self.assertEqual(linha["TIP_ESC_PRE"], "L")

	def test_tipo_de_escrituracao_e_obrigatorio(self):
		erro = _recusa(montar_0010, _presumido(tipo_escrituracao=""), *ANO)

		self.assertTrue(erro.ausente)

	def test_criterio_de_receita_e_obrigatorio(self):
		self.assertTrue(_recusa(montar_0010, _presumido(criterio_receita=""), *ANO).ausente)

	def test_apuracao_anual_nao_vale_sem_refis(self):
		erro = _recusa(montar_0010, _presumido(forma_apuracao="A"), *ANO)

		self.assertEqual(erro.campo, "forma_apuracao")

	def test_qualificacao_so_01_ou_02(self):
		self.assertEqual(
			_recusa(montar_0010, _presumido(qualificacao_pj="03"), *ANO).campo, "qualificacao_pj"
		)

	def test_qualificacao_saf_nao_e_suportada(self):
		self.assertEqual(_recusa(montar_0010, _real(qualificacao_pj="04"), *ANO).campo, "qualificacao_pj")


class TestImuneEIsenta(unittest.TestCase):
	def test_entidade_de_saude_imune(self):
		linha = montar_0010(_imune())

		self.assertEqual(linha["FORMA_TRIB"], "8")
		self.assertEqual(linha["TIP_ENT"], "16")
		self.assertEqual(linha["FORMA_APUR"], "")
		self.assertEqual(linha["FORMA_TRIB_PER"], "")

	def test_nao_preenche_o_que_o_manual_proibe(self):
		for campo, valor in (
			("forma_apuracao", "T"),
			("qualificacao_pj", "01"),
			("forma_tributacao_periodo", "RRRR"),
			("meses_balanco_reducao", "0" * 12),
		):
			with self.subTest(campo=campo):
				self.assertEqual(_recusa(montar_0010, _imune(**{campo: valor})).campo, campo)

	def test_tipo_de_entidade_e_obrigatorio(self):
		erro = _recusa(montar_0010, _imune(tipo_entidade=""))

		self.assertTrue(erro.ausente)

	def test_apuracao_do_irpj_e_da_csll_devem_coincidir(self):
		erro = _recusa(montar_0010, _imune(forma_apuracao_imune="A", apuracao_csll_imune="T"))

		self.assertEqual(erro.campo, "apuracao_csll_imune")

	def test_csll_desobrigada_dispensa_a_coincidencia(self):
		linha = montar_0010(_imune(forma_apuracao_imune="T", apuracao_csll_imune="D"))

		self.assertEqual(linha["APUR_CSLL"], "D")

	def test_nao_imune_nao_leva_tipo_de_entidade(self):
		self.assertEqual(_recusa(montar_0010, _real(tipo_entidade="07"), *ANO).campo, "tipo_entidade")


class TestZeroZeroDoisZero(unittest.TestCase):
	def test_trinta_e_dois_campos_na_ordem_do_manual(self):
		linha = montar_0020(Parametros0020(aliquota_csll="1", indicadores=_todos()), _real())

		self.assertEqual(len(linha), 32)
		self.assertEqual(list(linha)[:4], ["REG", "IND_ALIQ_CSLL", "IND_QTE_SCP", "IND_ADM_FUN_CLU"])
		self.assertEqual(list(linha)[-3:], ["IND_DEREX", "POSSUI_CEBAS", "CEBAS"])

	def test_ordem_dos_indicadores_contra_o_exemplo_literal_do_manual(self):
		"""Os indicadores vêm do exemplo do manual (p. 93, 31 valores), um a um, pela ordem de `INDICADORES_0020`.

		Os valores `S` caem exatamente nos quatro campos que o próprio manual nomeia nos comentários do
		exemplo (operações com o exterior, participações no exterior, coligadas, ativos no exterior): se a
		ordem dos 27 nomes divergisse da do leiaute, esse mapeamento falharia.
		"""
		exemplo = "|0020|1|0|N|N|S|N|N|S|N|N|N|N|S|N|S|N|N|N|N|N|N|N|N|N|N|N|N|N|N|S|123456789|"
		valores = exemplo.strip("|").split("|")[1:]

		self.assertEqual(len(valores), 31)

		indicadores = dict(zip(INDICADORES_0020, valores[2:29], strict=True))

		self.assertEqual(
			sorted(nome for nome, valor in indicadores.items() if valor == "S"),
			["IND_ATIV_EXT", "IND_OP_EXT", "IND_PART_COLIG", "IND_PART_EXT"],
		)

		linha = montar_linha(
			montar_0020(Parametros0020(aliquota_csll=valores[0], indicadores=indicadores), _real())
		)

		self.assertEqual(linha, "|".join(["", "0020", *valores[:29], "", ""]) + "|")

	def test_indicador_sem_resposta_e_ausente(self):
		indicadores = _todos()
		del indicadores["IND_OP_EXT"]

		erro = _recusa(montar_0020, Parametros0020(aliquota_csll="1", indicadores=indicadores), _real())

		self.assertEqual(erro.campo, "IND_OP_EXT")
		self.assertTrue(erro.ausente)

	def test_alíquota_sem_resposta_e_ausente(self):
		erro = _recusa(montar_0020, Parametros0020(aliquota_csll="", indicadores=_todos()), _real())

		self.assertEqual(erro.campo, "aliquota_csll")
		self.assertTrue(erro.ausente)

	def test_indicador_desconhecido(self):
		erro = _recusa(
			montar_0020, Parametros0020(aliquota_csll="1", indicadores=_todos() | {"IND_X": "S"}), _real()
		)

		self.assertEqual(erro.campo, "IND_X")

	def test_valor_que_nao_e_s_ou_n(self):
		erro = _recusa(
			montar_0020, Parametros0020(aliquota_csll="1", indicadores=_todos(IND_FIN="X")), _real()
		)

		self.assertEqual(erro.campo, "IND_FIN")

	def test_operacao_vinculada_exige_operacao_com_o_exterior(self):
		erro = _recusa(
			montar_0020, Parametros0020(aliquota_csll="1", indicadores=_todos(IND_OP_VINC="S")), _real()
		)

		self.assertEqual(erro.campo, "IND_OP_VINC")

	def test_presumido_sem_refis_nao_tem_participacao_no_exterior(self):
		erro = _recusa(
			montar_0020, Parametros0020(aliquota_csll="1", indicadores=_todos(IND_PART_EXT="S")), _presumido()
		)

		self.assertEqual(erro.campo, "IND_PART_EXT")

	def test_lucro_da_exploracao_so_no_lucro_real(self):
		erro = _recusa(
			montar_0020, Parametros0020(aliquota_csll="1", indicadores=_todos(IND_LUC_EXP="S")), _presumido()
		)

		self.assertEqual(erro.campo, "IND_LUC_EXP")

	def test_scp_na_ecf_de_quem_nao_participa(self):
		linha = montar_0020(Parametros0020(aliquota_csll="1", indicadores=_todos()), _real(), tipo_ecf="0")

		self.assertEqual(linha["IND_QTE_SCP"], "0")


class TestImuneNoZeroZeroDoisZero(unittest.TestCase):
	def _imune_sem_fundos(self, **ind) -> dict[str, str]:
		indicadores = _todos(**ind)
		indicadores["IND_ADM_FUN_CLU"] = ""

		return indicadores

	def test_entidade_de_saude_com_cebas(self):
		linha = montar_0020(
			Parametros0020(
				aliquota_csll="1",
				indicadores=self._imune_sem_fundos(),
				possui_cebas="S",
				cebas="123456789/09",
			),
			_imune(),
		)

		self.assertEqual((linha["POSSUI_CEBAS"], linha["CEBAS"]), ("S", "123456789/09"))
		self.assertEqual(linha["IND_ADM_FUN_CLU"], "")

	def test_resposta_sobre_o_cebas_e_obrigatoria_na_saude(self):
		erro = _recusa(
			montar_0020, Parametros0020(aliquota_csll="1", indicadores=self._imune_sem_fundos()), _imune()
		)

		self.assertEqual(erro.campo, "possui_cebas")
		self.assertTrue(erro.ausente)

	def test_possui_o_cebas_sem_numero(self):
		erro = _recusa(
			montar_0020,
			Parametros0020(aliquota_csll="1", indicadores=self._imune_sem_fundos(), possui_cebas="S"),
			_imune(),
		)

		self.assertEqual(erro.campo, "cebas")

	def test_nao_possui_o_cebas_com_numero(self):
		erro = _recusa(
			montar_0020,
			Parametros0020(
				aliquota_csll="1", indicadores=self._imune_sem_fundos(), possui_cebas="N", cebas="1"
			),
			_imune(),
		)

		self.assertEqual(erro.campo, "cebas")

	def test_entidade_de_outro_tipo_nao_informa_cebas(self):
		erro = _recusa(
			montar_0020,
			Parametros0020(aliquota_csll="1", indicadores=self._imune_sem_fundos(), possui_cebas="N"),
			_imune(tipo_entidade="04"),
		)

		self.assertEqual(erro.campo, "possui_cebas")

	def test_empresa_tributada_nao_informa_cebas(self):
		erro = _recusa(
			montar_0020, Parametros0020(aliquota_csll="1", indicadores=_todos(), possui_cebas="N"), _real()
		)

		self.assertEqual(erro.campo, "possui_cebas")

	def test_imune_nao_opera_com_o_exterior(self):
		erro = _recusa(
			montar_0020,
			Parametros0020(
				aliquota_csll="1", indicadores=self._imune_sem_fundos(IND_OP_EXT="S"), possui_cebas="N"
			),
			_imune(),
		)

		self.assertEqual(erro.campo, "IND_OP_EXT")

	def test_administradora_de_fundos_nao_se_preenche_para_esta_entidade(self):
		erro = _recusa(
			montar_0020,
			Parametros0020(aliquota_csll="1", indicadores=_todos(), possui_cebas="N"),
			_imune(),
		)

		self.assertEqual(erro.campo, "IND_ADM_FUN_CLU")


class TestZeroZeroDoisUm(unittest.TestCase):
	def test_dezessete_indicadores_na_ordem_do_manual(self):
		linha = montar_0021(
			Programas0021(indicadores={nome: "N" for nome in INDICADORES_0021} | {"IND_REPES": "S"})
		)

		self.assertEqual(len(linha), 18)
		self.assertEqual(list(linha)[1], "IND_REPES")
		self.assertEqual(list(linha)[-1], "IND_REDATA")

	def test_todos_n_e_recusado(self):
		erro = _recusa(montar_0021, Programas0021(indicadores={nome: "N" for nome in INDICADORES_0021}))

		self.assertIn("ao menos um", str(erro))

	def test_indicador_sem_resposta(self):
		indicadores = {nome: "N" for nome in INDICADORES_0021} | {"IND_REPES": "S"}
		del indicadores["IND_REDATA"]

		self.assertTrue(_recusa(montar_0021, Programas0021(indicadores=indicadores)).ausente)


class TestMontarParametros(unittest.TestCase):
	def test_sem_habilitacao_so_dois_registros(self):
		linhas = montar_parametros(
			_real(), Parametros0020(aliquota_csll="1", indicadores=_todos()), None, "0", *ANO
		)

		self.assertEqual([linha["REG"] for linha in linhas], ["0010", "0020"])

	def test_habilitada_exige_o_registro_0021(self):
		erro = _recusa(
			montar_parametros,
			_real(),
			Parametros0020(aliquota_csll="1", indicadores=_todos(IND_PJ_HAB="S")),
			None,
			"0",
			*ANO,
		)

		self.assertEqual(erro.campo, "IND_PJ_HAB")
		self.assertTrue(erro.ausente)

	def test_0021_sem_habilitacao_e_recusado(self):
		programas = Programas0021(indicadores={nome: "N" for nome in INDICADORES_0021} | {"IND_REPES": "S"})
		erro = _recusa(
			montar_parametros,
			_real(),
			Parametros0020(aliquota_csll="1", indicadores=_todos()),
			programas,
			"0",
			*ANO,
		)

		self.assertEqual(erro.campo, "IND_PJ_HAB")

	def test_habilitada_com_0021(self):
		programas = Programas0021(indicadores={nome: "N" for nome in INDICADORES_0021} | {"IND_REPES": "S"})
		linhas = montar_parametros(
			_real(),
			Parametros0020(aliquota_csll="1", indicadores=_todos(IND_PJ_HAB="S")),
			programas,
			"0",
			*ANO,
		)

		self.assertEqual([linha["REG"] for linha in linhas], ["0010", "0020", "0021"])


if __name__ == "__main__":
	unittest.main()
