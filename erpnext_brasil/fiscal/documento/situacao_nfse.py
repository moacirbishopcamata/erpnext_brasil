# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a tela da fatura mostra da NFS-e e a única ação que cabe em cada estado.

| Situação | Fatura enviada | Fatura cancelada |
|---|---|---|
| Não emitida, Rejeitada, Não Processada | emitir | nada: o cancelado não emite nota nova |
| Pendente | retomar | retomar: a nota pode existir |
| Autorizada | cancelar | cancelar: a nota sobrevive à fatura |
| Cancelada | nada: corrige-se a fatura | nada |

O servidor decide de novo ao executar: isto escolhe o botão, e não autoriza nada. Funções puras: nenhuma dependência do
Frappe.
"""

from collections.abc import Sequence
from enum import Enum

from erpnext_brasil.fiscal.documento.desfecho_nfse import (
	SITUACAO_AUTORIZADA,
	SITUACAO_CANCELADA,
	SITUACAO_PENDENTE,
)

__all__ = ["SITUACAO_NAO_EMITIDA", "AcaoNfse", "acao_da_nfse", "registro_atual"]

SITUACAO_NAO_EMITIDA = "Não emitida"

_PRECEDENCIA = (SITUACAO_AUTORIZADA, SITUACAO_PENDENTE, SITUACAO_CANCELADA)
"""A mesma ordem em que a emissão procura: a que vale, a que pode valer, a que já valeu."""

_RASCUNHO = 0
_ENVIADA = 1


class AcaoNfse(Enum):
	NENHUMA = ""
	EMITIR = "emitir"
	RETOMAR = "retomar"
	CANCELAR = "cancelar"


def registro_atual(registros: Sequence):
	"""O registro que descreve a nota, ou `None`. `registros` vem do mais antigo ao mais novo, cada um com `situacao`."""
	for situacao in _PRECEDENCIA:
		for registro in registros:
			if registro.situacao == situacao:
				return registro

	return registros[-1] if registros else None


def acao_da_nfse(situacao: str, docstatus: int, pode_emitir: bool) -> AcaoNfse:
	"""`pode_emitir`: a fatura é de serviços, e nenhuma outra nota ocupa a venda."""
	if docstatus == _RASCUNHO:
		return AcaoNfse.NENHUMA

	if situacao == SITUACAO_AUTORIZADA:
		return AcaoNfse.CANCELAR

	if situacao == SITUACAO_PENDENTE:
		return AcaoNfse.RETOMAR

	if situacao == SITUACAO_CANCELADA or docstatus != _ENVIADA or not pode_emitir:
		return AcaoNfse.NENHUMA

	return AcaoNfse.EMITIR
