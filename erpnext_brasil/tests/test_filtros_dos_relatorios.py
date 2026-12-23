# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Todo relatório do app oferece na tela os filtros que lê e confere a empresa pela função comum.

Os três relatórios nasceram sem `.js`: exigiam a empresa e não davam onde informá-la. Os testes chamavam `execute`
direto, com o filtro pronto, e por isso ninguém viu.
"""

import json
import re
import unittest
from pathlib import Path

RELATORIOS = Path(__file__).resolve().parent.parent / "registros_fiscais" / "report"


def _relatorios():
	return sorted(p for p in RELATORIOS.iterdir() if (p / f"{p.name}.json").exists())


class TestFiltrosDosRelatorios(unittest.TestCase):
	def test_a_tela_tem_exatamente_os_filtros_que_o_relatorio_le(self):
		self.assertGreaterEqual(len(_relatorios()), 3)

		for pasta in _relatorios():
			with self.subTest(relatorio=pasta.name):
				codigo = (pasta / f"{pasta.name}.py").read_text(encoding="utf-8")
				tela = (pasta / f"{pasta.name}.js").read_text(encoding="utf-8")
				nome = json.loads((pasta / f"{pasta.name}.json").read_text(encoding="utf-8"))["name"]
				lidos = set(re.findall(r"""filtros(?:\.get\(|\[)["'](\w+)["']""", codigo)) | {"company"}

				self.assertIn(f'frappe.query_reports["{nome}"]', tela)
				self.assertEqual(set(re.findall(r'fieldname: "(\w+)"', tela)), lidos)

	def test_a_empresa_passa_pela_conferencia_de_permissao(self):
		for pasta in _relatorios():
			with self.subTest(relatorio=pasta.name):
				codigo = (pasta / f"{pasta.name}.py").read_text(encoding="utf-8")
				self.assertIn("empresa_do_relatorio(filtros)", codigo)


if __name__ == "__main__":
	unittest.main()
