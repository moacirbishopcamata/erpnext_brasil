# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Mapeia um documento do ERPNext para a árvore da NF-e.

Lê um `Sales Invoice` e produz o que `montar_nfe` espera. Tamanho, casas decimais e caracteres são do lado puro.

Não calcula imposto: **refaz** a apuração do `validate` com as mesmas funções de `mapeamento`. Lê-la dos campos `br_*` seria
uma segunda tradução, com sua própria chance de divergir do que a tela mostra.

O que este módulo **se recusa** a inventar, e por isso falha alto:

- **`transp` e `pag`** vêm de quem chama: "sem transporte" (`modFrete="9"`) e "sem pagamento a destacar" (`tPag="90"`) são
  **afirmações sobre a operação**, não padrões razoáveis de assumir.
- **Natureza da operação, NCM, CFOP, CST do ICMS, endereço, indicador de IE**: cada ausência levanta
  `DadosInsuficientes` dizendo qual campo falta e **em qual cadastro**.

O **CST ou CSOSN do ICMS** depende do regime de quem emite, e a escolha é conferida em
`fiscal/documento/situacao_icms.py`. Os `Select` só oferecem o que `montar_imposto_item` monta.
A **origem da mercadoria** também é exigida: até 2026-12-22 saía sempre como nacional.

O indicador de IE é traduzido, não repassado: a tela guarda texto legível, e o `indIEDest` é `"1"`/`"2"`/`"9"`. A ponte é
`INDICADOR_IE_POR_ROTULO`, e um teste garante que ela cobre todas as opções da tela.
"""

from dataclasses import replace
from datetime import datetime

import frappe

from erpnext_brasil.fiscal.codigos.uf import codigo_da_uf
from erpnext_brasil.fiscal.documento.devolucao import (
	NotaDevolvida,
	identificacao_da_devolucao,
	tributos_da_devolucao_de_compra,
)
from erpnext_brasil.fiscal.documento.imposto_item import grupo_do_difal, montar_imposto_item
from erpnext_brasil.fiscal.documento.nfe import (
	DESTINO_INTERESTADUAL,
	DESTINO_INTERNA,
	MODELO_NFE,
	Emitente,
	Identificacao,
	montar_infnfe,
	montar_nfe,
	sortear_codigo_numerico,
)
from erpnext_brasil.fiscal.documento.produto import MAXIMO_DA_UNIDADE, montar_prod, montar_totais
from erpnext_brasil.fiscal.documento.situacao_icms import origem_da_mercadoria, situacao_do_icms
from erpnext_brasil.fiscal.impostos.apuracao import apurar_documento
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import atividade_na_nota
from erpnext_brasil.fiscal.impostos.transicao_reforma import conferir_ano_de_emissao
from erpnext_brasil.integracao.configuracao_fiscal import agora_da_emissao
from erpnext_brasil.integracao.difal import pendencias_do_difal
from erpnext_brasil.integracao.documento import DOCTYPES_DE_COMPRA, crt_da_empresa
from erpnext_brasil.integracao.ente_publico import compra_publica_do_documento, grupos_da_nota
from erpnext_brasil.integracao.mapeamento import (
	item_fiscal_de_linha,
	operacao_de_documento,
	valores_do_produto,
)
from erpnext_brasil.integracao.partes_da_nota import (
	DadosInsuficientes,
	_endereco_vinculado,
	_exigir,
	_grupo_endereco,
	destinatario_do_documento,
	endereco_do_destinatario,
)
from erpnext_brasil.integracao.rastreabilidade import montar_rastro_da_linha
from erpnext_brasil.integracao.regime_ibs_cbs import (
	composicao_da_empresa,
	emitente_com_regime_ibs_cbs,
	tipo_do_regime_ibs_cbs,
)
from erpnext_brasil.integracao.validacao_fiscal import conferir_grupos_montados
from erpnext_brasil.setup.custom_fields import CRT_POR_REGIME, INDICADOR_IE_POR_ROTULO

__all__ = ["DadosInsuficientes", "emitente_da_empresa", "itens_do_documento", "montar_nfe_do_documento"]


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


def _emitente(company: str) -> tuple[Emitente, dict]:
	"""O emitente e o endereço dele, de onde também saem o `cUF` e o `cMunFG` do `ide`."""
	empresa = frappe.get_cached_doc("Company", company)
	onde = f"endereço da Company {company}"
	endereco = _grupo_endereco(_endereco_vinculado("Company", company), onde)

	emitente = Emitente(
		cnpj=_exigir(empresa.get("tax_id"), "CNPJ do emitente", f"Company {company}"),
		nome=_exigir(empresa.get("company_name"), "razão social", f"Company {company}"),
		inscricao_estadual=_exigir(
			empresa.get("br_inscricao_estadual"), "inscrição estadual", f"Company {company}"
		),
		regime_tributario=_regime_tributario(empresa, company),
		endereco=endereco,
	)

	return emitente, endereco


emitente_da_empresa = _emitente
"""Nome público para quem precisa do CNPJ e da UF do emitente sem montar um documento (ex.: inutilização)."""


def _regime_tributario(empresa, company: str) -> str:
	rotulo = _exigir(empresa.get("br_regime_tributario"), "regime tributário", f"Company {company}")
	crt = CRT_POR_REGIME.get(rotulo)

	if not crt:
		raise DadosInsuficientes(
			f"regime tributário {rotulo!r} da Company {company} não tem CRT correspondente; "
			f"esperado um de {sorted(CRT_POR_REGIME)}"
		)

	return crt


def _identificacao(
	doc, endereco_emitente: dict, serie: str, ambiente: str, agora: datetime | None = None
) -> Identificacao:
	"""O grupo `ide`. `cUF` e `cMunFG` são os do **emitente**, onde o fato gerador ocorre."""
	uf_emitente = endereco_emitente["UF"]
	uf_destino = endereco_do_destinatario(doc)["UF"]

	numero = _exigir(doc.get("br_numero_nfe"), "número da NF-e", f"{doc.doctype} {doc.name}")

	return Identificacao(
		uf=codigo_da_uf(uf_emitente),
		municipio_fato_gerador=endereco_emitente["cMun"],
		natureza_operacao=_exigir(
			doc.get("br_natureza_operacao"), "natureza da operação", f"{doc.doctype} {doc.name}"
		),
		serie=serie,
		numero=numero,
		codigo_numerico=sortear_codigo_numerico(numero),
		emissao=agora or agora_da_emissao(),
		destino=DESTINO_INTERNA if uf_destino == uf_emitente else DESTINO_INTERESTADUAL,
		modelo=MODELO_NFE,
		# Não contribuinte é sempre consumidor final: a combinação contrária é a rejeição 696.
		consumidor_final="1" if INDICADOR_IE_POR_ROTULO.get(doc.get("br_indicador_ie")) == "9" else "0",
		ambiente="1" if ambiente == "producao" else "2",
	)


def _unidade(nome: str) -> str:
	"""`uCom` tem 6 posições: o símbolo cadastrado na unidade serve quando o nome não cabe."""
	if len(nome) <= MAXIMO_DA_UNIDADE:
		return nome

	return frappe.get_cached_value("UOM", nome, "symbol") or nome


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

	apuracao = apurar_documento([item_fiscal_de_linha(linha.as_dict()) for linha in doc.items], operacao)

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
			unidade=_unidade(_exigir(linha.get("uom") or item.get("stock_uom"), "unidade", onde)),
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


def montar_nfe_do_documento(
	doc,
	serie: str,
	ambiente: str,
	transp: dict,
	pag: dict,
	cobr=None,
	agora: datetime | None = None,
	devolvida: NotaDevolvida | None = None,
) -> dict:
	"""A árvore `NFe` completa e **ainda não assinada**, a partir de um documento.

	`transp` e `pag` vêm de quem chama porque descrevem fatos da operação que este módulo
	não tem como saber — ver docstring do módulo. `devolvida` é a nota que uma devolução desfaz; nesse caso
	`doc` já vem em valores positivos (`devolucao_nfe.em_valores_positivos`).
	"""
	if not doc.get("items"):
		raise DadosInsuficientes(f"{doc.doctype} {doc.name} não tem itens")

	emitente, endereco_emitente = _emitente(_exigir(doc.get("company"), "empresa", doc.name))
	emissao = agora or agora_da_emissao()
	emitente = emitente_com_regime_ibs_cbs(emitente, doc.company, emissao.date())
	itens, produtos, apuracao = itens_do_documento(doc, emissao)
	publicos = grupos_da_nota(doc, emitente.cnpj)
	identificacao = _identificacao(doc, endereco_emitente, serie, ambiente, emissao)

	totais = montar_totais(apuracao.itens, produtos, publicos.pop("retencao"))

	if devolvida:
		identificacao = replace(identificacao, **identificacao_da_devolucao(devolvida))

		if devolvida.de_compra:
			itens, totais = tributos_da_devolucao_de_compra(
				itens, totais, devolvida.percentuais, devolvida.crt
			)

	return montar_nfe(
		montar_infnfe(
			identificacao=identificacao,
			emitente=emitente,
			destinatario=destinatario_do_documento(doc),
			itens=itens,
			totais=totais,
			transp=transp,
			pag=pag,
			cobr=cobr,
			**publicos,
		)
	)
