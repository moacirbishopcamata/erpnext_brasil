# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/ecf_bloco_0.py` — Bloco 0 (Abertura/Identificação) da ECF.

O oráculo são os exemplos literais do Manual do Leiaute 12 (`docs/ecf-bloco-0.md`). Os testes anteriores
afirmavam `NOME_ESC == "ECF"` e `RETIFICADORA == "0"`: valores que o manual recusa. A suíte ficava verde
com o arquivo errado, porque comparava o código consigo mesmo, nunca com a fonte.
"""

import unittest
from datetime import date

from erpnext_brasil.contabil.ecf_bloco_0 import (
	DadosCadastrais,
	IdentificacaoEcf,
	SignatarioEcf,
	montar_0000,
	montar_0001,
	montar_0030,
	montar_0930,
	montar_0990,
	versao_do_leiaute,
)
from erpnext_brasil.contabil.ecf_campos import EcfInvalida
from erpnext_brasil.contabil.sped_texto import montar_linha


def _identificacao(**mudancas) -> IdentificacaoEcf:
	base = dict(
		cnpj="11111111000191",
		nome_empresarial="EMPRESA TESTE",
		data_inicio=date(2025, 1, 1),
		data_fim=date(2025, 12, 31),
		indicador_situacao_inicio_periodo="0",
		tipo_ecf="0",
	)

	return IdentificacaoEcf(**{**base, **mudancas})


def _cadastro(**mudancas) -> DadosCadastrais:
	base = dict(
		natureza_juridica="2046",
		cnae_fiscal="6204000",
		endereco="RUA TESTE",
		numero="1234",
		complemento="BLOCO Z SALA 301",
		bairro="BAIRRO ECF",
		uf="DF",
		codigo_municipio="5300108",
		cep="71000000",
		telefone="6133333333",
		email="testeecf@ecf.gov.br",
	)

	return DadosCadastrais(**{**base, **mudancas})


def _recusa(funcao, *args, **kwargs) -> EcfInvalida:
	with unittest.TestCase().assertRaises(EcfInvalida) as erro:
		funcao(*args, **kwargs)

	return erro.exception


class TestZeroZeroZeroZeroContraOManual(unittest.TestCase):
	def test_exemplo_do_manual_so_difere_na_versao_do_leiaute(self):
		"""O manual mostra `0011` no exemplo e diz que o ano-calendário 2025 usa `0012` (p. 61 e 68)."""
		linha = montar_linha(montar_0000(_identificacao()))

		self.assertEqual(linha, "|0000|LECF|0012|11111111000191|EMPRESA TESTE|0|0|||01012025|31122025|N||0||")

	def test_o_nome_do_tipo_de_escrituracao_e_fixo(self):
		self.assertEqual(montar_0000(_identificacao())["NOME_ESC"], "LECF")

	def test_os_padroes_sao_valores_validos_do_manual(self):
		linha = montar_0000(_identificacao())

		self.assertEqual(linha["RETIFICADORA"], "N")
		self.assertEqual(linha["SIT_ESPECIAL"], "0")
		self.assertEqual(linha["COD_VER"], "0012")

	def test_quinze_campos_na_ordem_do_manual(self):
		self.assertEqual(
			list(montar_0000(_identificacao())),
			[
				"REG", "NOME_ESC", "COD_VER", "CNPJ", "NOME", "IND_SIT_INI_PER", "SIT_ESPECIAL",
				"PAT_REMAN_CIS", "DT_SIT_ESP", "DT_INI", "DT_FIN", "RETIFICADORA", "NUM_REC",
				"TIP_ECF", "COD_SCP",
			],
		)  # fmt: skip


class TestVersaoDoLeiaute(unittest.TestCase):
	def test_ano_calendario_2025(self):
		self.assertEqual(versao_do_leiaute(date(2025, 1, 1)), "0012")

	def test_situacao_especial_de_2026(self):
		self.assertEqual(versao_do_leiaute(date(2026, 1, 1), "1"), "0012")

	def test_2026_normal_nao_tem_leiaute_conhecido(self):
		self.assertEqual(_recusa(versao_do_leiaute, date(2026, 1, 1)).campo, "data_inicio")

	def test_ano_sem_leiaute_conhecido(self):
		self.assertEqual(
			_recusa(
				montar_0000, _identificacao(data_inicio=date(2030, 1, 1), data_fim=date(2030, 12, 31))
			).campo,
			"data_inicio",
		)

	def test_versao_informada_diferente_da_derivada(self):
		erro = _recusa(montar_0000, _identificacao(codigo_versao_leiaute="0011"))

		self.assertEqual(erro.campo, "codigo_versao_leiaute")


class TestRegrasDoZeroZeroZeroZero(unittest.TestCase):
	def test_cnpj_invalido(self):
		self.assertEqual(_recusa(montar_0000, _identificacao(cnpj="11111111000192")).campo, "cnpj")

	def test_valores_fora_dos_dominios(self):
		for campo, valor in (
			("retificadora", "0"),
			("tipo_ecf", "3"),
			("situacao_especial", "10"),
			("indicador_situacao_inicio_periodo", "8"),
		):
			with self.subTest(campo=campo):
				self.assertEqual(_recusa(montar_0000, _identificacao(**{campo: valor})).campo, campo)

	def test_inicio_regular_exige_primeiro_de_janeiro(self):
		erro = _recusa(montar_0000, _identificacao(data_inicio=date(2025, 3, 1)))

		self.assertEqual(erro.campo, "data_inicio")

	def test_inicio_por_abertura_aceita_data_no_meio_do_ano(self):
		linha = montar_0000(
			_identificacao(indicador_situacao_inicio_periodo="1", data_inicio=date(2025, 3, 1))
		)

		self.assertEqual(linha["DT_INI"], date(2025, 3, 1))

	def test_data_minima_de_2014(self):
		erro = _recusa(montar_0000, _identificacao(data_inicio=date(2014, 1, 1), data_fim=date(2014, 12, 31)))

		self.assertEqual(erro.campo, "data_inicio")

	def test_anos_diferentes(self):
		self.assertEqual(_recusa(montar_0000, _identificacao(data_fim=date(2026, 12, 31))).campo, "data_fim")

	def test_fim_normal_e_trinta_e_um_de_dezembro(self):
		self.assertEqual(_recusa(montar_0000, _identificacao(data_fim=date(2025, 11, 30))).campo, "data_fim")

	def test_extincao_termina_na_data_do_evento(self):
		linha = montar_0000(
			_identificacao(
				situacao_especial="1", data_situacao_especial=date(2025, 6, 30), data_fim=date(2025, 6, 30)
			)
		)

		self.assertEqual(linha["DT_FIN"], date(2025, 6, 30))

	def test_mudanca_de_qualificacao_termina_na_vespera_do_evento(self):
		linha = montar_0000(
			_identificacao(
				situacao_especial="7", data_situacao_especial=date(2025, 7, 1), data_fim=date(2025, 6, 30)
			)
		)

		self.assertEqual(linha["SIT_ESPECIAL"], "7")

	def test_mudanca_de_qualificacao_no_proprio_dia_do_evento_e_recusada(self):
		erro = _recusa(
			montar_0000,
			_identificacao(
				situacao_especial="7", data_situacao_especial=date(2025, 7, 1), data_fim=date(2025, 7, 1)
			),
		)

		self.assertEqual(erro.campo, "data_fim")

	def test_situacao_especial_exige_a_data_do_evento(self):
		erro = _recusa(montar_0000, _identificacao(situacao_especial="1"))

		self.assertEqual(erro.campo, "data_situacao_especial")

	def test_situacao_normal_proibe_a_data_do_evento(self):
		erro = _recusa(montar_0000, _identificacao(data_situacao_especial=date(2025, 6, 30)))

		self.assertEqual(erro.campo, "data_situacao_especial")

	def test_cisao_parcial_exige_o_patrimonio_remanescente(self):
		dados = dict(
			situacao_especial="6", data_situacao_especial=date(2025, 6, 30), data_fim=date(2025, 6, 30)
		)

		self.assertEqual(_recusa(montar_0000, _identificacao(**dados)).campo, "patrimonio_remanescente_cisao")
		self.assertEqual(
			montar_0000(_identificacao(**dados, patrimonio_remanescente_cisao="40,5"))["PAT_REMAN_CIS"],
			montar_0000(_identificacao(**dados, patrimonio_remanescente_cisao="40.5"))["PAT_REMAN_CIS"],
		)

	def test_patrimonio_remanescente_fora_da_cisao_parcial(self):
		erro = _recusa(montar_0000, _identificacao(patrimonio_remanescente_cisao="10"))

		self.assertEqual(erro.campo, "patrimonio_remanescente_cisao")

	def test_retificadora_exige_recibo_e_original_proibe(self):
		self.assertEqual(
			_recusa(montar_0000, _identificacao(retificadora="S")).campo, "numero_recibo_anterior"
		)
		self.assertEqual(
			_recusa(montar_0000, _identificacao(numero_recibo_anterior="X" * 40)).campo,
			"numero_recibo_anterior",
		)
		self.assertEqual(
			montar_0000(_identificacao(retificadora="S", numero_recibo_anterior="A" * 40))["NUM_REC"],
			"A" * 40,
		)

	def test_scp_so_na_ecf_da_scp(self):
		scp = "11222333000181"

		self.assertEqual(_recusa(montar_0000, _identificacao(codigo_scp=scp)).campo, "codigo_scp")
		self.assertEqual(_recusa(montar_0000, _identificacao(tipo_ecf="2")).campo, "codigo_scp")
		self.assertEqual(
			_recusa(montar_0000, _identificacao(tipo_ecf="2", codigo_scp="11111111000191")).campo,
			"codigo_scp",
		)
		self.assertEqual(montar_0000(_identificacao(tipo_ecf="2", codigo_scp=scp))["COD_SCP"], scp)

	def test_barra_vertical_no_nome_e_recusada(self):
		self.assertEqual(
			_recusa(montar_0000, _identificacao(nome_empresarial="A | B")).campo, "nome_empresarial"
		)

	def test_caractere_fora_do_latin_1_e_recusado(self):
		self.assertEqual(
			_recusa(montar_0000, _identificacao(nome_empresarial="Empresa – Teste")).campo, "nome_empresarial"
		)


class TestZeroZeroZeroUm(unittest.TestCase):
	def test_com_dados(self):
		self.assertEqual(montar_linha(montar_0001(tem_dados=True)), "|0001|0|")

	def test_sem_dados(self):
		self.assertEqual(montar_0001(tem_dados=False), {"REG": "0001", "IND_DAD": "1"})


class TestZeroZeroTresZeroContraOManual(unittest.TestCase):
	def test_exemplo_literal_do_manual(self):
		self.assertEqual(
			montar_linha(montar_0030(_cadastro())),
			"|0030|2046|6204000|RUA TESTE|1234|BLOCO Z SALA 301|BAIRRO ECF|DF|5300108|71000000|6133333333|testeecf@ecf.gov.br|",
		)

	def test_email_e_obrigatorio(self):
		erro = _recusa(montar_0030, _cadastro(email=""))

		self.assertEqual(erro.campo, "email")
		self.assertTrue(erro.ausente)

	def test_email_malformado(self):
		for ruim in ("sem-arroba", "a@b", "a b@c.com", "a@b.comercial"):
			with self.subTest(email=ruim):
				self.assertEqual(_recusa(montar_0030, _cadastro(email=ruim)).campo, "email")

	def test_complemento_e_telefone_sao_opcionais(self):
		linha = montar_0030(_cadastro(complemento="", telefone=""))

		self.assertEqual(linha["COMPL"], "")
		self.assertEqual(linha["NUM_TEL"], "")

	def test_tamanhos_do_leiaute(self):
		for campo, valor in (
			("natureza_juridica", "206"),
			("cnae_fiscal", "620400"),
			("cep", "7100000"),
			("codigo_municipio", "530010"),
			("numero", "1234567"),
			("endereco", "R" * 151),
		):
			with self.subTest(campo=campo):
				self.assertEqual(_recusa(montar_0030, _cadastro(**{campo: valor})).campo, campo)

	def test_uf_desconhecida(self):
		self.assertEqual(_recusa(montar_0030, _cadastro(uf="XX")).campo, "uf")


class TestZeroNoveTresZero(unittest.TestCase):
	def _contador(self, **mudancas) -> SignatarioEcf:
		base = dict(
			nome="FULANO BELTRANO",
			cpf_cnpj="52998224725",
			qualificacao="900",
			crc="1SP123456",
			email="fulanobeltrano@email.com",
			telefone="6133334444",
		)

		return SignatarioEcf(**{**base, **mudancas})

	def test_contador_com_crc(self):
		linha = montar_0930(self._contador())

		self.assertEqual(linha["IDENT_QUALIF"], "900")
		self.assertEqual(linha["IND_CRC"], "1SP123456")

	def test_contador_sem_crc_e_recusado(self):
		self.assertEqual(_recusa(montar_0930, self._contador(crc="")).campo, "crc")

	def test_contador_e_identificado_por_cpf(self):
		self.assertEqual(_recusa(montar_0930, self._contador(cpf_cnpj="11111111000191")).campo, "cpf_cnpj")

	def test_representante_legal_nao_precisa_de_crc(self):
		linha = montar_0930(self._contador(qualificacao="203", crc=""))

		self.assertEqual(linha["IND_CRC"], "")

	def test_qualificacao_fora_da_tabela(self):
		self.assertEqual(_recusa(montar_0930, self._contador(qualificacao="123")).campo, "qualificacao")

	def test_cpf_invalido(self):
		self.assertEqual(_recusa(montar_0930, self._contador(cpf_cnpj="52998224726")).campo, "cpf_cnpj")


class TestZeroNoveNoveZero(unittest.TestCase):
	def test_encerramento_do_bloco_0(self):
		self.assertEqual(montar_linha(montar_0990(50)), "|0990|50|")


if __name__ == "__main__":
	unittest.main()
