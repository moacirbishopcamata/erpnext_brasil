# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Fala com a Sefin Nacional por REST, com o certificado A1 da empresa no TLS mútuo.

Implementa a porta `TransporteNfse`. O contrato (endereços, JSON, leitura) é de `fiscal/documento/sefin_nacional.py`; aqui
ficam a conexão, o ciclo de vida da chave em disco (`ArquivosTls`) e a tradução das falhas de rede.

**Nunca repete sozinho.** Uma queda depois do envio não diz se a nota foi gerada; quem decide é quem chama, consultando.

As mensagens de erro levam só o **tipo** da falha de rede. O certificado, a senha e o corpo, que tem dados do tomador, não
entram nelas.

Não importa `frappe`, como os outros transportes: recebe o certificado pronto e se testa sem bench.
"""

import socket
import ssl

from erpnext_brasil.fiscal.documento.evento_nfse import tipo_do_pedido
from erpnext_brasil.fiscal.documento.porta_nfse import (
	DesfechoIncerto,
	EventoRegistrado,
	NadaEnviado,
	NfseAutorizada,
	RespostaDps,
	RespostaEvento,
	SefinRecusou,
)
from erpnext_brasil.fiscal.documento.sefin_nacional import (
	corpo_da_dps,
	corpo_do_evento,
	ler_consulta_do_evento,
	ler_consulta_dps,
	ler_consulta_nfse,
	ler_resposta_da_dps,
	ler_resposta_do_evento,
	rota_da_dps,
	rota_da_nfse,
	rota_de_envio,
	rota_de_eventos,
	rota_do_evento,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.integracao.assinador_local import carregar_certificado
from erpnext_brasil.integracao.tls_certificado import ArquivosTls

__all__ = ["TransporteSefinNacional"]

_ESPERA = (10, 60)
"""Segundos para conectar e para responder. Escolha do projeto: a emissão é síncrona, e a Sefin não publica prazo."""


def _causas(erro: BaseException):
	"""O erro e o que está por baixo dele: `requests` embrulha `urllib3`, que embrulha `ssl`."""
	vistos = []
	pendentes = [erro]

	while pendentes:
		atual = pendentes.pop(0)

		if isinstance(atual, BaseException) and all(atual is not visto for visto in vistos):
			vistos.append(atual)
			pendentes += [*atual.args, getattr(atual, "reason", None), atual.__cause__, atual.__context__]

	return vistos


def _traduzir(erro: Exception) -> Exception:
	"""O desfecho de uma falha de rede. O que não se prova que ficou aqui conta como enviado."""
	from requests import ConnectTimeout

	causas = _causas(erro)
	tipo = type(erro).__name__

	if any(isinstance(causa, ssl.SSLCertVerificationError) for causa in causas):
		return NadaEnviado("O certificado do servidor da Sefin não pôde ser verificado; nada foi enviado")

	if any(isinstance(causa, ssl.SSLError) and "ALERT" in (causa.reason or "") for causa in causas):
		return SefinRecusou("A Sefin recusou a conexão segura. Confira se o certificado da empresa é aceito")

	if any(isinstance(causa, (ConnectTimeout, ConnectionRefusedError, socket.gaierror)) for causa in causas):
		return NadaEnviado(f"Não foi possível conectar à Sefin ({tipo}); nada foi enviado")

	# No TLS 1.3 a recusa do certificado da empresa pode chegar assim, como simples queda.
	return DesfechoIncerto(
		f"A conexão com a Sefin caiu depois do envio ({tipo}). Se persistir, confira o certificado da empresa"
	)


class TransporteSefinNacional:
	"""Use com `with`: a chave privada fica em disco só enquanto ele durar."""

	def __init__(self, pfx: bytes, senha: str, ambiente: str, sessao=None):
		"""`ambiente` é o `tpAmb`: 1 produção, 2 produção restrita. A senha é usada aqui e não fica no objeto."""
		rota_de_envio(ambiente)
		self._ambiente = ambiente
		self._tls = ArquivosTls(*carregar_certificado(pfx, senha))
		self._sessao = sessao
		self._sessao_e_minha = sessao is None

	def __enter__(self) -> "TransporteSefinNacional":
		self._tls.preparar()

		return self

	def __exit__(self, *_exc) -> None:
		self.fechar()

	def fechar(self) -> None:
		"""Apaga a chave do disco e encerra a conexão. Obrigatório se a classe não for usada com `with`."""
		self._tls.fechar()

		if self._sessao_e_minha and self._sessao is not None:
			self._sessao.close()
			self._sessao = None

	def enviar_dps(self, dps: dict) -> RespostaDps:
		corpo = corpo_da_dps(dps, para_xml(dps, declaracao=True), self._ambiente)
		status, resposta = self._pedir("POST", rota_de_envio(self._ambiente), corpo)

		return ler_resposta_da_dps(status, resposta, dps["DPS"]["infDPS"]["@Id"])

	def consultar_nfse(self, chave: str) -> NfseAutorizada | None:
		return ler_consulta_nfse(*self._pedir("GET", rota_da_nfse(self._ambiente, chave)), chave)

	def consultar_dps(self, id_dps: str) -> str | None:
		return ler_consulta_dps(*self._pedir("GET", rota_da_dps(self._ambiente, id_dps)))

	def enviar_evento(self, chave: str, pedido: dict) -> RespostaEvento:
		rota = rota_de_eventos(self._ambiente, chave)
		corpo = corpo_do_evento(pedido, para_xml(pedido, declaracao=True), chave, self._ambiente)

		return ler_resposta_do_evento(*self._pedir("POST", rota, corpo), chave, tipo_do_pedido(pedido))

	def consultar_evento(self, chave: str, tipo: str) -> EventoRegistrado | None:
		rota = rota_do_evento(self._ambiente, chave, tipo)

		return ler_consulta_do_evento(*self._pedir("GET", rota), chave, tipo)

	def _pedir(self, metodo: str, url: str, corpo: dict | None = None) -> tuple[int, bytes]:
		import requests

		if self._sessao is None:
			self._sessao = requests.Session()

		try:
			resposta = self._sessao.request(
				metodo,
				url,
				json=corpo,
				headers={"Accept": "application/json"},
				cert=(str(self._tls.cert), str(self._tls.chave)),
				timeout=_ESPERA,
				# Seguir um redirecionamento trocaria o POST por GET, ou levaria a nota a outro endereço.
				allow_redirects=False,
			)
		except requests.RequestException as erro:
			raise _traduzir(erro) from erro

		return resposta.status_code, resposta.content
