# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida contra o XSD a NFC-e em contingência off-line e o cancelamento por substituição (110112).

    python -X utf8 scripts/conferir_contingencia_no_xsd.py

Precisa de rede, como `conferir_compra_publica_no_xsd.py`, de quem reusa o esquema. Mesmos códigos de saída.
"""

import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.documento.consulta_nfce import url_chave, url_qrcode
from erpnext_brasil.fiscal.documento.evento import montar_evento_cancelamento_por_substituicao
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE, NAMESPACE_NFE, TIPO_EMISSAO_OFFLINE
from erpnext_brasil.fiscal.documento.qrcode_nfce import (
	anexar_infnfesupl,
	montar_infnfesupl,
	montar_qrcode_offline,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from scripts.conferir_compra_publica_no_xsd import CNPJ, _esquema
from scripts.conferir_simples_no_xsd import _nota

# Com microssegundos, como o relógio de verdade: o XSD recusa a data que os leve.
AGORA = datetime(2027, 3, 10, 14, 30, 15, 987654, tzinfo=timezone(timedelta(hours=-3)))
AMBIENTE = "homologacao"


def _chave(nota: dict) -> str:
	return nota["NFe"]["infNFe"]["@Id"].removeprefix("NFe")


def _contingencia() -> dict:
	nota = _nota(
		"3",
		"",
		MODELO_NFCE,
		numero="43",
		emissao=AGORA,
		tipo_emissao=TIPO_EMISSAO_OFFLINE,
		contingencia_desde=AGORA,
		justificativa_contingencia="SEFAZ sem resposta na transmissão da NFC-e",
	)
	digest = "MDEyMzQ1Njc4OTAxMjM0NTY3ODk="
	url = montar_qrcode_offline(
		_chave(nota), "2", "1", "SEGREDO", url_qrcode("SP", AMBIENTE), AGORA, Decimal("1000"), digest
	)

	return anexar_infnfesupl(nota, montar_infnfesupl(url, url_chave("SP", AMBIENTE)))


def _cancelamento(primeira: str, substituta: str) -> dict:
	"""Só o `detEvento`: é o que o XSD próprio do 110112 define."""
	evento = montar_evento_cancelamento_por_substituicao(
		chave_acesso=primeira,
		protocolo="135270000000001",
		justificativa="Substituída pela nota emitida em contingência",
		chave_substituta=substituta,
		cnpj_autor=CNPJ,
		data_evento=AGORA.isoformat(timespec="seconds"),
	)

	return {"detEvento": {"@xmlns": NAMESPACE_NFE, **evento["evento"]["infEvento"]["detEvento"]}}


def main() -> int:
	contingencia = _contingencia()
	casos = (
		("NFC-e com tpEmis=9", "nfe_v4.00.xsd", contingencia),
		(
			"cancelamento por substituição",
			"e110112_v1.00.xsd",
			_cancelamento(_chave(_nota("3", "", MODELO_NFCE)), _chave(contingencia)),
		),
	)
	invalidos = 0

	for nome, arquivo, arvore in casos:
		esquema = _esquema(arquivo)
		esquema.validate(etree.fromstring(para_xml(arvore).encode("utf-8")))
		erros = [erro for erro in esquema.error_log if "Signature" not in erro.message]
		print(f"{'INVÁLIDO' if erros else 'ok      '} {nome}")
		invalidos += bool(erros)

		for erro in erros:
			print(f"         {erro.message}")

	return 1 if invalidos else 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except OSError as erro:
		print(f"Não foi possível baixar o XSD, nada foi conferido: {erro}", file=sys.stderr)
		sys.exit(2)
