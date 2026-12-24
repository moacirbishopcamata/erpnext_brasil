# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Converte os anexos oficiais da NFS-e nacional (XLSX) nos CSV que o app embarca.

Uso, com os quatro XLSX baixados do portal numa pasta fora do repositório:

    python scripts/gerar_tabelas_nfse.py <pasta>

Os arquivos são reconhecidos pelo **hash**, não pelo nome, porque o portal os renomeia. Um anexo de versão nova não é
reconhecido e o script para: atualize antes a origem em `fiscal/codigos/tabelas_nfse.py`, revendo o layout. No fim, o
script imprime o hash de cada CSV, que também fica declarado lá.
"""

import csv
import hashlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from erpnext_brasil.fiscal.codigos.tabelas_nfse import PASTA_DOS_DADOS, TabelaNfse
from erpnext_brasil.fiscal.codigos.xlsx import ler_planilha

_PLANILHA_1 = "xl/worksheets/sheet1.xml"
_PLANILHA_2 = "xl/worksheets/sheet2.xml"


def _limpo(texto: str) -> str:
	return " ".join(texto.split())


def _simples(caminho: Path, planilha: str, codigo: str, titulo: str) -> list[dict]:
	return [
		{"CODIGO": linha[codigo].strip(), "TITULO": _limpo(linha[titulo])}
		for linha in ler_planilha(caminho, planilha)[1:]
	]


def _servicos(caminho: Path) -> list[dict]:
	"""Só os desdobros: as linhas de item e subitem não têm código de tributação."""
	saida = []

	for linha in ler_planilha(caminho, _PLANILHA_1)[1:]:
		if "A" not in linha:
			continue

		codigo = linha["A"].zfill(6)
		partes = "".join(linha[coluna].zfill(2) for coluna in "BCD")

		if codigo != partes:
			raise ValueError(f"serviço {codigo} não bate com item, subitem e desdobro ({partes})")

		saida.append({"CODIGO": codigo, "TITULO": _limpo(linha["E"])})

	return saida


def _nbs(caminho: Path) -> list[dict]:
	"""Só o nível mais detalhado, o único com os 9 dígitos do XSD, e só o que tem descrição."""
	return [
		{"CODIGO": linha["A"].strip().replace(".", ""), "TITULO": _limpo(linha["B"])}
		for linha in ler_planilha(caminho, _PLANILHA_2)[1:]
		if re.fullmatch(r"\d\.\d{4}\.\d{2}\.\d{2}", linha["A"].strip()) and "B" in linha
	]


def _indop_c(caminho: Path) -> list[dict]:
	"""O tipo de operação é célula mesclada: só a primeira linha do bloco o traz."""
	saida, tipo = [], ""

	for linha in ler_planilha(caminho, _PLANILHA_1)[1:]:
		if "G" not in linha:
			continue

		tipo = linha.get("B", tipo)
		saida.append({"CODIGO": linha["G"], "TITULO": _limpo(tipo), "LOCAL": _limpo(linha["H"]), "NFSE": "S"})

	return saida


def _indop_vii(caminho: Path) -> list[dict]:
	return [
		{
			"CODIGO": linha["A"],
			"TITULO": _limpo(linha["B"]),
			"LOCAL": _limpo(linha["D"]),
			"NFSE": linha.get("H", "").strip(),
		}
		for linha in ler_planilha(caminho, _PLANILHA_1)[1:]
	]


_CONVERSORES = {
	TabelaNfse.MUNICIPIOS: lambda caminho: _simples(caminho, _PLANILHA_1, "D", "C"),
	TabelaNfse.PAISES: lambda caminho: _simples(caminho, _PLANILHA_2, "A", "B"),
	TabelaNfse.SERVICOS: _servicos,
	TabelaNfse.NBS: _nbs,
	TabelaNfse.INDOP_ANEXO_C: _indop_c,
	TabelaNfse.INDOP_ANEXO_VII: _indop_vii,
}


def _csv(linhas: list[dict]) -> bytes:
	saida = io.StringIO()
	escritor = csv.DictWriter(saida, fieldnames=list(linhas[0]), delimiter=";", lineterminator="\n")
	escritor.writeheader()
	escritor.writerows(linhas)

	return saida.getvalue().encode("utf-8")


def gerar(pasta: Path) -> dict[str, bytes]:
	"""O conteúdo de cada CSV, sem gravar nada."""
	por_hash = {hashlib.sha256(a.read_bytes()).hexdigest(): a for a in sorted(Path(pasta).glob("*.xlsx"))}
	saida = {}

	for tabela, converter in _CONVERSORES.items():
		origem = tabela.value

		if origem.sha256_oficial not in por_hash:
			raise FileNotFoundError(
				f"{origem.arquivo_oficial} (SHA-256 {origem.sha256_oficial}) não está em {pasta}"
			)

		saida[origem.arquivo] = _csv(converter(por_hash[origem.sha256_oficial]))

	return saida


def main() -> int:
	if len(sys.argv) != 2:
		print(__doc__)
		return 2

	for nome, conteudo in gerar(Path(sys.argv[1])).items():
		(PASTA_DOS_DADOS / nome).write_bytes(conteudo)
		print(hashlib.sha256(conteudo).hexdigest(), nome)

	return 0


if __name__ == "__main__":
	sys.exit(main())
