# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os itens da nota: das linhas do documento aos grupos `prod` e `imposto`, com a apuração que os sustenta.

Vale para a NF-e (`nfe_documento.py`) e para a NFC-e (`nfce_documento.py`).

Não calcula imposto: **refaz** a apuração do `validate` com as mesmas funções de `mapeamento`. Lê-la dos campos `br_*` seria
uma segunda tradução, com sua própria chance de divergir do que a tela mostra.

NCM, CFOP, CST do ICMS e origem da mercadoria não são inventados: cada ausência levanta `DadosInsuficientes` dizendo qual
campo falta e **em qual cadastro**. O **CST ou CSOSN** depende do regime de quem emite, e a escolha é conferida em
`fiscal/documento/situacao_icms.py`. A origem também é exigida: até 2026-12-22 saía sempre como nacional.
"""

from datetime import datetime

import frappe

from erpnext_brasil.fiscal.documento.imposto_item import grupo_do_difal, montar_imposto_item
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFE
from erpnext_brasil.fiscal.documento.produto import montar_prod
from erpnext_brasil.fiscal.documento.situacao_icms import origem_da_mercadoria, situacao_do_icms
from erpnext_brasil.fiscal.impostos.apuracao import apurar_documento
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import atividade_na_nota
from erpnext_brasil.fiscal.impostos.transicao_reforma import conferir_ano_de_emissao
from erpnext_brasil.integracao.difal import pendencias_do_difal
from erpnext_brasil.integracao.documento import DOCTYPES_DE_COMPRA, crt_da_empresa, exigir_aliquotas
from erpnext_brasil.integracao.ente_publico import compra_publica_do_documento
from erpnext_brasil.integracao.mapeamento import (
	item_fiscal_de_linha,
	operacao_de_documento,
	valores_do_produto,
)
from erpnext_brasil.integracao.partes_da_nota import DadosInsuficientes, _exigir
from erpnext_brasil.integracao.rastreabilidade import montar_rastro_da_linha
from erpnext_brasil.integracao.regime_ibs_cbs import composicao_da_empresa, tipo_do_regime_ibs_cbs
from erpnext_brasil.integracao.unidade_de_medida import codigo_da_unidade
from erpnext_brasil.integracao.validacao_fiscal import conferir_grupos_montados
from erpnext_brasil.setup.custom_fields import INDICADOR_IE_POR_ROTULO

__all__ = ["itens_do_documento"]

# Campos do cabeçalho que a apuração consome — a mesma lista de `documento.apurar_impostos`.
_CAMPOS_DO_CABECALHO = (
	"br_indicador_ie",
	"br_destinado_a_revenda",
	"br_regime_pis_cofins",
	"br_ano_competencia",
	"br_excluir_icms_pis_cofins",
	"posting_date",
	"transaction_date",
)


def itens_do_documento(doc, emissao: datetime, modelo: str = MODELO_NFE):
	"""Os itens e as apurações na mesma ordem: `montar_totais` precisa dos dois alinhados."""
	cabecalho = {campo: doc.get(campo) for campo in _CAMPOS_DO_CABECALHO}
	# A devolução ao fornecedor do regime normal repete os tributos dele: com o nosso regime, a apuração do Simples os
	# zeraria. Vazio é o que a própria compra usa (`documento.py`). O grupo do Simples vem em `devolucao.py`.
	do_fornecedor = doc.doctype in DOCTYPES_DE_COMPRA and any(linha.get("br_cst_icms") for linha in doc.items)
	cabecalho["crt_empresa"] = "" if do_fornecedor else crt_da_empresa(doc.company)
	cabecalho["regime_ibs_cbs"] = "" if do_fornecedor else tipo_do_regime_ibs_cbs(doc.company)
	cabecalho["compra_publica"] = compra_publica_do_documento(doc)
	operacao = operacao_de_documento(cabecalho)

	# A devolução repete os tributos do ano da venda, que pode ser outro (NT 2026.005, item 2.4).
	if not doc.get("is_return"):
		conferir_ano_de_emissao(operacao.ano, emissao)

	itens_fiscais = [item_fiscal_de_linha(linha.as_dict()) for linha in doc.items]
	exigir_aliquotas(doc, itens_fiscais, operacao)
	apuracao = apurar_documento(itens_fiscais, operacao)

	composicao = composicao_da_empresa(doc.company, emissao.date())
	nao_contribuinte = INDICADOR_IE_POR_ROTULO.get(doc.get("br_indicador_ie"), "9") == "9"
	itens = []
	produtos = []

	for linha, resultado in zip(doc.items, apuracao.itens, strict=True):
		item = frappe.get_cached_doc("Item", linha.item_code)
		onde = f"Item {linha.item_code}"

		prod = montar_prod(
			codigo=linha.item_code,
			descricao=_exigir(linha.get("description") or item.get("item_name"), "descrição", onde),
			ncm=_exigir(item.get("br_ncm"), "NCM", onde),
			cfop=_exigir(linha.get("br_cfop_sugerido"), "CFOP", f"linha do {onde}"),
			unidade=codigo_da_unidade(_exigir(linha.get("uom") or item.get("stock_uom"), "unidade", onde)),
			quantidade=linha.get("qty"),
			valor_unitario=linha.get("rate"),
			**valores_do_produto(linha),
			cest=str(item.get("br_cest") or "").strip(),
			# Vazio na maioria dos produtos: linha sem lote não leva o grupo.
			lotes=montar_rastro_da_linha(linha),
			atividade_sn=atividade_na_nota(composicao, linha.get("br_atividade_sn"), f"linha do {onde}"),
		)

		produtos.append(prod)
		# Sem `@nItem`: quem numera é `montar_infnfe`. Numerar aqui também daria duas fontes ao mesmo dado.
		itens.append(
			{
				"prod": prod,
				**montar_imposto_item(
					resultado,
					icms_uf_dest=grupo_do_difal(resultado),
					origem=_exigir(origem_da_mercadoria(linha, item), "origem da mercadoria", onde),
					**situacao_do_icms(
						linha, cabecalho["crt_empresa"], nao_contribuinte, modelo, f"linha do {onde}"
					),
				),
			}
		)

	# O envio da fatura já recusa; aqui alcança a que foi enviada antes de o app calcular o DIFAL.
	if (
		modelo == MODELO_NFE
		and doc.doctype not in DOCTYPES_DE_COMPRA
		and (faltas := pendencias_do_difal(doc))
	):
		raise DadosInsuficientes("; ".join(faltas))

	conferir_grupos_montados(itens)

	return itens, produtos, apuracao
