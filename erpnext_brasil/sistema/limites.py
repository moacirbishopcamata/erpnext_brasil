# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Log com teto: ao encher, o arquivo roda e o mais antigo é descartado."""

import os
from pathlib import Path

__all__ = ["RegistroRotativo"]


class RegistroRotativo:
	"""Guarda no máximo `teto` bytes por arquivo e `arquivos` arquivos (`log`, `log.1`, `log.2`...).

	Um processo por arquivo: a rotação não tem trava. O arquivo nasce legível só pelo dono, onde o sistema permite.
	"""

	def __init__(self, caminho: Path, *, teto: int = 5 * 1024 * 1024, arquivos: int = 3):
		if teto < 1 or arquivos < 1:
			raise ValueError("teto e quantidade de arquivos devem ser maiores que zero")

		self.caminho = caminho
		self.teto = teto
		self.arquivos = arquivos

	def _numerado(self, numero: int) -> Path:
		return self.caminho.with_name(f"{self.caminho.name}.{numero}") if numero else self.caminho

	def _rodar(self) -> None:
		for numero in range(self.arquivos - 1, 0, -1):
			if self._numerado(numero - 1).exists():
				os.replace(self._numerado(numero - 1), self._numerado(numero))

		if self.arquivos == 1:
			self.caminho.unlink(missing_ok=True)

	def escrever(self, linha: str) -> None:
		"""Acrescenta uma linha; quebras internas viram espaço e o que passa do teto é cortado."""
		dados = " ".join(linha.splitlines()).encode("utf-8")[: self.teto - 1]
		dados = dados.decode("utf-8", errors="ignore").encode("utf-8") + b"\n"
		self.caminho.parent.mkdir(parents=True, exist_ok=True)

		if self.caminho.exists() and self.caminho.stat().st_size + len(dados) > self.teto:
			self._rodar()

		opcoes = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0)
		descritor = os.open(self.caminho, opcoes, 0o600)

		with os.fdopen(descritor, "ab") as arquivo:
			arquivo.write(dados)
