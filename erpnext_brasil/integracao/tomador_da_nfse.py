# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê quem paga a `Sales Invoice` e devolve o tomador da NFS-e. A regra está em `fiscal/documento/tomador_do_servico.py`.

Os campos de convênio são do Marley Health (`healthcare` 16.6.1, `setup.py`) e só existem com ele instalado. Sem eles o
tomador é o cliente da fatura.

Sem endereço cadastrado, a nota sai sem ele, que é facultativo; endereço pela metade é recusado. Telefone e e-mail não são
enviados: o leiaute não os exige.
"""

from decimal import Decimal

import frappe

from erpnext_brasil.fiscal.documento.dps_dados import DpsInvalida, EnderecoNacional, TomadorDps
from erpnext_brasil.fiscal.documento.tomador_do_servico import (
	LinhaCobrada,
	conferir_documento_da_operadora,
	quem_paga,
)
from erpnext_brasil.integracao.partes_da_nota import endereco_vinculado

__all__ = ["cliente_que_paga", "tomador_da_nfse"]


def cliente_que_paga(doc) -> str:
	"""O `Customer` em nome de quem a nota sai. Levanta `DpsInvalida` se não for um só."""
	return quem_paga(doc.customer, [_linha_cobrada(linha) for linha in doc.items])


def tomador_da_nfse(doc) -> TomadorDps:
	cliente = cliente_que_paga(doc)
	cadastro = frappe.get_cached_doc("Customer", cliente)
	documento = _texto(cadastro.get("tax_id"))

	if cliente != doc.customer:
		conferir_documento_da_operadora(cliente, documento)

	if not documento:
		raise DpsInvalida(f"O cliente {cliente} não tem CPF ou CNPJ no cadastro", "tomador")

	return TomadorDps(documento, _texto(cadastro.customer_name), _endereco(cliente))


def _linha_cobrada(linha) -> LinhaCobrada:
	operadora = _texto(linha.get("insurance_payor"))

	return LinhaCobrada(
		item=linha.item_code or linha.item_name,
		valor=_decimal(linha.amount),
		coberto=_decimal(linha.get("insurance_coverage_amount")),
		operadora=operadora,
		cliente_da_operadora=_cliente_da_operadora(operadora) if operadora else "",
	)


def _cliente_da_operadora(operadora: str) -> str:
	return _texto(frappe.db.get_value("Insurance Payor", operadora, "customer"))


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


def _texto(valor) -> str:
	return str(valor or "").strip()


def _decimal(valor) -> Decimal:
	return Decimal(str(valor or 0))
