# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Objeto de valor: para qual SEFAZ, em qual ambiente, com qual TLS já preparado.

`uf`/`ambiente`/sessão HTTP/arquivo de certificado/arquivo de chave sempre viajam juntos
entre `autorizacao_sefaz.py`, `eventos_sefaz.py` e `inutilizacao_sefaz.py` — não são
dado de uma chamada específica (isso é `documento`/`chave_acesso`/`evento`), são "com
quem e como estamos falando" durante toda a vida da conexão. Os três módulos repetiam os
mesmos cinco parâmetros soltos; a lista de parâmetros repetida era o próprio sinal de que
faltava este objeto (Fowler, *Replace Parameter List with Object*) — nada aqui é
impedido pelo Frappe, é módulo puro fora de qualquer `Document`.

Imutável (`frozen`): representa um TLS já preparado por `TransporteSefaz` para esta
sessão; trocar qualquer campo depois de criado significaria falar com outra SEFAZ ou
outro ambiente, não ajustar este. `TransporteSefaz` é quem monta — os módulos extraídos
só recebem e usam, nunca constroem um `ContextoSefaz` sozinhos.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from erpnext_brasil.fiscal.documento.porta import SefazSemResposta

__all__ = ["ContextoSefaz", "nao_respondeu"]


def nao_respondeu(erro: Exception) -> bool:
	"""O erro da requisição é ausência de resposta da SEFAZ, e não defeito daqui?

	Certificado recusado (`SSLError`, que em `requests` é filho de `ConnectionError`) e HTTP 4xx são defeito daqui.
	HTTP 5xx é queda, menos quando o corpo é uma falha SOAP que culpa o remetente (`Sender`): aí a requisição é que
	está errada, e nunca seria aceita.
	"""
	from requests import exceptions as http

	if isinstance(erro, http.SSLError):
		return False

	if isinstance(erro, http.HTTPError):
		corpo = erro.response.content

		return erro.response.status_code >= 500 and not (b"Fault" in corpo and b"Sender" in corpo)

	return isinstance(erro, (http.ConnectionError, http.Timeout, http.ChunkedEncodingError))


@dataclass(frozen=True)
class ContextoSefaz:
	"""`sessao_http` é injetável (padrão `requests.Session()`) pela mesma razão de
	`RepositorioClassificacao`/`Assinador`: testa a orquestração inteira sem rede."""

	uf: str
	ambiente: str
	sessao_http: object
	arquivo_cert: Path
	arquivo_chave: Path
	ao_assinar: Callable[[str], None] | None = None
	"""Recebe o XML assinado do evento antes de a requisição sair: depois, uma queda o perderia."""

	def entregar_assinado(self, xml: str) -> None:
		if self.ao_assinar is not None:
			self.ao_assinar(xml)

	def postar(
		self, url: str, envelope: str, content_type: str = "application/soap+xml; charset=utf-8"
	) -> bytes:
		"""Envia o envelope SOAP e devolve o corpo. Queda da SEFAZ vira `SefazSemResposta`; o resto sobe como veio."""
		try:
			resposta = self.sessao_http.post(
				url,
				data=envelope.encode("utf-8"),
				headers={"Content-Type": content_type},
				cert=(str(self.arquivo_cert), str(self.arquivo_chave)),
				timeout=30,
			)
			resposta.raise_for_status()
		except Exception as erro:
			if nao_respondeu(erro):
				raise SefazSemResposta(f"A SEFAZ não respondeu ({type(erro).__name__})") from erro

			raise

		return resposta.content
