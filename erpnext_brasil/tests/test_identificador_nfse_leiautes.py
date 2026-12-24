# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Identificadores da DPS e da NFS-e nos dois leiautes em produção.

O que o 1.01 já fazia está em `test_identificador_nfse.py`. Aqui: ida e volta (montar → ler → montar), o que só o
1.02 aceita, e a mesma chave lida pelos dois.

A conformidade ao XSD oficial roda com `XSD_NFSE_DIR` apontando para uma pasta que contenha, em qualquer nível, os
arquivos dos dois pacotes (`docs/nfse-fontes.md` dá origem e hash). Sem a variável esses testes são pulados, e sobra
a cópia dos padrões abaixo.
"""

import os
import pathlib
import re
import unittest
from dataclasses import asdict

from erpnext_brasil.fiscal.documento.identificador_nfse import (
	IdentificadorInvalido,
	ler_identificador_dps,
	ler_identificador_nfse,
	montar_identificador_dps,
	montar_identificador_nfse,
	serie_do_aplicativo,
)
from erpnext_brasil.fiscal.leiaute_nfse import LeiauteNfse

V1_01, V1_02 = LeiauteNfse.V1_01, LeiauteNfse.V1_02

CNPJ_NUMERICO = "11222333000181"
CNPJ_ALFANUMERICO = "12ABC34501DE35"
CPF = "12345678909"

# Transcritos de `tiposSimples_v1.01.xsd` e `tiposSimples_v1.02.xsd`.
PADROES = {
	(V1_01, "TSIdDPS"): r"DPS[0-9]{42}",
	(V1_01, "TSIdNFSe"): r"NFS[0-9]{50}",
	(V1_02, "TSIdDPS"): r"DPS[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}",
	(V1_02, "TSIdNFSe"): r"NFS[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]",
}

INSCRICOES = {
	V1_01: (("2", CNPJ_NUMERICO), ("1", CPF)),
	V1_02: (("2", CNPJ_NUMERICO), ("2", CNPJ_ALFANUMERICO), ("1", CPF)),
}


def dps(leiaute, **mudancas) -> str:
	campos = {
		"codigo_municipio": "1100205",
		"tipo_inscricao": "2",
		"inscricao_federal": CNPJ_NUMERICO,
		"serie": "12",
		"numero": "345",
		**mudancas,
	}

	return montar_identificador_dps(**campos, leiaute=leiaute)


def nfse(leiaute, **mudancas) -> str:
	do_leiaute = (
		{"codigo_aleatorio": "123456789"}
		if leiaute is V1_01
		else {"serie_dps": "12", "codigo_aleatorio": "A1B2"}
	)
	campos = {
		"codigo_municipio": "1100205",
		"ambiente_gerador": "2",
		"tipo_inscricao": "2",
		"inscricao_federal": CNPJ_NUMERICO,
		"numero": "77",
		"ano_mes": "2612",
		"digito_verificador": "3",
		**do_leiaute,
		**mudancas,
	}

	return montar_identificador_nfse(**campos, leiaute=leiaute)


def exemplos():
	"""Um identificador de cada tipo, por leiaute e por inscrição que ele aceita."""
	for leiaute, inscricoes in INSCRICOES.items():
		for tipo, inscricao in inscricoes:
			campos = {"tipo_inscricao": tipo, "inscricao_federal": inscricao}
			yield leiaute, "TSIdDPS", inscricao, dps(leiaute, **campos)
			yield leiaute, "TSIdNFSe", inscricao, nfse(leiaute, **campos)


class TestIdaEVolta(unittest.TestCase):
	def test_montar_ler_montar_da_no_mesmo_identificador(self):
		for leiaute, tipo, inscricao, original in exemplos():
			with self.subTest(leiaute=leiaute, tipo=tipo, inscricao=inscricao):
				if tipo == "TSIdDPS":
					lido = ler_identificador_dps(original, leiaute=leiaute)
					remontado = montar_identificador_dps(**asdict(lido), leiaute=leiaute)
				else:
					lido = ler_identificador_nfse(original, leiaute=leiaute)
					remontado = montar_identificador_nfse(**asdict(lido), leiaute=leiaute)

				self.assertEqual(remontado, original)
				self.assertEqual(lido.inscricao_federal, inscricao)

	def test_todo_identificador_casa_com_o_padrao_do_xsd(self):
		for leiaute, tipo, _inscricao, identificador in exemplos():
			with self.subTest(leiaute=leiaute, tipo=tipo, identificador=identificador):
				self.assertRegex(identificador, rf"\A{PADROES[leiaute, tipo]}\Z")


class TestCnpjAlfanumerico(unittest.TestCase):
	def test_so_o_1_02_aceita_letras(self):
		self.assertIn(CNPJ_ALFANUMERICO, dps(V1_02, inscricao_federal=CNPJ_ALFANUMERICO))

		for montar in (dps, nfse):
			with self.subTest(montar.__name__), self.assertRaises(IdentificadorInvalido) as erro:
				montar(V1_01, inscricao_federal=CNPJ_ALFANUMERICO)

			self.assertEqual(erro.exception.campo, "inscricao_federal")

	def test_mascara_e_minuscula_sao_normalizadas(self):
		self.assertEqual(
			dps(V1_02, inscricao_federal="12.abc.345/01de-35"),
			dps(V1_02, inscricao_federal=CNPJ_ALFANUMERICO),
		)

	def test_cpf_nao_aceita_letra(self):
		with self.assertRaises(IdentificadorInvalido):
			dps(V1_02, tipo_inscricao="1", inscricao_federal="1234567890A")

	def test_o_1_01_recusa_ler_identificador_com_letra(self):
		with self.assertRaises(IdentificadorInvalido):
			ler_identificador_dps(dps(V1_02, inscricao_federal=CNPJ_ALFANUMERICO), leiaute=V1_01)


class TestCpf(unittest.TestCase):
	def test_cnpj_que_comeca_por_000_nao_passa_por_cpf(self):
		"""`00000000000191` completaria as 14 posições e sairia como o CPF 000.000.001-91."""
		with self.assertRaises(IdentificadorInvalido):
			dps(V1_02, tipo_inscricao="1", inscricao_federal="00000000000191")

	def test_cpf_sem_os_tres_zeros_no_identificador_e_recusado(self):
		with self.assertRaises(IdentificadorInvalido):
			ler_identificador_dps(
				"DPS1100205" + "1" + "11222333000181" + "00012" + "0" * 14 + "1", leiaute=V1_02
			)


class TestSerie(unittest.TestCase):
	def test_o_1_02_vai_ate_89999(self):
		self.assertEqual(ler_identificador_dps(dps(V1_02, serie="89999"), leiaute=V1_02).serie, "89999")
		self.assertEqual(ler_identificador_dps(dps(V1_01, serie="90000"), leiaute=V1_01).serie, "90000")

		with self.assertRaises(IdentificadorInvalido) as erro:
			dps(V1_02, serie="90000")

		self.assertEqual(erro.exception.campo, "serie")

	def test_a_serie_com_zeros_a_esquerda_vale_nos_dois(self):
		for leiaute in LeiauteNfse:
			with self.subTest(leiaute):
				self.assertEqual(dps(leiaute, serie="00012"), dps(leiaute, serie="12"))


class TestChaveDaNfse(unittest.TestCase):
	def test_as_mesmas_posicoes_tem_sentidos_diferentes_em_cada_leiaute(self):
		"""Uma chave só com dígitos é válida nos dois: quem adivinhasse o leiaute inventaria uma série."""
		chave = nfse(V1_01, codigo_aleatorio="000121234")

		antiga = ler_identificador_nfse(chave, leiaute=V1_01)
		nova = ler_identificador_nfse(chave, leiaute=V1_02)

		self.assertEqual((antiga.serie_dps, antiga.codigo_aleatorio), ("", "000121234"))
		self.assertEqual((nova.serie_dps, nova.codigo_aleatorio), ("00012", "1234"))

	def test_a_serie_e_exigida_no_1_02_e_recusada_no_1_01(self):
		for leiaute, serie in ((V1_02, ""), (V1_01, "12")):
			with self.subTest(leiaute), self.assertRaises(IdentificadorInvalido) as erro:
				nfse(leiaute, serie_dps=serie)

			self.assertEqual(erro.exception.campo, "serie_dps")

	def test_o_codigo_aleatorio_de_um_leiaute_nao_serve_no_outro(self):
		for leiaute, codigo in ((V1_01, "A1B2"), (V1_02, "123456789"), (V1_02, "a1b2")):
			with (
				self.subTest(leiaute=leiaute, codigo=codigo),
				self.assertRaises(IdentificadorInvalido) as erro,
			):
				nfse(leiaute, codigo_aleatorio=codigo)

			self.assertEqual(erro.exception.campo, "codigo_aleatorio")

	def test_le_a_chave_sem_o_prefixo(self):
		completo = nfse(V1_02)

		self.assertEqual(
			ler_identificador_nfse(completo, leiaute=V1_02),
			ler_identificador_nfse(completo.removeprefix("NFS"), leiaute=V1_02),
		)


PASTA_XSD = os.environ.get("XSD_NFSE_DIR", "")


@unittest.skipUnless(
	PASTA_XSD and pathlib.Path(PASTA_XSD).is_dir(),
	"defina XSD_NFSE_DIR com os esquemas 1.01 e 1.02 da NFS-e (ver docs/nfse-fontes.md)",
)
class TestConformidadeAoXsd(unittest.TestCase):
	"""Contra os `tiposSimples` oficiais, e não contra a cópia dos padrões neste arquivo."""

	def _validador(self, leiaute, tipo):
		from lxml import etree

		(arquivo,) = pathlib.Path(PASTA_XSD).rglob(f"tiposSimples_v{leiaute.value}.xsd")
		ns = "http://www.sped.fazenda.gov.br/nfse"
		esquema = etree.XMLSchema(
			etree.fromstring(
				f'<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="{ns}" xmlns="{ns}">'
				f'<xs:include schemaLocation="{arquivo.resolve().as_uri()}"/><xs:element name="v" type="{tipo}"/>'
				"</xs:schema>"
			)
		)

		return lambda valor: esquema.validate(etree.fromstring(f'<v xmlns="{ns}">{valor}</v>'))

	def test_identificadores_passam_e_os_do_outro_leiaute_nao(self):
		for leiaute, tipo, _inscricao, identificador in exemplos():
			with self.subTest(leiaute=leiaute, identificador=identificador):
				self.assertTrue(self._validador(leiaute, tipo)(identificador))

		com_letra = dps(V1_02, inscricao_federal=CNPJ_ALFANUMERICO)
		self.assertFalse(self._validador(V1_01, "TSIdDPS")(com_letra))

	def test_o_limite_da_serie_e_o_do_1_02(self):
		valida = self._validador(V1_02, "TSSerieDPS")

		for serie, aceita in (("1", True), ("00012", True), ("89999", True), ("90000", False)):
			with self.subTest(serie):
				self.assertIs(valida(serie), aceita)

	def test_os_padroes_copiados_sao_os_do_arquivo(self):
		for (leiaute, tipo), padrao in PADROES.items():
			with self.subTest(leiaute=leiaute, tipo=tipo):
				(arquivo,) = pathlib.Path(PASTA_XSD).rglob(f"tiposSimples_v{leiaute.value}.xsd")
				trecho = (
					arquivo.read_text(encoding="utf-8")
					.split(f'name="{tipo}"')[1]
					.split("</xs:simpleType>")[0]
				)
				self.assertEqual(re.search(r'pattern value="([^"]*)"', trecho).group(1), padrao)


class TestSerieDoAplicativo(unittest.TestCase):
	def test_a_mesma_serie_escrita_de_dois_jeitos_e_uma_so(self):
		self.assertEqual({serie_do_aplicativo(s) for s in ("1", "00001", " 01 ")}, {"1"})
		self.assertEqual(serie_do_aplicativo("49999"), "49999")

	def test_fora_da_faixa_do_aplicativo_e_recusada(self):
		for serie in ("", None, "0", "00000", "50000", "70000", "A1", "-1", "1.5", "000001", "\u0661"):
			with self.subTest(repr(serie)), self.assertRaisesRegex(IdentificadorInvalido, "1 a 49999"):
				serie_do_aplicativo(serie)


if __name__ == "__main__":
	unittest.main()
