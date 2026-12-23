# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Texto de fora não entra como HTML nas telas.

O servidor do Frappe filtra as mensagens que envia, mas o `frappe.msgprint` chamado no navegador insere o texto como
está. O nome do emitente vem do XML do fornecedor: com HTML dentro, rodaria script na sessão de quem importa.
"""

import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LISTA_CRUA = re.compile(r"\$\{\s*(?:resultado|resposta|message)[\w.]*\.join\(")


class TestHtmlDasTelas(unittest.TestCase):
	def test_o_emitente_da_nota_importada_e_escapado(self):
		tela = (RAIZ / "public" / "js" / "entrada_nfe.js").read_text(encoding="utf-8")
		usos = re.findall(r"[^\s]*resultado\.emitente", tela)

		self.assertEqual(usos, ["frappe.utils.escape_html(resultado.emitente"])

	def test_lista_devolvida_pelo_servidor_nao_vira_html_sem_escapar(self):
		self.assertRegex('`<li>${resultado.divergencias.join("</li>")}`', LISTA_CRUA)

		for arquivo in sorted(RAIZ.rglob("*.js")):
			with self.subTest(arquivo=arquivo.name):
				self.assertNotRegex(arquivo.read_text(encoding="utf-8"), LISTA_CRUA)


if __name__ == "__main__":
	unittest.main()
