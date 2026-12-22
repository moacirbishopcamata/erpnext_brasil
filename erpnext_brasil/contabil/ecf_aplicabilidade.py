# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ECF: quem entrega, e quem este projeto sabe gerar.

Fonte e confiança
-----------------
Manual de Orientação do Leiaute 12 da ECF, seção 1.1 (p. 12, **fonte primária**): "São obrigadas ao
preenchimento da ECF todas as pessoas jurídicas, inclusive imunes e isentas, sejam elas tributadas pelo lucro
real, lucro arbitrado ou lucro presumido, **exceto**: (I) as optantes do Simples Nacional; (II) os órgãos
públicos, as autarquias e as fundações públicas; (III) as pessoas jurídicas que não tenham efetuado qualquer
atividade operacional, não operacional, patrimonial ou financeira, inclusive aplicação no mercado financeiro
ou de capitais, durante **todo** o ano-calendário." A seção 1.30 acrescenta que a inatividade é anual:
"não existe inatividade mensal".

Por que as três condições são respostas, não inferências
--------------------------------------------------------
- "Órgão público, autarquia ou fundação pública" é natureza jurídica, mas a tabela de naturezas (`SPEDECF_NATUREZA_
  JURIDICA`) mora dentro do PVA e não foi lida; inferir pelo código poderia dispensar quem deve entregar.
- "Inativa" depende de fatos que o cadastro não prova.
- "Optante do Simples" pode ser lido do regime tributário (`optante_do_simples`), mas quem decide é a resposta.

Qualquer condição não respondida recusa com `ausente=True`: dispensar por omissão seria o erro mais caro.

Imune e isenta **não** dispensam (seção 1.4): continuam obrigadas desde o ano-calendário 2015.

O que este projeto ainda não sabe gerar
---------------------------------------
Sociedades em conta de participação (`TIP_ECF` = `1` ou `2`, registros `0035`) e a Tributação Específica do
Futebol (`FORMA_TRIB` = `10`, Bloco S) são recusadas por `exigir_suportada`, com o que falta, em vez de gerar
um arquivo incompleto.
"""

from dataclasses import dataclass

from erpnext_brasil.contabil.ecf_campos import EcfInvalida

__all__ = [
	"Aplicabilidade",
	"EcfDispensada",
	"exigir_aplicavel",
	"exigir_suportada",
	"optante_do_simples",
	"verificar_aplicabilidade",
]

_REGIMES_DO_SIMPLES = (
	"Simples Nacional",
	"Simples Nacional - excesso de sublimite de receita bruta",
	"Simples Nacional - MEI",
)
"""Valores de `Company.br_regime_tributario` de quem é optante do Simples Nacional."""


class EcfDispensada(ValueError):
	"""A empresa está dispensada da ECF. `motivo` diz qual das hipóteses do manual se aplica."""

	def __init__(self, motivo: str):
		super().__init__(motivo)
		self.motivo = motivo


@dataclass(frozen=True)
class Aplicabilidade:
	"""Resultado de `verificar_aplicabilidade`: obrigada, ou dispensada pelo `motivo`."""

	obrigada: bool
	motivo: str = ""


def optante_do_simples(regime_tributario: str | None) -> bool | None:
	"""`True`/`False` a partir de `Company.br_regime_tributario`; `None` se vazio ou desconhecido."""
	regime = str(regime_tributario or "").strip()

	if not regime:
		return None

	if regime in _REGIMES_DO_SIMPLES:
		return True

	if regime == "Regime Normal":
		return False

	return None


def _resposta(valor: bool | None, campo: str, pergunta: str) -> bool:
	if valor is None:
		raise EcfInvalida(f"falta responder: {pergunta}", campo, ausente=True)

	return bool(valor)


def verificar_aplicabilidade(
	optante_simples: bool | None, orgao_publico: bool | None, inativa_o_ano_todo: bool | None
) -> Aplicabilidade:
	"""A empresa entrega a ECF? Imune e isenta entregam: não há parâmetro para elas, de propósito."""
	simples = _resposta(optante_simples, "optante_simples", "a empresa é optante do Simples Nacional?")
	publico = _resposta(
		orgao_publico, "orgao_publico", "a empresa é órgão público, autarquia ou fundação pública?"
	)
	inativa = _resposta(
		inativa_o_ano_todo,
		"inativa_o_ano_todo",
		"a empresa ficou inativa durante todo o ano-calendário (sem nenhuma atividade operacional, não "
		"operacional, patrimonial ou financeira)?",
	)

	if simples:
		return Aplicabilidade(False, "é optante do Simples Nacional (IN RFB 2.004/2021, art. 1º)")

	if publico:
		return Aplicabilidade(
			False, "é órgão público, autarquia ou fundação pública (IN RFB 2.004/2021, art. 1º)"
		)

	if inativa:
		return Aplicabilidade(
			False,
			"esteve inativa durante todo o ano-calendário (a inatividade é anual; IN RFB 2.004/2021, art. 1º)",
		)

	return Aplicabilidade(True)


def exigir_aplicavel(
	optante_simples: bool | None, orgao_publico: bool | None, inativa_o_ano_todo: bool | None
) -> None:
	"""Levanta `EcfDispensada` com o motivo; `EcfInvalida` (ausente) se faltar resposta."""
	resultado = verificar_aplicabilidade(optante_simples, orgao_publico, inativa_o_ano_todo)

	if not resultado.obrigada:
		raise EcfDispensada(f"A ECF não se aplica: a empresa {resultado.motivo}.")


def exigir_suportada(tipo_ecf: str, forma_tributacao: str) -> None:
	"""Recusa o que o projeto ainda não gera: SCP (registro `0035`) e TEF/SAF (Bloco S)."""
	if str(tipo_ecf) in ("1", "2"):
		raise EcfInvalida(
			"a ECF de Sociedade em Conta de Participação (sócio ostensivo ou da própria SCP) exige o registro 0035 e "
			"não é gerada por este projeto",
			"tipo_ecf",
		)

	if str(forma_tributacao) == "10":
		raise EcfInvalida(
			"a Tributação Específica do Futebol (Bloco S) não é gerada por este projeto", "forma_tributacao"
		)
