# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida um exemplo de cada evento do eSocial contra o XSD do leiaute.

    python -X utf8 scripts/conferir_esocial_no_xsd.py

Lê os XSD de `github.com/nfephp-org/sped-esocial` direto para a memória e nada grava em
disco. Precisa de rede, e por isso não faz parte da suíte. Rode ao mexer em qualquer
`folha/esocial_s*.py` e quando o leiaute mudar.

Os exemplos levam uma assinatura fictícia: o que se confere é a estrutura, não a assinatura.
Sai com código 1 se algum exemplo for inválido e 2 se o
XSD não puder ser baixado.
"""

import sys
from functools import cache
from pathlib import Path
from urllib.request import urlopen

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.folha.esocial_assinatura import MaterialAssinatura
from erpnext_brasil.folha.esocial_evento import VERSAO_LEIAUTE
from erpnext_brasil.folha.esocial_montagem import montar_evento_assinado
from erpnext_brasil.tests.exemplos_esocial import EXEMPLOS, ID

BASE = f"https://raw.githubusercontent.com/nfephp-org/sped-esocial/master/schemes/{VERSAO_LEIAUTE}/"


class _AssinadorFicticio:
	def assinar(self, xml: bytes, id_elemento: str) -> MaterialAssinatura:
		return MaterialAssinatura(digest="AAAA", assinatura="AAAA", certificado="AAAA")


@cache
def _baixar(nome: str) -> bytes:
	with urlopen(BASE + nome, timeout=60) as resposta:
		return resposta.read()


class _EmMemoria(etree.Resolver):
	def resolve(self, url, _id, contexto):
		return self.resolve_string(_baixar(url.rsplit("/", 1)[-1]), contexto, base_url=url)


def _esquema(elemento: str) -> etree.XMLSchema:
	leitor = etree.XMLParser(no_network=True)
	leitor.resolvers.add(_EmMemoria())
	arquivo = f"{elemento}.xsd"

	return etree.XMLSchema(etree.fromstring(_baixar(arquivo), leitor, base_url=f"mem:///{arquivo}"))


def main() -> int:
	invalidos = 0

	for elemento, montadores in EXEMPLOS.items():
		esquema = _esquema(elemento)

		for montar in montadores:
			xml = montar_evento_assinado(montar(), ID, _AssinadorFicticio())
			valido = esquema.validate(etree.fromstring(xml.encode("utf-8")))
			print(f"{'ok      ' if valido else 'INVÁLIDO'} {elemento}")

			if not valido:
				invalidos += 1

				for erro in esquema.error_log:
					print(f"         linha {erro.line}: {erro.message}")

	return 1 if invalidos else 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except OSError as erro:
		print(f"Não foi possível baixar o XSD, nada foi conferido: {erro}", file=sys.stderr)
		sys.exit(2)
