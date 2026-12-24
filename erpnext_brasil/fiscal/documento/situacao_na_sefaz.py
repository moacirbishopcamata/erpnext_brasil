# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Consulta da situação de um documento pela chave: o pedido e a leitura da resposta, para NF-e, NFC-e, CT-e e MDF-e.

É o que permite repetir uma operação sem duplicá-la: a resposta que se perdeu na rede continua na SEFAZ, com o protocolo.

Fontes (secundárias: os XSD do Fisco nas cópias do `nfephp-org`, lidos em 23/12/2026):

- `leiauteConsSitNFe_v4.00.xsd`: `retConsSitNFe` com `cStat`, `protNFe` opcional e `procEventoNFe` de 0 a n;
- `consSitCTeTiposBasico_v4.00.xsd` e `consSitMDFeTiposBasico_v3.00.xsd`: a mesma forma, com `CTe` e `MDFe` no nome;
- `sped-cte` e `sped-mdfe`, `Tools::sefazConsultaChave`: o pedido vai em texto, e não compactado como na autorização.

O leiaute não garante que a SEFAZ devolva o `procEvento`: ele é opcional. Quem chama trata a ausência.

Há dois `cStat`. O de fora é a situação **atual**; o de dentro do protocolo é o da autorização original e continua 100
numa nota cancelada. Vale o de fora.
"""

from datetime import datetime

from erpnext_brasil.fiscal.documento.chave_acesso import validar_chave
from erpnext_brasil.fiscal.documento.porta import EventoNaSefaz, ResultadoConsulta
from erpnext_brasil.fiscal.documento.resposta_sefaz import RespostaSefazInvalida
from erpnext_brasil.fiscal.documento.xml_seguro import ler_xml

__all__ = ["interpretar_situacao", "montar_pedido_de_situacao"]

_PEDIDO = {"57": ("CTe", "cte", "4.00"), "58": ("MDFe", "mdfe", "3.00")}
"""Modelo → sufixo dos elementos, portal do namespace e versão. O da NF-e continua em `consulta.montar_cons_sit_nfe`."""


def montar_pedido_de_situacao(chave_acesso: str, modelo: str, ambiente: str) -> dict:
	"""O `consSitCTe` ou o `consSitMDFe`."""
	sufixo, portal, versao = _PEDIDO[modelo]

	return {
		f"consSit{sufixo}": {
			"@xmlns": f"http://www.portalfiscal.inf.br/{portal}",
			"@versao": versao,
			"tpAmb": ambiente,
			"xServ": "CONSULTAR",
			f"ch{sufixo}": validar_chave(chave_acesso),
		}
	}


def _filho(no, nome: str):
	achados = no.xpath(f"*[local-name()='{nome}']") if no is not None else []

	return achados[0] if achados else None


def _texto(no, nome: str) -> str:
	filho = _filho(no, nome)

	return (filho.text or "").strip() if filho is not None else ""


def _data(valor: str) -> datetime | None:
	try:
		return datetime.fromisoformat(valor) if valor else None
	except ValueError as e:
		raise RespostaSefazInvalida(f"Data inválida na consulta: {valor!r}") from e


def _evento(ret) -> EventoNaSefaz:
	inf = _filho(ret, "infEvento")
	sequencia = _texto(inf, "nSeqEvento")

	return EventoNaSefaz(
		tipo=_texto(inf, "tpEvento"),
		sequencia=int(sequencia) if sequencia.isdigit() else 1,
		protocolo=_texto(inf, "nProt"),
		codigo=_texto(inf, "cStat"),
		mensagem=_texto(inf, "xMotivo"),
		registrado_em=_data(_texto(inf, "dhRegEvento")),
	)


def interpretar_situacao(resposta: str | bytes, chave_acesso: str) -> ResultadoConsulta:
	"""Lê o `retConsSit…`, com ou sem o envelope SOAP em volta.

	Protocolo de outra chave é recusado: gravá-lo ligaria a este documento a autorização de outro.
	"""
	from lxml import etree

	try:
		raiz = ler_xml(resposta.encode("utf-8") if isinstance(resposta, str) else resposta)
	except etree.XMLSyntaxError as e:
		raise RespostaSefazInvalida(f"Resposta da consulta não é XML válido: {e}") from e

	if _filho(raiz, "cStat") is None:
		achados = raiz.xpath(".//*[starts-with(local-name(), 'retConsSit')]")
		raiz = achados[0] if achados else raiz

	codigo = _texto(raiz, "cStat")

	if not codigo:
		raise RespostaSefazInvalida("Resposta sem cStat: não é o retorno da consulta de situação")

	protocolos = raiz.xpath("*[starts-with(local-name(), 'prot')]/*[local-name()='infProt']")
	protocolo = protocolos[0] if protocolos else None

	for nome in ("chNFe", "chCTe", "chMDFe"):
		outra = _texto(protocolo, nome)

		if outra and outra != chave_acesso:
			raise RespostaSefazInvalida(f"A SEFAZ respondeu pela chave {outra}, e não por {chave_acesso}")

	eventos = raiz.xpath(
		"*[starts-with(local-name(), 'procEvento')]//*[starts-with(local-name(), 'retEvento')]"
		"[*[local-name()='infEvento']]"
	)

	return ResultadoConsulta(
		codigo=codigo,
		mensagem=_texto(raiz, "xMotivo"),
		estado_sefaz=codigo,
		protocolo=_texto(protocolo, "nProt"),
		recebido_em=_data(_texto(protocolo, "dhRecbto")),
		eventos=tuple(evento for evento in map(_evento, eventos) if evento.protocolo),
	)
