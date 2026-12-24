# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida eventos e inutilização contra o XSD oficial, com o texto como o usuário o digita.

    python -X utf8 scripts/conferir_eventos_no_xsd.py

Lê os XSD dos pacotes `sped-nfe`, `sped-cte` e `sped-mdfe` direto para a memória. Precisa de rede, e por isso não faz parte da
suíte. Sai com 1 se algum exemplo for inválido e com 2 se o XSD não puder ser baixado.
"""

import sys
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.evento import (
	montar_evento_cancelamento,
	montar_evento_cancelamento_por_substituicao,
	montar_evento_correcao,
)
from erpnext_brasil.fiscal.documento.evento_cte import montar_evento_cancelamento_cte
from erpnext_brasil.fiscal.documento.evento_mdfe import montar_evento_cancelamento_mdfe
from erpnext_brasil.fiscal.documento.inutilizacao import montar_inutilizacao
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from scripts.conferir_compra_publica_no_xsd import _esquema
from scripts.conferir_transporte_no_xsd import CTE, MDFE

NFE = "https://raw.githubusercontent.com/nfephp-org/sped-nfe/master/schemes/PL_010_V1.30/"
CNPJ, QUANDO, PROTOCOLO = "11222333000181", "2026-12-24T10:00:00-03:00", "135260000000001"
TEXTO = "Valor digitado errado –\no cliente pediu “outro” item…\n\n"


def _chave(modelo: str, numero: str = "1") -> str:
	return montar_chave("35", "2612", CNPJ, modelo, "1", numero, "1", "12345678")


def _casos() -> list[tuple[str, dict, str, str, str]]:
	"""Nome, árvore, arquivo do XSD, origem e o elemento conferido (CT-e e MDF-e têm um XSD por `detEvento`)."""
	autor = (CNPJ, QUANDO)
	nfce = (_chave("65"), PROTOCOLO, TEXTO, _chave("65", "2"))

	return [
		(
			"NF-e, cancelamento",
			montar_evento_cancelamento(_chave("55"), PROTOCOLO, TEXTO, *autor),
			"eventoCancNFe_v1.00.xsd",
			NFE,
			"",
		),
		("NF-e, correção", montar_evento_correcao(_chave("55"), TEXTO, *autor), "CCe_v1.00.xsd", NFE, ""),
		(
			"NFC-e, substituição",
			montar_evento_cancelamento_por_substituicao(*nfce, *autor),
			"eventoCancSubst_v1.00.xsd",
			NFE,
			"",
		),
		(
			"NF-e, inutilização",
			montar_inutilizacao("35", "26", CNPJ, "55", "1", "5", "6", TEXTO),
			"inutNFe_v4.00.xsd",
			NFE,
			"",
		),
		(
			"CT-e, cancelamento",
			montar_evento_cancelamento_cte(_chave("57"), PROTOCOLO, TEXTO, *autor),
			"evCancCTe_v4.00.xsd",
			CTE,
			"evCancCTe",
		),
		(
			"MDF-e, cancelamento",
			montar_evento_cancelamento_mdfe(_chave("58"), PROTOCOLO, TEXTO, *autor),
			"evCancMDFe_v3.00.xsd",
			MDFE,
			"evCancMDFe",
		),
	]


def main() -> int:
	invalidos = 0

	for caso, arvore, arquivo, origem, elemento in _casos():
		raiz = etree.fromstring(para_xml(arvore).encode("utf-8"))
		alvo = raiz if not elemento else etree.fromstring(etree.tostring(raiz.find(f".//{{*}}{elemento}")))
		esquema = _esquema(arquivo, origem)
		esquema.validate(alvo)
		erros = [erro.message for erro in esquema.error_log if "Signature" not in erro.message]
		invalidos += bool(erros)
		print(f"{'INVÁLIDO' if erros else 'ok      '} {caso}")

		for erro in erros:
			print(f"         {erro[:220]}")

	return 1 if invalidos else 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except OSError as erro:
		print(f"Não foi possível baixar o XSD, nada foi conferido: {erro}", file=sys.stderr)
		sys.exit(2)
