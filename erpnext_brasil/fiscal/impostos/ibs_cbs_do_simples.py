# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""IBS e CBS na nota do Simples Nacional a partir da cobrança (NT 2026.005).

O optante pode recolher IBS e CBS dentro do DAS ou optar pelo regime regular. No excesso de sublimite o IBS sai do DAS
e a CBS fica. Cada situação leva um conjunto de grupos na nota; a tabela está em `_COMPOSICAO`.

Fontes
------
- NT 2026.005 v1.01, item 2.3, pelas análises da Migrate e da Inventti, que coincidem; **o PDF oficial não foi lido**.
- Nome, ordem e tipo das tags: XSD do pacote `PL_010i`, no espelho `nfephp-org/sped-nfe`, lido em 2026-12-22.
- LC 214/2025 no Planalto, lida em 2026-12-22: art. 472, parágrafo único, III (compra de fornecedor do Simples não tem
  redutor) e Anexo XVIII (repartição de 2027 e 2028: até a 5ª faixa, IBS e CBS são sempre maiores que zero).

A alíquota efetiva muda todo mês com a receita e não é calculada aqui: vem do cadastro. A base usada é o valor da
operação, que é a receita bruta do item; a NT não tem campo de base em `gTribSN`.
"""

from dataclasses import dataclass, replace
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.compra_publica import FIM_SO_DO_IBS, CompraPublica
from erpnext_brasil.fiscal.impostos.ibs_cbs import ANO_TESTE, IBSCBSDoSimples, ResultadoIBSCBS
from erpnext_brasil.fiscal.impostos.icms import arredondar
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_DO_MEI

__all__ = [
	"ATIVIDADES",
	"ATIVIDADES_DO_ANEXO_I",
	"NAO_TRIBUTAVEL",
	"Composicao",
	"atividade_na_nota",
	"composicao_do_regime",
	"incluir_simples",
	"sem_grupo_regular",
]

ZERO = Decimal("0.00")
_CASAS_DA_ALIQUOTA = Decimal("0.000001")
"""Quatro casas em percentual, como a nota informa."""

ATIVIDADES = {
	"01": "Revenda ou venda de produção própria (Anexo I)",
	"02": "Demais bens materiais, sem ICMS (Anexo I)",
	"03": "Produção própria incentivada na Zona Franca de Manaus (Anexo II)",
	"04": "Demais bens incentivados na Zona Franca de Manaus, sem ICMS (Anexo II)",
	"90": "Operação não tributável",
}
"""`cAtivSN`."""

ATIVIDADES_DO_ANEXO_I = ("01", "02")
NAO_TRIBUTAVEL = "90"
ENTE_UNIAO = "1"


@dataclass(frozen=True)
class Composicao:
	"""Quais grupos de IBS e CBS a nota leva."""

	regular: bool = True
	"""`gIBSCBS`, com IBS pelo regime regular."""
	cbs_regular: bool = True
	"""Falso deixa `gCBS` com alíquota zero: a CBS está no DAS."""
	simples: bool = False
	"""`gTribSN`."""
	ibs_no_simples: bool = False
	atividade: bool = True
	"""`cAtivSN` em cada item."""


_NORMAL = Composicao(atividade=False)

_COMPOSICAO = {
	("1", ""): Composicao(regular=False, cbs_regular=False, simples=True, ibs_no_simples=True),
	("1", "1"): Composicao(),
	("2", ""): Composicao(cbs_regular=False, simples=True),
	("2", "1"): Composicao(),
	("3", ""): _NORMAL,
	("3", "2"): Composicao(simples=True, ibs_no_simples=True),
	("3", "3"): Composicao(simples=True),
	("3", "4"): Composicao(),
}
"""(CRT, `tpRegimeIBSCBS`) → grupos."""


def composicao_do_regime(crt: str, tipo_regime: str, ano: int) -> Composicao:
	"""Os grupos do regime. Antes da cobrança, no MEI e na compra (CRT vazio) nada muda em relação ao regime normal."""
	if ano <= ANO_TESTE or crt in ("", CRT_DO_MEI):
		return _NORMAL

	if (crt, tipo_regime) not in _COMPOSICAO:
		raise ValueError(
			"O regime de IBS e CBS da empresa não combina com o regime tributário dela. O regime regular é do optante do "
			"Simples; a opção pendente é da empresa do regime normal"
		)

	return _COMPOSICAO[crt, tipo_regime]


def atividade_na_nota(composicao: Composicao, atividade: str, onde: str) -> str:
	"""O `cAtivSN` do item, ou vazio quando a nota não o leva. As telas guardam "01 - Revenda..."."""
	if not composicao.atividade:
		return ""

	codigo = str(atividade or "").strip()[:2]

	if codigo not in ATIVIDADES:
		raise ValueError(f"A atividade do Simples Nacional é obrigatória na nota e está vazia em {onde}")

	return codigo


def sem_grupo_regular() -> ResultadoIBSCBS:
	"""IBS e CBS inteiramente no DAS: nada é somado ao preço nem lançado à parte."""
	return ResultadoIBSCBS(
		base=ZERO,
		aliquota_ibs_uf=ZERO,
		aliquota_ibs_mun=ZERO,
		aliquota_cbs=ZERO,
		ibs_uf=ZERO,
		ibs_mun=ZERO,
		cbs=ZERO,
		informativo=False,
		sem_grupo_regular=True,
	)


def incluir_simples(
	resultado: ResultadoIBSCBS,
	composicao: Composicao,
	receita: Decimal,
	aliquotas: tuple[Decimal, Decimal],
	atividade: str,
	ano: int,
	compra: CompraPublica | None = None,
) -> ResultadoIBSCBS:
	"""Acrescenta a parcela do DAS (`gTribSN`) e zera a CBS regular quando ela está no DAS.

	`aliquotas` são as efetivas de IBS e CBS. Falta delas não impede salvar a venda: fica marcada em `incompleto`, e a
	montagem da nota recusa.
	"""
	if not composicao.simples:
		return resultado

	if compra and composicao.regular and not composicao.cbs_regular:
		raise ValueError(
			"Venda a ente público por empresa com excesso de sublimite não é suportada: a lei não esclarece se o redutor "
			"vale para o IBS que saiu do DAS"
		)

	if compra and ano > FIM_SO_DO_IBS:
		raise ValueError(f"A destinação de IBS e CBS a ente público em {ano} ainda não está implementada")

	ibs, cbs = (aliquota.quantize(_CASAS_DA_ALIQUOTA) for aliquota in aliquotas)
	incompleto = not cbs or (composicao.ibs_no_simples and not ibs)

	if atividade == NAO_TRIBUTAVEL:
		ibs, cbs, incompleto = ZERO, ZERO, False

	if not composicao.ibs_no_simples:
		ibs = None
	elif compra and compra.tipo_ente == ENTE_UNIAO:
		ibs, cbs = ZERO, ibs + cbs

	simples = IBSCBSDoSimples(
		aliquota_ibs=ibs,
		aliquota_cbs=cbs,
		ibs=arredondar(receita * (ibs or ZERO)),
		cbs=arredondar(receita * cbs),
		incompleto=incompleto,
	)

	if composicao.cbs_regular:
		return replace(resultado, simples=simples)

	return replace(resultado, simples=simples, aliquota_cbs=ZERO, cbs=ZERO)
