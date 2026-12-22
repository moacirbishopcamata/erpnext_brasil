# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""eSocial S-1020 (evtTabLotacao): Tabela de Lotações Tributárias.

`codLotacao` do S-1200 sai daqui: é código do próprio empregador, e o eSocial recusa a
remuneração que cita uma lotação não cadastrada.

Só o tipo de lotação `01` é modelado: a atividade da própria empresa, sem tomador e sem obra
de terceiros. É o único dos tipos comuns em que o leiaute proíbe `tpInsc` e `nrInsc`, e o
único que dá para montar com o que o ERPNext sabe.

Fonte: `evtTabLotacao.xsd` de `v_S_01_03_00` (`github.com/nfephp-org/sped-esocial`).

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass

from erpnext_brasil.folha.esocial_evento import montar_raiz, sem_vazios
from erpnext_brasil.folha.esocial_s1000 import IdeEmpregador, IdeEvento, IdePeriodo

__all__ = [
	"CLASSIFICACOES_SEM_TERCEIROS",
	"TIPO_LOTACAO_PROPRIA",
	"DadosLotacao",
	"EsocialS1020Invalido",
	"montar_evento_s1020",
]

TIPO_LOTACAO_PROPRIA = "01"

CLASSIFICACOES_SEM_TERCEIROS = frozenset({"01", "02", "03", "04"})
"""`classTrib` em que o leiaute manda informar `codTercs` igual a `0000`."""


class EsocialS1020Invalido(ValueError):
	"""Dado que impede a montagem do evento."""


@dataclass(frozen=True)
class DadosLotacao:
	"""Lotação da própria empresa: código, FPAS e código de Terceiros."""

	cod_lotacao: str
	fpas: str
	cod_tercs: str
	class_trib: str

	def __post_init__(self):
		if not (1 <= len(self.cod_lotacao.strip()) <= 30):
			raise EsocialS1020Invalido(
				f"codLotacao deve ter de 1 a 30 caracteres, recebido {self.cod_lotacao!r}"
			)

		if not re.fullmatch(r"\d{3}", self.fpas):
			raise EsocialS1020Invalido(f"fpas deve ter 3 dígitos, recebido {self.fpas!r}")

		if not re.fullmatch(r"\d{4}", self.cod_tercs):
			raise EsocialS1020Invalido(f"codTercs deve ter 4 dígitos, recebido {self.cod_tercs!r}")

		if self.class_trib in CLASSIFICACOES_SEM_TERCEIROS and self.cod_tercs != "0000":
			raise EsocialS1020Invalido(
				f"com classificação tributária {self.class_trib}, codTercs deve ser 0000, "
				f"recebido {self.cod_tercs}"
			)


def montar_evento_s1020(
	id_evento: str,
	ide_evento: IdeEvento,
	ide_empregador: IdeEmpregador,
	periodo: IdePeriodo,
	dados: DadosLotacao,
	operacao: str = "inclusao",
) -> dict:
	"""Monta `evtTabLotacao`. `operacao` é `inclusao` ou `alteracao`."""
	if operacao not in ("inclusao", "alteracao"):
		raise EsocialS1020Invalido(f"operação deve ser inclusao ou alteracao, recebido {operacao!r}")

	return montar_raiz(
		"evtTabLotacao",
		id_evento,
		{
			"ideEvento": ide_evento.como_grupo(),
			"ideEmpregador": ide_empregador.como_grupo(),
			"infoLotacao": {
				operacao: {
					"ideLotacao": sem_vazios(
						{
							"codLotacao": dados.cod_lotacao,
							"iniValid": periodo.ini_valid,
							"fimValid": periodo.fim_valid,
						}
					),
					"dadosLotacao": {
						"tpLotacao": TIPO_LOTACAO_PROPRIA,
						"fpasLotacao": {"fpas": dados.fpas, "codTercs": dados.cod_tercs},
					},
				}
			},
		},
	)
