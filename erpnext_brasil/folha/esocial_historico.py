# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que fazer com um evento do eSocial, dado o que já foi enviado antes.

O eSocial aceita **uma** ocorrência válida por chave (`REGRA_CONTROLE_DUPLICIDADE`): um S-1200
por CPF e período, uma rubrica por código e início de validade. Mandar de novo o que já foi
aceito é recusado. O caminho muda com o tipo de evento:

- tabela (S-1000 a S-1020): `alteracao` no lugar de `inclusao`;
- S-1200, S-1210 e S-2200: retificação, com o recibo do evento aceito;
- S-1298 e S-1299: cada envio é novo.

Aqui se decide isso, sem banco. Quem lê o histórico é `integracao/esocial_registro.py`.

Funções puras: nenhuma dependência do Frappe.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

from erpnext_brasil.folha.esocial_lote_registro import SITUACOES_SEM_RESPOSTA

__all__ = [
	"ID_NEUTRO",
	"PRIMEIRO_ENVIO",
	"Decisao",
	"Envio",
	"EventoPreparado",
	"decidir",
	"periodo_fechado",
	"resumo_do_evento",
]

ID_NEUTRO = "ID1" + "0" * 33
"""`Id` fixo usado só para calcular o resumo: o verdadeiro muda a cada montagem."""


@dataclass(frozen=True)
class Envio:
	"""Uma linha do histórico: o evento e o lote em que ele foi."""

	lote: str
	situacao_do_lote: str
	tipo: str = ""
	referencia: str = ""
	nr_recibo: str | None = None
	resumo: str | None = None


@dataclass(frozen=True)
class Decisao:
	"""O destino de um evento. No máximo um dos três primeiros campos é preenchido.

	`nr_recibo`: o evento aceito que este substitui. `lote_pendente`: há envio sem resposta.
	`repetido`: o conteúdo é igual ao já aceito."""

	nr_recibo: str | None = None
	lote_pendente: str | None = None
	repetido: bool = False

	@property
	def ind_retif(self) -> int:
		return 2 if self.nr_recibo else 1

	@property
	def operacao(self) -> str:
		return "alteracao" if self.nr_recibo else "inclusao"


PRIMEIRO_ENVIO = Decisao()


@dataclass(frozen=True)
class EventoPreparado:
	"""Um evento pronto para receber `Id` e destino.

	`referencia` e `periodo` formam a chave que o eSocial usa para dizer que é repetido.
	`montar(id_evento, decisao)` devolve a árvore."""

	tipo: str
	referencia: str
	montar: Callable[[str, Decisao], dict]
	periodo: str = ""


def resumo_do_evento(evento: EventoPreparado) -> str:
	"""Resumo do conteúdo, que não muda com o `Id` nem com ser inclusão ou retificação."""
	arvore = evento.montar(ID_NEUTRO, PRIMEIRO_ENVIO)

	return hashlib.sha256(json.dumps(arvore, default=str, sort_keys=True).encode("utf-8")).hexdigest()


def decidir(envios: list[Envio], resumo: str) -> Decisao:
	"""`envios` são os da mesma chave, empresa e ambiente, do mais recente para o mais antigo.

	O envio sem resposta vem primeiro: enquanto ele não se resolve, não dá para saber se há
	o que retificar, e montar outro arrisca duplicar a folha."""
	for envio in envios:
		if envio.situacao_do_lote in SITUACOES_SEM_RESPOSTA:
			return Decisao(lote_pendente=envio.lote)

	aceito = next((envio for envio in envios if envio.nr_recibo), None)

	if aceito is None:
		return PRIMEIRO_ENVIO

	if aceito.resumo == resumo:
		return Decisao(repetido=True)

	return Decisao(nr_recibo=aceito.nr_recibo)


def periodo_fechado(envios: list[Envio]) -> bool:
	"""`envios` são os S-1298 e S-1299 do período, do mais recente para o mais antigo."""
	ultimo = next((envio for envio in envios if envio.nr_recibo), None)

	return ultimo is not None and ultimo.tipo == "S-1299"
