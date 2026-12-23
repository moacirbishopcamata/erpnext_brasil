# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Mascara segredos conhecidos em qualquer texto antes de ele ir à tela ou ao log.

É defesa em profundidade: o objetivo continua sendo o segredo nem chegar ao texto. Só mascara o que foi registrado;
um segredo que a ferramenta não conhece passa. Vive só na memória e nunca se mostra no `repr`.
"""

import json
from urllib.parse import quote

__all__ = ["MASCARA", "Redator"]

MASCARA = "••••"


class Redator:
	"""Mascara segredos conhecidos em qualquer texto que vá para a tela ou para o log."""

	def __init__(self) -> None:
		self._formas: set[str] = set()

	def __repr__(self) -> str:
		return f"Redator({len(self._formas)} formas)"

	def registrar(self, segredo: str) -> None:
		"""Passa a mascarar o valor, também como ele aparece numa URL e dentro de um JSON."""
		if segredo:
			self._formas |= {
				segredo,
				quote(segredo, safe=""),
				json.dumps(segredo)[1:-1],
				json.dumps(segredo, ensure_ascii=False)[1:-1],
			}

	def mascarar(self, texto: str) -> str:
		# Da maior para a menor: um segredo contido em outro deixaria o resto do maior à vista.
		for forma in sorted(self._formas, key=len, reverse=True):
			texto = texto.replace(forma, MASCARA)

		return texto
