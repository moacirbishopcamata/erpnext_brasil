# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/ecf_arquivo.py` — o arquivo de importação da ECF.

O teste que importa é o de costura (`TestContagensPeloTexto`): ele relê o **texto serializado** e recalcula
cada contagem sem passar por quem montou as linhas, e compara com o que o Bloco 9 e os encerramentos declaram.
"""

import unittest
from collections import Counter
from datetime import date

from erpnext_brasil.contabil import (
	ecf_arquivo,
	ecf_bloco_0,
	ecf_parametros,
)
from erpnext_brasil.contabil.ecf_aplicabilidade import EcfInvalida
from erpnext_brasil.contabil.ecf_arquivo import (
	LAYOUT,
	codificar_arquivo_ecf,
	montar_arquivo_ecf,
	montar_bloco_0,
	montar_bloco_9,
	serializar_arquivo_ecf,
	validar_estrutura,
)
from erpnext_brasil.contabil.ecf_bloco_0 import DadosCadastrais, IdentificacaoEcf, SignatarioEcf
from erpnext_brasil.contabil.ecf_parametros import INDICADORES_0020, Parametros0010, Parametros0020
from erpnext_brasil.contabil.sped_texto import montar_linha


def _identificacao(**mudancas) -> IdentificacaoEcf:
	base = dict(
		cnpj="11111111000191",
		nome_empresarial="CLÍNICA MADEIRA LTDA",
		data_inicio=date(2025, 1, 1),
		data_fim=date(2025, 12, 31),
		indicador_situacao_inicio_periodo="0",
		tipo_ecf="0",
	)

	return IdentificacaoEcf(**{**base, **mudancas})


def _p10(**mudancas) -> Parametros0010:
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


def _p20(**mudancas) -> Parametros0020:
	return Parametros0020(aliquota_csll="1", indicadores={nome: "N" for nome in INDICADORES_0020}, **mudancas)


def _cadastro(**mudancas) -> DadosCadastrais:
	base = dict(
		natureza_juridica="2062",
		cnae_fiscal="8640205",
		endereco="Rua Teste",
		numero="100",
		bairro="Centro",
		uf="RO",
		codigo_municipio="1100205",
		cep="76801000",
		email="contato@clinica.com.br",
	)

	return DadosCadastrais(**{**base, **mudancas})


def _contador(**mudancas) -> SignatarioEcf:
	base = dict(
		nome="FULANA CONTADORA",
		cpf_cnpj="52998224725",
		qualificacao="900",
		crc="1RO123456",
		email="contadora@email.com.br",
		telefone="69999990000",
	)

	return SignatarioEcf(**{**base, **mudancas})


def _representante(**mudancas) -> SignatarioEcf:
	return _contador(nome="BELTRANO SOCIO", cpf_cnpj="11144477735", qualificacao="203", crc="", **mudancas)


def _bloco_0(**mudancas):
	argumentos = dict(
		identificacao=_identificacao(),
		p10=_p10(),
		p20=_p20(),
		cadastro=_cadastro(),
		signatarios=(_contador(), _representante()),
	)

	return montar_bloco_0(**{**argumentos, **mudancas})


def _arquivo(**mudancas) -> list[dict]:
	return montar_arquivo_ecf(_bloco_0(**mudancas))


class TestBloco0(unittest.TestCase):
	def test_ordem_dos_registros(self):
		self.assertEqual(
			[linha["REG"] for linha in _bloco_0()],
			["0000", "0001", "0010", "0020", "0030", "0930", "0930", "0990"],
		)

	def test_0990_conta_as_linhas_do_proprio_bloco(self):
		bloco = _bloco_0()

		self.assertEqual(bloco[-1]["QTD_LIN"], str(len(bloco)))

	def test_sem_signatarios_o_0930_nao_sai(self):
		"""`0930` é facultativo na entrada (p. 43): o PVA pede os signatários na assinatura."""
		self.assertNotIn("0930", [linha["REG"] for linha in _bloco_0(signatarios=())])

	def test_recusa_scp_e_futebol_com_o_que_falta(self):
		for mudanca, trecho in (
			(dict(identificacao=_identificacao(tipo_ecf="1")), "0035"),
			(dict(p10=_p10(forma_tributacao="10")), "Bloco S"),
		):
			with self.subTest(trecho=trecho), self.assertRaises(EcfInvalida) as erro:
				_bloco_0(**mudanca)

			self.assertIn(trecho, str(erro.exception))

	def test_o_periodo_do_0000_confere_os_trimestres_do_0010(self):
		with self.assertRaises(EcfInvalida) as erro:
			_bloco_0(
				identificacao=_identificacao(
					indicador_situacao_inicio_periodo="1", data_inicio=date(2025, 7, 1)
				)
			)

		self.assertEqual(erro.exception.campo, "forma_tributacao_periodo")

	def test_um_erro_em_qualquer_registro_impede_o_bloco(self):
		with self.assertRaises(EcfInvalida) as erro:
			_bloco_0(cadastro=_cadastro(email=""))

		self.assertEqual(erro.exception.campo, "email")


class TestSignatarios(unittest.TestCase):
	def test_mais_de_dois(self):
		with self.assertRaises(EcfInvalida) as erro:
			_bloco_0(signatarios=(_contador(), _representante(), _representante()))

		self.assertEqual(erro.exception.campo, "signatarios")

	def test_falta_o_contador(self):
		with self.assertRaises(EcfInvalida) as erro:
			_bloco_0(signatarios=(_representante(),))

		self.assertIn("contador", str(erro.exception))

	def test_falta_o_representante(self):
		with self.assertRaises(EcfInvalida) as erro:
			_bloco_0(signatarios=(_contador(),))

		self.assertIn("representante", str(erro.exception))

	def test_imune_sem_ecd_dispensa_o_contador(self):
		p10 = Parametros0010(
			optante_refis="N",
			forma_tributacao="8",
			tipo_escrituracao="L",
			tipo_entidade="07",
			forma_apuracao_imune="A",
			apuracao_csll_imune="D",
		)
		p20 = Parametros0020(
			aliquota_csll="1",
			indicadores={nome: "N" for nome in INDICADORES_0020} | {"IND_ADM_FUN_CLU": ""},
		)
		bloco = montar_bloco_0(_identificacao(), p10, p20, _cadastro(), signatarios=(_representante(),))

		self.assertEqual([linha["REG"] for linha in bloco].count("0930"), 1)


class TestArquivoMinimo(unittest.TestCase):
	def test_ordem_dos_blocos(self):
		regs = [linha["REG"] for linha in _arquivo()]

		self.assertEqual(regs[:8], ["0000", "0001", "0010", "0020", "0030", "0930", "0930", "0990"])
		self.assertEqual(regs[8:12], ["C001", "C990", "E001", "E990"])
		self.assertEqual(regs[12:14], ["9001", "9900"])
		self.assertEqual(regs[-1], "9999")

	def test_c_e_e_saem_vazios_porque_quem_preenche_e_o_pva(self):
		arquivo = {linha["REG"]: linha for linha in _arquivo()}

		self.assertEqual(arquivo["C001"]["IND_DAD"], "1")
		self.assertEqual(arquivo["E001"]["IND_DAD"], "1")
		self.assertEqual(arquivo["C990"]["QTD_LIN"], "2")
		self.assertEqual(arquivo["E990"]["QTD_LIN"], "2")

	def test_nao_leva_registros_que_o_pva_calcula(self):
		regs = {linha["REG"] for linha in _arquivo()}

		for calculado in ("L100", "L300", "P100", "P150", "U100", "U150", "E010", "E020"):
			self.assertNotIn(calculado, regs)

	def test_o_arquivo_passa_na_validacao_estrutural(self):
		self.assertIsNone(validar_estrutura(_arquivo()))

	def test_bloco_0_malformado_e_recusado(self):
		with self.assertRaises(EcfInvalida):
			montar_arquivo_ecf([{"REG": "0001", "IND_DAD": "0"}])

		with self.assertRaises(EcfInvalida):
			montar_arquivo_ecf(
				[*_bloco_0()[:-1], {"REG": "C001", "IND_DAD": "1"}, {"REG": "0990", "QTD_LIN": "9"}]
			)

	def test_bloco_9_nao_e_informado(self):
		with self.assertRaises(EcfInvalida) as erro:
			montar_bloco_9([*_bloco_0(), {"REG": "9001", "IND_DAD": "0"}])

		self.assertEqual(erro.exception.campo, "bloco_9")


class TestLayoutContraOsMontadores(unittest.TestCase):
	"""O `LAYOUT` foi lido do manual; cada `montar_*` foi escrito a partir dele. Se divergirem, falha."""

	def test_cada_registro_gerado_tem_exatamente_os_campos_do_layout(self):
		for linha in _arquivo():
			with self.subTest(reg=linha["REG"]):
				self.assertEqual(tuple(linha), LAYOUT[linha["REG"]])

	def test_0021_tambem(self):
		indicadores = {nome: "N" for nome in ecf_parametros.INDICADORES_0021} | {"IND_REPES": "S"}
		linha = ecf_parametros.montar_0021(ecf_parametros.Programas0021(indicadores=indicadores))

		self.assertEqual(tuple(linha), LAYOUT["0021"])

	def test_o_layout_nao_tem_registro_sem_montador_nem_o_contrario(self):
		gerados = {linha["REG"] for linha in _arquivo()} | {"0021"}

		self.assertEqual(set(LAYOUT), gerados | {"9900"})

	def test_validar_estrutura_pega_campo_faltando_sobrando_e_fora_de_ordem(self):
		arquivo = _arquivo()
		sem_campo = [dict(linha) for linha in arquivo]
		del sem_campo[0]["COD_SCP"]

		with self.assertRaises(EcfInvalida) as erro:
			validar_estrutura(sem_campo)

		self.assertIn("faltam ['COD_SCP']", str(erro.exception))

		com_campo = [dict(linha) for linha in arquivo]
		com_campo[1]["EXTRA"] = "x"

		with self.assertRaises(EcfInvalida) as erro:
			validar_estrutura(com_campo)

		self.assertIn("sobram ['EXTRA']", str(erro.exception))

		trocado = [dict(linha) for linha in arquivo]
		trocado[1] = {"IND_DAD": "0", "REG": "0001"}

		with self.assertRaises(EcfInvalida) as erro:
			validar_estrutura(trocado)

		self.assertIn("ordem", str(erro.exception))

	def test_registro_desconhecido(self):
		with self.assertRaises(EcfInvalida) as erro:
			validar_estrutura([{"REG": "L100"}])

		self.assertIn("L100", str(erro.exception))


class TestContagensPeloTexto(unittest.TestCase):
	"""Relê o texto serializado e recalcula, sem passar por quem montou as linhas."""

	def setUp(self):
		self.texto = serializar_arquivo_ecf(_arquivo())
		self.linhas = self.texto.split("\r\n")

	def test_toda_linha_termina_em_cr_lf_inclusive_a_ultima(self):
		self.assertTrue(self.texto.endswith("\r\n"))
		self.assertEqual(self.linhas[-1], "")
		self.assertNotIn("\n", self.texto.replace("\r\n", ""))

	def test_toda_linha_comeca_e_termina_em_barra_vertical(self):
		for linha in self.linhas[:-1]:
			self.assertTrue(linha.startswith("|") and linha.endswith("|"), linha)

	def test_9999_e_o_total_de_linhas_do_texto(self):
		linhas = self.linhas[:-1]
		ultima = linhas[-1].strip("|").split("|")

		self.assertEqual(ultima[0], "9999")
		self.assertEqual(int(ultima[1]), len(linhas))

	def test_cada_9900_bate_com_a_contagem_do_texto(self):
		linhas = self.linhas[:-1]
		reais = Counter(linha.split("|")[1] for linha in linhas)
		declarados = {}

		for linha in linhas:
			campos = linha.strip("|").split("|")

			if campos[0] == "9900":
				declarados[campos[1]] = int(campos[2])

		self.assertEqual(declarados, dict(reais))

	def test_o_9900_conta_a_si_mesmo(self):
		linhas = self.linhas[:-1]
		qtd_9900 = sum(1 for linha in linhas if linha.startswith("|9900|"))
		auto = next(linha for linha in linhas if linha.startswith("|9900|9900|"))

		self.assertEqual(auto, f"|9900|9900|{qtd_9900}|||")

	def test_9990_e_o_numero_de_linhas_do_bloco_9(self):
		linhas = self.linhas[:-1]
		bloco_9 = [linha for linha in linhas if linha.split("|")[1].startswith("9")]
		linha_9990 = next(linha for linha in linhas if linha.startswith("|9990|"))

		self.assertEqual(linha_9990, f"|9990|{len(bloco_9)}|")

	def test_0990_e_o_numero_de_linhas_do_bloco_0(self):
		linhas = self.linhas[:-1]
		bloco_0 = [linha for linha in linhas if linha.split("|")[1].startswith("0")]
		linha_0990 = next(linha for linha in linhas if linha.startswith("|0990|"))

		self.assertEqual(linha_0990, f"|0990|{len(bloco_0)}|")

	def test_os_encerramentos_de_c_e_e_contam_duas_linhas(self):
		self.assertIn("|C990|2|", self.linhas)
		self.assertIn("|E990|2|", self.linhas)

	def test_datas_e_decimais_no_formato_do_leiaute(self):
		self.assertIn("|01012025|31122025|", self.texto)
		self.assertNotIn(
			".", "".join(linha for linha in self.linhas if linha.startswith(("|0000|", "|0010|")))
		)


class TestCodificacao(unittest.TestCase):
	def test_acentos_viram_um_byte_em_latin_1(self):
		self.assertEqual(codificar_arquivo_ecf("|0000|CLÍNICA|\r\n"), b"|0000|CL\xcdNICA|\r\n")

	def test_caractere_fora_do_latin_1_e_recusado(self):
		with self.assertRaises(EcfInvalida) as erro:
			codificar_arquivo_ecf("|0000|Empresa – Teste|\r\n")

		self.assertEqual(erro.exception.campo, "codificacao")
		self.assertIn("–", str(erro.exception))

	def test_o_arquivo_inteiro_codifica_e_decodifica_igual(self):
		texto = serializar_arquivo_ecf(_arquivo())

		self.assertEqual(codificar_arquivo_ecf(texto).decode("latin-1"), texto)
		self.assertIn(b"CL\xcdNICA MADEIRA LTDA", codificar_arquivo_ecf(texto))


class TestModulosNaoSeMisturam(unittest.TestCase):
	def test_a_serializacao_da_ecf_nao_e_a_da_efd(self):
		linha = {"REG": "0001", "IND_DAD": "0"}

		self.assertEqual(serializar_arquivo_ecf([linha]), montar_linha(linha) + "\r\n")
		self.assertTrue(hasattr(ecf_arquivo, "serializar_arquivo_ecf"))
		self.assertTrue(hasattr(ecf_bloco_0, "montar_0000"))


if __name__ == "__main__":
	unittest.main()
