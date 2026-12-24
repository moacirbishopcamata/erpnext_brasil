# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tabelas oficiais da NFS-e: o arquivo é o declarado, e código fora dele é recusado.

A conversão a partir dos XLSX oficiais roda com `ANEXOS_NFSE_DIR` apontando para a pasta que tem os anexos A, B, C e
VII (qualquer nome; são reconhecidos pelo hash). Sem ela, esse teste é pulado.
"""

import hashlib
import os
import re
import unittest
from pathlib import Path

from erpnext_brasil.fiscal.codigos.municipio import validar_municipio
from erpnext_brasil.fiscal.codigos.tabelas_nfse import (
	AGUAS_MARITIMAS,
	PASTA_DOS_DADOS,
	CodigoForaDaTabela,
	TabelaNfse,
	consultar,
	consultar_local_da_prestacao,
	linhas,
)

PASTA_ANEXOS = os.environ.get("ANEXOS_NFSE_DIR", "")

ESPERADO = {
	TabelaNfse.MUNICIPIOS: (5570, r"\d{7}"),
	TabelaNfse.PAISES: (250, r"[A-Z]{2}"),
	TabelaNfse.SERVICOS: (338, r"\d{6}"),
	TabelaNfse.NBS: (917, r"\d{9}"),
	TabelaNfse.INDOP_ANEXO_C: (26, r"\d{6}"),
	TabelaNfse.INDOP_ANEXO_VII: (40, r"\d{6}"),
}
"""Quantidade contada nos XLSX e o padrão do XSD 1.02 para o campo."""


class TestArquivos(unittest.TestCase):
	def test_hash_do_arquivo_e_o_declarado(self):
		for tabela in TabelaNfse:
			with self.subTest(tabela.name):
				conteudo = (PASTA_DOS_DADOS / tabela.value.arquivo).read_bytes()

				self.assertEqual(hashlib.sha256(conteudo).hexdigest(), tabela.value.sha256)

	def test_quantidade_padrao_e_titulo(self):
		self.assertEqual(set(ESPERADO), set(TabelaNfse))

		for tabela, (quantidade, padrao) in ESPERADO.items():
			with self.subTest(tabela.name):
				todas = linhas(tabela)

				# O índice é por código: um repetido sumiria, e a quantidade cairia.
				self.assertEqual(len(todas), quantidade)
				self.assertEqual([x.codigo for x in todas if not re.fullmatch(padrao, x.codigo)], [])
				self.assertEqual([x.codigo for x in todas if not x.titulo or "\ufffd" in x.titulo], [])

	def test_todo_municipio_passa_na_regra_do_ibge(self):
		for linha in linhas(TabelaNfse.MUNICIPIOS):
			validar_municipio(linha.codigo)

	@unittest.skipUnless(
		PASTA_ANEXOS, "defina ANEXOS_NFSE_DIR com os XLSX oficiais (ver docs/nfse-fontes.md)"
	)
	def test_a_conversao_dos_anexos_oficiais_da_os_mesmos_arquivos(self):
		from scripts.gerar_tabelas_nfse import gerar

		gerados = gerar(Path(PASTA_ANEXOS))

		self.assertEqual(set(gerados), {tabela.value.arquivo for tabela in TabelaNfse})

		for nome, conteudo in gerados.items():
			with self.subTest(nome):
				self.assertEqual(conteudo, (PASTA_DOS_DADOS / nome).read_bytes())


class TestConsulta(unittest.TestCase):
	def test_codigos_conhecidos(self):
		for tabela, codigo, trecho in (
			(TabelaNfse.MUNICIPIOS, "1100205", "Porto Velho"),
			(TabelaNfse.PAISES, "ZA", "África do Sul"),
			(TabelaNfse.SERVICOS, "040201", "Análises clínicas"),
			(TabelaNfse.SERVICOS, "040302", "Laboratórios"),
			(TabelaNfse.NBS, "126050000", "Serviços domésticos"),
		):
			with self.subTest(codigo):
				self.assertIn(trecho.lower(), consultar(tabela, codigo).titulo.lower())

	def test_codigo_inexistente_recusa_e_nomeia_a_tabela(self):
		for tabela, codigo in (
			(TabelaNfse.MUNICIPIOS, "1100200"),
			(TabelaNfse.PAISES, "XX"),
			(TabelaNfse.SERVICOS, "040399"),
			(TabelaNfse.NBS, "999999999"),
			(TabelaNfse.INDOP_ANEXO_C, "010101"),
			(TabelaNfse.INDOP_ANEXO_VII, "030103"),
		):
			with self.subTest(tabela.name):
				with self.assertRaises(CodigoForaDaTabela) as erro:
					consultar(tabela, codigo)

				self.assertIn(codigo, str(erro.exception))
				self.assertIn(tabela.value.nome, str(erro.exception))

	def test_nao_completa_nem_limpa_o_codigo(self):
		for tabela, codigo in (
			(TabelaNfse.SERVICOS, "40302"),
			(TabelaNfse.SERVICOS, 40302),
			(TabelaNfse.SERVICOS, " 040302"),
			(TabelaNfse.NBS, "1.2605.00.00"),
			(TabelaNfse.PAISES, "br"),
			(TabelaNfse.PAISES, ""),
			(TabelaNfse.PAISES, None),
		):
			with self.subTest(repr(codigo)), self.assertRaises(CodigoForaDaTabela):
				consultar(tabela, codigo)

	def test_item_e_subitem_sem_desdobro_nao_sao_codigo_de_tributacao(self):
		for codigo in ("040000", "040300"):
			with self.subTest(codigo), self.assertRaises(CodigoForaDaTabela):
				consultar(TabelaNfse.SERVICOS, codigo)

	def test_aguas_maritimas_so_como_local_da_prestacao(self):
		self.assertEqual(consultar_local_da_prestacao(AGUAS_MARITIMAS).codigo, "0000000")
		self.assertEqual(consultar_local_da_prestacao("1100205").titulo, "Porto Velho")

		with self.assertRaises(CodigoForaDaTabela):
			consultar(TabelaNfse.MUNICIPIOS, AGUAS_MARITIMAS)

		with self.assertRaises(CodigoForaDaTabela):
			consultar_local_da_prestacao("1100200")


class TestIndicadorDeOperacao(unittest.TestCase):
	def test_o_mesmo_codigo_muda_de_local_entre_as_edicoes(self):
		antes = consultar(TabelaNfse.INDOP_ANEXO_C, "030102")
		depois = consultar(TabelaNfse.INDOP_ANEXO_VII, "030102")

		self.assertEqual(antes.local, "Endereço do adquirente")
		self.assertNotEqual(antes.local, depois.local)

	def test_celula_mesclada_do_anexo_c_repete_o_tipo_de_operacao(self):
		self.assertEqual(
			consultar(TabelaNfse.INDOP_ANEXO_C, "030104").titulo,
			consultar(TabelaNfse.INDOP_ANEXO_C, "030101").titulo,
		)

	def test_codigo_do_anexo_vii_que_nao_e_de_nfse_recusa_com_outro_motivo(self):
		for codigo in ("010104", "010201", "080101"):  # NF-e, sem documento marcado, NFS-e Via
			with self.subTest(codigo), self.assertRaisesRegex(CodigoForaDaTabela, "não o indica para NFS-e"):
				consultar(TabelaNfse.INDOP_ANEXO_VII, codigo)


if __name__ == "__main__":
	unittest.main()
