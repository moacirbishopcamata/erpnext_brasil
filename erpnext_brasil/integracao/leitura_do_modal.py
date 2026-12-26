# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Conversões que a leitura dos modais compartilha. Nenhuma recusa: quem recusa é a montagem, nomeando o dado."""

from decimal import Decimal

__all__ = ["codigo", "decimal", "texto"]


def texto(valor) -> str:
	return str(valor or "").strip()


def codigo(rotulo, tabela: dict[str, str]) -> str:
	"""O código do leiaute. Rótulo desconhecido segue como está, para a recusa mostrá-lo."""
	limpo = texto(rotulo)

	return tabela.get(limpo, limpo)


def decimal(valor) -> Decimal:
	return Decimal(str(valor or 0))
