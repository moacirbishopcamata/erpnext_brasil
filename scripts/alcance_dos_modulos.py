# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Que módulos de regra nenhuma tela, rotina ou relatório alcança.

Regra pronta e testada que ninguém chama parece pronta na suíte e não existe para o usuário. Este script percorre as
importações a partir do que o Frappe executa e compara o que sobra com `PENDENTES`, onde cada módulo sem entrada tem
motivo e destino. `tests/test_alcance_dos_modulos.py` cobra que a lista esteja certa nos dois sentidos.

São pontos de entrada: `hooks.py`, os patches, tudo em `registros_fiscais/` (DocTypes, relatórios, páginas) e os módulos
citados em JavaScript, JSON e HTML. **Método exposto com `@frappe.whitelist()` que nenhuma tela cita não é entrada**: foi
assim que recursos inteiros ficaram meses sem botão.

Uso:
    python scripts/alcance_dos_modulos.py             # mostra a situação
    python scripts/alcance_dos_modulos.py --gravar    # atualiza docs/matriz-dos-modulos.md
"""

import ast
import re
import sys
from pathlib import Path
from typing import NamedTuple

REPOSITORIO = Path(__file__).resolve().parent.parent
APP = "erpnext_brasil"
MATRIZ = REPOSITORIO / "docs" / "matriz-dos-modulos.md"

PACOTES = ("fiscal", "contabil", "folha", "integracao", "setup")
"""Os pacotes vigiados. As ferramentas de operação (Cherry, Soda) têm entrada própria, fora do Frappe."""

_TESTES = {"tests", "tests_bench"}
_CITACAO = re.compile(rf"\b{APP}(?:\.\w+)+")


class Pendencia(NamedTuple):
	motivo: str
	destino: str
	"""Caminho, a partir da raiz, da change ou do documento que trata do módulo."""


def _familia(motivo: str, destino: str, *modulos: str) -> dict[str, Pendencia]:
	return {modulo: Pendencia(motivo, destino) for modulo in modulos}


_OBRIGATORIOS = "docs/relatorios-obrigatorios.md"

PENDENTES = {
	**_familia(
		"recurso pronto sem tela; a change liga",
		"openspec/changes/alcance-e-conformidade-dos-modulos",
		"contabil.pix",
		"fiscal.documento.informacoes_adicionais",
		"fiscal.impostos.aliquota_interestadual",
		"integracao.pix",
	),
	**_familia(
		"cópia superada por outro módulo; a change remove",
		"openspec/changes/alcance-e-conformidade-dos-modulos",
		"fiscal.cte_prestacao",
		"fiscal.documento.traducao_json",
		"folha.esocial_serializacao",
	),
	**_familia(
		"a emissão da NFS-e ainda não existe",
		"openspec/changes/nfse-e-modais-de-transporte",
		"fiscal.codigos.tabelas_nfse",
	),
	**_familia(
		"o arquivo da EFD-ICMS/IPI ainda não gera este bloco",
		_OBRIGATORIOS,
		"contabil.efd_bloco_d",
		"contabil.efd_icms_difal",
		"contabil.efd_icms_st",
	),
	**_familia("não há geração do arquivo", _OBRIGATORIOS, "contabil.efd_contribuicoes", "contabil.destda"),
	**_familia(
		"não há geração da ECD",
		_OBRIGATORIOS,
		"contabil.ecd_i050",
		"contabil.ecd_i150",
		"contabil.ecd_i200",
		"contabil.plano_de_contas",
	),
	**_familia(
		"o PVA da ECF calcula este bloco; descartar ou não é decisão da frente da ECF",
		"docs/ecf-estado.md",
		"contabil.ecf_bloco_j",
		"contabil.ecf_bloco_k",
		"contabil.ecf_bloco_l",
		"contabil.ecf_bloco_m",
		"contabil.ecf_bloco_n",
		"contabil.ecf_bloco_p",
	),
	**_familia(
		"não há envio da EFD-Reinf nem retenção entre empresas",
		_OBRIGATORIOS,
		"contabil.reinf_r2099",
		"contabil.reinf_r4020",
		"fiscal.impostos.retencoes",
	),
	**_familia(
		"falta o manual de um banco para o campo livre e o arquivo",
		"docs/boleto.md",
		"contabil.boleto",
		"contabil.cnab240_retorno",
		"contabil.cnab400_retorno",
		"contabil.conta_bancaria",
		"integracao.conta_bancaria",
	),
	**_familia(
		"não há tela de desligamento nem de FGTS rescisório",
		"docs/rh-estado-esocial.md",
		"folha.esocial_s2299",
		"folha.fgts",
	),
	**_familia(
		"não há relatório de margem nem de custo",
		"docs/precificacao-custos-rastreabilidade.md",
		"contabil.custo_aquisicao",
		"contabil.lucratividade",
		"fiscal.precificacao",
	),
	**_familia("falta o perfil do tomador no cadastro", "docs/cfop-transporte.md", "fiscal.cfop_transporte"),
	**_familia(
		"só o teste de bench o lê: declara os campos do ERPNext que o app usa",
		"erpnext_brasil/tests_bench/test_leituras_do_erpnext.py",
		"setup.leituras_do_erpnext",
	),
}


def modulos(raiz: Path) -> dict[str, Path]:
	"""`{nome pontilhado: arquivo}` do app em `raiz`, sem os testes."""
	achados = {}

	for arquivo in sorted((raiz / APP).rglob("*.py")):
		partes = arquivo.relative_to(raiz).with_suffix("").parts

		if not _TESTES.intersection(partes):
			achados[".".join(partes).removesuffix(".__init__")] = arquivo

	return achados


def _citados(texto: str, conhecidos) -> set[str]:
	"""Os módulos citados por nome pontilhado; `app.modulo.funcao` conta como `app.modulo`."""
	achados = set()

	for citacao in _CITACAO.findall(texto):
		while citacao and citacao not in conhecidos:
			citacao = citacao.rpartition(".")[0]

		achados.add(citacao)

	return achados - {"", APP}


def _usados(arvore: ast.AST, conhecidos) -> set[str]:
	nomes = set()

	for no in ast.walk(arvore):
		if isinstance(no, ast.Import):
			nomes.update(apelido.name for apelido in no.names)
		elif isinstance(no, ast.ImportFrom) and no.module:
			nomes.add(no.module)
			nomes.update(f"{no.module}.{apelido.name}" for apelido in no.names)
		elif isinstance(no, ast.Constant) and isinstance(no.value, str) and _CITACAO.fullmatch(no.value):
			# O Frappe liga por texto: hooks, `enqueue`, `get_attr`. Prosa que cita um módulo não conta.
			nomes.update(_citados(no.value, conhecidos))

	return nomes.intersection(conhecidos)


def _telas(raiz: Path) -> str:
	arquivos = [a for tipo in ("*.js", "*.json", "*.html") for a in sorted((raiz / APP).rglob(tipo))]
	patches = raiz / APP / "patches.txt"

	if patches.exists():
		arquivos.append(patches)

	return "\n".join(arquivo.read_text(encoding="utf-8") for arquivo in arquivos)


def sem_entrada(raiz: Path = REPOSITORIO) -> set[str]:
	"""Os módulos dos pacotes vigiados que nenhum ponto de entrada alcança, sem o prefixo do app."""
	arquivos = modulos(raiz)
	arvores = {nome: ast.parse(arquivo.read_text(encoding="utf-8")) for nome, arquivo in arquivos.items()}
	usa = {nome: _usados(arvore, arquivos) for nome, arvore in arvores.items()}

	entradas = (f"{APP}.hooks", f"{APP}.registros_fiscais.")
	fila = [nome for nome in arquivos if nome.startswith(entradas)]
	fila += _citados(_telas(raiz), arquivos)
	alcancados = set()

	while fila:
		nome = fila.pop()

		if nome not in alcancados:
			alcancados.add(nome)
			fila += usa[nome]

	return {
		nome.removeprefix(f"{APP}.")
		for nome in vigiados(arquivos)
		if nome not in alcancados and arvores[nome].body
	}


def vigiados(arquivos: dict[str, Path]) -> list[str]:
	"""Os módulos dos `PACOTES`; o `__init__` de pacote não é regra."""
	return [
		nome
		for nome, arquivo in arquivos.items()
		if arquivo.name != "__init__.py" and nome.split(".")[1] in PACOTES
	]


def problemas(encontrados: set[str], declarados: dict[str, Pendencia], raiz: Path = REPOSITORIO) -> list[str]:
	"""O que está errado entre a realidade e a lista declarada, uma frase por problema."""
	return [
		*(
			f"{nome}: nenhuma tela, rotina ou relatório chega a este módulo. Ligue-o, ou declare em PENDENTES o motivo "
			"e o destino."
			for nome in sorted(encontrados - set(declarados))
		),
		*(
			f"{nome}: declarado em PENDENTES, mas já é alcançado ou não existe mais. Retire a declaração."
			for nome in sorted(set(declarados) - encontrados)
		),
		*(
			f"{nome}: declaração sem motivo, ou destino que não existe: {pendencia.destino!r}."
			for nome, pendencia in sorted(declarados.items())
			if not pendencia.motivo or not pendencia.destino or not (raiz / pendencia.destino).exists()
		),
	]


def _assunto(arquivo: Path) -> str:
	docstring = ast.get_docstring(ast.parse(arquivo.read_text(encoding="utf-8"))) or ""

	return " ".join(docstring.split("\n\n")[0].split()).replace("|", "\\|")


def matriz(raiz: Path = REPOSITORIO) -> str:
	"""O texto de `docs/matriz-dos-modulos.md`."""
	arquivos = modulos(raiz)
	nomes = [nome.removeprefix(f"{APP}.") for nome in vigiados(arquivos)]
	saida = [
		"# Matriz dos módulos",
		"",
		"Gerada por `python scripts/alcance_dos_modulos.py --gravar`; não edite à mão. A suíte falha se ela envelhecer.",
		"",
		"**Ligado** quer dizer que alguma tela, rotina ou relatório chega ao módulo. Não quer dizer que o recurso foi",
		"homologado, nem que cobre todos os casos: isso está no documento de cada um e em [gaps.md](gaps.md).",
		"",
		"| Pacote | Módulos | Ligados | Sem entrada |",
		"|---|---|---|---|",
	]

	for pacote in PACOTES:
		do_pacote = [nome for nome in nomes if nome.startswith(f"{pacote}.")]
		parados = sum(nome in PENDENTES for nome in do_pacote)
		saida.append(f"| `{pacote}/` | {len(do_pacote)} | {len(do_pacote) - parados} | {parados} |")

	saida += ["", "## Sem entrada", "", "| Módulo | Por que | Onde é tratado |", "|---|---|---|"]
	saida += [
		f"| `{nome}` | {pendencia.motivo} | `{pendencia.destino}` |"
		for nome, pendencia in sorted(PENDENTES.items())
	]

	for pacote in PACOTES:
		saida += ["", f"## `{pacote}/`", "", "| Módulo | Assunto | Situação |", "|---|---|---|"]
		saida += [
			f"| `{nome.removeprefix(f'{pacote}.')}` | {_assunto(arquivos[f'{APP}.{nome}'])} | "
			f"{'**sem entrada**' if nome in PENDENTES else 'ligado'} |"
			for nome in nomes
			if nome.startswith(f"{pacote}.")
		]

	return "\n".join(saida) + "\n"


def main() -> int:
	achados = problemas(sem_entrada(), PENDENTES)

	for problema in achados:
		print(problema)

	if "--gravar" in sys.argv[1:] and not achados:
		MATRIZ.write_text(matriz(), encoding="utf-8", newline="\n")
		print(f"gravado: {MATRIZ.relative_to(REPOSITORIO)}")

	print(f"{len(PENDENTES)} módulos declarados sem entrada; {len(achados)} problemas")

	return 1 if achados else 0


if __name__ == "__main__":
	sys.exit(main())
