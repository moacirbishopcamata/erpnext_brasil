# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os documentos do site e produz o Bloco C do EFD-ICMS/IPI.

Última peça entre os blocos implementados e um arquivo real: `contabil/efd_arquivo.py`
monta o arquivo, `contabil/efd_bloco_c.py` sabe o leiaute, e faltava quem lesse
`Sales Invoice` e `Purchase Invoice` do período e produzisse os registros. O CT-e fica com `efd_transporte.py`.

O `C190` é agrupamento, não cópia de linha
--------------------------------------------------
O erro natural é emitir um `C190` por item, que é como o documento está estruturado no
ERPNext. O leiaute pede o contrário: **um registro por combinação distinta de
`CST_ICMS` + `CFOP` + `ALIQ_ICMS`**, com os valores somados. Uma nota com dez itens de
mesma tributação vira **um** `C190`, não dez.

Isso importa porque a validação do `C100` é sobre a soma: `VL_BC_ICMS` do documento tem
de bater com a soma dos analíticos. Emitir um por item bate por acaso; agrupar errado não
bate nunca — e o PVA só diz que a soma divergiu.

Entrada e saída não são o mesmo documento
-------------------------------------------------
`Sales Invoice` é saída (`IND_OPER = 1`), `Purchase Invoice` é entrada (`IND_OPER = 0`), e
a diferença não para aí: na entrada o **emitente é o fornecedor**, então `IND_EMIT` é `1`
(terceiros) e o `COD_PART` aponta para quem emitiu, não para quem recebeu.

O que este módulo **não** faz
-------------------------------------
- **Não inventa `COD_SIT`.** Documento cancelado no ERPNext (`docstatus = 2`) vira
  `COD_SIT = "02"`; o resto é `"00"` (regular). As demais situações do leiaute — denegado,
  extemporâneo, regime especial — dependem de fato que o ERPNext não registra, e supô-las
  seria declarar ao Fisco algo que ninguém disse.
- **Não cobre `C170`.** Para NF-e de emissão própria o guia dispensa (ver
  `docs/sped-fiscal.md`), e é o caso da esmagadora maioria.
- **Não decide o período.** Recebe as datas de quem chama.

Estado de verificação: exercitada em site real por `tests_bench/test_leitura_em_lote.py`; o arquivo não passou pelo PVA.
"""

from collections import defaultdict
from decimal import Decimal

import frappe
from frappe import _

from erpnext_brasil.contabil.efd_bloco_c import (
	EMISSAO_PROPRIA,
	EMISSAO_TERCEIROS,
	MODELO_NFCE,
	MODELO_NFE,
	OPERACAO_ENTRADA,
	OPERACAO_SAIDA,
	DocumentoFiscal,
	RegistroAnalitico,
	montar_c001,
	montar_c100,
	montar_c190,
	montar_c990,
	operacao_pelo_cfop,
)
from erpnext_brasil.contabil.efd_icms_difal import montar_c101
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.situacao_icms import origem_da_mercadoria
from erpnext_brasil.integracao.configuracao_fiscal import serie_padrao
from erpnext_brasil.integracao.efd_difal import CAMPOS_DO_DIFAL, complemento_do_documento
from erpnext_brasil.integracao.efd_participantes import codigo_da_parte
from erpnext_brasil.integracao.leitura_em_lote import documentos_do_periodo, e_cte

__all__ = ["SITUACAO_CANCELADO", "SITUACAO_REGULAR", "bloco_c_do_periodo"]

ZERO = Decimal("0.00")

SITUACAO_REGULAR = "00"
SITUACAO_CANCELADO = "02"

# `Sales Invoice` e `POS Invoice` são saída e de emissão própria; `Purchase Invoice` é entrada, e quem
# emitiu foi o fornecedor — daí `IND_EMIT` diferente e o participante ser outro campo.
_ORIGENS = {
	"Sales Invoice": (OPERACAO_SAIDA, EMISSAO_PROPRIA, "customer"),
	"POS Invoice": (OPERACAO_SAIDA, EMISSAO_PROPRIA, "customer"),
	"Purchase Invoice": (OPERACAO_ENTRADA, EMISSAO_TERCEIROS, "supplier"),
}

# O que este módulo lê do documento e da linha. Campo novo entra aqui também, ou chega vazio ao registro.
CAMPOS_DO_DOCUMENTO = (
	"company",
	"is_return",
	"posting_date",
	"customer",
	"supplier",
	"grand_total",
	"net_total",
	"discount_amount",
	"br_chave_acesso",
	"br_natureza_transporte",
	"br_numero_nfe",
	"br_modalidade_frete",
)
CAMPOS_DO_ITEM = (
	"item_code",
	"amount",
	"net_amount",
	"br_cfop_sugerido",
	"br_cst_icms",
	"br_origem_mercadoria",
	"br_aliquota_icms",
	"br_base_icms",
	"br_valor_icms",
	"br_valor_ipi",
	"br_valor_pis",
	"br_valor_cofins",
	*CAMPOS_DO_DIFAL,
)


def _decimal(valor) -> Decimal:
	"""Sempre positivo: na devolução o ERPNext inverte o sinal, e a EFD a distingue pelo CFOP."""
	if valor in (None, ""):
		return ZERO

	return abs(Decimal(str(valor)))


def _data_sped(valor) -> str:
	"""`ddmmaaaa`, o formato que o registro espera como texto já pronto."""
	return frappe.utils.getdate(valor).strftime("%d%m%Y")


def _emissao_da_devolucao(doc, chave: str, padrao: str) -> str:
	"""`IND_EMIT` pela chave: a devolução ao fornecedor é nota nossa, e a que o contribuinte nos devolve é dele."""
	empresa = "".join(
		c for c in str(frappe.get_cached_value("Company", doc.company, "tax_id") or "") if c.isalnum()
	)

	if not (doc.get("is_return") and chave and empresa):
		return padrao

	return EMISSAO_PROPRIA if ler_chave(chave).cnpj == empresa else EMISSAO_TERCEIROS


def _documento_fiscal(doc, doctype: str, serie: str) -> DocumentoFiscal:
	operacao, emissao, campo_parte = _ORIGENS[doctype]
	chave = str(doc.get("br_chave_acesso") or "").strip()
	modelo, numero = MODELO_NFE, str(doc.get("br_numero_nfe") or "").strip()
	participante = codigo_da_parte(campo_parte, doc.get(campo_parte))
	# A Exceção 9 do guia proíbe participante, IPI, PIS e COFINS no `C100` da NFC-e.
	campos_federais = ("valor_ipi", "valor_pis", "valor_cofins")
	federais = {campo: _somar_linhas(doc, f"br_{campo}") for campo in campos_federais}

	emissao_real = _emissao_da_devolucao(doc, chave, emissao)

	if emissao_real != emissao:
		# A série da empresa não serve à nota do outro, nem a do outro à nossa: as duas estão na chave.
		lida = ler_chave(chave)
		emissao, serie, numero = emissao_real, lida.serie, lida.numero

	if chave[20:22] == MODELO_NFCE:
		lida = ler_chave(chave)
		modelo, serie, numero = MODELO_NFCE, lida.serie, lida.numero
		participante, federais = "", {}

	return DocumentoFiscal(
		operacao=operacao_pelo_cfop((i.get("br_cfop_sugerido") for i in doc.get("items", [])), operacao),
		emissao=emissao,
		codigo_modelo=modelo,
		codigo_situacao=SITUACAO_CANCELADO if doc.docstatus == 2 else SITUACAO_REGULAR,
		numero=numero or doc.name,
		serie=serie,
		data_emissao=_data_sped(doc.posting_date),
		valor_documento=_decimal(doc.grand_total),
		# `IND_PGTO` e `IND_FRT` não têm padrão que se possa assumir; vêm dos campos que
		# `transporte_pagamento` também usa, e o registro recusa valor fora do domínio.
		indicador_pagamento="1" if doc.get("payment_schedule") else "0",
		indicador_frete=_indicador_frete(doc),
		codigo_participante=participante,
		chave_acesso=chave,
		valor_mercadorias=_decimal(doc.net_total),
		valor_desconto=_decimal(doc.get("discount_amount")),
		valor_bc_icms=_somar_linhas(doc, "br_base_icms"),
		valor_icms=_somar_linhas(doc, "br_valor_icms"),
		**federais,
	)


def _c100(doc, doctype: str, serie: str) -> dict:
	"""O `C100` do documento. O que o leiaute recusa para o arquivo inteiro, dizendo qual documento corrigir."""
	try:
		return montar_c100(_documento_fiscal(doc, doctype, serie))
	except EfdInvalido as erro:
		frappe.throw(f"{_(doctype)} {doc.name}: {erro}", title=_("Documento fora do leiaute da EFD"))


def _indicador_frete(doc) -> str:
	"""`IND_FRT` do `C100` a partir da modalidade escolhida no documento.

	Sem modalidade informada vale `"9"` — **e aqui isso é diferente da NF-e**. No XML,
	`modFrete="9"` é afirmação e o projeto se recusa a assumi-la. Na escrituração o
	documento **já existe**: ou tem transporte declarado, ou não tem, e o `C100` não admite
	o campo vazio. Declarar "sem ocorrência" é a leitura fiel do que o documento diz.
	"""
	from erpnext_brasil.setup.custom_fields import MODALIDADES_FRETE

	return MODALIDADES_FRETE.get((doc.get("br_modalidade_frete") or "").strip(), "9")


def _somar_linhas(doc, campo: str) -> Decimal:
	return sum((_decimal(linha.get(campo)) for linha in doc.get("items", [])), ZERO)


def _cst_de_tres_digitos(linha) -> str:
	"""`CST_ICMS` do `C190`: origem da mercadoria + CST, três dígitos.

	O usuário informa a origem no `Item`, e a linha guarda a cópia do momento da venda: a escrituração repete o que
	a nota disse, mesmo que o cadastro mude depois. Documento anterior ao campo usa o cadastro e, sem ele, "0", que
	era o que o XML levava.

	Sem CST na linha não há analítico possível — quem chama pula a linha, porque o `C190`
	não admite o campo vazio e inventar um valor seria declarar tributação que ninguém
	escolheu.
	"""
	cst = str(linha.get("br_cst_icms") or "").strip()

	if not cst:
		return ""

	item = frappe.get_cached_doc("Item", linha.item_code) if linha.get("item_code") else {}

	return f"{origem_da_mercadoria(linha, item) or '0'}{cst}"


def _analiticos(doc) -> list[RegistroAnalitico]:
	"""Agrupa os itens por `CST_ICMS` + `CFOP` + `ALIQ_ICMS` — ver docstring do módulo."""
	grupos: dict[tuple, dict] = defaultdict(
		lambda: {"operacao": ZERO, "base": ZERO, "icms": ZERO, "ipi": ZERO}
	)

	for linha in doc.get("items", []):
		# `br_cst_icms` guarda dois dígitos (o domínio do Select); o `C190` exige três,
		# com a origem da mercadoria na frente. Concatenar aqui é o que liga os dois
		# campos que o usuário preenche em telas diferentes — item e linha.
		cst = _cst_de_tres_digitos(linha)
		cfop = str(linha.get("br_cfop_sugerido") or "").strip()
		aliquota = _decimal(linha.get("br_aliquota_icms"))

		# Linha sem CFOP ou sem CST não vira analítico: o `C190` não admite os campos
		# vazios, e preenchê-los por conta própria declararia ao Fisco uma tributação que
		# ninguém escolheu. A linha aparece no total do `C100` e falta no analítico — o
		# PVA acusa a divergência, que é o comportamento certo: melhor a recusa explícita
		# do que um arquivo aceito descrevendo outra operação.
		if not cfop or not cst:
			continue

		chave = (cst, cfop, aliquota)
		acumulado = grupos[chave]
		acumulado["operacao"] += _decimal(linha.get("net_amount") or linha.get("amount"))
		acumulado["base"] += _decimal(linha.get("br_base_icms"))
		acumulado["icms"] += _decimal(linha.get("br_valor_icms"))
		acumulado["ipi"] += _decimal(linha.get("br_valor_ipi"))

	return [
		RegistroAnalitico(
			cst_icms=cst,
			cfop=cfop,
			aliquota_icms=aliquota,
			valor_operacao=valores["operacao"],
			valor_bc_icms=valores["base"],
			valor_icms=valores["icms"],
			valor_ipi=valores["ipi"],
		)
		for (cst, cfop, aliquota), valores in sorted(grupos.items(), key=lambda p: p[0][:2])
	]


def bloco_c_do_periodo(company: str, data_inicial: str, data_final: str) -> list[dict]:
	"""O Bloco C inteiro para o período, pronto para `efd_arquivo.montar_arquivo_efd`.

	Inclui documentos **cancelados** (`docstatus = 2`): o leiaute os exige com
	`COD_SIT = "02"`, porque o número foi consumido e a numeração precisa fechar sem
	lacuna. Omiti-los produziria buraco que o Fisco cobra.
	"""
	linhas: list[dict] = []

	# A série é da empresa, não do documento: um mesmo estabelecimento emite toda a NF-e
	# na mesma série, e o número é que anda. Ler uma vez evita uma consulta por documento.
	serie = serie_padrao(company, MODELO_NFE)

	for doctype in _ORIGENS:
		documentos = documentos_do_periodo(
			doctype,
			company,
			data_inicial,
			data_final,
			situacoes=(1, 2),
			campos=CAMPOS_DO_DOCUMENTO,
			tabelas={"items": CAMPOS_DO_ITEM, "payment_schedule": ()},
		)

		for doc in documentos:
			if e_cte(doc):
				continue  # vai no Bloco D

			linhas.append(_c100(doc, doctype, serie))

			# Documento cancelado não tem registro filho — a regra é a mesma do Bloco D.
			if doc.docstatus == 2:
				continue

			if complemento := complemento_do_documento(doc):
				linhas.append(montar_c101(complemento))

			linhas.extend(montar_c190(analitico) for analitico in _analiticos(doc))

	if not linhas:
		return [montar_c001(tem_dados=False), montar_c990(2)]

	completo = [montar_c001(tem_dados=True), *linhas]

	return [*completo, montar_c990(len(completo) + 1)]
