# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Confina a uma pasta os caminhos que vêm de fora (nome de site, de arquivo, valor de configuração)."""

from pathlib import Path, PurePosixPath, PureWindowsPath

__all__ = ["CaminhoForaDaPasta", "confinar"]


class CaminhoForaDaPasta(ValueError):
	"""O caminho pedido sai da pasta permitida."""


def confinar(base: Path, relativo: str) -> Path:
	"""O caminho resolvido de `relativo` dentro de `base`, ou recusa.

	A escrita é conferida nas duas convenções (`/` e `\\`), porque a janela roda no Windows e o bench no Linux. Depois
	de resolver os links simbólicos, o destino ainda tem de estar dentro da pasta.
	"""
	if not relativo or "\0" in relativo:
		raise CaminhoForaDaPasta("informe um caminho dentro da pasta")

	for convencao in (PurePosixPath(relativo), PureWindowsPath(relativo)):
		if convencao.anchor or ".." in convencao.parts:
			raise CaminhoForaDaPasta(f"{relativo!r} sai da pasta permitida")

	raiz = base.resolve()
	destino = (raiz / relativo).resolve()

	if not destino.is_relative_to(raiz):
		raise CaminhoForaDaPasta(f"{relativo!r} aponta para fora da pasta permitida")

	return destino
