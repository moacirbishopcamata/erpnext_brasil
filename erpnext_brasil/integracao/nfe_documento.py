# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Mapeia um documento do ERPNext para a árvore da NF-e.

Lê um `Sales Invoice` e produz o que `montar_nfe` espera. Tamanho, casas decimais e caracteres são do lado puro.

Os itens e a apuração vêm de `itens_da_nota.py`; o destinatário, de `partes_da_nota.py`.

O que este módulo **se recusa** a inventar, e por isso falha alto:

- **`transp` e `pag`** vêm de quem chama: "sem transporte" (`modFrete="9"`) e "sem pagamento a destacar" (`tPag="90"`) são
  **afirmações sobre a operação**, não padrões razoáveis de assumir.
- **Natureza da operação, endereço, indicador de IE**: cada ausência levanta `DadosInsuficientes` dizendo qual campo
  falta e **em qual cadastro**.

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
from erpnext_brasil.fiscal.documento.produto import montar_totais
from erpnext_brasil.integracao.configuracao_fiscal import agora_da_emissao
from erpnext_brasil.integracao.ente_publico import grupos_da_nota
from erpnext_brasil.integracao.informacoes_complementares import infadic_do_documento
from erpnext_brasil.integracao.itens_da_nota import itens_do_documento
from erpnext_brasil.integracao.partes_da_nota import (
	DadosInsuficientes,
	_exigir,
	_grupo_endereco,
	destinatario_do_documento,
	endereco_do_destinatario,
	endereco_vinculado,
)
from erpnext_brasil.integracao.regime_ibs_cbs import emitente_com_regime_ibs_cbs
from erpnext_brasil.setup.custom_fields import CRT_POR_REGIME, INDICADOR_IE_POR_ROTULO

__all__ = ["DadosInsuficientes", "emitente_da_empresa", "montar_nfe_do_documento"]


def _emitente(company: str) -> tuple[Emitente, dict]:
	"""O emitente e o endereço dele, de onde também saem o `cUF` e o `cMunFG` do `ide`."""
	empresa = frappe.get_cached_doc("Company", company)
	onde = f"endereço da Company {company}"
	endereco = _grupo_endereco(endereco_vinculado("Company", company), onde)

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
			infadic=infadic_do_documento(doc),
			**publicos,
		)
	)
