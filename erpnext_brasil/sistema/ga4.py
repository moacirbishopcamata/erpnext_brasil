# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Acessos ao sistema no formato do Google Analytics 4 (Measurement Protocol).

O que sai daqui é o **tipo de tela**, nunca o registro aberto: a rota do Desk traz nome de cliente, número de nota e
filtro, e isso não pode ir para terceiro. Por isso a rota é reconstruída com o que se conhece, em vez de limpa do que
se reconhece como sensível.

Fonte: https://developers.google.com/analytics/devguides/collection/protocol/ga4/reference (lida em 2026-12-22):
até 25 eventos por pedido, `client_id` obrigatório (dois números positivos unidos por ponto), valor de parâmetro com até
100 caracteres e evento de no máximo 72 horas atrás. Sem `session_id`: a mesma documentação pede para não o inventar no
servidor.
"""

import hashlib
import hmac
from collections.abc import Iterable, Iterator
from urllib.parse import quote

__all__ = ["EVENTOS_POR_PEDIDO", "corpos_dos_acessos", "identificador_anonimo", "tela_da_rota"]

EVENTOS_POR_PEDIDO = 25
TAMANHO_DO_VALOR = 100

# Nestas rotas, o segundo pedaço é o nome do DocType ou do relatório. Nas outras pode ser nome dado por usuário.
COM_NOME_DO_OBJETO = frozenset({"Form", "List", "Report", "Tree", "print", "query-report"})

ENDERECO = "https://desk.invalid/"
"""Domínio reservado (RFC 2606): o relatório de páginas exige um endereço, e o do site não precisa ir."""


def tela_da_rota(rota: str | None) -> str | None:
	"""`List/Sales Invoice/List` vira `List/Sales Invoice`; `Form/Customer/Fulano` vira `Form/Customer`."""
	partes = [parte.strip() for parte in (rota or "").split("?")[0].split("#")[0].split("/")]

	if not partes[0]:
		return None

	if partes[0] in COM_NOME_DO_OBJETO and len(partes) > 1 and partes[1]:
		return f"{partes[0]}/{partes[1]}"[:TAMANHO_DO_VALOR]

	return partes[0][:TAMANHO_DO_VALOR]


def identificador_anonimo(usuario: str, segredo: str) -> str:
	"""O mesmo usuário dá sempre o mesmo número, e do número não se chega ao usuário sem o segredo."""
	resumo = hmac.new(segredo.encode(), usuario.encode(), hashlib.sha256).digest()

	return ".".join(str(int.from_bytes(resumo[i : i + 4], "big") or 1) for i in (0, 4))


def corpos_dos_acessos(acessos: Iterable[tuple[str, str, float]], segredo: str) -> Iterator[dict]:
	"""Um corpo por pedido, a partir de `(usuário, rota, instante em segundos Unix)`."""
	por_usuario: dict[str, list[dict]] = {}

	for usuario, rota, instante in acessos:
		tela = tela_da_rota(rota)

		if not usuario or not tela:
			continue

		por_usuario.setdefault(usuario, []).append(
			{
				"name": "page_view",
				"params": {
					"page_title": tela,
					"page_location": ENDERECO + quote(tela),
					"timestamp_micros": int(instante * 1_000_000),
				},
			}
		)

	for usuario, eventos in por_usuario.items():
		for i in range(0, len(eventos), EVENTOS_POR_PEDIDO):
			yield {
				"client_id": identificador_anonimo(usuario, segredo),
				"consent": {"ad_user_data": "DENIED", "ad_personalization": "DENIED"},
				"events": eventos[i : i + EVENTOS_POR_PEDIDO],
			}
