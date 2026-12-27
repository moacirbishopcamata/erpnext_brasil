# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Aplicação da apuração fiscal aos documentos do ERPNext.

Camada fina de propósito: converte o documento em dicionários, chama a apuração e grava
o resultado. Toda a regra está em `fiscal/`, e toda a tradução em
`integracao/mapeamento.py` — as duas testáveis sem bench.

Ligado em `validate`, e não em `on_submit`, para que o usuário veja os impostos enquanto
ainda pode corrigir o documento.
"""

from dataclasses import replace

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import (
	DOCUMENTO_APURACAO_IMPOSSIVEL,
	formatar,
)
from erpnext_brasil.fiscal.impostos.aliquota_ausente import problemas_de_aliquota
from erpnext_brasil.fiscal.impostos.apuracao import apurar_documento
from erpnext_brasil.fiscal.impostos.ibs_cbs import aviso_sem_aliquota
from erpnext_brasil.fiscal.impostos.ipi import aviso_de_ipi
from erpnext_brasil.integracao.ente_publico import compra_publica_do_documento
from erpnext_brasil.integracao.mapeamento import (
	item_fiscal_de_linha,
	operacao_de_documento,
	resultado_para_campos,
)
from erpnext_brasil.integracao.regime_ibs_cbs import tipo_do_regime_ibs_cbs
from erpnext_brasil.integracao.repositorio_frappe import repositorio_da_requisicao
from erpnext_brasil.integracao.tabela_de_impostos import linhas_de_imposto, reconciliar_tabela_de_impostos
from erpnext_brasil.setup.custom_fields import CRT_POR_REGIME

# Documentos cujos itens recebem apuração fiscal.
DOCTYPES = ("Sales Invoice", "Delivery Note", "Purchase Invoice", "Purchase Receipt")

# Na compra quem emite é o fornecedor, e o regime dele não está no cadastro.
DOCTYPES_DE_COMPRA = ("Purchase Invoice", "Purchase Receipt")


def _pais_e_brasil(doc) -> bool:
	empresa = doc.get("company")

	if not empresa:
		return False

	return frappe.get_cached_value("Company", empresa, "country") == "Brazil"


def crt_da_empresa(company: str) -> str:
	"""CRT da empresa, ou vazio quando o regime não está cadastrado."""
	regime = frappe.get_cached_value("Company", company, "br_regime_tributario")

	return CRT_POR_REGIME.get(regime, "")


def _data_da_nota_original(doc):
	"""Data da nota devolvida: o estorno segue os tributos do ano dela, não os da devolução."""
	if not (doc.get("is_return") and doc.get("return_against")):
		return None

	return frappe.db.get_value(doc.doctype, doc.return_against, "posting_date")


def _contas_configuradas(empresa: str) -> dict[str, str]:
	"""Lê as contas contábeis por tributo das configurações da empresa.

	Devolve só o que estiver preenchido: tributo sem conta é omitido da tabela de
	impostos em vez de cair numa conta genérica — imposto em conta errada some na
	conciliação, o que é pior que imposto não lançado.
	"""
	nomes = {
		"ICMS": "br_conta_icms",
		"DIFAL": "br_conta_difal",
		"FCP do destino": "br_conta_fcp_destino",
		"IPI": "br_conta_ipi",
		"PIS": "br_conta_pis",
		"COFINS": "br_conta_cofins",
		"IBS": "br_conta_ibs",
		"CBS": "br_conta_cbs",
	}

	valores = frappe.db.get_value("Company", empresa, list(nomes.values()), as_dict=True) or {}

	contas = {tributo: valores.get(campo) for tributo, campo in nomes.items() if valores.get(campo)}

	return {**contas, **contas_dos_retidos(empresa)}


def contas_dos_retidos(empresa: str) -> dict[str, str]:
	"""As contas do ICMS-ST e do FCP retidos, da tabela da empresa.

	Tributo com duas contas fica de fora, como se não tivesse nenhuma: escolher uma lançaria na errada, e recusar aqui
	travaria também a compra e a venda que não retêm nada.
	"""
	linhas = frappe.get_cached_doc("Company", empresa).get("br_contas_dos_retidos") or []
	repetidos = _tributos_repetidos(linhas)

	return {linha.tributo: linha.conta for linha in linhas if linha.tributo not in repetidos}


def _tributos_repetidos(linhas) -> list[str]:
	tributos = [linha.tributo for linha in linhas]

	return sorted({tributo for tributo in tributos if tributos.count(tributo) > 1})


def conferir_contas_dos_retidos(doc, method=None) -> None:
	"""`validate` da `Company`: a conta repetida é recusada no cadastro, e não na hora de vender."""
	repetidos = _tributos_repetidos(doc.get("br_contas_dos_retidos") or [])

	if repetidos:
		frappe.throw(
			formatar(
				DOCUMENTO_APURACAO_IMPOSSIVEL,
				_("Há mais de uma conta para o mesmo tributo retido: {0}.").format(", ".join(repetidos)),
			)
		)


def _conta_de_deducao(doc) -> str:
	"""Onde debitar o tributo que já está no preço da venda; vazio na compra ou sem conta nenhuma."""
	if doc.doctype in DOCTYPES_DE_COMPRA:
		return ""

	empresa = frappe.get_cached_doc("Company", doc.company)

	return empresa.get("br_conta_deducao_receita") or empresa.get("default_income_account") or ""


def exigir_aliquotas(doc, itens, operacao) -> None:
	"""Recusa a venda com alíquota de IBS ou CBS vazia que a tabela oficial não diz ser zero.

	Chamada também na emissão da NF-e, da NFC-e e do CT-e: a fatura enviada antes desta regra não passa de novo pelo
	`validate`. A devolução de uma nota repete os tributos dela, e a compra não diz o regime do fornecedor.
	"""
	if doc.doctype in DOCTYPES_DE_COMPRA or doc.get("return_against"):
		return

	operacao = replace(operacao, crt=operacao.crt or crt_da_empresa(doc.company))
	problemas = problemas_de_aliquota(itens, operacao, repositorio_da_requisicao())

	if problemas:
		frappe.throw(
			formatar(DOCUMENTO_APURACAO_IMPOSSIVEL, "<br>".join(problemas)),
			title=_("Falta a alíquota de IBS e CBS"),
		)


def apurar_impostos(doc, method=None):
	"""Calcula os tributos brasileiros de cada item e sincroniza a tabela de impostos."""
	if not _pais_e_brasil(doc) or not doc.get("items"):
		return

	if not doc.get("br_apurar_impostos", True):
		# Escape consciente: documento importado de terceiro já traz os impostos do
		# emitente, e recalcular sobre eles produziria valores que não conferem com o
		# XML recebido.
		return

	cabecalho = {
		campo: doc.get(campo)
		for campo in (
			"br_indicador_ie",
			"br_destinado_a_revenda",
			"br_regime_pis_cofins",
			"br_ano_competencia",
			"br_excluir_icms_pis_cofins",
			# A data entra para que `mapeamento._ano_da_operacao` use o ano do próprio
			# documento quando `br_ano_competencia` estiver vazio, em vez do ano-teste
			# fixo da reforma — ver a correção registrada lá.
			"posting_date",
			"transaction_date",
			"is_return",
		)
	}

	cabecalho["crt_empresa"] = "" if doc.doctype in DOCTYPES_DE_COMPRA else crt_da_empresa(doc.company)
	cabecalho["regime_ibs_cbs"] = cabecalho["crt_empresa"] and tipo_do_regime_ibs_cbs(doc.company)
	cabecalho["posting_date"] = _data_da_nota_original(doc) or cabecalho["posting_date"]

	try:
		cabecalho["compra_publica"] = compra_publica_do_documento(doc)
		operacao = operacao_de_documento(cabecalho)
		itens = [item_fiscal_de_linha(linha.as_dict()) for linha in doc.items]
		exigir_aliquotas(doc, itens, operacao)
		apuracao = apurar_documento(itens, operacao)
	except ValueError as e:
		frappe.throw(
			formatar(
				DOCUMENTO_APURACAO_IMPOSSIVEL,
				_("Não foi possível apurar os impostos: {0}").format(str(e)),
			)
		)
		return

	for linha, resultado in zip(doc.items, apuracao.itens, strict=True):
		for campo, valor in resultado_para_campos(resultado).items():
			linha.set(campo, valor)

	_sincronizar_tabela_de_impostos(doc, apuracao.itens)

	maior_ipi = max(item.aliquota_ipi for item in itens)

	avisos = {aviso_sem_aliquota(i.item.classificacao_tributaria, i.ibs_cbs) for i in apuracao.itens}

	for aviso in filter(None, (aviso_de_ipi(operacao.ano, maior_ipi), *avisos)):
		frappe.msgprint(_(aviso), indicator="orange", alert=True)


def _sincronizar_tabela_de_impostos(doc, apuracoes) -> None:
	"""Reescreve as linhas de imposto geradas por este app, preservando as demais.

	A decisão de o que sobrevive está em `reconciliar_tabela_de_impostos`, que é pura e
	testada; aqui fica só a persistência.
	"""
	contas = _contas_configuradas(doc.company)

	if not contas:
		return

	existentes = [linha.as_dict() for linha in doc.get("taxes", [])]
	geradas = linhas_de_imposto(apuracoes, contas, _conta_de_deducao(doc))
	final = reconciliar_tabela_de_impostos(existentes, geradas)

	doc.set("taxes", [])

	# A dedução é conta de resultado, e o ERPNext exige centro de custo nela.
	centro = doc.get("cost_center") or frappe.get_cached_value("Company", doc.company, "cost_center")

	for linha in final:
		doc.append("taxes", {**linha, "cost_center": linha.get("cost_center") or centro})

	_recalcular_totais(doc)


def _recalcular_totais(doc) -> None:
	"""Refaz os totais com as linhas novas: o ERPNext calculou antes deste hook.

	Sem isto a linha aparecia na fatura e não chegava ao razão, que lê o valor em moeda da empresa e o achava zerado.
	"""
	total_anterior = doc.get("grand_total")
	doc.calculate_taxes_and_totals()

	if doc.get("grand_total") != total_anterior:
		doc.validate_all_documents_schedule()
		doc.set_total_in_words()
