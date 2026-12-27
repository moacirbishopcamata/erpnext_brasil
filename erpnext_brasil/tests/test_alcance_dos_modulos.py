# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Regra pronta está ligada a uma tela, ou declara por que não está.

A primeira classe prova o verificador num app de brinquedo; a segunda o aplica a este repositório.
"""

import tempfile
import unittest
from pathlib import Path

from scripts.alcance_dos_modulos import (
	MATRIZ,
	PENDENTES,
	REPOSITORIO,
	Pendencia,
	matriz,
	problemas,
	sem_entrada,
)

APP_DE_BRINQUEDO = {
	"hooks.py": 'doc_events = {"Item": {"validate": "erpnext_brasil.integracao.pelo_hook.validar"}}',
	"integracao/__init__.py": "",
	"integracao/pelo_hook.py": "from erpnext_brasil.fiscal.em_cadeia import regra",
	"integracao/pela_tela.py": "import frappe",
	"integracao/exposto_sem_tela.py": "import frappe\n@frappe.whitelist()\ndef gerar(): pass",
	"integracao/pela_tela_longa.py": "import frappe",
	"public/js/tela.js": 'frappe.call({method: "erpnext_brasil.integracao.pela_tela_longa.abrir"})',
	"registros_fiscais/doctype/nota/nota.py": "from erpnext_brasil.fiscal import pelo_doctype",
	"fiscal/__init__.py": "",
	"fiscal/em_cadeia.py": "from erpnext_brasil.fiscal.no_fim import x",
	"fiscal/no_fim.py": "x = 1",
	"fiscal/pelo_doctype.py": "x = 1",
	"fiscal/solto.py": '"""Citado só na prosa de erpnext_brasil.fiscal.citado_na_prosa."""',
	"fiscal/citado_na_prosa.py": "x = 1",
	"fiscal/par_a.py": "import erpnext_brasil.fiscal.par_b",
	"fiscal/par_b.py": "import erpnext_brasil.fiscal.par_a",
	"fiscal/so_no_teste.py": "x = 1",
	"tests/test_x.py": "from erpnext_brasil.fiscal.so_no_teste import x",
}


NO_README = {
	"contabil.ecd_i050": "ECD",
	"contabil.efd_contribuicoes": "EFD-Contribuições",
	"contabil.reinf_r4020": "EFD-Reinf",
	"contabil.destda": "DeSTDA",
	"contabil.boleto": "Boleto",
	"contabil.lucratividade": "margem",
	"fiscal.impostos.retencoes": "Retenções",
	"folha.esocial_s2299": "S-2299",
	"folha.fgts": "FGTS",
}
"""Como o README chama a área de cada família sem entrada."""


class TestVerificador(unittest.TestCase):
	def setUp(self):
		pasta = tempfile.TemporaryDirectory()
		self.addCleanup(pasta.cleanup)
		self.raiz = Path(pasta.name)

		for nome, conteudo in APP_DE_BRINQUEDO.items():
			arquivo = self.raiz / "erpnext_brasil" / nome
			arquivo.parent.mkdir(parents=True, exist_ok=True)
			arquivo.write_text(conteudo, encoding="utf-8")

	def test_so_sobra_o_que_ninguem_alcanca(self):
		self.assertEqual(
			sem_entrada(self.raiz),
			{
				"fiscal.solto",
				"fiscal.citado_na_prosa",
				"fiscal.par_a",
				"fiscal.par_b",
				"fiscal.so_no_teste",
				"integracao.exposto_sem_tela",
				# A tela cita `pela_tela_longa`: o nome mais curto não pode pegar carona.
				"integracao.pela_tela",
			},
		)

	def test_acusa_o_que_nao_foi_declarado_e_a_declaracao_velha(self):
		(self.raiz / "docs").mkdir()
		declarados = {
			"fiscal.solto": Pendencia("motivo", "docs"),
			"fiscal.no_fim": Pendencia("já foi ligado", "docs"),
		}
		achados = problemas({"fiscal.solto", "fiscal.par_a"}, declarados, self.raiz)

		self.assertEqual(len(achados), 2)
		self.assertIn("fiscal.par_a: nenhuma tela", achados[0])
		self.assertIn("fiscal.no_fim: declarado em PENDENTES", achados[1])

	def test_acusa_declaracao_sem_motivo_ou_sem_destino_real(self):
		for pendencia in (Pendencia("", "erpnext_brasil"), Pendencia("m", ""), Pendencia("m", "docs/nao.md")):
			with self.subTest(pendencia):
				achados = problemas({"fiscal.solto"}, {"fiscal.solto": pendencia}, self.raiz)

				self.assertEqual(len(achados), 1)
				self.assertIn("fiscal.solto: declaração", achados[0])


class TestEsteRepositorio(unittest.TestCase):
	def test_todo_modulo_esta_ligado_ou_declarado(self):
		self.assertEqual(problemas(sem_entrada(), PENDENTES), [])

	def test_o_readme_nao_chama_de_pronto_o_que_ninguem_alcanca(self):
		texto = (REPOSITORIO / "README.md").read_text(encoding="utf-8")
		linhas = [linha.strip("| ").split(" | ") for linha in texto.splitlines() if linha.startswith("| ")]

		for modulo in NO_README.keys() & PENDENTES.keys():
			with self.subTest(modulo):
				citam = [situacao for area, situacao, *_ in linhas if NO_README[modulo] in area]

				self.assertTrue(citam, f"o README não diz a situação de {NO_README[modulo]}")
				self.assertEqual([s for s in citam if s.startswith(("pronto", "completo", "maduro"))], [])

	def test_a_matriz_publicada_esta_em_dia(self):
		self.assertEqual(
			MATRIZ.read_text(encoding="utf-8"),
			matriz(),
			f"{MATRIZ.relative_to(REPOSITORIO)} envelheceu: "
			"rode `python scripts/alcance_dos_modulos.py --gravar`",
		)


if __name__ == "__main__":
	unittest.main()
