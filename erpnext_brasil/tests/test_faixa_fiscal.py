# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A situação da NF-e, da NFC-e, do CT-e e do MDF-e na faixa do topo do formulário, com as telas executadas no Node.

Nos indicadores do painel ela sumia: no Frappe 16 eles ficam na aba de conexões da `Sales Invoice` e da
`Purchase Invoice`.

Teste-âncora: `test_a_situacao_fica_na_faixa_e_nao_nos_indicadores`.
"""

import re
import shutil
import unittest

from erpnext_brasil.fiscal.documento.situacao_fiscal import SITUACOES_DO_DOCUMENTO
from erpnext_brasil.tests.ajudantes import TELAS, abrir_tela

NFE = ("emissao_nfe.js", "Sales Invoice", {}, "NF-e")
CTE = ("emissao_cte.js", "Sales Invoice", {"br_natureza_transporte": "Normal"}, "CT-e")
MDFE = ("emissao_mdfe.js", "Shipment", {}, "MDF-e")
CORES_DA_FAIXA = {"yellow", "blue", "red", "green", "orange", "white"}
"""`show_message` em `frappe/public/js/frappe/form/layout.js` troca qualquer outra por azul, calado."""

CHAVE_NFCE = "1" * 20 + "65" + "1" * 22


@unittest.skipUnless(shutil.which("node"), "requer node, para executar a tela")
class TestFaixaFiscal(unittest.TestCase):
	def abrir(self, tela, situacao, docstatus=1, **extras) -> dict:
		arquivo, doctype, doc, _sigla = tela
		resposta = {
			"situacao": situacao,
			"emitido": situacao in ("Autorizado", "Denegado", "Cancelado"),
			"vale": situacao == "Autorizado",
			"chave_acesso": "",
			"cartas_de_correcao": 0,
			"motivos": [],
			**extras,
		}

		return abrir_tela(("faixa_fiscal.js", arquivo), doctype, {"docstatus": docstatus, **doc}, resposta)

	def faixa(self, tela, situacao, docstatus=1, **extras) -> tuple:
		faixas = self.abrir(tela, situacao, docstatus, **extras)["faixas"]
		self.assertEqual(len(faixas), 1, faixas)

		return tuple(faixas[0])

	def test_a_situacao_fica_na_faixa_e_nao_nos_indicadores(self):
		for tela in (NFE, CTE, MDFE):
			for situacao in SITUACOES_DO_DOCUMENTO:
				with self.subTest(tela=tela[3], situacao=situacao):
					visto = self.abrir(tela, situacao)
					self.assertEqual(visto["indicadores"], [])

					if situacao == "Não emitido":
						self.assertEqual(visto["faixas"], [])
						continue

					((texto, cor),) = visto["faixas"]
					self.assertIn(f"{tela[3]}: {situacao}", texto)
					self.assertIn(cor, CORES_DA_FAIXA)

	def test_a_nota_que_sobrevive_ao_documento_cancelado(self):
		for tela in (NFE, CTE, MDFE):
			with self.subTest(tela=tela[3]):
				texto, cor = self.faixa(tela, "Autorizado", docstatus=2)
				self.assertIn("continua valendo", texto)
				self.assertEqual(cor, "orange")

				texto, cor = self.faixa(tela, "Cancelado", docstatus=2)
				self.assertNotIn("continua valendo", texto)

	def test_a_recusa_aponta_o_ultimo_registro(self):
		for tela in (NFE, CTE, MDFE):
			with self.subTest(tela=tela[3]):
				texto, _cor = self.faixa(tela, "Rejeitado", motivos=["TRF-1", "TRF-<2"])
				self.assertIn("TRF-&lt;2", texto)
				self.assertNotIn("TRF-1", texto)

	def test_cartas_de_correcao(self):
		for tela in (NFE, CTE):
			with self.subTest(tela=tela[3]):
				texto, cor = self.faixa(tela, "Autorizado", cartas_de_correcao=2)
				self.assertIn("Cartas de correção: 2", texto)
				self.assertEqual(cor, "green")

	def test_manifesto_encerrado_nao_pede_cancelamento(self):
		for docstatus in (1, 2):
			with self.subTest(docstatus=docstatus):
				self.assertEqual(
					self.faixa(MDFE, "Autorizado", docstatus, encerrado=True), ("MDF-e: Encerrado", "blue")
				)

	def test_nota_na_fila_aparece_antes_de_existir(self):
		self.assertEqual(self.faixa(NFE, "Não emitido", em_fila=True), ("Transmissão na fila", "blue"))
		self.assertEqual(self.abrir(NFE, "Não emitido", em_fila=True)["botoes"], [])

	def test_a_nfce_e_chamada_pelo_nome(self):
		self.assertEqual(
			self.faixa(NFE, "Autorizado", chave_acesso=CHAVE_NFCE), ("NFC-e: Autorizado", "green")
		)

	def test_a_tela_quebrada_diz_o_erro_do_javascript(self):
		with self.assertRaisesRegex(AssertionError, "mostrar_situacao_fiscal is not defined"):
			abrir_tela(("emissao_mdfe.js",), "Shipment", {"docstatus": 1}, {"situacao": "Autorizado"})

	def test_contingencia(self):
		pendencia = {
			"name": "P",
			"situacao": "Pendente",
			"primeira_nota": "Resolvida",
			"transmitir_ate": "27-12-2026",
			"exige_tratamento": 0,
		}
		aberta = self.abrir(NFE, "Não emitido", contingencia=pendencia)
		self.assertEqual(aberta["faixas"], [["NFC-e em contingência, transmitir até 27-12-2026", "orange"]])
		self.assertEqual(aberta["botoes"], ["Ver a contingência", "Imprimir cupom"])

		recusada = {**pendencia, "situacao": "Rejeitada", "exige_tratamento": 1}
		self.assertEqual(
			self.faixa(NFE, "Não emitido", contingencia=recusada), ("NFC-e em contingência: Rejeitada", "red")
		)

		autorizada = {**pendencia, "situacao": "Autorizada"}
		self.assertEqual(
			self.faixa(NFE, "Autorizado", contingencia=autorizada, chave_acesso=CHAVE_NFCE),
			("NFC-e: Autorizado", "green"),
		)

		texto, cor = self.faixa(
			NFE,
			"Autorizado",
			contingencia={**autorizada, "primeira_nota": "Cancelar"},
			chave_acesso=CHAVE_NFCE,
		)
		self.assertEqual((texto, cor), ("NFC-e: Autorizado<br>Primeira nota: Cancelar", "orange"))


class TestLigacao(unittest.TestCase):
	def test_quem_usa_a_faixa_a_recebe(self):
		"""A função mora em outro arquivo: sem ele no `hooks.py`, a tela quebraria ao abrir."""
		from erpnext_brasil import hooks

		usam = {
			f"public/js/{a.name}"
			for a in TELAS.glob("*.js")
			if re.search(r"mostrar_(faixa|situacao)_fiscal\(", a.read_text("utf-8"))
		}
		usam.discard("public/js/faixa_fiscal.js")
		self.assertGreaterEqual(len(usam), 4)

		for doctype, arquivos in hooks.doctype_js.items():
			if usam & set([arquivos] if isinstance(arquivos, str) else arquivos):
				with self.subTest(doctype=doctype):
					self.assertIn("public/js/faixa_fiscal.js", arquivos)


if __name__ == "__main__":
	unittest.main()
