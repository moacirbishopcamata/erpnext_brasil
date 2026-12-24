# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""As tabelas oficiais da NFS-e nacional: município, país, serviço, NBS e indicador de operação.

O emissor rejeita código fora destas tabelas (Anexo I v1.02: `E0302`, `E0304`, `E0310`, `E0316`, `E0901`). Aqui a
recusa vem antes da transmissão, e **nunca há sugestão de código parecido**: escolher o serviço é do contribuinte.

De onde vêm
-----------
Dos anexos em XLSX do portal `gov.br/nfse`, convertidos em CSV por `scripts/gerar_tabelas_nfse.py`. Cada tabela
guarda o arquivo de origem, a versão e os dois hashes: o do XLSX publicado e o do CSV embarcado. Ver
`docs/nfse-fontes.md`.

O que o XLSX tem de errado, e a conversão corrige
-------------------------------------------------
- O código de serviço está gravado como número e perdeu o zero à esquerda (`40302` é `040302`).
- A NBS vem com pontos, e 97 códigos com espaço no fim; o XSD (`TSCodNBS`) pede 9 dígitos.
- A NBS lista também os níveis de agrupamento, que não têm 9 dígitos, e um `9.9999.99.99` sem descrição. Nenhum dos
  dois entra. Deixar o segundo de fora é escolha nossa: o portal não diz para que ele serve.

O indicador de operação tem duas edições
----------------------------------------
O Anexo I v1.02 traz as duas lado a lado, "01/01/2026 até DD/MM/AAAA" e "a partir de DD/MM/AAAA", **com a data em
branco**. O mesmo código muda de sentido entre elas (`030102`: endereço do adquirente no Anexo C, local da prestação
no Anexo VII). Por isso são duas tabelas, quem chama diz qual, e este módulo não decide qual vale.

Funções puras: nenhuma dependência do Frappe.
"""

import csv
from dataclasses import dataclass
from enum import Enum
from functools import cache
from pathlib import Path

__all__ = [
	"AGUAS_MARITIMAS",
	"PASTA_DOS_DADOS",
	"CodigoForaDaTabela",
	"LinhaNfse",
	"OrigemNfse",
	"TabelaNfse",
	"consultar",
	"consultar_local_da_prestacao",
	"linhas",
]

PASTA_DOS_DADOS = Path(__file__).parent / "dados"

AGUAS_MARITIMAS = "0000000"
"""Vale só como local da prestação (`cLocPrestacao`, regra `E0302`), nunca como município de um endereço."""


@dataclass(frozen=True)
class OrigemNfse:
	"""De que arquivo oficial saiu a tabela, e como conferir que ninguém a editou."""

	nome: str
	arquivo_oficial: str
	sha256_oficial: str
	arquivo: str
	sha256: str


_ANEXO_A = (
	"anexo_a-municipio_ibge-paises_iso2-v1-00-snnfse-20251210.xlsx",
	"238b715ab2dcc2c9e0857c44d69048e0af806b45ec8499568342de4a37f4419d",
)
_ANEXO_B = (
	"anexo_b-nbs2-lista_servico_nacional-snnfse-v1-01-20260122.xlsx",
	"e74b0be8ad204e458932efb1716225a3fb5703a84e5475ce5c4c6789d1c61b1a",
)
_ANEXO_C = (
	"anexo-c-indop-ibscbs-snnfse-v1-01.xlsx",
	"f59f066c5c3584ac26cc07d9b23f9fb6713e4bc9212b5e37fededf9244f29d15",
)
_ANEXO_VII = (
	"anexovii-indop_ibscbs_v1-03-00-nt009.xlsx",
	"95f30a44ee94adeea57fb92f3a0337b1e62fdc106f393e73894087889be9e5aa",
)


class TabelaNfse(Enum):
	MUNICIPIOS = OrigemNfse(
		"municípios (Anexo A v1.00)",
		*_ANEXO_A,
		"nfse_municipios.csv",
		"71bc2c15467d661fd606a9bfa11b6e461c0e808ad31180289f53ce4f0b44d3e9",
	)
	PAISES = OrigemNfse(
		"países ISO 2 (Anexo A v1.00)",
		*_ANEXO_A,
		"nfse_paises.csv",
		"283143830d6c832baf791bd4ff60fcaf18c119a9dbe2b9cbc9f7a24cc6f129d6",
	)
	SERVICOS = OrigemNfse(
		"lista nacional de serviços (Anexo B v1.01)",
		*_ANEXO_B,
		"nfse_servicos.csv",
		"4bd4eeadbed115f416cb21715353611f2c051dbe1d8a37284c1a660cadf71578",
	)
	NBS = OrigemNfse(
		"NBS 2.0 (Anexo B v1.01)",
		*_ANEXO_B,
		"nfse_nbs.csv",
		"5ae147f27d67b50670b1b814c890f52b19513cf626b2602e6f8cb0295551d024",
	)
	INDOP_ANEXO_C = OrigemNfse(
		"indicador de operação (Anexo C v1.01)",
		*_ANEXO_C,
		"nfse_indop_anexo_c.csv",
		"bdd5c7ca7bbd7d4042f97ede28fe40f9baa1f1eb2759a195b4e0ad1aa1be203e",
	)
	INDOP_ANEXO_VII = OrigemNfse(
		"indicador de operação (Anexo VII v1.03.00)",
		*_ANEXO_VII,
		"nfse_indop_anexo_vii.csv",
		"db7f6f2c0d94dcb66d58570442b85f63899b025a018328ed7d0e345190754637",
	)


@dataclass(frozen=True)
class LinhaNfse:
	codigo: str
	titulo: str
	local: str = ""
	"""Só no indicador de operação: o local do fornecimento que o código declara."""
	serve_para_nfse: bool = True
	"""Falso só no Anexo VII, que lista também códigos de NF-e e de NFS-e Via."""


class CodigoForaDaTabela(ValueError):
	"""O código não está na tabela oficial, ou está mas não serve para NFS-e."""


@cache
def _indice(tabela: TabelaNfse) -> dict[str, LinhaNfse]:
	caminho = PASTA_DOS_DADOS / tabela.value.arquivo

	with caminho.open(encoding="utf-8", newline="") as arquivo:
		return {
			linha["CODIGO"]: LinhaNfse(
				linha["CODIGO"], linha["TITULO"], linha.get("LOCAL", ""), linha.get("NFSE", "S") == "S"
			)
			for linha in csv.DictReader(arquivo, delimiter=";")
		}


def linhas(tabela: TabelaNfse) -> tuple[LinhaNfse, ...]:
	"""Todas as linhas, na ordem do anexo."""
	return tuple(_indice(tabela).values())


def consultar(tabela: TabelaNfse, codigo: str) -> LinhaNfse:
	"""A linha do código, escrito como vai no XML (sem pontos e com os zeros à esquerda).

	Não completa nem limpa o código: `40302` pode ser `040302` ou um erro de digitação, e quem sabe é o usuário.
	"""
	linha = _indice(tabela).get(codigo) if isinstance(codigo, str) else None

	if linha is None:
		raise CodigoForaDaTabela(f"O código {codigo!r} não existe na tabela de {tabela.value.nome} da NFS-e.")

	if not linha.serve_para_nfse:
		raise CodigoForaDaTabela(
			f"O código {codigo} está na tabela de {tabela.value.nome}, mas ela não o indica para NFS-e."
		)

	return linha


def consultar_local_da_prestacao(codigo: str) -> LinhaNfse:
	"""Como `consultar` em `MUNICIPIOS`, aceitando também as águas marítimas."""
	if codigo == AGUAS_MARITIMAS:
		return LinhaNfse(AGUAS_MARITIMAS, "Águas marítimas")

	return consultar(TabelaNfse.MUNICIPIOS, codigo)
