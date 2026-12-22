# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Avisa quando as alíquotas embutidas da reforma tributária ficam para trás.

O risco real, encontrado numa auditoria de alertas
----------------------------------------------------------
`ibs_cbs.py` embute alíquotas de **um único ano**: 2026, o ano-teste (0,9% CBS + 0,1%
IBS, total de 1%, sem recolhimento). Isso está certo — as alíquotas de 2027 em diante
dependem de lei ainda por fixar, e inventá-las seria pior.

O perigo não é o cálculo: é o **padrão**. `Operacao.ano` nasce valendo `ANO_TESTE`, e
`integracao/mapeamento.operacao_de_documento` usava esse padrão quando o documento não
tinha ano de competência preenchido. Em 2027, um documento sem aquele campo cairia em
2026 e seria apurado com **1%** — enquanto a CBS plena já vale e PIS/COFINS já foram
extintos. Erro silencioso, de valor grande, e para menos: o tipo que só aparece numa
fiscalização.

Duas correções, e esta é a metade que avisa
----------------------------------------------------
1. `operacao_de_documento` passou a usar o **ano do próprio documento** quando o campo
   está vazio, em vez do ano-teste fixo. Com isso, um documento de 2027 pede as
   alíquotas de 2027 e `aliquotas_do_ano` **falha alto** ("não estão embutidas: informe
   as alíquotas vigentes") em vez de calcular errado em silêncio. Em 2026 nada muda: o
   ano do documento **é** o ano-teste.
2. Este módulo, que avisa **antes** de o usuário esbarrar no erro — na virada do ano,
   não na primeira nota que ele tentar emitir.

Puro: recebe o ano, não o consulta
------------------------------------------
`date.today()` ficaria escondido aqui dentro e tornaria impossível testar qualquer ano
que não o de hoje — o mesmo cuidado de `validade_certificado.py`.
"""

from dataclasses import dataclass
from datetime import date, datetime

from erpnext_brasil.fiscal.impostos.ibs_cbs import ANO_CBS_PLENA, ANO_TESTE

__all__ = [
	"INICIO_DA_COBRANCA",
	"SituacaoTransicao",
	"ano_de_regime",
	"avaliar_transicao",
	"conferir_ano_de_emissao",
]

INICIO_DA_COBRANCA = date(2027, 3, 1)
"""Quando CBS e IBS passam a ser cobrados e PIS/COFINS deixam de existir.

Pela LC 214/2025 seria 01/01/2027. O acordo homologado pelo relator no STF em 21/12/2026
(ADIs 8.053 e 8.071) adiou para 01/03/2027 e manteve o regime de 2026 em janeiro e fevereiro.
Fontes: cgibs.gov.br/mni (proposta, 19/12/2026) e imprensa jurídica (homologação); o texto da
decisão não foi lido. **Falta o referendo do Plenário**: se cair, volte para `date(2027, 1, 1)`.
"""


def ano_de_regime(data: date) -> int:
	"""Ano cujas regras de IBS, CBS, PIS e COFINS valem na data; difere do civil em jan-fev/2027."""
	return min(data.year, ANO_TESTE) if data < INICIO_DA_COBRANCA else data.year


@dataclass(frozen=True)
class SituacaoTransicao:
	"""Como o ano avaliado se relaciona com o único ano de alíquotas embutidas."""

	ano: int
	aliquotas_embutidas: bool
	deve_alertar: bool
	mensagem: str = ""


def avaliar_transicao(ano: int) -> SituacaoTransicao:
	"""Avalia se `ano` ainda é coberto pelas alíquotas embutidas no app.

	Alerta em dois casos, por motivos opostos:

	- **ano posterior** ao ano-teste: as alíquotas embutidas não valem mais, e qualquer
	  apuração que dependa delas está errada;
	- **ano anterior**: apuração de período em que IBS/CBS ainda nem existiam, sinal de
	  que o ano de competência foi digitado errado.
	"""
	if ano in (ANO_TESTE, ANO_CBS_PLENA):
		return SituacaoTransicao(ano=ano, aliquotas_embutidas=True, deve_alertar=False)

	if ano > ANO_CBS_PLENA:
		return SituacaoTransicao(
			ano=ano,
			aliquotas_embutidas=False,
			deve_alertar=True,
			mensagem=(
				f"Estamos em {ano}, mas este sistema só tem embutidas as alíquotas de "
				f"IBS/CBS até {ANO_CBS_PLENA}. As alíquotas vigentes precisam ser informadas "
				"no cadastro do item ou no documento, senão a apuração é recusada. Isso é "
				"proposital: apurar com alíquota antiga seria recolher a menos."
			),
		)

	return SituacaoTransicao(
		ano=ano,
		aliquotas_embutidas=False,
		deve_alertar=True,
		mensagem=(
			f"O ano de competência {ano} é anterior a {ANO_TESTE}, quando IBS e CBS "
			"ainda não existiam. Confira se o ano foi digitado corretamente."
		),
	)


def conferir_ano_de_emissao(ano_apurado: int, emissao: datetime) -> None:
	"""Recusa nota apurada pelas regras de um ano e emitida sob as de outro."""
	vigente = ano_de_regime(emissao.date())

	if ano_apurado != vigente:
		raise ValueError(
			f"Os tributos foram apurados pelas regras de {ano_apurado}, mas em {emissao:%d/%m/%Y} valem as de {vigente}. "
			"Ajuste a data de lançamento (ou o ano de competência) e salve de novo."
		)
