# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Apoio dos testes de conformidade dos grupos de modal ao XSD oficial.

Os XSD não entram no repositório (tamanho e origem): quem quer rodar a conformidade baixa o pacote
(`docs/cte-modais.md` lista origem e hash) e aponta `XSD_MODAIS_DIR` para uma pasta com `cte/` e
`mdfe/`. Sem a variável, os testes que dependem dela são **pulados com o motivo declarado** — o
mesmo padrão da lista do IBGE. Isso significa que a CI não prova conformidade ao XSD.
"""

import os
import pathlib

PASTA = os.environ.get("XSD_MODAIS_DIR", "")

MOTIVO = "defina XSD_MODAIS_DIR com as pastas cte/ e mdfe/ dos esquemas (ver docs/cte-modais.md)"


def disponivel() -> bool:
	return bool(PASTA) and pathlib.Path(PASTA).is_dir()


def validar(xml: str, documento: str, arquivo: str) -> list[str]:
	"""Valida `xml` contra o XSD `arquivo` de `documento` (`cte` ou `mdfe`); devolve os erros."""
	from lxml import etree

	esquema = etree.XMLSchema(etree.parse(str(pathlib.Path(PASTA) / documento / arquivo)))
	alvo = etree.fromstring(xml.encode("utf-8"))

	if esquema.validate(alvo):
		return []

	return [f"linha {e.line}: {e.message}" for e in esquema.error_log]
