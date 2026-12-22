# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Leva as regras de ente público ao cadastro, à fatura e à NF-e.

A regra está em `fiscal/ente_publico.py`, `fiscal/impostos/compra_publica.py`,
`fiscal/impostos/retencao_publica.py` e `contabil/despesa_publica.py`. Aqui só se lê o documento,
chama-se a regra e grava-se o resultado. Ver `docs/entes-publicos.md`.
"""

from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext_brasil.contabil.despesa_publica import diferencas_por_natureza
from erpnext_brasil.fiscal.documento.compra_publica_xml import (
	grupo_compra,
	grupo_compra_governamental,
	grupo_retencao,
)
from erpnext_brasil.fiscal.ente_publico import EntePublico, classificar
from erpnext_brasil.fiscal.impostos.compra_publica import (
	INICIO,
	NAO_SE_APLICA,
	OPERACOES,
	CompraPublica,
	redutor_do_ano,
)
from erpnext_brasil.fiscal.impostos.retencao_publica import calcular_retencao_publica
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_DO_MEI
from erpnext_brasil.fiscal.impostos.transicao_reforma import ano_de_regime
from erpnext_brasil.integracao.mapeamento import item_fiscal_de_linha
from erpnext_brasil.integracao.regime_ibs_cbs import composicao_da_empresa
from erpnext_brasil.setup.custom_fields import CRT_POR_REGIME

CRT_NORMAL = "3"


def _decimal(valor) -> Decimal:
	return Decimal(str(valor or 0))


def _ente(doctype: str, nome: str | None) -> EntePublico | None:
	if not nome:
		return None

	valores = frappe.get_cached_value(doctype, nome, ["br_natureza_juridica", "br_esfera_estatal"])

	if valores is None:
		frappe.throw(_("{0} {1} não existe.").format(_(doctype), nome), frappe.DoesNotExistError)

	natureza, esfera = valores

	return classificar(natureza, esfera or "")


def _crt(company: str) -> str:
	return CRT_POR_REGIME.get(frappe.get_cached_value("Company", company, "br_regime_tributario"), "")


def _ano(doc) -> int:
	return ano_de_regime(getdate(doc.get("posting_date")))


def classificar_parte(doc, method=None):
	"""`validate` de cliente, fornecedor e empresa: grava o texto que as telas destacam."""
	ente = classificar(doc.get("br_natureza_juridica"), doc.get("br_esfera_estatal") or "")
	doc.br_ente_publico = ente.descricao if ente else ""


def compra_publica_do_documento(doc) -> CompraPublica | None:
	"""A compra pública declarada na nota de venda; `None` quando não há o que aplicar."""
	rotulo = doc.get("br_operacao_governo")
	ente = _ente("Customer", doc.get("customer")) if rotulo and rotulo != NAO_SE_APLICA else None

	if not ente:
		return None

	uf = frappe.db.get_value("Address", doc.customer_address, "state") if doc.get("customer_address") else ""

	return CompraPublica(
		tipo_ente=ente.tipo_na_nfe(uf or ""),
		operacao=OPERACOES[rotulo],
		documentos_anteriores=tuple((doc.get("br_nfe_anteriores_governo") or "").split()),
	)


def grupos_da_nota(doc, cnpj_emitente: str) -> dict:
	"""Os grupos da NF-e que só a venda a ente público tem, prontos para `montar_infnfe`."""
	_exigir_operacao(doc)

	try:
		# A nota do MEI não leva IBS e CBS, e sem eles não há o que destinar.
		destina = _ano(doc) >= INICIO and _crt(doc.company) != CRT_DO_MEI
		compra = compra_publica_do_documento(doc) if destina else None

		return {
			"compra_governamental": compra
			and grupo_compra_governamental(compra, _redutor(doc), cnpj_emitente),
			"compra": grupo_compra(
				doc.get("br_nota_empenho"), doc.get("po_no"), doc.get("br_contrato_publico")
			)
			if doc.get("br_ente_publico")
			else None,
			"retencao": grupo_retencao(
				_decimal(doc.get("br_base_retencao")),
				_decimal(doc.get("br_ir_retido")),
				_decimal(doc.get("br_csll_retida")),
			),
		}
	except ValueError as erro:
		frappe.throw(str(erro), title=_("Venda a ente público"))


def _redutor(doc) -> Decimal:
	"""Zero quando IBS e CBS estão no DAS: a compra de fornecedor do Simples não tem redutor (art. 472)."""
	composicao = composicao_da_empresa(doc.company, getdate(doc.posting_date))

	return redutor_do_ano(_ano(doc)) if composicao.regular else Decimal(0)


def _exigir_operacao(doc) -> None:
	"""A partir da cobrança de 2027, só quem vende sabe se a compra foi presencial e dispensada."""
	ente = _ente("Customer", doc.get("customer"))

	if not ente or not ente.direito_publico or doc.get("br_operacao_governo"):
		return

	if _ano(doc) >= INICIO and _crt(doc.company) != CRT_DO_MEI:
		frappe.throw(
			_("O cliente é ente público: escolha a Operação com ente público antes de emitir a NF-e."),
			title=_("Venda a ente público"),
		)


def _base_da_retencao(doc) -> Decimal:
	"""O valor a ser pago: itens, IPI e, quando cobrados, IBS e CBS."""
	sinal = -1 if doc.get("is_return") else 1
	campos = ["br_valor_ipi"] + (["br_valor_ibs", "br_valor_cbs"] if _ano(doc) >= INICIO else [])
	total = Decimal(0)

	for linha in doc.get("items") or []:
		item = item_fiscal_de_linha(linha.as_dict())
		acessorios = item.valor_liquido - item.valor_produtos + item.imposto_seletivo
		total += item.valor_produtos + sinal * acessorios + sum(_decimal(linha.get(c)) for c in campos)

	return total


def apurar_retencao(doc, method=None):
	"""`validate` da fatura: quanto o ente retém, na venda a ele ou na compra feita por ele."""
	venda = doc.doctype == "Sales Invoice"
	ente = _ente("Customer", doc.get("customer")) if venda else _ente("Company", doc.get("company"))
	natureza = doc.get("br_natureza_retencao")
	retencao = None

	if ente and natureza:
		no_simples = venda and _crt(doc.company) not in ("", CRT_NORMAL)

		try:
			retencao = calcular_retencao_publica(
				ente, natureza, _base_da_retencao(doc), getdate(doc.posting_date), no_simples
			)
		except ValueError as erro:
			frappe.throw(str(erro), title=_("Retenção por ente público"))

		if retencao.motivo:
			frappe.msgprint(_(retencao.motivo), indicator="blue", alert=True)

	doc.br_base_retencao = retencao.base if retencao else 0
	doc.br_ir_retido = retencao.ir if retencao else 0
	doc.br_csll_retida = retencao.csll if retencao else 0
	doc.br_liquido_apos_retencao = retencao.liquido if retencao else 0
	doc.br_codigo_receita_retencao = retencao.codigo_receita if retencao else ""


def avisar_sem_empenho(doc, method=None):
	"""Lei 4.320/1964, art. 60. Avisa em vez de barrar: o § 1º admite dispensa da nota de empenho."""
	ente = _ente("Company", doc.get("company"))

	if ente and ente.direito_publico and not doc.get("br_nota_empenho"):
		frappe.msgprint(
			_("Despesa pública sem nota de empenho informada (Lei 4.320/1964, art. 60)."),
			indicator="orange",
		)


def conferir_naturezas_do_lancamento(doc, method=None):
	"""PCASP: cada natureza da informação fecha sozinha. Avisa só quando toda conta tem código."""
	ente = _ente("Company", doc.get("company"))

	if not ente or not ente.direito_publico:
		return

	linhas = [
		(
			frappe.get_cached_value("Account", linha.account, "account_number"),
			_decimal(linha.debit),
			_decimal(linha.credit),
		)
		for linha in doc.get("accounts") or []
		if linha.account
	]

	try:
		diferencas = diferencas_por_natureza(linhas)
	except ValueError:
		return  # plano de contas que não é o PCASP

	if diferencas:
		frappe.msgprint(
			_("O lançamento mistura naturezas da informação do PCASP e não fecha em: {0}.").format(
				", ".join(diferencas)
			),
			indicator="orange",
		)
