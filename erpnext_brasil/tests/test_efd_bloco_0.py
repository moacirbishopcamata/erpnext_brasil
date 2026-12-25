# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/efd_bloco_0.py` — Bloco 0 do EFD-ICMS/IPI."""

import unittest
from decimal import Decimal as d

from erpnext_brasil.contabil.efd_bloco_0 import (
	ATIVIDADE_INDUSTRIAL,
	ATIVIDADE_OUTROS,
	CLASSIFICACOES_IPI,
	FINALIDADE_SUBSTITUTO,
	TIPOS_ITEM,
	Contabilista,
	DadosComplementares,
	Identificacao,
	Item,
	Participante,
	montar_0000,
	montar_0001,
	montar_0002,
	montar_0005,
	montar_0100,
	montar_0150,
	montar_0190,
	montar_0200,
	montar_0990,
)
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido


def _identificacao(**overrides) -> Identificacao:
	base = dict(
		codigo_versao="017",
		data_inicial="01012026",
		data_final="31012026",
		nome="Empresa Teste LTDA",
		uf="RO",
		inscricao_estadual="00000000",
		codigo_municipio="1100205",
		perfil="A",
		atividade=ATIVIDADE_INDUSTRIAL,
		classificacao_industrial="00",
		cnpj="11222333000181",
	)
	base.update(overrides)

	return Identificacao(**base)


def _participante(**campos) -> Participante:
	base = dict(
		codigo="F001",
		nome="Fornecedor",
		codigo_pais="01058",
		cnpj="11222333000181",
		codigo_municipio="1100205",
		endereco="Rua A",
	)

	return Participante(**{**base, **campos})


def _contabilista(**campos) -> Contabilista:
	base = dict(
		nome="Contabilista Teste",
		cpf="52998224725",
		crc="RO-001234/O-5",
		email="contabil@exemplo.com.br",
		codigo_municipio="1100205",
	)

	return Contabilista(**{**base, **campos})


class TestContabilista(unittest.TestCase):
	def test_os_campos_saem_na_ordem_do_guia(self):
		campos = montar_0100(
			_contabilista(cnpj_escritorio="11222333000181", cep="76801000", telefone="6932221000")
		)

		self.assertEqual(
			list(campos),
			"REG NOME CPF CRC CNPJ CEP END NUM COMPL BAIRRO FONE FAX EMAIL COD_MUN".split(),
		)
		self.assertEqual((campos["CNPJ"], campos["CEP"], campos["FAX"]), ("11222333000181", "76801000", ""))

	def test_o_que_o_pva_recusaria_e_recusado_antes(self):
		casos = (
			({"nome": ""}, "NOME"),
			({"email": ""}, "EMAIL"),
			({"crc": ""}, "CRC"),
			({"crc": "X" * 16}, "CRC"),
			({"cpf": ""}, "CPF"),
			({"cpf": "52998224724"}, "CPF"),
			({"cpf": "11222333000181"}, "CPF"),
			({"cnpj_escritorio": "11222333000180"}, "CNPJ"),
			({"cep": "7680100"}, "CEP"),
			({"codigo_municipio": ""}, "COD_MUN"),
			({"codigo_municipio": "110020X"}, "COD_MUN"),
		)

		for mudanca, esperado in casos:
			with self.subTest(mudanca), self.assertRaisesRegex(EfdInvalido, esperado):
				_contabilista(**mudanca)

	def test_todas_as_faltas_saem_juntas_e_sem_repetir_o_cpf(self):
		with self.assertRaises(EfdInvalido) as contexto:
			_contabilista(nome="", cpf="52998224724", codigo_municipio="1")

		for esperado in ("NOME", "CPF", "COD_MUN"):
			self.assertIn(esperado, str(contexto.exception))

		self.assertNotIn("52998224724", str(contexto.exception))


class TestClassificacaoIndustrial(unittest.TestCase):
	def test_toda_classificacao_da_tabela_e_aceita(self):
		self.assertEqual(sorted(CLASSIFICACOES_IPI), [f"{n:02}" for n in range(10)])

		for codigo in CLASSIFICACOES_IPI:
			with self.subTest(codigo):
				identificacao = _identificacao(classificacao_industrial=codigo)
				self.assertEqual(
					montar_0002(identificacao.classificacao_industrial),
					{"REG": "0002", "CLAS_ESTAB_IND": codigo},
				)

	def test_o_industrial_sem_ela_e_recusado(self):
		for codigo in ("", "10", "0"):
			with self.subTest(codigo), self.assertRaisesRegex(EfdInvalido, "0002"):
				_identificacao(classificacao_industrial=codigo)

	def test_quem_nao_e_industrial_nao_pode_te_la(self):
		with self.assertRaisesRegex(EfdInvalido, "0002"):
			_identificacao(atividade=ATIVIDADE_OUTROS)

		_identificacao(atividade=ATIVIDADE_OUTROS, classificacao_industrial="")


class TestIdentificacao(unittest.TestCase):
	def test_valida(self):
		_identificacao()

	def test_cnpj_e_cpf_juntos_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_identificacao(cpf="11122233344")

	def test_sem_cnpj_nem_cpf_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_identificacao(cnpj="")

	def test_cpf_exige_atividade_outros(self):
		"""Regra cruzada do próprio layout: pessoa física não é industrial na EFD."""
		with self.assertRaises(EfdInvalido):
			_identificacao(cnpj="", cpf="11122233344", atividade=ATIVIDADE_INDUSTRIAL)

	def test_cpf_com_atividade_outros_e_valido(self):
		_identificacao(cnpj="", cpf="11122233344", atividade=ATIVIDADE_OUTROS, classificacao_industrial="")

	def test_perfil_invalido_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_identificacao(perfil="D")

	def test_finalidade_invalida_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_identificacao(finalidade="2")

	def test_codigo_municipio_fora_do_formato_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_identificacao(codigo_municipio="110020")

	def test_uf_invalida_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_identificacao(uf="RON")


class TestMontar0000(unittest.TestCase):
	def test_quinze_campos_na_ordem_do_layout(self):
		campos = montar_0000(_identificacao())

		self.assertEqual(
			list(campos),
			[
				"REG",
				"COD_VER",
				"COD_FIN",
				"DT_INI",
				"DT_FIN",
				"NOME",
				"CNPJ",
				"CPF",
				"UF",
				"IE",
				"COD_MUN",
				"IM",
				"SUFRAMA",
				"IND_PERFIL",
				"IND_ATIV",
			],
		)
		self.assertEqual(campos["REG"], "0000")

	def test_finalidade_substituto(self):
		campos = montar_0000(_identificacao(finalidade=FINALIDADE_SUBSTITUTO))

		self.assertEqual(campos["COD_FIN"], "1")

	def test_uf_normalizada(self):
		self.assertEqual(montar_0000(_identificacao(uf="ro"))["UF"], "RO")


class TestMontar0001(unittest.TestCase):
	def test_com_dados_e_zero(self):
		"""Achado real: invertido em relação ao `IND_MOV_ST` do E210."""
		self.assertEqual(montar_0001(tem_dados=True)["IND_MOV"], "0")

	def test_sem_dados_e_um(self):
		self.assertEqual(montar_0001(tem_dados=False)["IND_MOV"], "1")


class TestParticipante(unittest.TestCase):
	def test_valido_com_cnpj(self):
		_participante()

	def test_valido_sem_cnpj_nem_cpf(self):
		"""Participante estrangeiro: o layout não exige nenhum dos dois."""
		_participante(codigo_pais="02496", cnpj="", codigo_municipio="")

		with self.assertRaisesRegex(EfdInvalido, "exterior"):
			_participante(codigo_pais="02496", codigo_municipio="")

	def test_brasileiro_exige_documento_municipio_e_endereco(self):
		"""Guia 3.2.5, campos 05, 06, 08 e 10. As faltas saem juntas, para corrigir de uma vez."""
		for pais in ("01058", "1058"):
			with self.subTest(pais=pais), self.assertRaisesRegex(EfdInvalido, "endereço.*CNPJ.*município"):
				_participante(codigo_pais=pais, cnpj="", codigo_municipio="", endereco="")

		_participante(cnpj="", cpf="11122233344")

	def test_codigo_maior_que_o_campo_e_erro(self):
		_participante(codigo="X" * 60)

		with self.assertRaises(EfdInvalido):
			_participante(codigo="X" * 61)

	def test_cnpj_e_cpf_juntos_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_participante(cpf="11122233344")

	def test_codigo_vazio_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_participante(codigo="")

	def test_pais_vazio_e_erro(self):
		with self.assertRaises(EfdInvalido):
			_participante(codigo_pais="")


class TestDadosComplementares(unittest.TestCase):
	def test_dez_campos_na_ordem_do_layout(self):
		campos = montar_0005(
			DadosComplementares("Fantasia", "76801000", "Rua A", "Centro", telefone="6932221111")
		)

		self.assertEqual(
			list(campos),
			["REG", "FANTASIA", "CEP", "END", "NUM", "COMPL", "BAIRRO", "FONE", "FAX", "EMAIL"],
		)
		self.assertEqual((campos["CEP"], campos["BAIRRO"], campos["NUM"]), ("76801000", "Centro", ""))

	def test_o_que_falta_sai_numa_mensagem_so(self):
		with self.assertRaisesRegex(EfdInvalido, "FANTASIA.*END.*BAIRRO.*CEP"):
			DadosComplementares("", "76801-000", "", "")


class TestMontar0150(unittest.TestCase):
	def test_treze_campos_na_ordem_do_layout(self):
		campos = montar_0150(_participante(numero="100", bairro="Centro"))

		self.assertEqual(
			list(campos),
			[
				"REG",
				"COD_PART",
				"NOME",
				"COD_PAIS",
				"CNPJ",
				"CPF",
				"IE",
				"COD_MUN",
				"SUFRAMA",
				"END",
				"NUM",
				"COMPL",
				"BAIRRO",
			],
		)
		self.assertEqual(campos["BAIRRO"], "Centro")


class TestMontar0190(unittest.TestCase):
	def test_tres_campos(self):
		campos = montar_0190("UN", "Unidade")

		self.assertEqual(list(campos), ["REG", "UNID", "DESCR"])
		self.assertEqual(campos["UNID"], "UN")

	def test_unidade_vazia_e_erro(self):
		with self.assertRaises(EfdInvalido):
			montar_0190("", "Unidade")

	def test_unidade_maior_que_o_campo_e_erro(self):
		"""O campo tem 6 posições, e "Unidade" tem 7."""
		with self.assertRaises(EfdInvalido):
			montar_0190("Unidade", "Unidade")

	def test_descricao_vazia_e_erro(self):
		with self.assertRaises(EfdInvalido):
			montar_0190("UN", "")


class TestItem(unittest.TestCase):
	def test_valido(self):
		Item(codigo="P1", descricao="Produto", unidade_inventario="UN", tipo="00")

	def test_codigo_que_nao_cabe_ou_tem_o_separador_e_erro(self):
		for codigo in ("P" * 61, "P|1"):
			with self.subTest(codigo=codigo), self.assertRaises(EfdInvalido):
				Item(codigo=codigo, descricao="Produto", unidade_inventario="UN", tipo="00")

	def test_tipo_invalido_e_erro(self):
		with self.assertRaises(EfdInvalido):
			Item(codigo="P1", descricao="Produto", unidade_inventario="UN", tipo="50")

	def test_todos_os_tipos_da_tabela_sao_aceitos(self):
		for tipo in TIPOS_ITEM:
			Item(codigo="P1", descricao="Produto", unidade_inventario="UN", tipo=tipo)

	def test_ncm_fora_do_formato_e_erro(self):
		with self.assertRaises(EfdInvalido):
			Item(codigo="P1", descricao="P", unidade_inventario="UN", tipo="00", codigo_ncm="123")

	def test_ncm_vazio_e_aceito(self):
		Item(codigo="P1", descricao="P", unidade_inventario="UN", tipo="09")

	def test_unidade_vazia_e_erro(self):
		with self.assertRaises(EfdInvalido):
			Item(codigo="P1", descricao="P", unidade_inventario="", tipo="00")


class TestMontar0200(unittest.TestCase):
	def test_treze_campos_incluindo_cest(self):
		"""O 13º campo (CEST) não existe no Guia de 2013 — foi acrescentado em 2017."""
		campos = montar_0200(
			Item(
				codigo="P1",
				descricao="Produto",
				unidade_inventario="UN",
				tipo="00",
				codigo_ncm="84713019",
				aliquota_icms=d("17.50"),
				cest="2810400",
			)
		)

		self.assertEqual(
			list(campos),
			[
				"REG",
				"COD_ITEM",
				"DESCR_ITEM",
				"COD_BARRA",
				"COD_ANT_ITEM",
				"UNID_INV",
				"TIPO_ITEM",
				"COD_NCM",
				"EX_IPI",
				"COD_GEN",
				"COD_LST",
				"ALIQ_ICMS",
				"CEST",
			],
		)
		self.assertEqual(campos["CEST"], "2810400")
		self.assertEqual(campos["ALIQ_ICMS"], d("17.50"))

	def test_cest_vazio_nao_e_erro(self):
		"""O layout manda não preencher quando mais de um CEST cabe no produto."""
		campos = montar_0200(Item(codigo="P1", descricao="P", unidade_inventario="UN", tipo="00"))

		self.assertEqual(campos["CEST"], "")


class TestMontar0990(unittest.TestCase):
	def test_contagem_de_linhas(self):
		campos = montar_0990(42)

		self.assertEqual(list(campos), ["REG", "QTD_LIN_0"])
		self.assertEqual(campos["QTD_LIN_0"], "42")

	def test_contagem_impossivel_e_erro(self):
		with self.assertRaises(EfdInvalido):
			montar_0990(1)


if __name__ == "__main__":
	unittest.main()
