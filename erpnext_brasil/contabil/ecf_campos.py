# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ECF: os tipos de campo do leiaute, como recusas que nomeiam o dado.

Fonte: Manual de Orientação do Leiaute 12 da ECF, seções 2.2 e 2.3 (p. 31-33), lido do portal
oficial (`docs/ecf-fontes.md`). Os registros do Bloco 0 e do Bloco 9 compartilham as mesmas poucas
regras de campo, e repeti-las em cada registro produziria uma variação de cada erro.

O que o manual diz
------------------
- Alfanumérico (`C`): "todos os caracteres das posições da Tabela ASCII, excetuados o `|` e os não
  imprimíveis (caracteres 00 a 31)"; até 255 caracteres, salvo indicação. O arquivo é gravado em
  **ISO‑8859‑1**, então um caractere acima de U+00FF não tem representação: recusa-se em vez de trocar.
- Numérico (`N`): algarismos e vírgula; sem separador de milhar, sinal ou `%`.
- Data: `ddmmaaaa`.

`ausente` distingue "não foi informado" de "foi informado e o leiaute o recusa": a camada de cima
mostra mensagens diferentes ("falta responder X" × "X tem valor inválido").
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

__all__ = [
	"EcfInvalida",
	"alfanumerico",
	"data",
	"digitos",
	"inteiro",
	"opcao",
	"percentual",
	"sim_nao",
]

SIM_NAO = {"S": "sim", "N": "não"}


class EcfInvalida(ValueError):
	"""Dado da ECF que o leiaute recusa. `campo` nomeia o dado, não a variável."""

	def __init__(self, mensagem: str, campo: str, ausente: bool = False):
		super().__init__(mensagem)
		self.campo = campo
		self.ausente = ausente


def _texto(valor) -> str:
	return str(valor if valor is not None else "").strip()


def alfanumerico(valor, campo: str, rotulo: str, maximo: int = 255, minimo: int = 1) -> str:
	"""Campo `C`: sem `|`, sem caractere de controle e dentro de ISO‑8859‑1."""
	limpo = _texto(valor)

	if len(limpo) < minimo:
		raise EcfInvalida(f"{rotulo} não foi informado", campo, ausente=True)

	if len(limpo) > maximo:
		raise EcfInvalida(f"{rotulo} passa de {maximo} caracteres ({len(limpo)})", campo)

	if "|" in limpo:
		raise EcfInvalida(f"{rotulo} não pode conter o caractere '|' (é o delimitador do arquivo)", campo)

	estranhos = sorted({c for c in limpo if ord(c) < 0x20 or ord(c) > 0xFF})

	if estranhos:
		raise EcfInvalida(
			f"{rotulo} tem caractere que o arquivo ISO-8859-1 não representa "
			f"({', '.join(repr(c) for c in estranhos)})",
			campo,
		)

	return limpo


def digitos(valor, campo: str, rotulo: str, tamanho: int | tuple[int, int], obrigatorio: bool = True) -> str:
	"""Campo `N` guardado como texto de algarismos (CNAE, CEP, código de município…).

	`tamanho` é o comprimento exato, ou `(mínimo, máximo)`.
	"""
	limpo = _texto(valor)
	minimo, maximo = (tamanho, tamanho) if isinstance(tamanho, int) else tamanho

	if not limpo:
		if obrigatorio:
			raise EcfInvalida(f"{rotulo} não foi informado", campo, ausente=True)

		return ""

	if not limpo.isdigit() or not minimo <= len(limpo) <= maximo:
		esperado = f"{minimo}" if minimo == maximo else f"{minimo} a {maximo}"
		raise EcfInvalida(f"{rotulo} deve ter {esperado} algarismos, recebido {limpo!r}", campo)

	return limpo


def inteiro(valor, campo: str, rotulo: str, maximo_digitos: int, obrigatorio: bool = True) -> str:
	"""Campo `N` inteiro sem zeros à esquerda obrigatórios (contagens)."""
	limpo = _texto(valor)

	if not limpo:
		if obrigatorio:
			raise EcfInvalida(f"{rotulo} não foi informado", campo, ausente=True)

		return ""

	if not limpo.isdigit() or len(limpo) > maximo_digitos:
		raise EcfInvalida(
			f"{rotulo} deve ser um inteiro de até {maximo_digitos} algarismos, recebido {limpo!r}", campo
		)

	return str(int(limpo))


def opcao(
	valor, campo: str, rotulo: str, validos: dict[str, str] | set[str], obrigatorio: bool = True
) -> str:
	"""Um dos códigos do leiaute. Com `dict`, a mensagem lista o código e o significado."""
	limpo = _texto(valor)

	if not limpo:
		if obrigatorio:
			raise EcfInvalida(f"{rotulo} não foi informado", campo, ausente=True)

		return ""

	if limpo not in validos:
		lista = (
			", ".join(f"{codigo} ({descricao})" for codigo, descricao in validos.items())
			if isinstance(validos, dict)
			else ", ".join(sorted(validos))
		)
		raise EcfInvalida(f"{rotulo} deve ser um de: {lista}; recebido {limpo!r}", campo)

	return limpo


def sim_nao(valor, campo: str, rotulo: str, obrigatorio: bool = True) -> str:
	"""Indicador `S`/`N`."""
	return opcao(valor, campo, rotulo, SIM_NAO, obrigatorio)


def data(valor, campo: str, rotulo: str, obrigatorio: bool = True) -> date | None:
	"""Campo de data: precisa chegar como `date` (a serialização escreve `ddmmaaaa`)."""
	if valor is None or valor == "":
		if obrigatorio:
			raise EcfInvalida(f"{rotulo} não foi informada", campo, ausente=True)

		return None

	if not isinstance(valor, date):
		raise EcfInvalida(f"{rotulo} deve ser uma data, recebido {valor!r}", campo)

	return valor


def percentual(valor, campo: str, rotulo: str, casas: int = 4) -> Decimal | None:
	"""Percentual de 0 a 100 com até `casas` decimais; vazio vira `None`."""
	if valor is None or str(valor).strip() == "":
		return None

	try:
		numero = Decimal(str(valor).replace(",", "."))
	except (InvalidOperation, ValueError) as e:
		raise EcfInvalida(f"{rotulo} não é um número: {valor!r}", campo) from e

	if not numero.is_finite() or not Decimal(0) <= numero <= Decimal(100):
		raise EcfInvalida(f"{rotulo} deve estar entre 0 e 100, recebido {valor!r}", campo)

	if not re.fullmatch(rf"\d+(\.\d{{1,{casas}}})?", format(numero.normalize(), "f")):
		raise EcfInvalida(f"{rotulo} aceita até {casas} casas decimais, recebido {valor!r}", campo)

	return numero
