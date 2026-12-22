# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que o optante do Simples Nacional recolhe no DAS e, por isso, não apura na nota.

Fontes
------
LC 123/2006, art. 13: o recolhimento único abrange IPI, COFINS, PIS e ICMS. No excesso de sublimite (CRT 2) saem do
DAS só o ICMS e o ISS (art. 13-A), e o ICMS passa a ser apurado como no regime normal; os federais continuam no DAS.
O MEI (CRT 4) paga valor fixo (art. 18-A).

IBS e CBS: em 2026 as alíquotas de teste não se aplicam ao optante (LC 214/2025, art. 348, III, "c", lida no
Planalto em 2026-12-22), e o MEI não informa o grupo em ano nenhum (NT 2026.005 v1.01, pela análise da é-Simples
Auditoria; o texto da NT não foi lido). A mesma nota técnica cria, para o optante, os campos `gTribSN` e `cAtivSN`,
que este app ainda não monta: `docs/gaps.md`.

Antes, a venda do optante apurava 0,65% de PIS e 3% de COFINS e os lançava como devidos, além do DAS.
"""

from decimal import Decimal

from erpnext_brasil.fiscal.impostos.ibs_cbs import ANO_TESTE, ResultadoIBSCBS
from erpnext_brasil.fiscal.impostos.pis_cofins import ResultadoContribuicao

__all__ = [
	"CRT_COM_CSOSN",
	"CRT_COM_FEDERAIS_NO_DAS",
	"CRT_DO_MEI",
	"contribuicao_no_das",
	"ibs_cbs_fora_da_nota",
]

CRT_DO_MEI = "4"

CRT_COM_CSOSN = ("1", CRT_DO_MEI)
"""ICMS no DAS: a nota informa CSOSN, nunca CST (rejeições 590 e 591)."""

CRT_COM_FEDERAIS_NO_DAS = ("1", "2", CRT_DO_MEI)


def contribuicao_no_das(crt: str) -> ResultadoContribuicao | None:
	"""PIS e COFINS zerados para o optante; `None` para quem os apura na nota."""
	if crt not in CRT_COM_FEDERAIS_NO_DAS:
		return None

	zero = Decimal("0.00")

	return ResultadoContribuicao(
		base=zero, aliquota_pis=zero, aliquota_cofins=zero, pis=zero, cofins=zero, no_das=True
	)


def ibs_cbs_fora_da_nota(crt: str, ano: int) -> ResultadoIBSCBS | None:
	"""IBS e CBS zerados e sem grupo na nota: o MEI sempre, o optante só em 2026. `None` para os demais."""
	if crt != CRT_DO_MEI and not (crt in CRT_COM_FEDERAIS_NO_DAS and ano == ANO_TESTE):
		return None

	zero = Decimal("0.00")

	return ResultadoIBSCBS(
		base=zero,
		aliquota_ibs_uf=zero,
		aliquota_ibs_mun=zero,
		aliquota_cbs=zero,
		ibs_uf=zero,
		ibs_mun=zero,
		cbs=zero,
		informativo=True,
		fora_da_nota=True,
	)
