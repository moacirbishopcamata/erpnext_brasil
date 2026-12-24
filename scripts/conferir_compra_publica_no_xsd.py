# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida NF-e de venda a ente público, e uma comum, contra o XSD da NF-e.

    python -X utf8 scripts/conferir_compra_publica_no_xsd.py

Lê os XSD de `github.com/nfephp-org/sped-nfe` direto para a memória e nada grava em disco.
Precisa de rede, e por isso não faz parte da suíte. A falta de `Signature` é ignorada: o que se
confere é a estrutura. Sai com código 1 se algum exemplo for inválido e 2 se o
XSD não puder ser baixado.
"""

import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import cache
from pathlib import Path
from urllib.request import urlopen

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.documento.compra_publica_xml import (
	grupo_compra,
	grupo_compra_governamental,
	grupo_retencao,
)
from erpnext_brasil.fiscal.documento.imposto_item import montar_imposto_item
from erpnext_brasil.fiscal.documento.nfe import (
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
from erpnext_brasil.fiscal.ente_publico import classificar
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.compra_publica import REDUTOR_POR_ANO, CompraPublica
from erpnext_brasil.fiscal.impostos.retencao_publica import NATUREZAS, calcular_retencao_publica

BASE = "https://raw.githubusercontent.com/nfephp-org/sped-nfe/master/schemes/PL_010i/"
CNPJ = "11222333000181"
ENDERECO = {
	"xLgr": "Rua Um",
	"nro": "100",
	"xBairro": "Centro",
	"cMun": "3550308",
	"xMun": "São Paulo",
	"UF": "SP",
	"CEP": "01001000",
}


@cache
def _baixar(nome: str, base: str = BASE) -> bytes:
	with urlopen(base + nome, timeout=60) as resposta:
		return resposta.read()


class _EmMemoria(etree.Resolver):
	def __init__(self, base: str):
		super().__init__()
		self.base = base

	def resolve(self, url, _id, contexto):
		return self.resolve_string(_baixar(url.rsplit("/", 1)[-1], self.base), contexto, base_url=url)


def _esquema(arquivo: str = "nfe_v4.00.xsd", base: str = BASE) -> etree.XMLSchema:
	leitor = etree.XMLParser(no_network=True)
	leitor.resolvers.add(_EmMemoria(base))

	return etree.XMLSchema(etree.fromstring(_baixar(arquivo, base), leitor, base_url=f"mem:///{arquivo}"))


def _nota(natureza: str) -> dict:
	ente = classificar(natureza)
	compra = CompraPublica(ente.tipo_na_nfe("SP"), "1") if ente else None
	item = ItemFiscal(Decimal("1000.00"), cst_ibs_cbs="000", classificacao_tributaria="000001")
	apuracao = apurar(item, Operacao(ano=2027, crt="3", compra_publica=compra))
	prod = montar_prod("1", "Item", "84713012", "5102", "UN", 1, 1000, 1000)
	extras = {}
	retencao = None

	if ente:
		retido = calcular_retencao_publica(ente, next(iter(NATUREZAS)), Decimal("1000"), date(2027, 3, 10))
		retencao = grupo_retencao(retido.base, retido.ir, retido.csll)
		extras = {
			"compra_governamental": grupo_compra_governamental(compra, REDUTOR_POR_ANO[2027], CNPJ),
			"compra": grupo_compra("2027NE000123", "PED-1", "CT-1"),
		}

	return montar_nfe(
		montar_infnfe(
			identificacao=Identificacao(
				uf="35",
				municipio_fato_gerador="3550308",
				natureza_operacao="Venda de mercadoria",
				serie="1",
				numero="42",
				codigo_numerico="12345678",
				emissao=datetime(2027, 3, 10, 14, 30, tzinfo=timezone(timedelta(hours=-3))),
			),
			emitente=Emitente(CNPJ, "Empresa Exemplo Ltda", "110042490114", "3", endereco=ENDERECO),
			destinatario=Destinatario("Prefeitura Exemplo", "9", "11444777000161", endereco=ENDERECO),
			itens=[{"prod": prod, **montar_imposto_item(apuracao, cst_icms="00")}],
			totais=montar_totais([apuracao], [prod], retencao),
			transp=montar_transp("9")["transp"],
			pag=montar_pag([{"forma": "90", "valor": None}])["pag"],
			**extras,
		)
	)


def main() -> int:
	esquema = _esquema()
	invalidos = 0

	for natureza in ("206-2", "101-5", "123-6", "124-4", "121-0", "135-0"):
		esquema.validate(etree.fromstring(para_xml(_nota(natureza)).encode("utf-8")))
		erros = [erro for erro in esquema.error_log if "Signature" not in erro.message]
		print(f"{'INVÁLIDO' if erros else 'ok      '} natureza jurídica {natureza}")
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
