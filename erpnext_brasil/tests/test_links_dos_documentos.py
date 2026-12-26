# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os links entre documentos levam a um arquivo e a um título que existem.

Tarefa 9.2 de `nfse-e-modais-de-transporte`. Link quebrado não dá erro em lugar nenhum: quem lê é que descobre. Só os links
locais são conferidos; os da internet dependem de rede.
"""

import pathlib
import re
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
DOCUMENTOS = sorted([*RAIZ.glob("*.md"), *(RAIZ / "docs").rglob("*.md")])

_BLOCO = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)
_CODIGO = re.compile(r"`[^`\n]*`")
_LINK = re.compile(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
_EXTERNO = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def ancoras(texto: str) -> set[str]:
	"""Os identificadores que o GitHub dá aos títulos: minúsculas, sem pontuação, espaço vira hífen."""
	achadas: set[str] = set()

	for titulo in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", _BLOCO.sub("", texto), re.M):
		visivel = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titulo)
		base = re.sub(r"[^\w\- ]", "", visivel.lower()).replace(" ", "-")
		nome, repetida = base, 0

		while nome in achadas:
			repetida += 1
			nome = f"{base}-{repetida}"

		achadas.add(nome)

	return achadas


def quebrados(documento: pathlib.Path) -> list[str]:
	texto = documento.read_text(encoding="utf-8")
	problemas = []

	for destino in _LINK.findall(_CODIGO.sub("", _BLOCO.sub("", texto))):
		if _EXTERNO.match(destino):
			continue

		caminho, _, ancora = destino.partition("#")
		alvo = documento.parent / caminho if caminho else documento

		if not alvo.exists():
			problemas.append(f"{documento.relative_to(RAIZ).as_posix()}: {destino} não existe")
		elif ancora and alvo.suffix == ".md" and ancora not in ancoras(alvo.read_text(encoding="utf-8")):
			problemas.append(f"{documento.relative_to(RAIZ).as_posix()}: {destino} aponta título inexistente")

	return problemas


class TestLinksDosDocumentos(unittest.TestCase):
	def test_todo_link_local_leva_a_algum_lugar(self):
		self.assertEqual([p for documento in DOCUMENTOS for p in quebrados(documento)], [])

	def test_todo_documento_esta_no_indice(self):
		indice = (RAIZ / "docs" / "README.md").read_text(encoding="utf-8")
		citados = {destino.partition("#")[0] for destino in _LINK.findall(indice)}
		existentes = {documento.name for documento in (RAIZ / "docs").glob("*.md")}

		self.assertEqual(sorted(existentes - citados - {"README.md"}), [])

	def test_a_ancora_segue_a_regra_do_github(self):
		texto = "# O documento: `corrigido`!\n## A\n## A\n```\n# comentário\n```\n## ~~🟡 MDF-e~~ — pago\n"

		self.assertEqual(ancoras(texto), {"o-documento-corrigido", "a", "a-1", "-mdf-e--pago"})


if __name__ == "__main__":
	unittest.main()
