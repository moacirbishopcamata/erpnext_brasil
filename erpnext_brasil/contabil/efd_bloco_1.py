# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Bloco 1 da EFD-ICMS/IPI: as treze perguntas de sim ou não do registro `1010`.

Todo contribuinte apresenta o `1010`. Cada "S" obriga a apresentar também o registro da pergunta, e este projeto não gera
nenhum deles: `registros_a_completar` diz quais faltam, para a tela avisar.

Pergunta sem resposta recusa o arquivo. Tratá-la como "N" declararia ao Fisco uma negativa que ninguém deu.

As três da GIAF só admitem "S" em Pernambuco. Fora de lá saem "N" sem perguntar.

Fontes, lidas em 2026-12-27:

- campos e ordem: Nota Técnica EFD ICMS IPI 2026.001 v1.0 (leiaute 021, vigente a partir de 1º/01/2027), registros `1001`,
  `1010` e `1990`. Leitura direta do documento oficial;
- a regra de Pernambuco: Guia Prático, registro `1010`, na transcrição de vriconsulting.com.br.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido

__all__ = [
	"NAO",
	"PERGUNTAS",
	"SIM",
	"Pergunta",
	"montar_bloco_1",
	"perguntas_da_uf",
	"registros_a_completar",
]

SIM, NAO = "Sim", "Não"
UF_DA_GIAF = "PE"

_CODIGOS = {SIM: "S", NAO: "N"}


@dataclass(frozen=True)
class Pergunta:
	"""Um campo do `1010`, o registro que o "S" obriga e a coluna que guarda a resposta."""

	campo: str
	registro: str
	coluna: str
	rotulo: str
	descricao: str
	so_na_uf: str = ""


PERGUNTAS = (
	Pergunta(
		"IND_EXP",
		"1100",
		"exportacao",
		"Exportação averbada",
		"Houve averbação de exportação no período?",
	),
	Pergunta(
		"IND_CCRF",
		"1200",
		"creditos_icms",
		"Créditos de ICMS controlados",
		"Há créditos de ICMS que a SEFAZ manda controlar?",
	),
	Pergunta(
		"IND_COMB",
		"1300",
		"combustiveis",
		"Varejo de combustíveis",
		"É comércio varejista de combustíveis, com movimento ou estoque no período?",
	),
	Pergunta(
		"IND_USINA",
		"1390",
		"usina",
		"Usina de açúcar ou álcool",
		"Produz açúcar ou álcool carburante, com movimento ou estoque no período?",
	),
	Pergunta(
		"IND_VA",
		"1400",
		"valor_agregado",
		"Valor agregado",
		"O estado exige o registro 1400 e há informação a prestar?",
	),
	Pergunta(
		"IND_EE",
		"1500",
		"energia",
		"Energia para outro estado",
		"É distribuidora de energia e forneceu a consumidor de outro estado?",
	),
	Pergunta(
		"IND_CART",
		"1601",
		"pagamento_eletronico",
		"Venda com pagamento eletrônico",
		"Vendeu com cartão, Pix ou outro meio eletrônico? Se o estado dispensa o registro 1601, responda Não.",
	),
	Pergunta(
		"IND_FORM",
		"1700",
		"documento_em_papel",
		"Documento fiscal em papel",
		"Emitiu documento fiscal em papel em estado que controla os formulários?",
	),
	Pergunta(
		"IND_AER",
		"1800",
		"transporte_aereo",
		"Transporte aéreo",
		"Prestou transporte aéreo de cargas e de passageiros?",
	),
	Pergunta(
		"IND_GIAF1",
		"1960",
		"giaf1",
		"GIAF 1",
		"Só Pernambuco: incentivo fiscal da indústria.",
		UF_DA_GIAF,
	),
	Pergunta(
		"IND_GIAF3",
		"1970",
		"giaf3",
		"GIAF 3",
		"Só Pernambuco: incentivo fiscal da importação.",
		UF_DA_GIAF,
	),
	Pergunta(
		"IND_GIAF4",
		"1980",
		"giaf4",
		"GIAF 4",
		"Só Pernambuco: incentivo fiscal da central de distribuição.",
		UF_DA_GIAF,
	),
	Pergunta(
		"IND_REST_RESSARC_COMPL_ICMS",
		"1250",
		"ressarcimento",
		"Restituição ou complemento de ICMS",
		"Há saldos de restituição, ressarcimento ou complementação do ICMS?",
	),
)
"""Na ordem do leiaute, que é a do registro."""


def perguntas_da_uf(uf: str) -> tuple[Pergunta, ...]:
	"""As que a empresa do estado precisa responder."""
	return tuple(p for p in PERGUNTAS if p.so_na_uf in ("", uf))


def montar_bloco_1(respostas: Mapping[str, str | None], uf: str) -> list[dict]:
	"""`1001`, `1010` e `1990`. `respostas` é `{coluna: "Sim" ou "Não"}`."""
	cabem = perguntas_da_uf(uf)
	faltam = [p.rotulo for p in cabem if respostas.get(p.coluna) not in _CODIGOS]
	indevidas = [p.rotulo for p in PERGUNTAS if p not in cabem and respostas.get(p.coluna) == SIM]

	if faltam:
		raise EfdInvalido(f"responda Sim ou Não nas perguntas do Bloco 1 da EFD: {', '.join(faltam)}")

	if indevidas:
		raise EfdInvalido(f"só o contribuinte de {UF_DA_GIAF} responde Sim em: {', '.join(indevidas)}")

	registro = {p.campo: _CODIGOS[respostas[p.coluna]] if p in cabem else "N" for p in PERGUNTAS}

	return [{"REG": "1001", "IND_MOV": "0"}, {"REG": "1010", **registro}, {"REG": "1990", "QTD_LIN_1": "3"}]


def registros_a_completar(bloco_1: list[dict]) -> list[str]:
	"""Os registros que as respostas "S" obrigam e o bloco não traz."""
	presentes = {linha["REG"] for linha in bloco_1}
	(respostas,) = (linha for linha in bloco_1 if linha["REG"] == "1010")

	return [p.registro for p in PERGUNTAS if respostas[p.campo] == "S" and p.registro not in presentes]
