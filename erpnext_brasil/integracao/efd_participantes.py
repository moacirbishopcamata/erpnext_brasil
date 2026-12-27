# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os participantes da EFD: o código que o `C100` cita e o cadastro que o `0150` declara para ele.

As duas pontas moram juntas porque só valem se concordarem: quem escreve o `C100` e quem monta o `0150` usam
`codigo_da_parte`.

O endereço é o mesmo que a NF-e leva (`partes_da_nota`), lido do cadastro de hoje. O guia pede os dados "atualizados no
último evento fiscal" do período: quem mudou de endereço depois dele sai com o novo, e a alteração (`0175`) não é gerada.

Estado de verificação: exercitada em site real por `tests_bench/test_efd_cadastros.py`.
"""

import frappe
from frappe import _

from erpnext_brasil.contabil.efd_bloco_0 import PAIS_BRASIL, Participante
from erpnext_brasil.contabil.efd_cadastros import codigo_do_participante, reunir, texto_do_cadastro
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido
from erpnext_brasil.integracao.leitura_em_lote import ler_por_nome
from erpnext_brasil.integracao.partes_da_nota import endereco_vinculado

__all__ = ["codigo_da_parte", "inscricao_estadual", "participantes_citados", "so_letras_e_digitos"]

_PARTES = {"customer": ("Customer", "C"), "supplier": ("Supplier", "F")}
"""Campo do documento → DocType da parte e a letra que separa os dois no código."""

_DOCUMENTOS = (
	("Sales Invoice", "customer", "customer"),
	# O participante do CT-e é o tomador, que pode não ser o cliente da fatura.
	("Sales Invoice", "br_remetente_cte", "customer"),
	("Sales Invoice", "br_destinatario_cte", "customer"),
	("POS Invoice", "customer", "customer"),
	("Purchase Invoice", "supplier", "supplier"),
)
"""DocType, coluna que guarda o nome e o tipo da parte."""

_NOMES_DO_BRASIL = ("Brazil", "Brasil")
_TAMANHO_DO_CPF = 11
_TAMANHO_DO_CNPJ = 14


def so_letras_e_digitos(valor) -> str:
	"""Documento sem máscara. Letras ficam: o CNPJ passou a ser alfanumérico."""
	return "".join(c for c in str(valor or "") if c.isalnum()).upper()


def inscricao_estadual(valor) -> str:
	"""`IE` sem máscara. "ISENTO" é palavra da NF-e; aqui o campo é conferido como número e quem não tem o deixa vazio."""
	numero = so_letras_e_digitos(valor)

	return "" if numero.startswith("ISENT") else numero


def codigo_da_parte(campo: str, nome: str | None) -> str:
	"""`COD_PART` do cliente ou fornecedor de um documento, pelo campo em que ele está. Sem parte, vazio."""
	if not nome:
		return ""

	doctype, letra = _PARTES[campo]

	return codigo_do_participante(
		letra, nome, so_letras_e_digitos(frappe.get_cached_value(doctype, nome, "tax_id"))
	)


def participantes_citados(
	company: str, data_inicial: str, data_final: str, codigos: frozenset[str]
) -> tuple[list[Participante], list[str]]:
	"""Os cadastros dos `codigos` que os Blocos C e D citaram, e o que falta neles.

	A empresa que é cliente e fornecedora tem um código só; vale o cadastro de cliente, lido primeiro.
	"""
	partes: dict[str, tuple[str, frappe._dict]] = {}

	for campo, (doctype, _letra) in _PARTES.items():
		campos = ("tax_id", f"{campo}_name", "br_inscricao_estadual", "br_suframa")
		nomes = _nomes_no_periodo(campo, company, data_inicial, data_final) if codigos else set()

		for cadastro in ler_por_nome(doctype, nomes, campos).values():
			codigo = codigo_da_parte(campo, cadastro.name)

			if codigo in codigos:
				partes.setdefault(codigo, (campo, cadastro))

	return reunir(
		(
			f"{_(_PARTES[campo][0])} {cadastro.name}",
			lambda c=codigo, f=campo, p=cadastro: _participante(c, f, p),
		)
		for codigo, (campo, cadastro) in partes.items()
	)


def _nomes_no_periodo(campo: str, company: str, data_inicial: str, data_final: str) -> set[str]:
	nomes: set[str] = set()

	for doctype, coluna, tipo in _DOCUMENTOS:
		if tipo != campo:
			continue

		nomes.update(
			frappe.get_all(
				doctype,
				filters={
					"company": company,
					"docstatus": 1,
					"posting_date": ["between", [data_inicial, data_final]],
				},
				pluck=coluna,
			)
		)

	return nomes - {None, ""}


def _participante(codigo: str, campo: str, parte) -> Participante:
	doctype = _PARTES[campo][0]
	endereco = endereco_vinculado(doctype, parte.name)

	if not endereco:
		raise EfdInvalido("falta o endereço (END): nenhum está ligado ao cadastro")

	pais = _codigo_do_pais(endereco.get("country"))
	comum = {
		"codigo": codigo,
		"nome": texto_do_cadastro(parte.get(f"{campo}_name") or parte.name, 100),
		"codigo_pais": pais,
		"numero": texto_do_cadastro(endereco.get("br_numero_endereco"), 10),
		"complemento": texto_do_cadastro(endereco.get("address_line2"), 60),
		"bairro": texto_do_cadastro(endereco.get("br_bairro"), 60),
	}
	logradouro = endereco.get("address_line1")

	if pais != PAIS_BRASIL:
		# O guia manda deixar documento e município vazios e pôr cidade e país no próprio endereço.
		partes_do_endereco = (logradouro, endereco.get("city"), endereco.get("country"))

		return Participante(
			endereco=texto_do_cadastro(" - ".join(filter(None, partes_do_endereco)), 60), **comum
		)

	documento = so_letras_e_digitos(parte.get("tax_id"))

	return Participante(
		cnpj=documento if len(documento) == _TAMANHO_DO_CNPJ else "",
		cpf=documento if len(documento) == _TAMANHO_DO_CPF else "",
		inscricao_estadual=inscricao_estadual(parte.get("br_inscricao_estadual")),
		codigo_municipio=str(endereco.get("br_codigo_municipio_ibge") or "").strip(),
		suframa=so_letras_e_digitos(parte.get("br_suframa")),
		endereco=texto_do_cadastro(logradouro, 60),
		**comum,
	)


def _codigo_do_pais(pais: str | None) -> str:
	"""`COD_PAIS`. Sem código no cadastro do país é recusado: supor Brasil declararia o estrangeiro como brasileiro."""
	if not pais or pais in _NOMES_DO_BRASIL:
		return PAIS_BRASIL

	codigo = so_letras_e_digitos(frappe.get_cached_value("Country", pais, "br_codigo_bacen"))

	if not codigo:
		raise EfdInvalido(f"preencha o Código do País (BACEN) no cadastro do país {pais!r}")

	return codigo
