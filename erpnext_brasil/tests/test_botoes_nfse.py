# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A tela da NFS-e (`emissao_nfse.js`), executada no Node com um formulário de mentira.

Cobre o que o usuário vê e o que é chamado no servidor. Não cobre o navegador nem o Frappe de verdade.

Teste-âncora: `test_uma_acao_por_vez`.
"""

import json
import re
import shutil
import unittest

from erpnext_brasil.fiscal.documento import evento_nfse
from erpnext_brasil.fiscal.documento.situacao_nfse import SITUACAO_NAO_EMITIDA, AcaoNfse
from erpnext_brasil.tests.ajudantes import TELAS, abrir_tela

ARQUIVOS = ("faixa_fiscal.js", "emissao_nfse.js")
JS = (TELAS / "emissao_nfse.js").read_text(encoding="utf-8")
REGISTRO = TELAS.parents[1] / "registros_fiscais" / "doctype" / "transmissao_nfse" / "transmissao_nfse.json"

AUTORIZADA = {"situacao": "Autorizada", "acao": "cancelar", "registro": "TRS-1"}
PENDENTE = {"situacao": "Pendente", "acao": "retomar", "registro": "TRS-1", "mensagem": "caiu"}
VALORES = {"motivo": "1", "justificativa": "Valor digitado errado"}


@unittest.skipUnless(shutil.which("node"), "requer node, para executar a tela")
class TestTela(unittest.TestCase):
	def abrir(self, situacao=None, doc=None, clicar="", valores=None, arquivos=ARQUIVOS) -> dict:
		return abrir_tela(
			arquivos,
			"Sales Invoice",
			{"docstatus": 1, **(doc or {})},
			{
				"situacao": SITUACAO_NAO_EMITIDA,
				"acao": "",
				"ambiente": "Homologação",
				"registro": "",
				"mensagem": "",
				"impedimento": "",
				"tomador": "Maria",
				"motivos": [{"value": "1", "label": "Erro na emissão"}],
				"cancelamento_pendente": None,
				**(situacao or {}),
			},
			clicar,
			valores or VALORES,
		)

	def test_uma_acao_por_vez(self):
		for situacao, botoes in (
			({"acao": "emitir"}, ["Emitir NFS-e"]),
			({"situacao": "Rejeitada", "acao": "emitir", "registro": "T"}, ["Emitir NFS-e", "Ver a NFS-e"]),
			(PENDENTE, ["Retomar NFS-e", "Ver a NFS-e"]),
			(AUTORIZADA, ["Cancelar NFS-e", "Ver a NFS-e"]),
			({"situacao": "Cancelada", "registro": "T"}, ["Ver a NFS-e"]),
		):
			with self.subTest(situacao=situacao):
				visto = self.abrir(situacao)
				self.assertEqual(visto["botoes"], botoes)

	def test_a_confirmacao_diz_em_nome_de_quem_a_nota_sai(self):
		"""Com convênio, pode não ser o cliente da fatura."""
		visto = self.abrir({"acao": "emitir", "tomador": "Saúde <b>SA"}, clicar="Emitir NFS-e")

		self.assertIn("em nome de <b>Saúde &lt;b>SA</b>", visto["perguntas"][0])

	def test_fatura_que_nao_e_de_servicos_nao_ganha_nada(self):
		visto = self.abrir()

		self.assertEqual((visto["botoes"], visto["faixas"]), ([], []))

	def test_rascunho_e_transporte_nem_perguntam_ao_servidor(self):
		for doc in ({"docstatus": 0}, {"br_natureza_transporte": "Normal"}):
			with self.subTest(doc=doc):
				self.assertEqual(self.abrir({"acao": "emitir"}, doc)["chamadas"], [])

	def test_a_faixa_do_topo_diz_a_situacao_e_o_que_falta(self):
		"""Na faixa, e não nos indicadores, que o Frappe 16 esconde na aba de conexões."""
		recusa = {"situacao": "Rejeitada", "acao": "emitir", "registro": "T", "mensagem": "<b>E0014"}

		for situacao, faixa in (
			({"acao": "emitir"}, []),
			({"impedimento": "cancele antes"}, [["NFS-e: cancele antes", "yellow"]]),
			(recusa, [["NFS-e em Homologação: Rejeitada<br>&lt;b>E0014", "orange"]]),
			(AUTORIZADA, [["NFS-e em Homologação: Autorizada", "green"]]),
		):
			with self.subTest(situacao=situacao):
				self.assertEqual(self.abrir(situacao)["faixas"], faixa)

	def test_a_nota_que_sobrevive_a_fatura_nao_aparece_como_resolvida(self):
		((texto, cor),) = self.abrir(AUTORIZADA, doc={"docstatus": 2})["faixas"]

		self.assertIn("continua valendo", texto)
		self.assertEqual(cor, "orange")

	def test_emitir_pergunta_transmite_e_recarrega(self):
		visto = self.abrir({"acao": "emitir"}, clicar="Emitir NFS-e")

		self.assertIn("Homologação", visto["perguntas"][0])
		self.assertEqual(
			visto["chamadas"][1:],
			[["erpnext_brasil.integracao.emissao_nfse.emitir_nfse", {"name": "F-1"}, True]],
		)
		self.assertEqual(visto["recargas"], 1)

	def test_retomar_diz_que_consulta_antes(self):
		visto = self.abrir(PENDENTE, doc={"docstatus": 2}, clicar="Retomar NFS-e")

		self.assertIn("Consultar agora", visto["perguntas"][0])
		self.assertEqual(visto["chamadas"][1][0], "erpnext_brasil.integracao.emissao_nfse.emitir_nfse")

	def test_cancelar_leva_o_motivo_e_a_justificativa(self):
		visto = self.abrir(AUTORIZADA, clicar="Cancelar NFS-e")

		self.assertEqual(
			visto["chamadas"][1:],
			[["erpnext_brasil.integracao.cancelamento_nfse.cancelar_nfse", {"name": "F-1", **VALORES}, True]],
		)
		self.assertIn("não pode ser desfeita", visto["perguntas"][0])

	def test_justificativa_fora_do_limite_nao_sai_da_tela(self):
		for tamanho, sai in ((14, False), (15, True), (255, True), (256, False)):
			with self.subTest(tamanho=tamanho):
				visto = self.abrir(
					AUTORIZADA,
					clicar="Cancelar NFS-e",
					valores={"motivo": "1", "justificativa": f" {'x' * tamanho} "},
				)
				self.assertEqual(len(visto["chamadas"]) == 2, sai)

	def test_cancelamento_sem_resposta_volta_preenchido(self):
		pendente = {"motivo": "9", "justificativa": "Pedido que ficou sem resposta"}
		visto = self.abrir({**AUTORIZADA, "cancelamento_pendente": pendente}, clicar="Cancelar NFS-e")
		aviso, motivo, justificativa = visto["dialogos"][0]

		self.assertEqual(aviso["hidden"], 0)
		self.assertEqual((motivo["default"], justificativa["default"]), tuple(pendente.values()))
		self.assertIn("cancelamento ficou sem resposta", visto["faixas"][0][0])

	def test_a_tela_da_nfe_se_cala_na_fatura_de_servicos(self):
		nfe = ("faixa_fiscal.js", "emissao_nfe.js")
		nota = {"situacao": "Não emitido", "emitido": False, "vale": False, "em_fila": False}

		self.assertEqual(self.abrir(nota, arquivos=nfe)["botoes"], ["Emitir NF-e"])
		self.assertEqual(self.abrir({**nota, "de_servico": True}, arquivos=nfe)["botoes"], [])

		for existente in (
			{"situacao": "Pendente"},
			{"situacao": "Autorizado", "emitido": True, "vale": True},
		):
			with self.subTest(existente=existente):
				visto = self.abrir({**nota, "de_servico": True, **existente}, arquivos=nfe)
				self.assertTrue(visto["botoes"])


class TestEspelhos(unittest.TestCase):
	"""O que a tela repete do domínio."""

	def test_toda_situacao_tem_cor(self):
		campos = json.loads(REGISTRO.read_text(encoding="utf-8"))["fields"]
		opcoes = next(c["options"] for c in campos if c["fieldname"] == "situacao").split("\n")
		cores = JS[JS.index("COR_DA_SITUACAO_NFSE") : JS.index("BOTAO_DA_ACAO_NFSE")]

		for situacao in [*opcoes, SITUACAO_NAO_EMITIDA]:
			self.assertRegex(cores, rf'"?{situacao}"?: "')

	def test_toda_acao_tem_botao(self):
		botoes = re.findall(r"^\t(\w+): \{ rotulo", JS, re.M)

		self.assertEqual(set(botoes), {acao.value for acao in AcaoNfse} - {""})

	def test_o_limite_da_justificativa(self):
		self.assertIn(f"MINIMA_NFSE = {evento_nfse._MINIMO_DA_JUSTIFICATIVA};", JS)
		self.assertIn(f"MAXIMA_NFSE = {evento_nfse._MAXIMO_DA_JUSTIFICATIVA};", JS)


if __name__ == "__main__":
	unittest.main()
