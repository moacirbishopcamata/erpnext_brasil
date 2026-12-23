# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Pós-condição e invariante conferidas em execução (Design by Contract).

Violação aqui é defeito **nosso**, nunca dado errado de quem chama: entrada inválida levanta a exceção do domínio
(`CteInvalido`, `NumeracaoInvalida`...), que a tela mostra como algo a corrigir.

Não é `assert`: o Python o remove com `-O`, e a conferência sumiria sem aviso.
"""

__all__ = ["ContratoViolado", "garantir"]


class ContratoViolado(AssertionError):
	"""O código não entregou o que promete. Não capture para seguir em frente: o resultado está errado."""


def garantir(condicao: bool, mensagem: str) -> None:
	"""Levanta `ContratoViolado` se a condição prometida não vale."""
	if not condicao:
		raise ContratoViolado(mensagem)
