# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Grupos de IBS/CBS do layout da NF-e (NT 2025.002).

O que este módulo devolve — e por que não é XML
-----------------------------------------------
Devolve **dicionários com os nomes oficiais das tags**, não uma string de XML. O motivo
é a porta de transmissão: o ACBrLib consome INI, a ACBr API consome JSON, e um provedor
comercial pode querer outra coisa. Emitir XML aqui obrigaria todo adaptador a
desmontá-lo de volta. A árvore de dicionários serializa para qualquer um dos três, e é
o formato que se consegue testar por igualdade.

Percentual, não fração
----------------------
Dentro do app a alíquota é sempre fração (0.001). No XML ela é **percentual com quatro
casas** (`0.1000`), e valores monetários têm duas (`10.00`). A conversão acontece aqui,
num lugar só — é justamente a fronteira onde a regra "alíquota é fração" precisa ser
desfeita, e concentrá-la evita que alguém a desfaça no meio de um cálculo.

Estrutura (grupo UB, nível de item)
-----------------------------------
    IBSCBS
      CST
      cClassTrib
      gIBSCBS
        vBC
        gIBSUF   -> pIBSUF, vIBSUF
        gIBSMun  -> pIBSMun, vIBSMun
        vIBS
        gCBS     -> pCBS, vCBS
      gTribSN
        gIBSSN   -> pIBSSN, vIBSSN
        gCBSSN   -> pCBSSN, vCBSSN

`gTribSN` é a parcela recolhida no DAS (NT 2026.005). Conforme o regime, a nota leva `gIBSCBS`,
`gTribSN` ou os dois: `fiscal/impostos/ibs_cbs_do_simples.py`.

Totais (grupo W03): `IBSCBSTot`, com `vBCIBSCBS`, `gIBS` (contendo `gIBSUFTot`,
`gIBSMunTot` e `vIBS`) e `gCBS`.

Os nomes acima foram conferidos em duas fontes independentes que descrevem a NT
2025.002. **Antes de emitir em produção, valide contra o XSD oficial** — nome de tag
errado não gera imposto errado, gera documento rejeitado, e o XSD é a única fonte que
não interpreta.
"""

from decimal import Decimal

from erpnext_brasil.fiscal.codigos.classificacao import (
	formato_valido_cclasstrib,
	formato_valido_cst,
)
from erpnext_brasil.fiscal.documento.compra_publica_xml import detalhar_item
from erpnext_brasil.fiscal.impostos.compra_publica import ResultadoCompraPublica
from erpnext_brasil.fiscal.impostos.ibs_cbs import IBSCBSDoSimples, ResultadoIBSCBS

__all__ = ["grupo_ibscbs_item", "grupo_totais_ibscbs", "percentual", "valor"]

# Casas decimais exigidas pelo layout.
_CASAS_ALIQUOTA = Decimal("0.0001")
_CASAS_VALOR = Decimal("0.01")

CST_MONOFASICO = "620"


def percentual(fracao: Decimal) -> str:
	"""Converte fração interna em percentual do XML: 0.001 -> "0.1000"."""
	return str((fracao * 100).quantize(_CASAS_ALIQUOTA))


def valor(montante: Decimal) -> str:
	"""Formata valor monetário com as duas casas que o layout exige."""
	return str(montante.quantize(_CASAS_VALOR))


def grupo_ibscbs_item(
	resultado: ResultadoIBSCBS,
	cst: str,
	classificacao_tributaria: str,
) -> dict:
	"""Monta o grupo UB de um item da NF-e.

	`cst` e `classificacao_tributaria` (`cClassTrib`) vêm das tabelas de classificação do
	IBS e da CBS — são dados de cadastro do item e da operação, não algo derivável do
	cálculo, por isso entram como parâmetro.

	Vazio quando o emitente não informa o grupo (MEI, e optante do Simples em 2026).
	"""
	if resultado.fora_da_nota:
		return {}

	if not cst or not classificacao_tributaria:
		raise ValueError(
			"CST e cClassTrib são obrigatórios no grupo IBSCBS: sem eles o documento é "
			"rejeitado, e não há valor padrão seguro a assumir"
		)

	# Formatos fixados pelo XSD: TCST = \d{3}, TcClassTrib = \d{6}. Barrar aqui evita
	# montar um documento inteiro para descobrir na SEFAZ que o código tinha um dígito
	# a menos — erro comum quando o valor vem de planilha e perde o zero à esquerda.
	if not formato_valido_cst(cst):
		raise ValueError(f"CST do IBS/CBS deve ter exatamente 3 dígitos, recebido {cst!r}")

	if not formato_valido_cclasstrib(classificacao_tributaria):
		raise ValueError(f"cClassTrib deve ter exatamente 6 dígitos, recebido {classificacao_tributaria!r}")

	grupo = {"CST": cst, "cClassTrib": classificacao_tributaria}

	if not resultado.sem_grupo_regular:
		grupo["gIBSCBS"] = _grupo_regular(resultado)

	if resultado.simples:
		if cst == CST_MONOFASICO:
			raise ValueError("CST 620 (tributação monofásica) no Simples Nacional não é montado por este app")

		grupo["gTribSN"] = _grupo_do_simples(resultado.simples)

	return {"IBSCBS": grupo}


def _grupo_regular(resultado: ResultadoIBSCBS) -> dict:
	"""`gIBSCBS`, com o detalhe da compra pública quando houver."""
	grupo = {
		"vBC": valor(resultado.base),
		"gIBSUF": {
			"pIBSUF": percentual(resultado.aliquota_ibs_uf),
			"vIBSUF": valor(resultado.ibs_uf),
		},
		"gIBSMun": {
			"pIBSMun": percentual(resultado.aliquota_ibs_mun),
			"vIBSMun": valor(resultado.ibs_mun),
		},
		"vIBS": valor(resultado.ibs),
		"gCBS": {
			"pCBS": percentual(resultado.aliquota_cbs),
			"vCBS": valor(resultado.cbs),
		},
	}

	return detalhar_item(grupo, resultado) if isinstance(resultado, ResultadoCompraPublica) else grupo


def _grupo_do_simples(simples: IBSCBSDoSimples) -> dict:
	"""`gTribSN`. Sem `gIBSSN` quando o IBS saiu do DAS."""
	if simples.incompleto:
		raise ValueError(
			"Faltam as alíquotas efetivas de IBS e CBS no Simples Nacional. Informe-as no cadastro da empresa "
			"(Anexo I) ou na linha"
		)

	grupo = {}

	if simples.aliquota_ibs is not None:
		grupo["gIBSSN"] = {"pIBSSN": percentual(simples.aliquota_ibs), "vIBSSN": valor(simples.ibs)}

	return {**grupo, "gCBSSN": {"pCBSSN": percentual(simples.aliquota_cbs), "vCBSSN": valor(simples.cbs)}}


def grupo_totais_ibscbs(resultados: list[ResultadoIBSCBS]) -> dict:
	"""Monta o grupo de totais (`IBSCBSTot`, tipo `TIBSCBSMonoTot`) somando os itens.

	Os totais são somados a partir dos **valores já arredondados de cada item**, e não
	recalculados sobre a base total. As duas contas divergem em centavos, e o validador
	confere o total contra a soma dos itens — recalcular é como se produz a rejeição de
	"total diverge da soma dos itens".

	Atenção à assimetria com o nível de item: dentro de `gIBS`, os subgrupos repetem os
	nomes `gIBSUF` e `gIBSMun` (não existe sufixo `Tot`), e **todos os seus filhos são
	obrigatórios** quando o grupo é informado. Por isso `vDif`, `vDevTrib`, `vCredPres` e
	`vCredPresCondSus` saem zerados em vez de omitidos: diferimento, devolução de tributo
	e crédito presumido ainda não são calculados por este app, mas o layout exige o campo.
	"""
	if not resultados:
		raise ValueError("Não há itens para totalizar")

	if all(r.fora_da_nota for r in resultados):
		return {}

	base = sum((r.base for r in resultados), Decimal("0.00"))
	ibs_uf = sum((r.ibs_uf for r in resultados), Decimal("0.00"))
	ibs_mun = sum((r.ibs_mun for r in resultados), Decimal("0.00"))
	cbs = sum((r.cbs for r in resultados), Decimal("0.00"))

	zero = valor(Decimal("0.00"))

	totais = {"vBCIBSCBS": valor(base)}

	if not all(r.sem_grupo_regular for r in resultados):
		totais["gIBS"] = {
			"gIBSUF": {"vDif": zero, "vDevTrib": zero, "vIBSUF": valor(ibs_uf)},
			"gIBSMun": {"vDif": zero, "vDevTrib": zero, "vIBSMun": valor(ibs_mun)},
			"vIBS": valor(ibs_uf + ibs_mun),
			"vCredPres": zero,
			"vCredPresCondSus": zero,
		}
		totais["gCBS"] = {
			"vDif": zero,
			"vDevTrib": zero,
			"vCBS": valor(cbs),
			"vCredPres": zero,
			"vCredPresCondSus": zero,
		}

	# Rejeições 1275 e 1276: o total do Simples existe se, e só se, algum item o tiver.
	if simples := [r.simples for r in resultados if r.simples]:
		totais["gTribSN"] = {
			"vIBSSN": valor(sum((s.ibs for s in simples), Decimal("0.00"))),
			"vCBSSN": valor(sum((s.cbs for s in simples), Decimal("0.00"))),
		}

	return {"IBSCBSTot": totais}
