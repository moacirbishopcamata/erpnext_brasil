# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida contra o XSD da NF-e o produto, as partes, o transporte e a cobrança com dados como o ERPNext os guarda.

    python -X utf8 scripts/conferir_produto_no_xsd.py

Os exemplos são de propósito "sujos" (HTML, travessão, inscrição com pontos, valor com uma casa): é assim que chegam do
cadastro. Com dado já limpo a conferência passava, e a nota real era recusada.

Precisa de rede, como `conferir_compra_publica_no_xsd.py`, de quem reusa o esquema. Mesmos códigos de saída.
"""

import sys
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.documento.cobranca import Duplicata, Fatura, montar_cobr
from erpnext_brasil.fiscal.documento.devolucao import (
	NotaDevolvida,
	identificacao_da_devolucao,
	pagamento_da_devolucao,
	tributos_da_devolucao_de_compra,
)
from erpnext_brasil.fiscal.documento.imposto_item import (
	CST_ICMS_SUPORTADOS,
	grupo_do_difal,
	montar_imposto_item,
)
from erpnext_brasil.fiscal.documento.nfe import (
	Destinatario,
	Emitente,
	Identificacao,
	montar_dest,
	montar_emit,
	montar_ide,
)
from erpnext_brasil.fiscal.documento.produto import montar_prod, montar_rastro, montar_totais
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.transporte import montar_transp
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from scripts.conferir_compra_publica_no_xsd import CNPJ, ENDERECO, _esquema
from scripts.conferir_simples_no_xsd import _nota

IE_COM_PONTOS = "110.042.490.114"

PRODUTO = {
	"codigo": "1",
	"descricao": "Item",
	"ncm": "84713012",
	"cfop": "5102",
	"unidade": "UN",
	"quantidade": 1,
	"valor_unitario": 1000,
	"valor_total": 1000,
}


def _com_produto(**ajustes) -> Callable[[dict], None]:
	def aplicar(inf: dict) -> None:
		inf["det"][0]["prod"] = montar_prod(**{**PRODUTO, **ajustes})

	return aplicar


def _com_emitente(inf: dict) -> None:
	inf["emit"] = montar_emit(
		Emitente(
			cnpj=CNPJ,
			nome="Comércio e Indústria de Produtos Diversos do Estado de São Paulo Limitada",
			inscricao_estadual=IE_COM_PONTOS,
			regime_tributario="3",
			endereco=ENDERECO,
			nome_fantasia="Fantasia",
			inscricao_municipal="123",
			cnae="6201501",
		)
	)


def _com_destinatario(inf: dict) -> None:
	inf["dest"] = montar_dest(
		Destinatario(
			nome="Fulano – Comércio",
			indicador_ie="1",
			cnpj_cpf=CNPJ,
			inscricao_estadual=IE_COM_PONTOS,
			endereco=ENDERECO,
		)
	)


def _com_transportador(inf: dict) -> None:
	inf["transp"] = montar_transp(
		"0",
		transportador_cnpj_cpf=CNPJ,
		transportador_nome="Transportes " * 8,
		transportador_ie=IE_COM_PONTOS,
	)["transp"]


def _com_cobranca(inf: dict) -> None:
	valor = Decimal("1000.0")
	cobranca = montar_cobr(Fatura(valor, numero="F1"), [Duplicata(date(2027, 1, 10), valor, "001")])
	# `cobr` fica entre `transp` e `pag`: tirar e recolocar `pag` mantém a ordem do esquema.
	pagamento = inf.pop("pag")
	inf.update(cobr=cobranca["cobr"], pag=pagamento)


def _como_devolucao(inf: dict, de_compra: bool = False) -> None:
	"""A chave de origem é a da própria nota de exemplo: é válida, e o XSD não compara as duas."""
	devolvida = NotaDevolvida(inf["@Id"].removeprefix("NFe"), de_compra)
	dados = Identificacao(
		uf="35",
		municipio_fato_gerador="3550308",
		natureza_operacao="Devolucao de venda",
		serie="1",
		numero="43",
		codigo_numerico="87654321",
		emissao=datetime(2027, 3, 10, 14, 30, tzinfo=timezone(timedelta(hours=-3))),
		**identificacao_da_devolucao(devolvida),
	)
	inf["ide"] = montar_ide(dados, inf["@Id"])
	inf["pag"] = pagamento_da_devolucao()["pag"]
	_com_produto(cfop="5202" if de_compra else "1202")(inf)


def _com_difal(inf: dict) -> None:
	"""A venda interestadual a não contribuinte: `ICMSUFDest` no item e os três totais dele."""
	(item,) = inf["det"]
	apuracao = apurar(
		ItemFiscal(
			Decimal(1000),
			aliquota_icms=Decimal("0.12"),
			aliquota_interna_destino=Decimal("0.205"),
			aliquota_fcp_destino=Decimal("0.02"),
			cst_ibs_cbs="000",
			classificacao_tributaria="000001",
		),
		Operacao(destinatario_contribuinte=False, ano=2026),
	)
	montado = montar_imposto_item(apuracao, cst_icms="00", icms_uf_dest=grupo_do_difal(apuracao))
	item["imposto"] = montado["imposto"]
	inf["total"] = montar_totais([apuracao], [item["prod"]])


def _como_devolucao_do_simples(cst: str, crt: str = "1") -> Callable[[dict], None]:
	"""O optante devolve ao fornecedor do regime normal, que tributou com `cst`."""

	def aplicar(inf: dict) -> None:
		(item,) = inf["det"]
		icms = apurar(
			ItemFiscal(
				Decimal(100),
				aliquota_icms=Decimal("0.18") if cst in ("00", "20") else Decimal(0),
				reducao_icms=Decimal("0.3") if cst == "20" else Decimal(0),
				cst_ibs_cbs="000",
				classificacao_tributaria="000001",
			),
			Operacao(ano=2026),
		)
		item["imposto"]["ICMS"] = montar_imposto_item(icms, cst_icms=cst)["imposto"]["ICMS"]
		_como_devolucao_de_compra(inf, crt)
		inf["emit"]["CRT"] = crt

	return aplicar


def _como_devolucao_de_compra(inf: dict, crt: str = "3") -> None:
	"""Com PIS, COFINS e IPI, que é onde ela difere: a nota de exemplo é de 2027 e já não traz os dois primeiros."""
	_como_devolucao(inf, de_compra=True)
	(item,) = inf["det"]
	imposto = item["imposto"]
	ipi = {"cEnq": "999", "IPITrib": {"CST": "50", "vBC": "100.00", "pIPI": "5.0000", "vIPI": "5.00"}}
	item["imposto"] = {
		"ICMS": imposto["ICMS"],
		"IPI": ipi,
		"PIS": {},
		"COFINS": {},
		**{grupo: valor for grupo, valor in imposto.items() if grupo not in ("ICMS", "IPI")},
	}
	inf["total"]["ICMSTot"]["vIPI"] = "5.00"
	inf["det"], inf["total"] = tributos_da_devolucao_de_compra(
		inf["det"], inf["total"], [Decimal("33.3333")], crt
	)


CASOS = {
	"devolução de venda": _como_devolucao,
	"venda com DIFAL e FCP": _com_difal,
	"devolução de compra": _como_devolucao_de_compra,
	**{
		f"devolução de compra no Simples, CST {cst}": _como_devolucao_do_simples(cst)
		for cst in CST_ICMS_SUPORTADOS
	},
	"devolução de compra no MEI": _como_devolucao_do_simples("00", "4"),
	"lote e atividade": _com_produto(
		lotes=[montar_rastro("L1", 1, "2026-01-01", "2027-01-01")], atividade_sn="01"
	),
	"descrição em HTML, com travessão": _com_produto(descricao="<div><p>Cabo – 3 m</p><p>azul</p></div>"),
	"descrição com quebra de linha": _com_produto(descricao="linha um\nlinha dois"),
	"descrição de 200 posições": _com_produto(descricao="x" * 200),
	"unidade por extenso": _com_produto(unidade="Unidade"),
	"CEST com pontos": _com_produto(cest="01.001.00"),
	"preço com quatro casas": _com_produto(quantidade=1000, valor_unitario=0.0125, valor_total=12.5),
	"acessórios e desconto": _com_produto(frete=1, seguro=2, desconto=3, outras_despesas=4),
	"emitente completo": _com_emitente,
	"destinatário": _com_destinatario,
	"transportador": _com_transportador,
	"cobrança": _com_cobranca,
}


def main() -> int:
	esquema = _esquema()
	invalidos = 0

	for caso, aplicar in CASOS.items():
		nota = _nota("3", "", "55")
		aplicar(nota["NFe"]["infNFe"])
		esquema.validate(etree.fromstring(para_xml(nota).encode("utf-8")))
		erros = [erro.message for erro in esquema.error_log if "Signature" not in erro.message]
		invalidos += bool(erros)
		print(f"{'INVÁLIDO' if erros else 'ok      '} {caso}")

		for erro in erros:
			print(f"         {erro[:200]}")

	return 1 if invalidos else 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except OSError as erro:
		print(f"Não foi possível baixar o XSD, nada foi conferido: {erro}", file=sys.stderr)
		sys.exit(2)
