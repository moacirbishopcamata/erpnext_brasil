# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Disjuntor (*circuit breaker*) da SEFAZ: depois de falhas seguidas, para de esperar por quem não está respondendo.

Cada emissão sem resposta custa até 30 segundos, com o consumidor na frente do caixa. Fechado, tudo passa. Aberto, nada
passa até acabar a pausa. Aí uma emissão só vai à SEFAZ, como sonda, e o resultado dela fecha ou reabre o disjuntor.

Só decide se vale tentar. Se cabe contingência, quem diz é `contingencia_nfce`. Nada aqui lê o relógio: "agora" é
parâmetro. Os números são escolha deste app, e não regra da SEFAZ.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

__all__ = ["FALHAS_PARA_ABRIR", "PAUSA", "VALIDADE", "Disjuntor"]

FALHAS_PARA_ABRIR = 2
"""Uma falha pode ser só daquela conexão."""

PAUSA = timedelta(minutes=2)
"""Entre uma sonda e outra: no pior caso, um consumidor a cada dois minutos espera pela SEFAZ."""

VALIDADE = timedelta(minutes=10)
"""Falha mais antiga que isto não diz nada sobre agora."""


@dataclass(frozen=True)
class Disjuntor:
	"""Falhas seguidas e o instante da última tentativa que falhou ou que saiu como sonda."""

	falhas: int = 0
	ultima: datetime | None = None

	def _ha(self, agora: datetime, prazo: timedelta) -> bool:
		"""A última tentativa foi há menos de `prazo`? Instante futuro é relógio que voltou, e não vale."""
		return self.ultima is not None and timedelta(0) <= agora - self.ultima < prazo

	def desarmado(self, agora: datetime) -> bool:
		"""Houve falhas seguidas bastantes, e elas ainda valem?"""
		return self.falhas >= FALHAS_PARA_ABRIR and self._ha(agora, VALIDADE)

	def bloqueia(self, agora: datetime) -> bool:
		"""A emissão de agora deve ir direto para a contingência?"""
		return self.desarmado(agora) and self._ha(agora, PAUSA)

	def com_sonda(self, agora: datetime) -> "Disjuntor":
		"""Reinicia a pausa **antes** de a sonda sair, para as outras vendas não irem junto com ela."""
		return Disjuntor(self.falhas, agora)

	def com_falha(self, agora: datetime) -> "Disjuntor":
		return Disjuntor((self.falhas if self._ha(agora, VALIDADE) else 0) + 1, agora)
