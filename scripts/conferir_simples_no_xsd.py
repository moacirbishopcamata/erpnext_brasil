# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida contra o XSD a NF-e e a NFC-e de cada regime de IBS e CBS da NT 2026.005.

    python -X utf8 scripts/conferir_simples_no_xsd.py

Precisa de rede, como `conferir_compra_publica_no_xsd.py`, de quem reusa o esquema. Mesmos códigos de saída.
"""

import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.documento.compra_publica_xml import grupo_compra_governamental
from erpnext_brasil.fiscal.documento.imposto_item import montar_imposto_item
from erpnext_brasil.fiscal.documento.nfe import (
	MODELO_NFCE,
	MODELO_NFE,
	Destinatario,
	Emitente,
	Identificacao,
	montar_infnfe,
	montar_nfe,
)
from erpnext_brasil.fiscal.documento.pagamento import montar_pag
from erpnext_brasil.fiscal.documento.produto import montar_prod, montar_totais
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.transporte import montar_transp
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.compra_publica import CompraPublica
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import atividade_na_nota, composicao_do_regime
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN
from scripts.conferir_compra_publica_no_xsd import CNPJ, ENDERECO, _esquema

TIPOS_POR_CRT = {"1": ("", "1"), "2": ("", "1"), "3": ("", "2", "3", "4"), "4": ("",)}
REGIMES = [(crt, tipo) for crt, tipos in TIPOS_POR_CRT.items() for tipo in tipos]
UNIAO = CompraPublica("1", "1")
IDENTIFICACAO = {
	"uf": "35",
	"municipio_fato_gerador": "3550308",
	"natureza_operacao": "Venda de mercadoria",
	"serie": "1",
	"numero": "42",
	"codigo_numerico": "12345678",
	"emissao": datetime(2027, 3, 10, 14, 30, tzinfo=timezone(timedelta(hours=-3))),
	"consumidor_final": "1",
}


def _nota(crt: str, tipo: str, modelo: str, compra: CompraPublica | None = None, **identificacao) -> dict:
	"""`identificacao` sobrepõe os campos de `Identificacao` deste exemplo."""
	item = ItemFiscal(
		Decimal("1000.00"),
		aliquota_ibs_sn=Decimal("0.000068"),
		aliquota_cbs_sn=Decimal("0.006132"),
		atividade_sn="01",
		cst_ibs_cbs="000",
		classificacao_tributaria="000001",
	)
	apuracao = apurar(item, Operacao(ano=2027, crt=crt, regime_ibs_cbs=tipo, compra_publica=compra))
	composicao = composicao_do_regime(crt, tipo, 2027)
	atividade = atividade_na_nota(composicao, "01", "item 1")
	prod = montar_prod("1", "Item", "84713012", "5102", "UN", 1, 1000, 1000, atividade_sn=atividade)
	situacao = {"csosn": "102"} if crt in CRT_COM_CSOSN else {"cst_icms": "00"}

	return montar_nfe(
		montar_infnfe(
			identificacao=Identificacao(**{**IDENTIFICACAO, "modelo": modelo, **identificacao}),
			emitente=Emitente(
				CNPJ, "Empresa Exemplo Ltda", "110042490114", crt, endereco=ENDERECO, regime_ibs_cbs=tipo
			),
			destinatario=Destinatario("Cliente Exemplo", "9", "11444777000161", endereco=ENDERECO),
			itens=[{"prod": prod, **montar_imposto_item(apuracao, **situacao)}],
			totais=montar_totais([apuracao], [prod]),
			transp=montar_transp("9")["transp"],
			pag=montar_pag([{"forma": "01", "valor": Decimal("1000.00")}])["pag"],
			compra_governamental=compra and grupo_compra_governamental(compra, Decimal(0), CNPJ),
		)
	)


def main() -> int:
	esquema = _esquema()
	casos = [(*regime, modelo, None) for regime in REGIMES for modelo in (MODELO_NFE, MODELO_NFCE)]
	invalidos = 0

	for crt, tipo, modelo, compra in (*casos, ("1", "", MODELO_NFE, UNIAO)):
		esquema.validate(etree.fromstring(para_xml(_nota(crt, tipo, modelo, compra)).encode("utf-8")))
		erros = [erro for erro in esquema.error_log if "Signature" not in erro.message]
		caso = f"CRT {crt}, regime {tipo or '-'}, modelo {modelo}{' à União' if compra else ''}"
		print(f"{'INVÁLIDO' if erros else 'ok      '} {caso}")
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
