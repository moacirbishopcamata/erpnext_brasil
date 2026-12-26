# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os `Transmissao Fiscal` de um documento e devolve a situação fiscal dele.

Por que a tela precisa disto
----------------------------------
Antes deste módulo, o `Sales Invoice` decidia o que oferecer olhando `br_chave_acesso`: um
campo local, gravado na emissão. Isso basta para saber que **houve** emissão e não basta
para nada além — uma nota cancelada continua com a chave preenchida, então a tela seguia
oferecendo "Cancelar NF-e" para algo já cancelado, e nada dizia ao usuário que o documento
não vale mais.

A situação real não está no documento: está espalhada pelos registros de transmissão, e
depende do **tipo** de cada um (ver `fiscal/documento/situacao_fiscal.py`, onde a regra
vive e é testada sem bench).

Este módulo é só o adaptador: lê o site, monta `RegistroLido`, chama a função pura e
serializa. Nenhuma regra de domínio aqui — se aparecer um `if` decidindo o que vale perante
o Fisco, ele está no arquivo errado.

Permissão
---------------
`frappe.has_permission(..., throw=True)` antes de ler. O método é `@frappe.whitelist()`,
portanto alcançável por qualquer sessão autenticada: sem a checagem, ele contaria quantas
notas um documento teve e devolveria chave e protocolo a quem não pode nem abrir o
documento.
"""

from dataclasses import asdict

import frappe

from erpnext_brasil.fiscal.documento.situacao_fiscal import (
	FAMILIA_NFE,
	RegistroLido,
	SituacaoFiscal,
	da_familia,
	sem_as_substituidas,
	situacao_do_documento,
)
from erpnext_brasil.integracao.fila_fiscal import esta_na_fila
from erpnext_brasil.integracao.nfse_da_fatura import e_de_servico

__all__ = ["contingencia_do_documento", "ler_situacao", "registros_do_documento", "situacao_fiscal"]

CAMPOS_LIDOS = ("name", "tipo", "situacao", "chave_acesso", "protocolo")
"""O que basta para decidir a situação — deliberadamente sem os XML.

Um `Transmissao Fiscal` guarda o XML enviado e o de retorno, que somam centenas de KB. A
tela precisa deles nunca; trazê-los a cada `refresh` de formulário transformaria um
indicador em transferência de megabytes por clique.
"""


def registros_do_documento(doctype: str, name: str, ambiente: str = "") -> list[RegistroLido]:
	"""Os registros de transmissão deste documento, no vocabulário do módulo puro.

	`ambiente` é o rótulo do DocType (`Produção`, `Homologação`); vazio traz os dois.
	"""
	filtros = {"documento_tipo": doctype, "documento": name}

	if ambiente:
		filtros["ambiente"] = ambiente

	linhas = frappe.get_all(
		"Transmissao Fiscal",
		filters=filtros,
		fields=list(CAMPOS_LIDOS),
		order_by="creation asc",
	)

	return [
		RegistroLido(
			tipo=linha.get("tipo") or "",
			situacao=linha.get("situacao") or "",
			chave_acesso=linha.get("chave_acesso") or "",
			protocolo=linha.get("protocolo") or "",
			nome=linha.get("name") or "",
		)
		for linha in linhas
	]


def contingencia_do_documento(doctype: str, name: str):
	"""A `Pendencia Nfce` deste documento, ou `None` se ele não saiu em contingência."""
	campos = ["name", "situacao", "chave_primeira", "primeira_nota", "transmitir_ate", "exige_tratamento"]
	pendencias = frappe.get_all(
		"Pendencia Nfce", {"tipo_documento": doctype, "documento": name}, campos, limit_page_length=1
	)

	return pendencias[0] if pendencias else None


def ler_situacao(doctype: str, name: str, familia: str = FAMILIA_NFE) -> tuple[SituacaoFiscal, dict | None]:
	"""A situação fiscal e a contingência, sem conferir permissão: isso é de quem chama."""
	contingencia = contingencia_do_documento(doctype, name)
	registros = da_familia(registros_do_documento(doctype, name), familia)
	substituidas = [contingencia.chave_primeira] if contingencia and contingencia.chave_primeira else []

	return situacao_do_documento(sem_as_substituidas(registros, substituidas)), contingencia


@frappe.whitelist()
def situacao_fiscal(doctype: str, name: str, familia: str = FAMILIA_NFE) -> dict:
	"""Situação fiscal do documento, para a tela.

	Devolve os campos de `SituacaoFiscal` — `situacao`, `chave_acesso`, `protocolo`,
	`registro`, `cartas_de_correcao`, `registros`, `motivos` — mais `emitido` e `vale`,
	que são propriedades e não entram no `asdict`.

	`familia` é `"nfe"` (padrão: NF-e e NFC-e) ou `"cte"`: a fatura de transporte tem as duas
	histórias no mesmo documento, e cada botão pergunta só pela sua.

	Nunca levanta por ausência de registro: documento sem transmissão é o caso comum, e
	tem resposta própria (`Não emitido`).
	"""
	frappe.has_permission(doctype, "read", doc=name, throw=True)

	situacao, contingencia = ler_situacao(doctype, name, familia)

	# `em_fila` **não** vem dos registros: vem da fila. É o estado que existe entre o
	# clique e o `Transmissao Fiscal`, e não pertence ao domínio fiscal — um documento
	# enfileirado não tem situação perante o Fisco, tem uma tarefa pendente.
	return {
		**asdict(situacao),
		"motivos": list(situacao.motivos),
		"emitido": situacao.emitido,
		"vale": situacao.vale,
		"em_fila": esta_na_fila(doctype, name),
		# Também não é situação fiscal: a nota off-line vale desde a emissão, e falta a autorização.
		"contingencia": contingencia,
		# A tela da NF-e se cala: a nota desta fatura é a NFS-e, de `situacao_nfse`.
		"de_servico": doctype == "Sales Invoice" and e_de_servico(name),
	}
