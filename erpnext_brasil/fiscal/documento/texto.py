# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Texto livre no formato que o tipo `TString` da NF-e aceita.

O tipo só admite os caracteres de `!` a `ÿ` (Latin-1), sem espaço nas pontas nem quebra de linha (`tiposBasico_v4.00.xsd`,
PL_010i, lido em 2026-12-24). O cadastro do ERPNext traz HTML do editor, travessão, aspas curvas e emoji.

Serve para texto descritivo, que se pode encurtar. Código e documento não passam por aqui: cortar trocaria o dado.
"""

import re
from html import unescape

__all__ = ["texto_do_leiaute"]

# Só marcação de verdade: "<10mm" é medida, não tag.
_TAG_HTML = re.compile(r"</?[A-Za-z][^<>]*>")
_FORA_DO_LATIN_1 = re.compile(r"[^\x20-\x7e\xa1-\xff]")
_TIPOGRAFICOS = str.maketrans(
	{"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"', "…": "...", "•": "-"}
)


def texto_do_leiaute(valor, maximo: int) -> str:
	"""`valor` em uma linha, só com caracteres aceitos e no máximo `maximo` posições. Vazio continua vazio."""
	texto = unescape(_TAG_HTML.sub(" ", str(valor or ""))).translate(_TIPOGRAFICOS)
	limpo = _FORA_DO_LATIN_1.sub("", " ".join(texto.split()))

	return " ".join(limpo.split())[:maximo].strip()
