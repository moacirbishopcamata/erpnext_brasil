# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Monta e assina o pedido de cancelamento da NFS-e (`pedRegEvento`, evento `101101`).

Fonte: `pedRegEvento_v1.02.xsd`, `tiposEventos_v1.02.xsd` e `tiposSimples_v1.02.xsd` (08/12/2026), lidos em 2026-12-26;
hashes em `docs/nfse-fontes.md`.

O autor é o prestador que consta no identificador da DPS, e não o cadastro atual da empresa: é dele que a nota fala, e o
cadastro pode ter mudado.

O prazo e o valor máximo para cancelar são de cada município (Manual Integrado v1.00.02, parametrização do evento), e só
a Sefin os confere.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass
from datetime import datetime

from erpnext_brasil.fiscal.documento.assinatura import Assinador, montar_signature
from erpnext_brasil.fiscal.documento.dps import NAMESPACE_NFSE, conferir_fuso
from erpnext_brasil.fiscal.documento.identificador_nfse import TIPO_INSCRICAO_CNPJ, ler_identificador_dps
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.texto import texto_do_leiaute, texto_livre
from erpnext_brasil.fiscal.leiaute_nfse import LeiauteNfse

__all__ = [
	"EVENTO_CANCELAMENTO",
	"MOTIVOS_DE_CANCELAMENTO",
	"DadosCancelamento",
	"EventoNfseInvalido",
	"assinar_evento",
	"montar_cancelamento",
	"tipo_do_pedido",
]

EVENTO_CANCELAMENTO = "101101"

MOTIVOS_DE_CANCELAMENTO = {"1": "Erro na emissão", "2": "Serviço não prestado", "9": "Outros"}
"""`TSCodJustCanc`."""

_LEIAUTE = LeiauteNfse.V1_02
_CHAVE = re.compile(r"[0-9A-Z]{50}")
_MINIMO_DA_JUSTIFICATIVA = 15
_MAXIMO_DA_JUSTIFICATIVA = 255


class EventoNfseInvalido(ValueError):
	"""Dado que produziria um pedido que a Sefin recusa."""


@dataclass(frozen=True)
class DadosCancelamento:
	ambiente: str
	chave: str
	id_dps: str
	momento: datetime
	versao_aplicativo: str
	motivo: str
	justificativa: str


def _exigir(condicao: object, mensagem: str) -> None:
	if not condicao:
		raise EventoNfseInvalido(mensagem)


def montar_cancelamento(dados: DadosCancelamento) -> dict:
	"""A árvore `pedRegEvento` **não assinada**. A justificativa não é encurtada: seria mudar o que foi declarado."""
	justificativa = texto_livre(dados.justificativa)
	versao = texto_do_leiaute(dados.versao_aplicativo, 20)

	_exigir(dados.ambiente in ("1", "2"), f"O ambiente deve ser 1 ou 2, recebido {dados.ambiente!r}")
	_exigir(_CHAVE.fullmatch(dados.chave or ""), f"Chave da NFS-e fora do formato: {dados.chave!r}")
	_exigir(versao, "Falta a versão do aplicativo")
	_exigir(
		dados.motivo in MOTIVOS_DE_CANCELAMENTO,
		f"O motivo do cancelamento deve ser um de {list(MOTIVOS_DE_CANCELAMENTO)}, recebido {dados.motivo!r}",
	)
	_exigir(
		_MINIMO_DA_JUSTIFICATIVA <= len(justificativa) <= _MAXIMO_DA_JUSTIFICATIVA,
		f"A justificativa do cancelamento deve ter de {_MINIMO_DA_JUSTIFICATIVA} a {_MAXIMO_DA_JUSTIFICATIVA} "
		f"caracteres, e tem {len(justificativa)}",
	)
	conferir_fuso(dados.momento, "momento")
	emitente = ler_identificador_dps(dados.id_dps, leiaute=_LEIAUTE)
	autor = "CNPJAutor" if emitente.tipo_inscricao == TIPO_INSCRICAO_CNPJ else "CPFAutor"

	return {
		"pedRegEvento": {
			"@xmlns": NAMESPACE_NFSE,
			"@versao": _LEIAUTE.value,
			"infPedReg": {
				"@Id": f"PRE{dados.chave}{EVENTO_CANCELAMENTO}",
				"tpAmb": dados.ambiente,
				"verAplic": versao,
				"dhEvento": dados.momento.isoformat(timespec="seconds"),
				autor: emitente.inscricao_federal,
				"chNFSe": dados.chave,
				f"e{EVENTO_CANCELAMENTO}": {
					"xDesc": "Cancelamento de NFS-e",
					"cMotivo": dados.motivo,
					"xMotivo": justificativa,
				},
			},
		}
	}


def assinar_evento(pedido: dict, assinador: Assinador) -> dict:
	"""A árvore com `Signature` depois de `infPedReg`, no mesmo perfil da DPS. A árvore recebida não muda."""
	identificador = pedido["pedRegEvento"]["infPedReg"]["@Id"]
	material = assinador.assinar(para_xml(pedido).encode("utf-8"), identificador)

	return {"pedRegEvento": {**pedido["pedRegEvento"], **montar_signature(identificador, material)}}


def tipo_do_pedido(pedido: dict) -> str:
	"""As 6 últimas posições do identificador (`TSIdPedRegEvt`)."""
	return pedido["pedRegEvento"]["infPedReg"]["@Id"][-6:]
