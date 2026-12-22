# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""eSocial S-1005 (evtTabEstab): Tabela de Estabelecimentos.

O S-1200 e o S-2200 citam o CNPJ do estabelecimento, e o eSocial confere se ele está nesta
tabela. Sem o S-1005 aceito, a folha e a admissão são recusadas.

Fonte: `evtTabEstab.xsd` de `v_S_01_03_00` (`github.com/nfephp-org/sped-esocial`).

Fora de escopo: obra de construção civil (CNO), CAEPF, aprendiz e PCD por decisão judicial, e
RAT ou FAP divergentes por processo. `fap` é aceito só para o caso em que o leiaute o exige
sem processo: estabelecimento que não consta da tabela FAP.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from erpnext_brasil.folha.esocial_evento import montar_raiz, sem_vazios
from erpnext_brasil.folha.esocial_s1000 import IdeEmpregador, IdeEvento, IdePeriodo

__all__ = ["DadosEstabelecimento", "EsocialS1005Invalido", "montar_evento_s1005"]

_FAP_MINIMO = Decimal("0.5")
_FAP_MAXIMO = Decimal("2")


class EsocialS1005Invalido(ValueError):
	"""Dado que impede a montagem do evento."""


@dataclass(frozen=True)
class DadosEstabelecimento:
	"""Estabelecimento com CNPJ próprio e o CNAE preponderante, com 7 algarismos."""

	cnpj: str
	cnae: str
	fap: Decimal | None = None

	def __post_init__(self):
		if not re.fullmatch(r"[A-Z0-9]{12}\d{2}", self.cnpj):
			raise EsocialS1005Invalido(f"CNPJ do estabelecimento deve ter 14 posições: {self.cnpj!r}")

		if not re.fullmatch(r"\d{7}", self.cnae):
			raise EsocialS1005Invalido(f"cnaePrep deve ter 7 algarismos, recebido {self.cnae!r}")

		if self.fap is not None and not (_FAP_MINIMO <= self.fap <= _FAP_MAXIMO):
			raise EsocialS1005Invalido(f"fap deve estar entre 0,5 e 2,0, recebido {self.fap}")


def montar_evento_s1005(
	id_evento: str,
	ide_evento: IdeEvento,
	ide_empregador: IdeEmpregador,
	periodo: IdePeriodo,
	dados: DadosEstabelecimento,
	operacao: str = "inclusao",
) -> dict:
	"""Monta `evtTabEstab`. `operacao` é `inclusao` ou `alteracao`."""
	if operacao not in ("inclusao", "alteracao"):
		raise EsocialS1005Invalido(f"operação deve ser inclusao ou alteracao, recebido {operacao!r}")

	return montar_raiz(
		"evtTabEstab",
		id_evento,
		{
			"ideEvento": ide_evento.como_grupo(),
			"ideEmpregador": ide_empregador.como_grupo(),
			"infoEstab": {
				operacao: {
					"ideEstab": sem_vazios(
						{
							"tpInsc": 1,
							"nrInsc": dados.cnpj,
							"iniValid": periodo.ini_valid,
							"fimValid": periodo.fim_valid,
						}
					),
					"dadosEstab": sem_vazios(
						{
							"cnaePrep": dados.cnae,
							"aliqGilrat": None if dados.fap is None else {"fap": dados.fap},
						}
					),
				}
			},
		},
	)
