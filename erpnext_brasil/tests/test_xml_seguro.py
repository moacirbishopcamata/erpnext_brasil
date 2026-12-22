# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""XML de terceiro não lê arquivo do servidor nem declara entidade (RT-05)."""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from erpnext_brasil.fiscal.documento.leitura_nfe import NfeIlegivel, ler_nfe
from erpnext_brasil.fiscal.documento.xml_seguro import ler_xml

RAIZ = Path(__file__).resolve().parents[1]


class TestXmlSeguro(unittest.TestCase):
	def test_xml_comum_e_lido_com_acento_e_entidades_predefinidas(self):
		self.assertEqual(ler_xml("<a>São &amp; João</a>".encode()).text, "São & João")

	def test_entidade_que_le_arquivo_e_recusada_e_o_conteudo_nao_aparece(self):
		with tempfile.TemporaryDirectory() as pasta:
			segredo = Path(pasta) / "segredo.txt"
			segredo.write_text("conteudo-secreto", encoding="utf-8")
			xml = f'<!DOCTYPE a [<!ENTITY x SYSTEM "{segredo.as_uri()}">]><a>&x;</a>'

			with self.assertRaises(etree.XMLSyntaxError) as contexto:
				ler_xml(xml.encode())

		self.assertNotIn("conteudo-secreto", str(contexto.exception))

	def test_entidade_interna_e_dtd_vazia_sao_recusadas(self):
		for xml in ('<!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>', "<!DOCTYPE a><a/>"):
			with self.subTest(xml=xml), self.assertRaises(etree.XMLSyntaxError):
				ler_xml(xml.encode())

	def test_a_nota_de_fornecedor_com_dtd_vira_recusa_do_dominio(self):
		with self.assertRaises(NfeIlegivel):
			ler_nfe('<!DOCTYPE NFe [<!ENTITY x "y">]><NFe>&x;</NFe>')

	def test_ninguem_le_xml_por_fora(self):
		diretos = [
			p.relative_to(RAIZ).as_posix()
			for p in RAIZ.rglob("*.py")
			if "tests" not in p.parts
			and "tests_bench" not in p.parts
			and p.name != "xml_seguro.py"
			and "etree.fromstring(" in p.read_text(encoding="utf-8")
		]

		self.assertEqual(diretos, [])
