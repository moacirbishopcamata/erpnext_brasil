# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida contra o XSD o grupo `imposto` de cada CST, CSOSN e origem, com DIFAL e com ISSQN.

    python -X utf8 scripts/conferir_impostos_no_xsd.py

O manifesto de nomes de tag (`tests/test_conformidade_xsd.py`) não vê posição, grupo inexistente nem valor fora da
enumeração. Foi assim que `ICMS41`, o DIFAL dentro de `ICMS` e o `pICMSInter` com quatro casas passaram até 2026-12-24.

Precisa de rede, como `conferir_compra_publica_no_xsd.py`, de quem reusa o esquema. Mesmos códigos de saída.
"""

import sys
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.documento.imposto_item import (
	CSOSN_SUPORTADOS,
	CST_ICMS_SUPORTADOS,
	EXIGIBILIDADES_DO_ISS,
	ORIGENS_VALIDAS,
	montar_icms_uf_dest,
	montar_imposto_item,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.icms import calcular_difal
from scripts.conferir_compra_publica_no_xsd import _esquema
from scripts.conferir_simples_no_xsd import _nota

INTERNA = Decimal("0.18")


def _apuracao(**ajustes):
	valores = {
		"valor_produtos": Decimal("1000.00"),
		"aliquota_icms": INTERNA,
		"aliquota_ipi": Decimal("0.10"),
		"cst_ibs_cbs": "000",
		"classificacao_tributaria": "000001",
	}

	return apurar(ItemFiscal(**{**valores, **ajustes}), Operacao(ano=2026))


def _difal(interestadual: str, fcp: str = "0") -> dict:
	inter, fundo = Decimal(interestadual), Decimal(fcp)
	resultado = calcular_difal(Decimal("1000.00"), inter, INTERNA, aliquota_fcp=fundo)

	return montar_icms_uf_dest(resultado, inter, INTERNA, Decimal("1"), fundo)


def _casos() -> Iterator[tuple[str, dict]]:
	reduzida = _apuracao(reducao_icms=Decimal("0.3333"))
	comum = _apuracao(aliquota_credito_sn=Decimal("0.0125"))

	for origem in ORIGENS_VALIDAS:
		for cst in CST_ICMS_SUPORTADOS:
			apuracao = reduzida if cst == "20" else comum
			yield f"CST {cst}, origem {origem}", montar_imposto_item(apuracao, cst_icms=cst, origem=origem)

		for csosn in CSOSN_SUPORTADOS:
			yield f"CSOSN {csosn}, origem {origem}", montar_imposto_item(comum, csosn=csosn, origem=origem)

	for interestadual in ("0.04", "0.07", "0.12"):
		for fcp in ("0", "0.02"):
			difal = _difal(interestadual, fcp)
			yield (
				f"DIFAL {interestadual}, FCP {fcp}",
				montar_imposto_item(comum, cst_icms="00", icms_uf_dest=difal),
			)

	for exigibilidade in EXIGIBILIDADES_DO_ISS:
		servico = {
			"base": Decimal("100.00"),
			"aliquota": Decimal("0.05"),
			"municipio": "3550308",
			"item_lista_servico": "14.01",
			"exigibilidade": exigibilidade,
			"incentivo_fiscal": False,
		}
		yield f"ISSQN, exigibilidade {exigibilidade}", montar_imposto_item(comum, issqn=servico)


def main() -> int:
	esquema = _esquema()
	invalidos = total = 0

	for caso, imposto in _casos():
		nota = _nota("3", "", "55")
		nota["NFe"]["infNFe"]["det"][0]["imposto"] = imposto["imposto"]
		esquema.validate(etree.fromstring(para_xml(nota).encode("utf-8")))
		erros = [erro.message for erro in esquema.error_log if "Signature" not in erro.message]
		total += 1
		invalidos += bool(erros)

		for erro in erros:
			print(f"INVÁLIDO {caso}: {erro}")

	print(f"{total} casos, {invalidos} inválidos")

	return 1 if invalidos else 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except OSError as erro:
		print(f"Não foi possível baixar o XSD, nada foi conferido: {erro}", file=sys.stderr)
		sys.exit(2)
