# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Texto livre no formato que o tipo `TString` da NF-e aceita.

O tipo só admite os caracteres de `!` a `ÿ` (Latin-1), sem espaço nas pontas nem quebra de linha (`tiposBasico_v4.00.xsd`,
PL_010i, lido em 2026-12-24). O cadastro do ERPNext traz HTML do editor, travessão, aspas curvas e emoji.

Serve para texto descritivo, que se pode encurtar. Código e documento não passam por aqui: cortar trocaria o dado.
"""

import re
from html import unescape

__all__ = [
	"caracteres_recusados",
	"em_uma_linha",
	"endereco_do_transporte",
	"texto_do_leiaute",
	"texto_livre",
]

_ORDEM_NO_TRANSPORTE = ("xLgr", "nro", "xCpl", "xBairro", "cMun", "xMun", "CEP", "UF")

# Só marcação de verdade: "<10mm" é medida, não tag.
_TAG_HTML = re.compile(r"</?[A-Za-z][^<>]*>")
_FORA_DO_LATIN_1 = re.compile(r"[^\x20-\x7e\xa1-\xff]")
_TIPOGRAFICOS = str.maketrans(
	{"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"', "…": "...", "•": "-"}
)


def em_uma_linha(valor) -> str:
	"""`valor` em uma linha, com travessão, aspas curvas e reticências na forma simples. Não apaga nada."""
	return " ".join(str(valor or "").translate(_TIPOGRAFICOS).split())


def caracteres_recusados(texto: str) -> list[str]:
	"""Os caracteres de `texto` que o `TString` não aceita, sem repetir, na ordem em que aparecem."""
	return list(dict.fromkeys(_FORA_DO_LATIN_1.findall(texto)))


def texto_livre(valor) -> str:
	"""`valor` em uma linha, só com caracteres aceitos e **sem corte**.

	Para justificativa e correção, que o usuário digita em várias linhas: quem chama confere o tamanho depois, porque
	encurtar mudaria o que ele declarou.
	"""
	texto = unescape(_TAG_HTML.sub(" ", str(valor or ""))).translate(_TIPOGRAFICOS)

	return " ".join(_FORA_DO_LATIN_1.sub("", " ".join(texto.split())).split())


def texto_do_leiaute(valor, maximo: int) -> str:
	"""`valor` em uma linha, só com caracteres aceitos e no máximo `maximo` posições. Vazio continua vazio."""
	return texto_livre(valor)[:maximo].strip()


def endereco_do_transporte(endereco: dict) -> dict:
	"""O endereço na ordem do CT-e e do MDF-e, em que o CEP vem **antes** da UF.

	Na NF-e é o contrário, e o cadastro é lido uma vez só, na ordem dela. O XSD é uma sequência: a ordem trocada é recusada.
	"""
	return {campo: endereco[campo] for campo in _ORDEM_NO_TRANSPORTE if endereco.get(campo)}
