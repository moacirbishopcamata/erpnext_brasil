# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Validações dos tipos simples do XSD que os grupos de modal do CT-e e do MDF-e compartilham.

Por que existe
--------------
Os modais aquaviário, aéreo e ferroviário usam os mesmos tipos básicos (`TString`, `TDec_1302`,
`TContainer`…), e repetir a validação em seis módulos produziria seis variações do mesmo erro.
Cada função devolve o valor **já no formato do leiaute** (texto, nunca `float`) e levanta
`ModalInvalido` com o `campo` e uma mensagem em português que nomeia o dado — recusa antes de a
SEFAZ ver o documento, como o resto do projeto.

O que a fonte diz (`docs/cte-modais.md`)
----------------------------------------
- `TString`: `[!-ÿ]{1}[ -ÿ]{0,}[!-ÿ]{1}|[!-ÿ]{1}` — o primeiro e o último caractere não são espaço, e
  **nenhum caractere passa de U+00FF**. Um travessão (`—`) ou aspas tipográficas (`"`) são recusados
  aqui em vez de serem trocados em silêncio; o XSD os recusaria.
- Decimais: `TDec_1302` (até 13 inteiros e exatamente 2 decimais), `TDec_1104` (11 e 4),
  `TDec_0302_0303` (até 3 inteiros, 2 ou 3 decimais). `TDec_0303` **difere** entre o CT-e
  (`0.NNN`) e o MDF-e (`0.NN` abaixo de 1), por isso `decimal` aceita `casas_abaixo_de_um`.
- Nada aqui conhece tabelas externas (tipo de embarcação, portos): só o formato.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

__all__ = [
	"GrupoDeModal",
	"ModalInvalido",
	"data",
	"decimal",
	"opcao",
	"padrao",
	"texto",
]

_TSTRING = re.compile(r"[!-ÿ][ -ÿ]*[!-ÿ]|[!-ÿ]")


class ModalInvalido(ValueError):
	"""Dado de um grupo de modal que o leiaute recusa. `campo` nomeia o dado, não a variável.

	`ausente` distingue "não foi informado" de "foi informado e o leiaute o recusa", que a camada de
	cima traduz em códigos de erro diferentes (dado obrigatório ausente × dado inválido).
	"""

	def __init__(self, mensagem: str, campo: str, ausente: bool = False):
		super().__init__(mensagem)
		self.campo = campo
		self.ausente = ausente


@dataclass(frozen=True)
class GrupoDeModal:
	"""Como um modal com dados próprios entra no documento."""

	nome: str
	"""O nome na mensagem ao usuário."""
	atributo: str
	"""O campo de `DadosCte` ou `DadosMdfe` que traz os dados."""
	tag: str
	montar: Callable[..., dict]
	exigidos: str
	"""O que falta quando os dados não vieram."""

	def conferir_modal(self, dados, documento: str, em_uso: bool) -> None:
		"""Recusa o modal sem os dados dele, e os dados sem o modal."""
		informado = getattr(dados, self.atributo) is not None

		if informado and not em_uso:
			raise ModalInvalido(
				f"há dados do modal {self.nome}, mas o modal do {documento} é {dados.modal!r}; corrija o modal ou "
				f"retire os dados do modal {self.nome}",
				self.atributo,
			)

		if em_uso and not informado:
			raise ModalInvalido(
				f"o modal {self.nome} exige {self.exigidos}; nenhum foi informado",
				self.atributo,
				ausente=True,
			)

	def conteudo(self, dados) -> dict:
		"""`{tag: grupo}`, com a recusa já nomeando o modal e o campo."""
		try:
			return {self.tag: self.montar(getattr(dados, self.atributo))}
		except ModalInvalido as e:
			raise ModalInvalido(f"modal {self.nome}: {e}", f"{self.atributo}.{e.campo}", e.ausente) from e


def texto(valor, campo: str, rotulo: str, minimo: int = 1, maximo: int = 60) -> str:
	"""`TString` com tamanho: sem espaço nas pontas e só caracteres até U+00FF."""
	limpo = str(valor if valor is not None else "").strip()

	if not minimo <= len(limpo) <= maximo:
		raise ModalInvalido(
			f"{rotulo} deve ter de {minimo} a {maximo} caracteres, recebido {limpo!r}",
			campo,
			ausente=not limpo,
		)

	if not _TSTRING.fullmatch(limpo):
		estranhos = sorted({c for c in limpo if ord(c) > 0xFF or ord(c) < 0x20})
		raise ModalInvalido(
			f"{rotulo} tem caractere que o leiaute não aceita ({', '.join(repr(c) for c in estranhos)}); "
			"use só letras, números e pontuação simples",
			campo,
		)

	return limpo


def padrao(valor, campo: str, rotulo: str, regex: str, formato: str, maiusculas: bool = False) -> str:
	"""Texto que precisa casar por inteiro com `regex`; `formato` explica o esperado ao usuário."""
	limpo = str(valor if valor is not None else "").strip()

	if maiusculas:
		limpo = limpo.upper()

	if not re.fullmatch(regex, limpo):
		raise ModalInvalido(f"{rotulo} deve ser {formato}, recebido {limpo!r}", campo, ausente=not limpo)

	return limpo


def data(valor, campo: str, rotulo: str) -> str:
	"""`TData`: `AAAA-MM-DD`, de 2000 a 2099."""
	if not str(valor or "").strip():
		raise ModalInvalido(f"{rotulo} não foi informada", campo, ausente=True)

	try:
		dia = valor if isinstance(valor, date) else date.fromisoformat(str(valor).strip())
	except ValueError as e:
		raise ModalInvalido(f"{rotulo} não é uma data: {valor!r}", campo) from e

	if not 2000 <= dia.year <= 2099:
		raise ModalInvalido(f"{rotulo} deve ser de 2000 a 2099, recebido {dia.year}", campo)

	return dia.strftime("%Y-%m-%d")


def opcao(valor, campo: str, rotulo: str, validos: dict[str, str] | set[str]) -> str:
	"""Um dos códigos permitidos. Com `dict`, a mensagem lista o código e o significado."""
	limpo = str(valor if valor is not None else "").strip()

	if limpo not in validos:
		lista = (
			", ".join(f"{codigo} ({descricao})" for codigo, descricao in validos.items())
			if isinstance(validos, dict)
			else ", ".join(sorted(validos))
		)
		raise ModalInvalido(f"{rotulo} deve ser um de: {lista}; recebido {limpo!r}", campo, ausente=not limpo)

	return limpo


def decimal(
	valor,
	campo: str,
	rotulo: str,
	inteiros: int,
	casas: int,
	casas_abaixo_de_um: int | None = None,
) -> str:
	"""Decimal não negativo no formato do leiaute: sem zeros à esquerda e com `casas` decimais.

	`casas_abaixo_de_um` existe porque o `TDec_0303` do MDF-e exige 2 decimais para valores menores
	que 1 e 3 para os demais (o do CT-e exige 3 nos dois casos).
	"""
	if valor is None or str(valor).strip() == "":
		raise ModalInvalido(f"{rotulo} não foi informado", campo, ausente=True)

	try:
		numero = Decimal(str(valor))
	except (InvalidOperation, ValueError) as e:
		raise ModalInvalido(f"{rotulo} não é um número: {valor!r}", campo) from e

	if not numero.is_finite() or numero < 0:
		raise ModalInvalido(f"{rotulo} deve ser um número não negativo, recebido {valor!r}", campo)

	quantizado = numero.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)

	if casas_abaixo_de_um is not None and quantizado < 1:
		menor = numero.quantize(Decimal(1).scaleb(-casas_abaixo_de_um), rounding=ROUND_HALF_UP)
		# 0,996 arredonda para 1, e de 1 em diante o tipo pede todas as casas: "1.00" seria recusado.
		quantizado = menor if menor < 1 else Decimal(1).quantize(Decimal(1).scaleb(-casas))

	if len(str(int(quantizado))) > inteiros:
		raise ModalInvalido(f"{rotulo} passa de {inteiros} dígitos inteiros: {valor!r}", campo)

	return format(quantizado, "f")
