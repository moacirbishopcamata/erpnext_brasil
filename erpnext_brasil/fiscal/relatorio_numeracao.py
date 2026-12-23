# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Consulta pura do relatório "Lacunas de Numeracao" (`proposta-de-relatorios.md`).

A numeração fiscal é sequencial; cada número consumido precisa terminar em autorização, denegação, cancelamento ou
inutilização de faixa (`fiscal/documento/inutilizacao.py`). O contador de `Numeracao Fiscal` diz até onde se
consumiu; as `Transmissao Fiscal` dizem o que aconteceu com cada número. Esta função cruza os dois.

Faixas já inutilizadas (`Transmissao Fiscal` do tipo Inutilização, aceita pela SEFAZ) fecham os números que cobrem:
o que sobra são **candidatos** à inutilização — exatamente o que precisa ser conferido.
"""

from collections.abc import Iterator

__all__ = ["DESFECHOS_QUE_FECHAM", "EM_CONTINGENCIA", "faixas_sem_desfecho"]

EM_CONTINGENCIA = "Em contingência"

DESFECHOS_QUE_FECHAM = frozenset({"Autorizado", "Denegado", "Cancelado", EM_CONTINGENCIA})
"""Situações que encerram o número: ele existe na SEFAZ e não precisa de inutilização.

A NFC-e em contingência entra aqui antes de autorizada: o número está num cupom entregue, e inutilizá-lo tornaria
a nota impossível de autorizar.
"""

SEM_REGISTRO = "Sem registro"
SO_REJEITADO = "Só rejeitado"
PENDENTE = "Pendente"


def _motivo(situacoes: set[str]) -> str | None:
	if situacoes & DESFECHOS_QUE_FECHAM:
		return None

	if not situacoes:
		return SEM_REGISTRO

	if "Pendente" in situacoes:
		return PENDENTE

	return SO_REJEITADO


def faixas_sem_desfecho(
	ultimo_numero: int,
	situacoes_por_numero: dict[int, set[str]],
	primeiro: int = 1,
	inutilizadas: tuple[tuple[int, int], ...] = (),
) -> list[dict]:
	"""Faixas consecutivas de números `primeiro..ultimo_numero` que não terminaram em desfecho que feche.

	`situacoes_por_numero`: `{número: {situações das transmissões com esse número}}`. `inutilizadas`: faixas
	`(inicial, final)` já aceitas pela SEFAZ — números nelas não são lacuna. Números fora do intervalo
	consumido são ignorados. Números consecutivos com o **mesmo motivo** viram uma faixa só (é como a inutilização
	é pedida: `nNFIni`–`nNFFin`).
	"""
	faixas: list[dict] = []

	def acrescentar(inicio: int, fim: int, motivo: str | None) -> None:
		if motivo is None:
			return

		for de, ate in _fora_das_inutilizadas(inicio, fim, inutilizadas):
			if faixas and faixas[-1]["motivo"] == motivo and faixas[-1]["fim"] == de - 1:
				faixas[-1]["fim"] = ate
			else:
				faixas.append({"inicio": de, "fim": ate, "motivo": motivo})

	# Anda pelos números conhecidos, e não por todos: o contador vai a 999.999.999, e um valor digitado errado
	# ocuparia o servidor por minutos.
	proximo = primeiro

	for numero in sorted(n for n in situacoes_por_numero if primeiro <= n <= ultimo_numero):
		acrescentar(proximo, numero - 1, SEM_REGISTRO)
		acrescentar(numero, numero, _motivo(situacoes_por_numero[numero]))
		proximo = numero + 1

	acrescentar(proximo, ultimo_numero, SEM_REGISTRO)

	for faixa in faixas:
		faixa["quantidade"] = faixa["fim"] - faixa["inicio"] + 1

	return faixas


def _fora_das_inutilizadas(inicio: int, fim: int, inutilizadas) -> Iterator[tuple[int, int]]:
	"""Os pedaços de `inicio..fim` que nenhuma faixa inutilizada cobre. Nada se `fim < inicio`."""
	for de, ate in sorted(inutilizadas):
		if ate < inicio or de > fim:
			continue

		if de > inicio:
			yield inicio, de - 1

		inicio = ate + 1

	if inicio <= fim:
		yield inicio, fim
