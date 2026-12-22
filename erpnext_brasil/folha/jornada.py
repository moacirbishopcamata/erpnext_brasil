# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Limite legal de jornada semanal e de descanso, por data.

Fonte: EC 141/2026, lida no texto do Planalto em 2026-12-22.

- art. 6º: 42 horas dois meses após a publicação (16/10/2026) e 40 horas um ano depois;
- art. 10, I: os 2 dias de repouso valem também após os dois meses;
- art. 8º: não se aplica a quem tem diploma superior e ganha ao menos 2,5 vezes o teto do
  RGPS (salvo liberalidade ou norma coletiva) — por isso a marcação `fora_da_regra`.

**Não julgado aqui:** o regime compensatório por norma coletiva (art. 7º, § 2º), que
admite média mensal de descansos, e escalas como a 12x36. Por isso a regra avisa e nunca
bloqueia. Funções puras.
"""

from dataclasses import dataclass
from datetime import date

__all__ = ["LimiteDeJornada", "aviso_de_jornada", "limite_legal"]

INICIO_42_HORAS = date(2026, 12, 16)
INICIO_40_HORAS = date(2027, 12, 16)


@dataclass(frozen=True)
class LimiteDeJornada:
	horas_semanais: int
	dias_de_descanso: int


def limite_legal(data: date) -> LimiteDeJornada:
	if data >= INICIO_40_HORAS:
		return LimiteDeJornada(40, 2)

	if data >= INICIO_42_HORAS:
		return LimiteDeJornada(42, 2)

	return LimiteDeJornada(44, 1)


def aviso_de_jornada(
	data: date, horas_semanais: float | None, dias_de_descanso: int | None, fora_da_regra: bool = False
) -> str | None:
	"""Texto do aviso quando o contrato excede o limite; `None` quando não há o que dizer.

	Zero ou vazio significa "não informado" e não é julgado.
	"""
	if fora_da_regra:
		return None

	limite = limite_legal(data)
	excede_horas = bool(horas_semanais) and horas_semanais > limite.horas_semanais
	falta_descanso = bool(dias_de_descanso) and dias_de_descanso < limite.dias_de_descanso

	if not (excede_horas or falta_descanso):
		return None

	return (
		f"A jornada informada excede o limite da EC 141/2026: em {data:%d/%m/%Y} o limite é de "
		f"{limite.horas_semanais} horas semanais e {limite.dias_de_descanso} dias de repouso."
	)
