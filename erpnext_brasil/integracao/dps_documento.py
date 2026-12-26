# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê a `Sales Invoice`, a empresa, o cliente e os itens, e devolve os `DadosDps` da NFS-e.

A regra está em `fiscal/documento/`: aqui só se lê o cadastro. O que falta é recusado com o nome do dado.

O que é lido, e de onde
-----------------------
- **Valor do serviço**: a soma dos itens em reais (`base_total`), e o desconto do documento como incondicionado.
- **Discriminação**: o nome do item no cadastro. O nome e a descrição da linha são livres e podem ter dado de paciente.
- **IBS e CBS**: o CST e o cClassTrib da linha, só quando a competência os exige (`ibs_cbs_obrigatorio`). Antes disso o
  grupo é facultativo e não vai.
- **Tomador**: sempre o cliente da fatura. Sem endereço cadastrado, a nota sai sem ele, que é facultativo; endereço pela
  metade é recusado. Telefone e e-mail não são enviados: o leiaute não os exige.

O que é recusado porque a nota sairia errada
--------------------------------------------
Retenção de tributos federais e cobrança fora dos itens (frete ou taxa na tabela de impostos): a DPS tem campo para elas
ou para o valor cheio, mas ainda não há leitura do cadastro que as declare.
"""

from decimal import Decimal

import frappe
from frappe.utils import getdate

from erpnext_brasil import __version__
from erpnext_brasil.fiscal.documento.caminho_nfse import CaminhoNfse
from erpnext_brasil.fiscal.documento.dps_dados import (
	DadosDps,
	DpsInvalida,
	EnderecoNacional,
	IbsCbsDps,
	IssDps,
	PrestadorDps,
	RegimeEspecial,
	ServicoDps,
	SimplesNacional,
	TomadorDps,
	ValoresDps,
)
from erpnext_brasil.fiscal.documento.dps_tributos import ibs_cbs_obrigatorio
from erpnext_brasil.fiscal.documento.fatura_de_servico import (
	APURACOES_DO_SIMPLES,
	REGIMES_ESPECIAIS,
	SIMPLES_POR_REGIME,
	TIPOS_DE_IMUNIDADE,
	TRIBUTACOES_DO_ISS,
	LinhaDeServico,
	carga_da_empresa,
	discriminacao,
	edicao_do_indicador,
	servico_unico,
)
from erpnext_brasil.integracao.configuracao_nfse import caminho_da_empresa, serie_da_dps
from erpnext_brasil.integracao.partes_da_nota import endereco_vinculado
from erpnext_brasil.integracao.repositorio_frappe import repositorio_da_requisicao

__all__ = ["dados_da_dps"]

_CAMPOS_DO_ITEM = (
	"item_name",
	"is_stock_item",
	"br_codigo_tributacao_nacional",
	"br_codigo_tributacao_municipal",
	"br_codigo_nbs",
	"br_indicador_operacao",
)


def dados_da_dps(doc, tp_amb: str, momento) -> DadosDps:
	"""Os dados da NFS-e de `doc`. Levanta `ValueError` com o que falta; não grava nada nem aloca número."""
	competencia = getdate(doc.get("br_competencia_nfse") or doc.posting_date)
	empresa = frappe.get_cached_doc("Company", doc.company)
	municipio = _municipio_do_emissor_nacional(doc.company, competencia)
	linhas = [_linha(linha) for linha in doc.items]
	servico = servico_unico(linhas)
	prestador = _prestador(empresa)

	return DadosDps(
		ambiente=tp_amb,
		emissao=momento,
		competencia=competencia,
		versao_aplicativo=f"erpnext_br {__version__}",
		serie=serie_da_dps(doc.company),
		municipio_emissor=municipio,
		prestador=prestador,
		tomador=_tomador(doc.customer),
		servico=ServicoDps(
			codigo_nacional=servico.codigo_nacional,
			descricao=discriminacao(linhas, competencia),
			municipio_prestacao=_texto(doc.get("br_municipio_prestacao")) or municipio,
			codigo_municipal=servico.codigo_municipal,
			nbs=servico.nbs,
		),
		valores=_valores(doc),
		iss=_iss(doc),
		carga_tributaria=carga_da_empresa(
			prestador.simples,
			_fracao(empresa.get("br_carga_simples")),
			tuple(
				_fracao(empresa.get(campo))
				for campo in ("br_carga_federal", "br_carga_estadual", "br_carga_municipal")
			),
		),
		ibs_cbs=(
			_ibs_cbs(servico)
			if ibs_cbs_obrigatorio(prestador.simples, competencia, servico.codigo_nacional)
			else None
		),
	)


def _texto(valor) -> str:
	return str(valor or "").strip()


def _decimal(valor) -> Decimal:
	return Decimal(str(valor or 0))


def _fracao(percentual) -> Decimal:
	return _decimal(percentual) / 100


def _codigo(mapa: dict, rotulo, campo: str, quem: str):
	"""O código do rótulo. Rótulo desconhecido só chega aqui por importação ou `db.set_value`, e não se adivinha."""
	if rotulo not in mapa:
		raise DpsInvalida(f"{campo} de {quem} não é reconhecido: {rotulo or 'vazio'}")

	return mapa[rotulo]


def _municipio_do_emissor_nacional(company: str, competencia) -> str:
	"""O município da empresa, se a nota sai pelo emissor nacional; senão, recusa antes de qualquer envio."""
	decisao = caminho_da_empresa(company, competencia)
	endereco = endereco_vinculado("Company", company)
	municipio = _texto(endereco.get("br_codigo_municipio_ibge"))

	if decisao.caminho is not CaminhoNfse.NACIONAL:
		raise DpsInvalida(
			f"O app só emite pelo emissor nacional, e o caminho da NFS-e em {endereco.get('city')} ({municipio}) é "
			f"{decisao.caminho.value}. {decisao.motivo}",
			"caminho",
		)

	return municipio


def _prestador(empresa) -> PrestadorDps:
	quem = f"Company {empresa.name}"
	simples = _codigo(SIMPLES_POR_REGIME, empresa.get("br_regime_tributario"), "O regime tributário", quem)
	apuracao, regime = "", RegimeEspecial.NENHUM

	if simples is SimplesNacional.ME_EPP:
		rotulo = empresa.get("br_apuracao_simples_nfse")
		apuracao = _codigo(APURACOES_DO_SIMPLES, rotulo, "A apuração do ISS no Simples", quem)

	if simples is not SimplesNacional.MEI and empresa.get("br_regime_especial_iss"):
		rotulo = empresa.get("br_regime_especial_iss")
		regime = _codigo(REGIMES_ESPECIAIS, rotulo, "O regime especial do ISS", quem)

	inscricao = _texto(empresa.get("br_inscricao_municipal"))

	if empresa.get("br_informar_im_nfse") and not inscricao:
		raise DpsInvalida(f"{quem} manda informar a inscrição municipal na NFS-e, mas ela está vazia")

	return PrestadorDps(
		documento=_texto(empresa.get("tax_id")),
		simples=simples,
		apuracao_simples=apuracao,
		regime_especial=regime,
		inscricao_municipal=inscricao if empresa.get("br_informar_im_nfse") else "",
	)


def _tomador(cliente: str) -> TomadorDps:
	cadastro = frappe.get_cached_doc("Customer", cliente)
	documento = _texto(cadastro.get("tax_id"))

	if not documento:
		raise DpsInvalida(f"O cliente {cliente} não tem CPF ou CNPJ no cadastro", "tomador")

	return TomadorDps(documento, _texto(cadastro.customer_name), _endereco(cliente))


def _endereco(cliente: str) -> EnderecoNacional | None:
	endereco = endereco_vinculado("Customer", cliente)

	if not endereco:
		return None

	if endereco.get("country") != "Brazil":
		raise DpsInvalida(
			f"O endereço do cliente {cliente} é do exterior, que ainda não é montado", "tomador"
		)

	return EnderecoNacional(
		municipio=_texto(endereco.get("br_codigo_municipio_ibge")),
		cep=_texto(endereco.get("pincode")),
		logradouro=_texto(endereco.get("address_line1")),
		numero=_texto(endereco.get("br_numero_endereco")),
		bairro=_texto(endereco.get("br_bairro")),
		complemento=_texto(endereco.get("address_line2")),
	)


def _linha(linha) -> LinhaDeServico:
	item = frappe.get_cached_value("Item", linha.item_code, _CAMPOS_DO_ITEM, as_dict=True)

	if not item:
		raise DpsInvalida(f"A linha {linha.idx} não tem item do cadastro, de onde sai o código do serviço")

	return LinhaDeServico(
		item=linha.item_code,
		nome=_texto(item.item_name),
		quantidade=_decimal(linha.qty),
		codigo_nacional=_texto(item.br_codigo_tributacao_nacional),
		codigo_municipal=_texto(item.br_codigo_tributacao_municipal),
		nbs=_texto(item.br_codigo_nbs),
		indicador_operacao=_texto(item.br_indicador_operacao),
		cst_ibs_cbs=_texto(linha.get("br_cst_ibs_cbs")),
		classificacao=_texto(linha.get("br_cclasstrib")),
		de_estoque=bool(item.is_stock_item),
	)


def _valores(doc) -> ValoresDps:
	if doc.get("br_ir_retido") or doc.get("br_csll_retida"):
		raise DpsInvalida(
			"A fatura tem retenção de tributos federais, que a NFS-e ainda não declara", "valores"
		)

	for linha in doc.get("taxes", []):
		if linha.get("br_gerado_automaticamente") or linha.get("included_in_print_rate"):
			continue

		if linha.base_tax_amount:
			raise DpsInvalida(
				f"A linha {linha.idx} da tabela de impostos ({linha.account_head}) muda o total fora dos itens. "
				"Cobre o valor como item de serviço; retenção na fonte ainda não é declarada na NFS-e",
				"valores",
			)

	return ValoresDps(_decimal(doc.base_total), _decimal(doc.base_discount_amount))


def _iss(doc) -> IssDps:
	tributacao = _codigo(TRIBUTACOES_DO_ISS, doc.get("br_tributacao_iss"), "A tributação do ISS", doc.name)
	imunidade = doc.get("br_tipo_imunidade_iss")

	return IssDps(
		tributacao=tributacao,
		retido_pelo_tomador=bool(doc.get("br_iss_retido")),
		aliquota=_fracao(doc.get("br_aliquota_iss")) or None,
		tipo_imunidade=_codigo(TIPOS_DE_IMUNIDADE, imunidade, "O tipo de imunidade", doc.name)
		if imunidade
		else "",
	)


def _ibs_cbs(servico: LinhaDeServico) -> IbsCbsDps:
	repositorio = repositorio_da_requisicao()
	cst = repositorio.cst().get(servico.cst_ibs_cbs)
	classificacao = repositorio.classificacoes().get(servico.classificacao)

	if not cst or not classificacao:
		raise DpsInvalida(
			f"A NFS-e desta competência exige o CST e o cClassTrib do IBS e da CBS, e os do item {servico.item} "
			f"(CST {servico.cst_ibs_cbs or 'vazio'}, cClassTrib {servico.classificacao or 'vazio'}) não estão nas "
			"tabelas importadas",
			"ibs_cbs",
		)

	# O indicador é do cadastro do item, e o CST, da venda: a mesma consulta pode sair tributada numa e imune noutra.
	indicador = "" if cst.proibe("ind_gIBSCBS") else servico.indicador_operacao

	return IbsCbsDps(cst, classificacao, indicador, edicao_do_indicador(indicador) if indicador else None)
