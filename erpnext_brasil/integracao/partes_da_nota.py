# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Quem está na nota: leitura do cadastro da outra parte e do endereço, dizendo onde falta o dado.

Separado de `nfe_documento` quando a devolução de compra passou a ter o **fornecedor** como destinatário. Até então o
cliente estava escrito em três lugares da montagem.

Estado de verificação: exercitada em site real por `tests_bench/test_emissao_nfe.py` e `test_devolucao_de_compra.py`.
"""

import frappe

from erpnext_brasil.fiscal.documento.nfe import Destinatario, montar_endereco
from erpnext_brasil.integracao.documento import DOCTYPES_DE_COMPRA
from erpnext_brasil.setup.custom_fields import INDICADOR_IE_POR_ROTULO

__all__ = [
	"DadosInsuficientes",
	"destinatario_do_documento",
	"endereco_do_destinatario",
	"endereco_vinculado",
	"parte_da_nota",
]


class DadosInsuficientes(ValueError):
	"""O documento não tem o que a NF-e exige — nunca preenchido por suposição."""


def _exigir(valor, campo: str, onde: str) -> str:
	texto = str(valor or "").strip()

	if not texto:
		raise DadosInsuficientes(f"{campo} é obrigatório na NF-e e está vazio em {onde}")

	return texto


def endereco_vinculado(doctype: str, nome: str) -> dict:
	"""O `Address` ligado à parte, como `dict`. Vazio quando não há.

	O contato também se liga à parte por `Dynamic Link`, e `parent_doctype` só serve à permissão: sem o `parenttype` no
	filtro, o cliente com contato cadastrado podia devolver o nome do contato, e a emissão parava sem achar o endereço.
	"""
	ligacao = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": doctype, "link_name": nome, "parenttype": "Address"},
		fields=["parent"],
		limit=1,
		parent_doctype="Address",
	)

	if not ligacao:
		return {}

	return frappe.get_cached_doc("Address", ligacao[0].parent).as_dict()


def uf_da_parte(doctype: str, nome: str) -> str:
	"""A UF do endereço que vai na nota, ou vazio: na gravação do rascunho a falta dele ainda não é erro."""
	return str(endereco_vinculado(doctype, nome).get("state") or "").strip().upper()


def _grupo_endereco(endereco: dict, onde: str) -> dict:
	"""O endereço do cadastro no sub-grupo `enderEmit`/`enderDest`, dizendo onde falta o dado."""
	return montar_endereco(
		logradouro=_exigir(endereco.get("address_line1"), "logradouro", onde),
		numero=_exigir(endereco.get("br_numero_endereco"), "número do endereço", onde),
		bairro=_exigir(endereco.get("br_bairro"), "br_bairro", onde),
		codigo_municipio=_exigir(endereco.get("br_codigo_municipio_ibge"), "código IBGE do município", onde),
		municipio=_exigir(endereco.get("city"), "município", onde),
		uf=_exigir(endereco.get("state"), "UF", onde),
		cep=_exigir(endereco.get("pincode"), "CEP", onde),
	)


def parte_da_nota(doc) -> tuple[str, str]:
	"""O DocType e o nome de quem está do outro lado: o cliente ou, na devolução de compra, o fornecedor."""
	compra = doc.doctype in DOCTYPES_DE_COMPRA
	doctype, campo, rotulo = (
		("Supplier", "supplier", "fornecedor") if compra else ("Customer", "customer", "cliente")
	)

	return doctype, _exigir(doc.get(campo), rotulo, f"{doc.doctype} {doc.name}")


def endereco_do_destinatario(doc) -> dict:
	doctype, nome = parte_da_nota(doc)

	return _grupo_endereco(endereco_vinculado(doctype, nome), f"endereço do {doctype} {nome}")


def destinatario_do_documento(doc) -> Destinatario:
	doctype, nome = parte_da_nota(doc)
	parte = frappe.get_cached_doc(doctype, nome)
	rotulo = _exigir(doc.get("br_indicador_ie"), "indicador de IE", f"{doc.doctype} {doc.name}")
	indicador = INDICADOR_IE_POR_ROTULO.get(rotulo)

	if not indicador:
		raise DadosInsuficientes(
			f"indicador de IE {rotulo!r} não tem indIEDest correspondente; "
			f"esperado um de {sorted(INDICADOR_IE_POR_ROTULO)}"
		)

	documento = "".join(c for c in str(parte.get("tax_id") or "") if c.isalnum())

	return Destinatario(
		nome=_exigir(parte.get(f"{frappe.scrub(doctype)}_name"), "nome do destinatário", f"{doctype} {nome}"),
		indicador_ie=indicador,
		cnpj_cpf=_exigir(documento, "CNPJ/CPF do destinatário", f"{doctype} {nome}"),
		inscricao_estadual=str(parte.get("br_inscricao_estadual") or "").strip(),
		endereco=endereco_do_destinatario(doc),
	)
