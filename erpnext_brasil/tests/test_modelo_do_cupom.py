# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O modelo de impressão "Cupom NFC-e" em disco: o que o Frappe exige e o que o manual do DANFE NFC-e obriga."""

import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOME = "Cupom NFC-e"
PASTA = RAIZ / "registros_fiscais" / "print_format" / "cupom_nfc_e"
MODELO = (PASTA / "cupom_nfc_e.html").read_text(encoding="utf-8")

SEGUROS = {
	# Números, datas e chave montados por `danfe_nfce`, rótulos fixos e o SVG gerado aqui: não carregam texto livre.
	"valor",
	"rotulo",
	"via",
	"impresso.qrcode",
	"item.quantidade",
	"item.valor_unitario",
	"item.valor_total",
	"cupom.troco",
	"cupom.chave",
	"cupom.numero",
	"cupom.serie",
	"cupom.emissao",
	"cupom.autorizacao",
	"cupom.tributos",
	"contingencia(cupom)",
	'_("NÃO É DOCUMENTO FISCAL")',
}


class TestModeloDoCupom(unittest.TestCase):
	def test_o_frappe_encontra_o_modelo(self):
		dados = json.loads((PASTA / "cupom_nfc_e.json").read_text(encoding="utf-8"))

		self.assertEqual((dados["name"], dados["doc_type"]), (NOME, "Sales Invoice"))
		self.assertEqual(dados["standard"], "Yes")
		self.assertEqual(dados["custom_format"], 1, "sem isto o Frappe ignora o HTML e usa o modelo padrão")
		self.assertEqual(re.sub(r"[ -]", "_", NOME).lower(), PASTA.name)
		self.assertTrue((PASTA / "__init__.py").exists() and (PASTA.parent / "__init__.py").exists())

	def test_o_caixa_tem_um_modelo_que_o_perfil_dele_enxerga(self):
		"""O `POS Profile` filtra os modelos por `doc_type = POS Invoice`, qualquer que seja o documento da venda."""
		pasta = PASTA.parent / "cupom_nfc_e_do_caixa"
		dados = json.loads((pasta / "cupom_nfc_e_do_caixa.json").read_text(encoding="utf-8"))
		modelo = (pasta / "cupom_nfc_e_do_caixa.html").read_text(encoding="utf-8")
		(incluido,) = re.findall(r'include "erpnext_brasil/(.+?)"', modelo)

		self.assertEqual((dados["name"], dados["doc_type"]), ("Cupom NFC-e do Caixa", "POS Invoice"))
		self.assertEqual((dados["standard"], dados["custom_format"]), ("Yes", 1))
		self.assertEqual(RAIZ / incluido, PASTA / "cupom_nfc_e.html")
		self.assertTrue((pasta / "__init__.py").exists())

	def test_a_tela_abre_o_modelo_pelo_nome_certo(self):
		tela = (RAIZ / "public" / "js" / "emissao_nfe.js").read_text(encoding="utf-8")

		self.assertIn(f'frappe.utils.print(frm.doctype, frm.docname, "{NOME}")', tela)

	def test_textos_obrigatorios_do_manual(self):
		for texto in (
			"Documento Auxiliar da Nota Fiscal de Consumidor Eletrônica",
			"Consulte pela Chave de Acesso em",
			"Protocolo de autorização:",
			"EMITIDA EM CONTINGÊNCIA",
			"Pendente de autorização",
			"EMITIDA EM AMBIENTE DE HOMOLOGAÇÃO – SEM VALOR FISCAL",
		):
			with self.subTest(texto=texto):
				self.assertIn(texto, MODELO)

	def test_a_contingencia_aparece_em_dois_lugares(self):
		self.assertEqual(MODELO.count("{{ contingencia(cupom) }}"), 2)

	def test_texto_livre_da_nota_sai_escapado(self):
		"""O Frappe não escapa sozinho: um nome de cliente com HTML rodaria no navegador de quem imprime."""
		impressos = re.findall(r"\{\{\s*(.+?)\s*\}\}", MODELO)
		crus = {trecho for trecho in impressos if not re.search(r"\|\s*e$", trecho)}

		self.assertEqual(crus - SEGUROS, set())


if __name__ == "__main__":
	unittest.main()
