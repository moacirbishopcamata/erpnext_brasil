# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""As versões do leiaute da NFS-e nacional em produção, e qual delas é o alvo.

Por que é um parâmetro
----------------------
Desde 08/12/2026 o emissor nacional tem **dois endpoints de produção em paralelo**, e cada um só aceita o seu
leiaute: `1.01` (NT 004 e NT 007) e `1.02` (NT 009). Os dois divergem até na composição da chave da NFS-e, então
nenhuma função deste app assume um deles em silêncio: quem monta ou lê diz qual é.

Fonte (primária, lida em 2026-12-23; detalhes e hashes em `docs/nfse-fontes.md`)
-------------------------------------------------------------------------------
- Portal da NFS-e, *Documentação Atual (Produção)*, modificada em 18/12/2026: a tabela dos dois ambientes.
- Notícia de 08/12/2026, *Releases 1, 2 e 3 em produção*: o endpoint novo só aceita `1.02`; o antigo continua
  durante a transição, e a data em que será desligado **não foi divulgada**.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass
from enum import Enum

__all__ = ["ESQUEMAS", "LEIAUTE_ALVO", "EsquemasNfse", "LeiauteDesconhecido", "LeiauteNfse", "ler_leiaute"]


class LeiauteNfse(Enum):
	"""O valor é o do atributo `versao` do XML (`TVerNFSe`)."""

	V1_01 = "1.01"
	V1_02 = "1.02"


class LeiauteDesconhecido(ValueError):
	"""Versão que nenhum endpoint de produção aceita."""


@dataclass(frozen=True)
class EsquemasNfse:
	"""O pacote de XSD de uma versão, como o portal o publica."""

	arquivo: str
	sha256: str
	notas_tecnicas: str


ESQUEMAS = {
	LeiauteNfse.V1_01: EsquemasNfse(
		arquivo="esquemas-xsd-v1.01-20260209.zip",
		sha256="e7935cbd9470527c6cc32984c1b2263e614183bf0139ce2733eaaed2de9a8072",
		notas_tecnicas="NT 004 e NT 007",
	),
	LeiauteNfse.V1_02: EsquemasNfse(
		arquivo="esquemas-xsd-v1.02-20261208.zip",
		sha256="1674752917cda3f7d7ba318c4550e2dd9a1c5af93009680f24f42616db4529e3",
		notas_tecnicas="NT 009",
	),
}

LEIAUTE_ALVO = LeiauteNfse.V1_02
"""O leiaute em que este app vai emitir. **Escolha do projeto**, não regra: o portal aceita os dois, mas o `1.01` já
tem o desligamento anunciado (sem data) e não admite CNPJ alfanumérico."""


def ler_leiaute(versao: str) -> LeiauteNfse:
	"""O leiaute de uma versão escrita como no XML; recusa a que não está em produção."""
	try:
		return LeiauteNfse(versao)
	except ValueError:
		aceitas = ", ".join(leiaute.value for leiaute in LeiauteNfse)

		raise LeiauteDesconhecido(f"leiaute da NFS-e deve ser um de {aceitas}, recebido {versao!r}") from None
