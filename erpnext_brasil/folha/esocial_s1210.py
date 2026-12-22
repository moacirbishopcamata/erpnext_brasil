# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""eSocial S-1210 (evtPgtos): Pagamentos de Rendimentos do Trabalho.

O S-1200 diz quanto é **devido**; o S-1210 diz quanto e **quando** foi pago. O IRRF nasce
deste evento, porque o imposto é do mês do pagamento.

Dois períodos, e trocá-los é o erro fácil
-----------------------------------------
- `perApur` do evento é o mês do **pagamento**;
- `perRef` de cada pagamento é a competência da **folha** (`perApur` do S-1200).

A folha de novembro paga em 5 de dezembro tem `perApur` 2026-12 e `perRef` 2026-11.

Uma só ocorrência por CPF no mês
--------------------------------
`REGRA_CONTROLE_DUPLICIDADE`: não há dois S-1210 válidos para o mesmo CPF no mesmo período.
Salário e 13º pagos no mesmo mês vão no **mesmo** evento, um `infoPgto` para cada.

Fontes: `evtPgtos.xsd` de `v_S_01_03_00` (`github.com/nfephp-org/sped-esocial`) e a página
oficial de regras do leiaute S-1.3 (`REGRA_VALIDA_DT_PGTO`).

Fora de escopo
--------------
`infoIRComplem`: dedução por dependente, pensão alimentícia, previdência complementar, plano
de saúde e processo judicial, cada um por CPF ou CNPJ de terceiro que o ERPNext não guarda.
Também residente no exterior. Está em `docs/gaps.md`.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erpnext_brasil.folha.esocial_evento import montar_raiz, sem_vazios
from erpnext_brasil.folha.esocial_s1200 import IdeEmpregador, IdeEvento

__all__ = [
	"PAGAMENTO_DE_REMUNERACAO",
	"EsocialS1210Invalido",
	"Pagamento",
	"montar_evento_s1210",
]

PAGAMENTO_DE_REMUNERACAO = 1
"""`tpPgto`: pagamento do que foi apurado em `ideDmDev` do S-1200."""


class EsocialS1210Invalido(ValueError):
	"""Dado que impede a montagem do evento."""


@dataclass(frozen=True)
class Pagamento:
	"""`infoPgto`: um demonstrativo do S-1200 e o dia em que foi pago."""

	dt_pgto: date
	per_ref: str
	ide_dm_dev: str
	vr_liq: Decimal

	def __post_init__(self):
		if len(self.per_ref) not in (4, 7):
			raise EsocialS1210Invalido(f"perRef deve ser AAAA-MM ou AAAA, recebido {self.per_ref!r}")

		if not (1 <= len(self.ide_dm_dev) <= 30):
			raise EsocialS1210Invalido(f"ideDmDev deve ter de 1 a 30 caracteres: {self.ide_dm_dev!r}")

		if self.vr_liq < 0:
			raise EsocialS1210Invalido(f"vrLiq não pode ser negativo, recebido {self.vr_liq}")

		# `REGRA_VALIDA_DT_PGTO`: o período anual vale como dezembro.
		referencia = self.per_ref if len(self.per_ref) == 7 else f"{self.per_ref}-12"

		if self.dt_pgto.strftime("%Y-%m") < referencia:
			raise EsocialS1210Invalido(
				f"o pagamento de {self.dt_pgto.isoformat()} é anterior à folha de {self.per_ref}"
			)


def montar_evento_s1210(
	id_evento: str,
	ide_evento: IdeEvento,
	ide_empregador: IdeEmpregador,
	cpf: str,
	pagamentos: tuple[Pagamento, ...],
) -> dict:
	"""Monta `evtPgtos` com todos os pagamentos de um CPF no mês de `ide_evento.per_apur`.

	`indApuracao` não existe neste evento: ele é sempre mensal, mesmo pagando o 13º.
	"""
	if not (cpf.isdigit() and len(cpf) == 11):
		raise EsocialS1210Invalido(f"cpfBenef deve ter 11 dígitos, recebido {cpf!r}")

	if not (1 <= len(pagamentos) <= 999):
		raise EsocialS1210Invalido(f"o evento aceita de 1 a 999 pagamentos, recebido {len(pagamentos)}")

	for pagamento in pagamentos:
		if pagamento.dt_pgto.strftime("%Y-%m") != ide_evento.per_apur:
			raise EsocialS1210Invalido(
				f"pagamento de {pagamento.dt_pgto.isoformat()} fora do período {ide_evento.per_apur}"
			)

	chaves = {(p.per_ref, p.ide_dm_dev) for p in pagamentos}

	if len(chaves) != len(pagamentos):
		raise EsocialS1210Invalido("há dois pagamentos do mesmo demonstrativo no mesmo evento")

	return montar_raiz(
		"evtPgtos",
		id_evento,
		{
			"ideEvento": sem_vazios(
				{
					"indRetif": ide_evento.ind_retif,
					"nrRecibo": ide_evento.nr_recibo,
					"perApur": ide_evento.per_apur,
					"tpAmb": ide_evento.tp_amb,
					"procEmi": ide_evento.proc_emi,
					"verProc": ide_evento.ver_proc,
				}
			),
			"ideEmpregador": {"tpInsc": ide_empregador.tp_insc, "nrInsc": ide_empregador.nr_insc},
			"ideBenef": {
				"cpfBenef": cpf,
				"infoPgto": [
					{
						"dtPgto": p.dt_pgto.isoformat(),
						"tpPgto": PAGAMENTO_DE_REMUNERACAO,
						"perRef": p.per_ref,
						"ideDmDev": p.ide_dm_dev,
						"vrLiq": p.vr_liq,
					}
					for p in pagamentos
				],
			},
		},
	)
