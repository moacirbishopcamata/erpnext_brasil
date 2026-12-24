# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a empresa tem cadastrado para a NFS-e: por qual emissor ela sai e a série da DPS.

A regra está em `fiscal/documento/caminho_nfse.py` e `fiscal/documento/identificador_nfse.py`; aqui se lê o cadastro.
O campo do emissor só responde quando a regra não sabe. O município vem do endereço da empresa, o mesmo que a NF-e usa.

Ainda não há emissão: quem vai chamar `caminho_da_empresa` e `serie_da_dps` é a tarefa 4.7 da change
`nfse-e-modais-de-transporte`. Até lá, só a conferência do cadastro roda em produção.
"""

from datetime import date

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import (
	CADASTRO_CAMINHO_NFSE_INCOERENTE,
	CADASTRO_SERIE_DPS_INVALIDA,
	formatar,
)
from erpnext_brasil.fiscal.documento.caminho_nfse import (
	CaminhoIncoerente,
	DecisaoDeCaminho,
	caminho_com_escolha,
)
from erpnext_brasil.fiscal.documento.identificador_nfse import (
	IdentificadorInvalido,
	serie_do_aplicativo,
)
from erpnext_brasil.integracao.configuracao_fiscal import ConfiguracaoFiscalAusente
from erpnext_brasil.integracao.nfe_documento import _endereco_vinculado

__all__ = ["caminho_da_empresa", "conferir_nfse_da_empresa", "serie_da_dps"]

_CAMPOS_DO_CAMINHO = ("br_caminho_nfse", "br_regime_tributario")


def _municipio(company: str) -> str:
	return (_endereco_vinculado("Company", company).get("br_codigo_municipio_ibge") or "").strip()


def caminho_da_empresa(company: str, competencia: date) -> DecisaoDeCaminho:
	"""O emissor da NFS-e da empresa para um serviço daquela competência; a dúvida volta como `DESCONHECIDO`.

	Levanta `ConfiguracaoFiscalAusente` sem o município no endereço, e `CaminhoIncoerente` se o cadastro contradiz a
	regra.
	"""
	municipio = _municipio(company)

	if not municipio:
		raise ConfiguracaoFiscalAusente(
			f"O endereço da empresa {company} não tem o código IBGE do município, que decide o emissor da NFS-e."
		)

	empresa = frappe.db.get_value("Company", company, _CAMPOS_DO_CAMINHO, as_dict=True)

	return caminho_com_escolha(
		municipio, empresa.br_regime_tributario or "", competencia, empresa.br_caminho_nfse or ""
	)


def serie_da_dps(company: str) -> str:
	"""A série da DPS, sem zeros à esquerda. Levanta `ConfiguracaoFiscalAusente` se a empresa não a tem."""
	serie = (frappe.db.get_value("Company", company, "br_serie_nfse") or "").strip()

	if not serie:
		raise ConfiguracaoFiscalAusente(f"A empresa {company} não tem a Série da DPS preenchida.")

	# Conferida também na leitura: `db.set_value` e importação de dados não passam pelo `validate`.
	return serie_do_aplicativo(serie)


def conferir_nfse_da_empresa(doc, method=None) -> None:
	"""`validate` da `Company`: normaliza a série e recusa o emissor que a regra contradiz."""
	if doc.get("country") != "Brazil":
		return

	if doc.get("br_serie_nfse"):
		try:
			doc.br_serie_nfse = serie_do_aplicativo(doc.br_serie_nfse)
		except IdentificadorInvalido as erro:
			frappe.throw(formatar(CADASTRO_SERIE_DPS_INVALIDA, str(erro)), title=_("Série da DPS"))

	_conferir_caminho(doc)


def _conferir_caminho(doc) -> None:
	"""Só quando o emissor ou o regime muda.

	A regra depende da data: um cadastro certo em outubro passa a contradizê-la em novembro, e isso não pode impedir
	ninguém de salvar a empresa por outro motivo. A emissão confere de novo, pela competência.
	"""
	if not doc.get("br_caminho_nfse") or not any(map(doc.has_value_changed, _CAMPOS_DO_CAMINHO)):
		return

	municipio = _municipio(doc.name)

	if not municipio:
		return

	hoje = frappe.utils.getdate()

	try:
		caminho_com_escolha(municipio, doc.get("br_regime_tributario") or "", hoje, doc.br_caminho_nfse)
	except CaminhoIncoerente as erro:
		frappe.throw(formatar(CADASTRO_CAMINHO_NFSE_INCOERENTE, str(erro)), title=_("Emissor da NFS-e"))
