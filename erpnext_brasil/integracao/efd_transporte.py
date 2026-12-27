# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os CT-e do site e produz o Bloco D da EFD-ICMS/IPI.

O CT-e emitido fica numa `Sales Invoice`, e o frete comprado, numa `Purchase Invoice` com a chave do CT-e da
transportadora. As duas saem daqui, e `efd_escrituracao` as pula (`leitura_em_lote.e_cte`).

O ICMS do CT-e emitido não está nas linhas da fatura: vem dos campos próprios dele, pela mesma conta que montou o XML. O do
frete comprado é o que as linhas declaram, como nas demais compras.

Leituras deste projeto, não conferidas no PVA:

- `VL_NT` é o valor da prestação nos CST 40 e 41;
- `IND_FRT` é `1` quando o tomador é o remetente ou o destinatário, e `2` nos outros casos. No frete comprado é `1`: a
  empresa é a tomadora, e supõe-se que a carga seja dela;
- a compra não guarda os municípios nem o tipo do CT-e. Saem vazios, e a tela avisa.

Não gera `D101` (DIFAL do transporte) nem `D195`/`D197`.

Fonte: Guia Prático EFD-ICMS/IPI, registro D100, na transcrição de vriconsulting.com.br (lida em 2026-12-27).

Estado de verificação: exercitada em site real por `tests_bench/test_efd_transporte.py`; o arquivo não passou pelo PVA.
"""

from collections import defaultdict
from collections.abc import Iterator
from decimal import Decimal

import frappe
from frappe import _

from erpnext_brasil.contabil.efd_bloco_d import (
	EMISSAO_DE_TERCEIROS,
	EMISSAO_PROPRIA,
	MODELO_CTE,
	OPERACAO_AQUISICAO,
	OPERACAO_PRESTACAO,
	AnaliticoTransporte,
	DocumentoTransporte,
	montar_bloco_d,
)
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido
from erpnext_brasil.fiscal.cte import TIPO_CTE_NORMAL, CteInvalido
from erpnext_brasil.fiscal.cte_montagem import calcular_icms
from erpnext_brasil.fiscal.documento.chave_acesso import ChaveInvalida, ler_chave
from erpnext_brasil.integracao.cte_documento import icms_da_fatura, valor_da_prestacao
from erpnext_brasil.integracao.efd_participantes import codigo_da_parte
from erpnext_brasil.integracao.leitura_em_lote import documentos_do_periodo, e_cte
from erpnext_brasil.integracao.tabela_de_impostos import MARCA_AUTOMATICA
from erpnext_brasil.setup.campos_documento import TOMADOR_CTE_POR_ROTULO

__all__ = ["aviso_do_transporte", "bloco_d_do_periodo", "icms_do_transporte"]

ZERO = Decimal("0.00")

_CAMPO_DO_TOMADOR = {"0": "br_remetente_cte", "3": "br_destinatario_cte", "4": "customer"}
_TOMADOR_OUTROS = "4"
_CST_NAO_TRIBUTADO = ("40", "41")
_CST_SIMPLES = "SN"
_CST_REDUZIDO = "20"

_LEITURA = {
	"Sales Invoice": {
		"campos": (
			"company",
			"posting_date",
			"customer",
			"grand_total",
			"br_chave_acesso",
			"br_natureza_transporte",
			"br_cfop_transporte",
			"br_tomador_cte",
			"br_remetente_cte",
			"br_destinatario_cte",
			"br_municipio_inicio",
			"br_municipio_fim",
			"br_cst_icms_cte",
			"br_aliquota_icms_cte",
			"br_reducao_base_icms_cte",
		),
		"tabelas": {"taxes": ("tax_amount", "description", MARCA_AUTOMATICA)},
	},
	"Purchase Invoice": {
		"campos": ("company", "posting_date", "supplier", "grand_total", "br_chave_acesso"),
		"tabelas": {
			"items": (
				"amount",
				"net_amount",
				"br_cfop_sugerido",
				"br_cst_icms",
				"br_aliquota_icms",
				"br_base_icms",
				"br_valor_icms",
			)
		},
	},
}

Par = tuple[DocumentoTransporte, list[AnaliticoTransporte]]


def _decimal(valor) -> Decimal:
	return abs(Decimal(str(valor or 0)))


def _identificacao(doc) -> dict:
	"""O que o `D100` tem em qualquer situação. Série e número são os da chave, que o PVA compara com eles."""
	chave = str(doc.get("br_chave_acesso") or "").strip()

	if not chave:
		raise EfdInvalido("a fatura de transporte não tem CT-e autorizado (falta a chave de acesso)")

	lida = ler_chave(chave)

	return {
		"codigo_modelo": MODELO_CTE,
		"codigo_situacao": "02" if doc.docstatus == 2 else "00",
		"serie": str(lida.serie).zfill(3),
		"numero": str(int(lida.numero)),
		"chave_acesso": chave,
		"data_emissao": frappe.utils.getdate(doc.posting_date),
	}


def _prestacao(doc) -> Par:
	"""O CT-e que a empresa emitiu."""
	comum = {"operacao": OPERACAO_PRESTACAO, "emissao": EMISSAO_PROPRIA, **_identificacao(doc)}

	if doc.docstatus == 2:
		return DocumentoTransporte(**comum, valor_documento=ZERO, valor_servico=ZERO), []

	valor = valor_da_prestacao(doc).quantize(ZERO)
	icms = icms_da_fatura(doc)
	base, imposto = calcular_icms(icms, valor)
	tomador = TOMADOR_CTE_POR_ROTULO.get(doc.get("br_tomador_cte"), "")

	documento = DocumentoTransporte(
		**comum,
		codigo_participante=codigo_da_parte("customer", doc.get(_CAMPO_DO_TOMADOR.get(tomador, "customer"))),
		data_aquisicao_prestacao=comum["data_emissao"],
		tipo_cte=TIPO_CTE_NORMAL,
		valor_documento=valor,
		valor_servico=valor,
		indicador_frete="2" if tomador == _TOMADOR_OUTROS else "1",
		valor_bc_icms=base,
		valor_icms=imposto,
		valor_nao_tributado=valor if icms.cst in _CST_NAO_TRIBUTADO else ZERO,
		codigo_municipio_origem=doc.get("br_municipio_inicio") or "",
		codigo_municipio_destino=doc.get("br_municipio_fim") or "",
	)
	analitico = AnaliticoTransporte(
		cst_icms="090" if icms.cst == _CST_SIMPLES else f"0{icms.cst}",
		cfop=str(doc.get("br_cfop_transporte") or ""),
		aliquota_icms=icms.aliquota,
		valor_operacao=valor,
		valor_bc_icms=base,
		valor_icms=imposto,
		valor_reducao_bc=valor - base if icms.cst == _CST_REDUZIDO else ZERO,
	)

	return documento, [analitico]


def _aquisicao(doc) -> Par:
	"""O frete comprado: um analítico por CST, CFOP e alíquota das linhas."""
	comum = {"operacao": OPERACAO_AQUISICAO, "emissao": EMISSAO_DE_TERCEIROS, **_identificacao(doc)}

	if doc.docstatus == 2:
		return DocumentoTransporte(**comum, valor_documento=ZERO, valor_servico=ZERO), []

	grupos: dict[tuple, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO, ZERO])

	for linha in doc.get("items") or []:
		chave = (
			str(linha.get("br_cst_icms") or ""),
			str(linha.get("br_cfop_sugerido") or ""),
			_decimal(linha.get("br_aliquota_icms")),
		)
		valores = (linha.get("net_amount") or linha.get("amount"), linha.get("br_base_icms"))
		novos = (*valores, linha.get("br_valor_icms"))
		grupos[chave] = [soma + _decimal(novo) for soma, novo in zip(grupos[chave], novos, strict=True)]

	valor = _decimal(doc.grand_total)
	documento = DocumentoTransporte(
		**comum,
		codigo_participante=codigo_da_parte("supplier", doc.supplier),
		data_aquisicao_prestacao=comum["data_emissao"],
		valor_documento=valor,
		valor_servico=valor,
		indicador_frete="1",
		valor_bc_icms=sum((base for _valor, base, _icms in grupos.values()), ZERO),
		valor_icms=sum((icms for _valor, _base, icms in grupos.values()), ZERO),
	)

	return documento, [
		AnaliticoTransporte(
			cst_icms=f"0{cst}",
			cfop=cfop,
			aliquota_icms=aliquota,
			valor_operacao=operacao,
			valor_bc_icms=base,
			valor_icms=icms,
		)
		for (cst, cfop, aliquota), (operacao, base, icms) in sorted(grupos.items())
	]


_MONTAR = {"Sales Invoice": _prestacao, "Purchase Invoice": _aquisicao}


def _pares(company: str, data_inicial, data_final, situacoes: tuple[int, ...]) -> Iterator[Par]:
	"""Os CT-e do período. O que o leiaute recusa para o arquivo inteiro, dizendo qual documento corrigir."""
	for doctype, leitura in _LEITURA.items():
		documentos = documentos_do_periodo(
			doctype, company, data_inicial, data_final, situacoes=situacoes, **leitura
		)

		for doc in filter(e_cte, documentos):
			# A conta do CT-e nomeia o documento nas recusas, e a leitura em lote não traz o tipo.
			doc.doctype = doctype

			try:
				par = _MONTAR[doctype](doc)
				montar_bloco_d([par])
			except (EfdInvalido, CteInvalido, ChaveInvalida, ValueError) as erro:
				frappe.throw(f"{_(doctype)} {doc.name}: {erro}", title=_("CT-e fora do leiaute da EFD"))

			yield par


def bloco_d_do_periodo(company: str, data_inicial, data_final) -> list[dict]:
	"""O Bloco D inteiro, com os cancelados: o número deles foi usado, e a numeração precisa fechar."""
	return montar_bloco_d(list(_pares(company, data_inicial, data_final, (1, 2))))


def icms_do_transporte(company: str, data_inicial, data_final) -> tuple[Decimal, Decimal]:
	"""`(débitos, créditos)` dos CT-e para o `E110`: a soma dos mesmos analíticos que vão no Bloco D."""
	totais = {OPERACAO_PRESTACAO: ZERO, OPERACAO_AQUISICAO: ZERO}

	for documento, analiticos in _pares(company, data_inicial, data_final, (1,)):
		totais[documento.operacao] += sum((a.valor_icms for a in analiticos), ZERO)

	return totais[OPERACAO_PRESTACAO], totais[OPERACAO_AQUISICAO]


def aviso_do_transporte(bloco_d: list[dict]) -> str:
	"""O que o usuário tem de completar no PVA, ou vazio."""
	incompletos = sum(
		linha["REG"] == "D100" and linha["COD_SIT"] == "00" and not linha["COD_MUN_ORIG"] for linha in bloco_d
	)

	if not incompletos:
		return ""

	return _(
		"{0} CT-e de frete saíram sem o tipo e o município de origem e destino, que a compra não guarda: "
		"complete-os no PVA."
	).format(incompletos)
