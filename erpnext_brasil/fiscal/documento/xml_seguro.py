# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leitura única de XML que vem de fora: nota de fornecedor, resposta da SEFAZ, retorno do eSocial.

O XML de terceiro pode declarar entidades que leem arquivo do servidor, buscam endereço na rede ou se multiplicam até
esgotar a memória (RT-05 da revisão total). Nenhum documento fiscal usa DTD, então a presença de uma já é recusa.
"""

__all__ = ["ler_xml"]


def ler_xml(bruto: bytes):
	"""A raiz do XML. Levanta `etree.XMLSyntaxError` para XML malformado ou com DTD, como o `lxml` já fazia."""
	from lxml import etree

	leitor = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
	raiz = etree.fromstring(bruto, leitor)

	if raiz.getroottree().docinfo.internalDTD is not None:
		raise etree.XMLSyntaxError("o documento declara DTD, que nenhum documento fiscal usa", 0, 1, 1)

	return raiz
