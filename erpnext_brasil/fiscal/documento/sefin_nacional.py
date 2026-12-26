# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O contrato REST da Sefin Nacional: endereços, corpo do envio e leitura das respostas.

Fontes, e quanto vale cada uma
------------------------------
- **Oficial**: as rotas e a resposta síncrona (Manual dos Contribuintes, API v1.2, itens 1.3 a 1.5); os endereços (página
  *APIs - Produção e Produção Restrita*, modificada em 18/12/2026, lida em 2026-12-26); GZip com Base64 (Manual Integrado
  v1.00.02, item 6.1.3).
- **De terceiros**: os **nomes dos campos do JSON** e a forma da lista de erros. O Swagger que os define só abre com
  certificado digital. Foram comparadas, em 2026-12-26, bibliotecas abertas independentes (`Gomes343/PyNFSeNacional`,
  `caioagiani/nfse-br`, `mendesalexandre/php-nfse-nacional`); as três usam os mesmos nomes. A homologação confirma.
  A lista `eventos` com `arquivoXml` foi comparada em `Gomes343/PyNFSeNacional`, `GustavoOta/dfe` e `nfewizard-org/nfewizard-io`.

Na dúvida, incerto
------------------
Só é autorizada a nota cujo XML veio, abre e é da DPS enviada; só é rejeição o HTTP 4xx com erro legível. O resto vira
`DesfechoIncerto`: afirmar sem prova deixaria uma nota na Sefin e nenhuma aqui, ou o contrário.

Funções puras: nenhuma dependência do Frappe nem de rede.
"""

import base64
import binascii
import gzip
import io
import json
import re
import zlib
from datetime import datetime

from erpnext_brasil.fiscal.documento.dps import NAMESPACE_NFSE
from erpnext_brasil.fiscal.documento.porta_nfse import (
	DesfechoIncerto,
	ErroSefin,
	EventoRegistrado,
	NadaEnviado,
	NfseAutorizada,
	RespostaDps,
	RespostaEvento,
	SefinRecusou,
)
from erpnext_brasil.fiscal.documento.xml_seguro import ler_xml
from erpnext_brasil.fiscal.leiaute_nfse import LeiauteNfse

__all__ = [
	"HOMOLOGACAO",
	"PRODUCAO",
	"compactar",
	"corpo_da_dps",
	"corpo_do_evento",
	"descompactar",
	"ler_consulta_do_evento",
	"ler_consulta_dps",
	"ler_consulta_nfse",
	"ler_resposta_da_dps",
	"ler_resposta_do_evento",
	"rota_da_dps",
	"rota_da_nfse",
	"rota_de_envio",
	"rota_de_eventos",
	"rota_do_evento",
]

PRODUCAO = "1"
HOMOLOGACAO = "2"
"""Os valores de `tpAmb`. Homologação, aqui, é o ambiente que o portal chama de Produção Restrita."""

_ENDERECOS = {
	PRODUCAO: "https://sefin.nfse.gov.br/v2",
	HOMOLOGACAO: "https://sefin.producaorestrita.nfse.gov.br/API/SefinNacional",
}
"""Só os do leiaute 1.02, o único que o app monta: o endereço antigo de produção recusa a versão nova."""

_CHAVE = re.compile(r"[0-9A-Z]{50}")
_TIPO = re.compile(r"[0-9]{6}")
_ID_DPS = re.compile(r"DPS[0-9A-Z]{42}")
_MAXIMO_DESCOMPACTADO = 10 * 1024 * 1024
"""Escolha do projeto: uma nota tem dezenas de KB, e um GZip pequeno pode se expandir até esgotar a memória."""

_NFSE = f"{{{NAMESPACE_NFSE}}}"


def _base(ambiente: str) -> str:
	if ambiente not in _ENDERECOS:
		raise NadaEnviado(f"O ambiente da NFS-e deve ser 1 ou 2, recebido {ambiente!r}")

	return _ENDERECOS[ambiente]


def _exigir_formato(padrao: re.Pattern, valor: str, nome: str) -> str:
	"""O valor vai na URL: fora do formato, mudaria a rota."""
	if not padrao.fullmatch(valor or ""):
		raise NadaEnviado(f"{nome} fora do formato: {valor!r}")

	return valor


def rota_de_envio(ambiente: str) -> str:
	return f"{_base(ambiente)}/nfse"


def rota_da_nfse(ambiente: str, chave: str) -> str:
	return f"{_base(ambiente)}/nfse/{_exigir_formato(_CHAVE, chave, 'Chave da NFS-e')}"


def rota_da_dps(ambiente: str, id_dps: str) -> str:
	return f"{_base(ambiente)}/dps/{_exigir_formato(_ID_DPS, id_dps, 'Identificador da DPS')}"


def rota_de_eventos(ambiente: str, chave: str) -> str:
	return f"{rota_da_nfse(ambiente, chave)}/eventos"


def rota_do_evento(ambiente: str, chave: str, tipo: str) -> str:
	"""O primeiro evento desse tipo na nota. O cancelamento só ocorre uma vez (`nSeqEvento` 001 no XSD)."""
	return f"{rota_de_eventos(ambiente, chave)}/{_exigir_formato(_TIPO, tipo, 'Tipo do evento')}/1"


def compactar(xml: str) -> str:
	# `mtime=0`: a mesma DPS produz sempre o mesmo corpo.
	return base64.b64encode(gzip.compress(xml.encode("utf-8"), mtime=0)).decode("ascii")


def descompactar(texto: str) -> str:
	"""O inverso de `compactar`. Levanta `ValueError` se o conteúdo não abre ou passa do limite."""
	try:
		with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(texto, validate=True))) as arquivo:
			xml = arquivo.read(_MAXIMO_DESCOMPACTADO + 1)
	except (binascii.Error, OSError, EOFError, zlib.error) as erro:
		raise ValueError("o conteúdo não é GZip em Base64") from erro

	if len(xml) > _MAXIMO_DESCOMPACTADO:
		raise ValueError("o conteúdo descompactado passa do limite")

	return xml.decode("utf-8")


def corpo_da_dps(dps: dict, xml: str, ambiente: str) -> dict:
	"""O JSON do envio. Recusa a DPS que a Sefin não poderia aceitar neste ambiente."""
	raiz = dps["DPS"]

	if "Signature" not in raiz:
		raise NadaEnviado("A DPS não está assinada (E0717)")

	if raiz["@versao"] != LeiauteNfse.V1_02.value:
		raise NadaEnviado(f"Este endereço só recebe o leiaute 1.02, e a DPS está no {raiz['@versao']}")

	# Uma DPS de teste em produção viraria nota de verdade.
	if raiz["infDPS"]["tpAmb"] != ambiente:
		raise NadaEnviado(f"A DPS é do ambiente {raiz['infDPS']['tpAmb']}, e o envio, do {ambiente}")

	return {"dpsXmlGZipB64": compactar(xml)}


def corpo_do_evento(pedido: dict, xml: str, chave: str, ambiente: str) -> dict:
	raiz = pedido["pedRegEvento"]

	if "Signature" not in raiz:
		raise NadaEnviado("O pedido de evento não está assinado")

	if raiz["infPedReg"]["chNFSe"] != chave:
		raise NadaEnviado("O pedido de evento é de outra NFS-e")

	if raiz["infPedReg"]["tpAmb"] != ambiente:
		raise NadaEnviado(
			f"O pedido de evento é do ambiente {raiz['infPedReg']['tpAmb']}, e o envio, do {ambiente}"
		)

	return {"pedidoRegistroEventoXmlGZipB64": compactar(xml)}


def _objeto(corpo: bytes) -> dict | None:
	"""O corpo como objeto JSON, ou `None`: um intermediário responde página HTML."""
	try:
		dados = json.loads(corpo)
	except ValueError:
		return None

	return dados if isinstance(dados, dict) else None


def _mensagens(dados: dict, *nomes: str) -> tuple[ErroSefin, ...]:
	"""Os erros ou alertas. Vêm em lista ou em objeto único, com inicial maiúscula ou não, conforme a rota."""
	brutos = next((dados[nome] for nome in nomes if dados.get(nome)), [])
	mensagens = []

	for bruto in brutos if isinstance(brutos, list) else [brutos]:
		if not isinstance(bruto, dict):
			continue

		campos = {str(nome).lower(): str(valor).strip() for nome, valor in bruto.items() if valor}
		mensagem = ErroSefin(
			campos.get("codigo", ""),
			campos.get("descricao") or campos.get("mensagem", ""),
			campos.get("complemento", ""),
		)

		if mensagem.codigo or mensagem.descricao:
			mensagens.append(mensagem)

	return tuple(mensagens)


def _erros(dados: dict) -> tuple[ErroSefin, ...]:
	return _mensagens(dados, "erros", "erro")


def _foi_barrada(status: int) -> bool:
	"""3xx e 4xx: ninguém processou o pedido. O 408 fica de fora, porque quem desistiu de esperar pode ter recebido."""
	return 300 <= status < 500 and status != 408


def _sem_decisao(status: int, erros: tuple[ErroSefin, ...] = ()) -> Exception:
	"""A exceção de uma resposta que não decide: sem documento e sem erro legível, ou com erro num HTTP 5xx."""
	if status in (401, 403):
		return SefinRecusou(
			f"A Sefin recusou o acesso (HTTP {status}). Confira se o certificado é válido e é da empresa"
		)

	if status == 429:
		return SefinRecusou("A Sefin limitou o número de requisições (HTTP 429). Aguarde e tente de novo")

	if _foi_barrada(status):
		return SefinRecusou(f"A Sefin não aceitou a requisição (HTTP {status})")

	detalhe = f": {'; '.join(map(str, erros))}" if erros else ""

	return DesfechoIncerto(f"A Sefin respondeu HTTP {status} sem dizer o que houve com o pedido{detalhe}")


def _texto(raiz, caminho: str) -> str:
	return (raiz.findtext("/".join(f"{_NFSE}{tag}" for tag in caminho.split("/"))) or "").strip()


def _abrir(compactado) -> tuple[str, object]:
	from lxml import etree

	try:
		xml = descompactar(compactado)

		return xml, ler_xml(xml.encode("utf-8"))
	except (TypeError, ValueError, etree.XMLSyntaxError) as erro:
		raise DesfechoIncerto("A Sefin devolveu um documento que não abre") from erro


def _ler_nota(compactado) -> NfseAutorizada:
	xml, raiz = _abrir(compactado)
	informacoes = raiz.find(f"{_NFSE}infNFSe")
	dps = raiz.find(f"{_NFSE}infNFSe/{_NFSE}DPS/{_NFSE}infDPS")

	if raiz.tag != f"{_NFSE}NFSe" or informacoes is None or dps is None:
		raise DesfechoIncerto("A Sefin devolveu um documento que não é uma NFS-e")

	chave = (informacoes.get("Id") or "").removeprefix("NFS")

	try:
		processada_em = datetime.fromisoformat(_texto(informacoes, "dhProc"))
	except ValueError as erro:
		raise DesfechoIncerto("A NFS-e devolvida não traz a data de processamento") from erro

	if not _CHAVE.fullmatch(chave):
		raise DesfechoIncerto("A NFS-e devolvida não traz a chave de acesso")

	return NfseAutorizada(chave=chave, id_dps=dps.get("Id") or "", processada_em=processada_em, xml=xml)


def ler_resposta_da_dps(status: int, corpo: bytes, id_dps: str) -> RespostaDps:
	"""A decisão sobre a DPS enviada, ou a exceção do desfecho que não é decisão."""
	dados = _objeto(corpo) or {}

	if 200 <= status < 300 and dados.get("nfseXmlGZipB64"):
		nota = _ler_nota(dados["nfseXmlGZipB64"])

		if nota.id_dps != id_dps:
			raise DesfechoIncerto(f"A Sefin devolveu a NFS-e de outra DPS ({nota.id_dps})")

		return RespostaDps(nota=nota, alertas=_mensagens(dados, "alertas"))

	erros = _erros(dados)

	if erros and _foi_barrada(status):
		return RespostaDps(erros=erros)

	raise _sem_decisao(status, erros)


def _ler_evento(compactado, chave: str, tipo: str) -> EventoRegistrado:
	xml, raiz = _abrir(compactado)
	informacoes = raiz.find(f"{_NFSE}infEvento")
	pedido = raiz.find("/".join(f"{_NFSE}{tag}" for tag in ("infEvento", "pedRegEvento", "infPedReg")))

	if (
		raiz.tag != f"{_NFSE}evento"
		or pedido is None
		or _texto(pedido, "chNFSe") != chave
		or pedido.find(f"{_NFSE}e{tipo}") is None
	):
		raise DesfechoIncerto(f"A Sefin devolveu um documento que não é o evento {tipo} desta NFS-e")

	try:
		registrado_em = datetime.fromisoformat(_texto(informacoes, "dhProc"))
	except ValueError as erro:
		raise DesfechoIncerto("O evento devolvido não traz a data do registro") from erro

	if not informacoes.get("Id"):
		raise DesfechoIncerto("O evento devolvido não traz o identificador")

	return EventoRegistrado(identificador=informacoes.get("Id"), registrado_em=registrado_em, xml=xml)


def ler_resposta_do_evento(status: int, corpo: bytes, chave: str, tipo: str) -> RespostaEvento:
	dados = _objeto(corpo) or {}

	if 200 <= status < 300 and dados.get("eventoXmlGZipB64"):
		return RespostaEvento(evento=_ler_evento(dados["eventoXmlGZipB64"], chave, tipo))

	erros = _erros(dados)

	if erros and _foi_barrada(status):
		return RespostaEvento(erros=erros)

	raise _sem_decisao(status, erros)


def _nao_existe(status: int, dados: dict | None) -> bool:
	"""404 **com** corpo JSON é a Sefin dizendo que não há; sem ele, pode ser só um endereço errado."""
	return status == 404 and dados is not None


def _consulta_sem_resposta(status: int, dados: dict | None) -> Exception:
	erros = _erros(dados or {})

	if erros and _foi_barrada(status):
		return SefinRecusou("; ".join(map(str, erros)))

	return _sem_decisao(status, erros)


def ler_consulta_nfse(status: int, corpo: bytes, chave: str) -> NfseAutorizada | None:
	dados = _objeto(corpo)

	if _nao_existe(status, dados):
		return None

	if status == 200 and dados and dados.get("nfseXmlGZipB64"):
		nota = _ler_nota(dados["nfseXmlGZipB64"])

		if nota.chave != chave:
			raise DesfechoIncerto(f"A Sefin devolveu outra NFS-e ({nota.chave})")

		return nota

	raise _consulta_sem_resposta(status, dados)


def ler_consulta_dps(status: int, corpo: bytes) -> str | None:
	dados = _objeto(corpo)

	if _nao_existe(status, dados):
		return None

	chave = str((dados or {}).get("chaveAcesso") or "")

	if status == 200 and _CHAVE.fullmatch(chave):
		return chave

	raise _consulta_sem_resposta(status, dados)


def _sem_a_camada_extra(texto: str) -> str:
	"""Na consulta, o GZip em Base64 pode vir codificado em Base64 outra vez."""
	try:
		interno = base64.b64decode(texto, validate=True)
	except (TypeError, ValueError) as erro:
		raise DesfechoIncerto("A Sefin devolveu um evento que não abre") from erro

	return texto if interno.startswith(b"\x1f\x8b") else interno.decode("ascii", "replace")


def ler_consulta_do_evento(status: int, corpo: bytes, chave: str, tipo: str) -> EventoRegistrado | None:
	dados = _objeto(corpo)

	if _nao_existe(status, dados):
		return None

	eventos = (dados or {}).get("eventos")

	if status == 200 and eventos == []:
		return None

	if status == 200 and isinstance(eventos, list) and isinstance(eventos[0], dict):
		return _ler_evento(_sem_a_camada_extra(eventos[0].get("arquivoXml")), chave, tipo)

	raise _consulta_sem_resposta(status, dados)
