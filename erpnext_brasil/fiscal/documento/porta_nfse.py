# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A porta de transmissão da NFS-e nacional: o que se pede ao emissor e como o desfecho volta.

Não é `TransporteFiscal`: a Sefin responde na hora, com a nota inteira ou com uma lista de erros, sem lote, recibo nem
protocolo (Manual dos Contribuintes, API v1.2, item 1.3.2).

Os quatro desfechos de um envio
-------------------------------
| Desfecho | Como chega | A DPS pode ser enviada de novo? |
|---|---|---|
| autorizada ou rejeitada | `RespostaDps` | rejeitada, depois de corrigir |
| nada saiu daqui | `NadaEnviado` | sim |
| a Sefin barrou sem processar | `SefinRecusou` | sim, depois de resolver a causa |
| não se sabe | `DesfechoIncerto` | **só depois** de `consultar_dps` |

O último é o que importa separar: a nota pode existir na Sefin, e tratá-lo como falha comum levaria alguém a emitir outra.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from erpnext_brasil.fiscal.documento.porta import NadaEnviado, TransporteIndisponivel

__all__ = [
	"DesfechoIncerto",
	"ErroSefin",
	"EventoRegistrado",
	"NadaEnviado",
	"NfseAutorizada",
	"RespostaDps",
	"RespostaEvento",
	"SefinRecusou",
	"TransporteNfse",
]

_DPS_JA_USADA = "E0014"


class SefinRecusou(TransporteIndisponivel):
	"""A Sefin barrou a requisição antes de processá-la: certificado, limite de uso ou endereço."""


class DesfechoIncerto(TransporteIndisponivel):
	"""O pedido saiu e não há resposta que diga o que houve. Consulte antes de repetir."""


@dataclass(frozen=True)
class ErroSefin:
	codigo: str
	descricao: str
	complemento: str = ""

	def __str__(self) -> str:
		texto = f"{self.codigo}: {self.descricao}" if self.codigo else self.descricao

		return f"{texto} ({self.complemento})" if self.complemento else texto


@dataclass(frozen=True)
class NfseAutorizada:
	"""A nota como a Sefin a gerou. Todos os campos são lidos do `xml`, que é o documento assinado."""

	chave: str
	id_dps: str
	processada_em: datetime
	xml: str


@dataclass(frozen=True)
class RespostaDps:
	"""A decisão da Sefin sobre uma DPS: a nota, ou os erros que a impediram."""

	nota: NfseAutorizada | None = None
	erros: tuple[ErroSefin, ...] = ()
	alertas: tuple[ErroSefin, ...] = ()

	@property
	def autorizada(self) -> bool:
		return self.nota is not None

	@property
	def dps_ja_usada(self) -> bool:
		"""Já existe NFS-e desta DPS (`E0014`): recupere-a com `consultar_dps`, em vez de tratar como rejeição."""
		return any(erro.codigo == _DPS_JA_USADA for erro in self.erros)


@dataclass(frozen=True)
class EventoRegistrado:
	"""O evento como a Sefin o gerou. Todos os campos são lidos do `xml`, que é o documento assinado."""

	identificador: str
	registrado_em: datetime
	xml: str


@dataclass(frozen=True)
class RespostaEvento:
	"""O evento registrado, ou os erros que o impediram."""

	evento: EventoRegistrado | None = None
	erros: tuple[ErroSefin, ...] = ()

	@property
	def registrado(self) -> bool:
		return self.evento is not None


@runtime_checkable
class TransporteNfse(Protocol):
	"""Toda operação pode levantar os três desfechos da tabela do módulo, filhos de `TransporteIndisponivel`."""

	def enviar_dps(self, dps: dict) -> RespostaDps:
		"""Envia a DPS **já assinada** (`assinar_dps`)."""
		...

	def consultar_nfse(self, chave: str) -> NfseAutorizada | None:
		"""A nota da chave, ou `None` se a Sefin afirma que ela não existe."""
		...

	def consultar_dps(self, id_dps: str) -> str | None:
		"""A chave da NFS-e gerada por esta DPS, ou `None` se a Sefin afirma que não há."""
		...

	def enviar_evento(self, chave: str, pedido: dict) -> RespostaEvento:
		"""Envia o `pedRegEvento` **já assinado** sobre a nota da chave."""
		...

	def consultar_evento(self, chave: str, tipo: str) -> EventoRegistrado | None:
		"""O evento desse tipo na nota, ou `None` se a consulta não o acha.

		`None` não prova que ele não existe: logo depois do registro, a consulta pode ainda não o ver.
		"""
		...
