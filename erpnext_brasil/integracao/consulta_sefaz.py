# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Consulta da situação de um documento pela chave, no serviço do modelo dela: NF-e, NFC-e, CT-e ou MDF-e.

Função livre que recebe um `ContextoSefaz` pronto, como as de `autorizacao_sefaz.py`. Não importa `frappe`.

Estado de verificação: endereços, envelopes e leiaute vêm de fonte secundária (ver `fiscal/documento/situacao_na_sefaz`);
nada foi enviado a uma SEFAZ real.
"""

from erpnext_brasil.fiscal.codigos.uf import codigo_da_uf
from erpnext_brasil.fiscal.documento import (
	autorizadores_cte,
	autorizadores_mdfe,
	autorizadores_sefaz,
	soap,
	soap_cte,
	soap_mdfe,
)
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.consulta import montar_cons_sit_nfe
from erpnext_brasil.fiscal.documento.porta import NadaEnviado, ResultadoConsulta
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.situacao_na_sefaz import interpretar_situacao, montar_pedido_de_situacao
from erpnext_brasil.integracao.contexto_sefaz import ContextoSefaz

__all__ = ["consultar_situacao"]

MODELO_CTE = "57"
MODELO_MDFE = "58"


def consultar_situacao(chave_acesso: str, contexto: ContextoSefaz) -> ResultadoConsulta:
	"""O modelo sai da própria chave (posições 21-22): documento e serviço não podem divergir."""
	modelo = ler_chave(chave_acesso).modelo
	consultar = {MODELO_CTE: _do_cte, MODELO_MDFE: _do_mdfe}.get(modelo, _da_nfe)

	return interpretar_situacao(consultar(chave_acesso, modelo, contexto), chave_acesso)


def _ambiente(contexto: ContextoSefaz) -> str:
	return "1" if contexto.ambiente == "producao" else "2"


def _exigir(url: str | None, contexto: ContextoSefaz, modelo: str) -> str:
	if not url:
		raise NadaEnviado(
			f"Não há endereço de consulta confirmado para o modelo {modelo} na UF {contexto.uf!r} "
			f"(ambiente {contexto.ambiente!r})"
		)

	return url


def _da_nfe(chave: str, modelo: str, contexto: ContextoSefaz) -> str:
	servico = "NfeConsultaProtocolo"
	url = autorizadores_sefaz.endpoint(contexto.uf, servico, ambiente=contexto.ambiente, modelo=modelo)
	pedido = para_xml(montar_cons_sit_nfe(chave, _ambiente(contexto)))
	corpo = contexto.postar(_exigir(url, contexto, modelo), soap.montar_envelope(servico, pedido))

	return soap.extrair_resultado(corpo)


def _do_cte(chave: str, modelo: str, contexto: ContextoSefaz) -> bytes:
	url = autorizadores_cte.endpoint(contexto.uf, soap_cte.SERVICO_CONSULTA, ambiente=contexto.ambiente)
	pedido = para_xml(montar_pedido_de_situacao(chave, modelo, _ambiente(contexto)))

	return contexto.postar(
		_exigir(url, contexto, modelo),
		soap_cte.montar_envelope_consulta(pedido, codigo_da_uf(contexto.uf)),
		soap_cte.content_type_consulta(),
	)


def _do_mdfe(chave: str, modelo: str, contexto: ContextoSefaz) -> bytes:
	servico = soap_mdfe.SERVICO_CONSULTA
	url = autorizadores_mdfe.endpoint(contexto.uf, servico, ambiente=contexto.ambiente)
	pedido = para_xml(montar_pedido_de_situacao(chave, modelo, _ambiente(contexto)))

	return contexto.postar(
		_exigir(url, contexto, modelo),
		soap_mdfe.montar_envelope(servico, pedido, codigo_da_uf(contexto.uf)),
		soap_mdfe.content_type(servico),
	)
