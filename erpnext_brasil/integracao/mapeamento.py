# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Tradução entre as linhas do ERPNext e a apuração fiscal.

A costura
---------
De um lado, linhas de item e de imposto do ERPNext — dicionários de campos. Do outro, os
tipos da apuração. Este módulo é a **costura** entre as duas formas, e é por isso que ele
existe separado: costura mal feita é onde bug silencioso mora, e mantê-la num arquivo
próprio permite testá-la sem bench, sem site e sem banco.

Nada aqui importa `frappe`. Recebe e devolve dicionários; quem grava é
`integracao/documento.py`.

Alíquotas: percentual na borda, fração no núcleo
------------------------------------------------
O ERPNext guarda alíquota como **percentual** (`18` para 18%), e a apuração exige
**fração** (`0.18`). A conversão acontece aqui, na entrada, e só aqui — mesma disciplina
já aplicada na fronteira do XML, onde a conversão é no sentido inverso.

Por que as linhas de imposto saem como "Actual"
-----------------------------------------------
O ERPNext recalcularia os impostos com o próprio motor se as linhas fossem
`On Net Total`. Como a aritmética brasileira já foi apurada aqui — com composição de
bases que o motor do núcleo não modela —, as linhas são gravadas com `charge_type`
`Actual` e o valor pronto. Assim o ERPNext **usa** o número em vez de recomputá-lo, e o
total do documento não diverge da apuração.
"""

from datetime import date
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.apuracao import ApuracaoItem, ItemFiscal, Operacao
from erpnext_brasil.fiscal.impostos.st_devido import ParametrosSt, StRetido
from erpnext_brasil.fiscal.impostos.transicao_reforma import ano_de_regime

__all__ = [
	"CAMPOS_RESULTADO",
	"campos_do_st",
	"fracao",
	"item_fiscal_de_linha",
	"operacao_de_documento",
	"percentual",
	"resultado_para_campos",
	"valores_do_produto",
]

ZERO = Decimal("0.00")
CEM = Decimal("100")

# Campos gravados de volta na linha do item. Declarados aqui para que os campos
# customizados e a gravação não divirjam: a mesma lista alimenta os dois.
CAMPOS_RESULTADO = (
	"br_base_icms",
	"br_valor_icms",
	"br_valor_difal",
	"br_valor_fcp_destino",
	"br_valor_ipi",
	"br_ipi_na_base_icms",
	"br_base_pis_cofins",
	"br_valor_pis",
	"br_valor_cofins",
	"br_base_ibs_cbs",
	"br_valor_ibs",
	"br_valor_cbs",
	"br_valor_ibs_sn",
	"br_valor_cbs_sn",
)


def fracao(valor) -> Decimal:
	"""Converte percentual do ERPNext em fração. `18` -> `0.18`."""
	if valor in (None, ""):
		return ZERO

	return Decimal(str(valor)) / CEM


def percentual(valor: Decimal) -> Decimal:
	"""Converte fração em percentual do ERPNext. `0.18` -> `18`."""
	return valor * CEM


def _decimal(valor) -> Decimal:
	if valor in (None, ""):
		return ZERO

	return Decimal(str(valor))


def _valor_liquido(linha: dict) -> Decimal:
	"""`net_amount`, com o desconto do documento já rateado. Zero é valor: o item com 100% de desconto não vale o cheio."""
	liquido = linha.get("net_amount")

	return _decimal(linha.get("amount") if liquido in (None, "") else liquido)


def valores_do_produto(linha: dict) -> dict[str, Decimal]:
	"""Os valores do grupo `prod`, dos mesmos campos que `item_fiscal_de_linha` lê.

	`vProd` é o valor cheio, e o desconto rateado do documento vai em `vDesc`: assim `vProd` fecha com quantidade x preço
	(rejeição 629), e a nota fecha com a base do imposto.
	"""
	total, liquido = _decimal(linha.get("amount")), _valor_liquido(linha)

	return {
		"valor_total": max(total, liquido),
		"frete": _decimal(linha.get("br_frete")),
		"seguro": _decimal(linha.get("br_seguro")),
		"outras_despesas": _decimal(linha.get("br_outras_despesas")),
		"desconto": _decimal(linha.get("br_desconto_incondicional")) + max(total - liquido, ZERO),
	}


def item_fiscal_de_linha(linha: dict) -> ItemFiscal:
	"""Monta um `ItemFiscal` a partir de uma linha de item do ERPNext.

	Usa os campos nativos onde existem (`net_amount`, `discount_amount`) e os
	customizados para o que é fiscal brasileiro. Campo ausente vale zero: uma nota sem
	IPI não deve exigir que o usuário preencha alíquota zero em toda linha.
	"""
	return ItemFiscal(
		valor_produtos=_valor_liquido(linha),
		frete=_decimal(linha.get("br_frete")),
		seguro=_decimal(linha.get("br_seguro")),
		outras_despesas=_decimal(linha.get("br_outras_despesas")),
		descontos=_decimal(linha.get("br_desconto_incondicional")),
		aliquota_icms=fracao(linha.get("br_aliquota_icms")),
		reducao_icms=fracao(linha.get("br_reducao_icms")),
		# Quem diz que o DIFAL é devido é a regra gravada: alíquota zero é uma alíquota, e não a falta dela.
		aliquota_interna_destino=fracao(linha.get("br_aliquota_interna_destino"))
		if linha.get("br_regra_difal")
		else None,
		aliquota_fcp_destino=fracao(linha.get("br_aliquota_fcp_destino")),
		st=_parametros_do_st(linha),
		aliquota_ipi=fracao(linha.get("br_aliquota_ipi")),
		aliquota_credito_sn=fracao(linha.get("br_aliquota_credito_sn")),
		aliquota_ibs_sn=fracao(linha.get("br_aliquota_ibs_sn")),
		aliquota_cbs_sn=fracao(linha.get("br_aliquota_cbs_sn")),
		atividade_sn=str(linha.get("br_atividade_sn") or "")[:2],
		imposto_seletivo=_decimal(linha.get("br_imposto_seletivo")),
		aliquota_ibs_uf=fracao(linha["br_aliquota_ibs_uf"])
		if linha.get("br_aliquota_ibs_uf") not in (None, "")
		else None,
		aliquota_ibs_mun=fracao(linha["br_aliquota_ibs_mun"])
		if linha.get("br_aliquota_ibs_mun") not in (None, "")
		else None,
		aliquota_cbs=fracao(linha["br_aliquota_cbs"])
		if linha.get("br_aliquota_cbs") not in (None, "")
		else None,
		cst_ibs_cbs=(linha.get("br_cst_ibs_cbs") or "").strip(),
		classificacao_tributaria=(linha.get("br_cclasstrib") or "").strip(),
	)


def _parametros_do_st(linha: dict) -> ParametrosSt | None:
	"""Como em `DIFAL`, quem diz que há ICMS-ST é a regra gravada, e não um número diferente de zero."""
	if not linha.get("br_regra_st"):
		return None

	return ParametrosSt(
		margem=fracao(linha.get("br_mva_st")),
		aliquota_interna=fracao(linha.get("br_aliquota_interna_st")),
		aliquota_fcp=fracao(linha.get("br_aliquota_fcp_st")),
		aliquota_propria=fracao(linha.get("br_aliquota_propria_st")),
	)


def campos_do_st(parametros: ParametrosSt | None, regra: str, retido: StRetido | None) -> dict:
	"""Os campos do ICMS-ST na linha. Sem parâmetros, todos vazios: a linha que deixou de reter não guarda sobra."""
	p, r = parametros or ParametrosSt(ZERO, ZERO, ZERO, ZERO), retido or StRetido(ZERO, ZERO, ZERO)

	return {
		"br_regra_st": regra or None,
		"br_mva_st": percentual(p.margem),
		"br_aliquota_interna_st": percentual(p.aliquota_interna),
		"br_aliquota_fcp_st": percentual(p.aliquota_fcp),
		"br_aliquota_propria_st": percentual(p.aliquota_propria),
		"br_base_st": r.base,
		"br_valor_st": r.valor,
		"br_valor_fcp_st": r.fcp,
	}


def _ano_da_operacao(documento: dict) -> int:
	"""Ano de competência: o informado, o do próprio documento, ou o padrão — nessa ordem.

	**Correção de risco silencioso (2026-09-03).** Antes, campo vazio caía direto no
	padrão de `Operacao.ano`, que é o ano-teste da reforma (2026). Em 2027 isso apuraria
	o documento com a alíquota-teste de 1% enquanto a CBS plena já vale e PIS/COFINS já
	foram extintos — errado, para menos, e em silêncio.

	Usar a data do próprio documento faz o caso futuro **falhar alto**:
	`ibs_cbs.aliquotas_do_ano` recusa ano sem alíquota embutida, com a mensagem que diz o
	que fazer. Em 2026 nada muda — o ano do documento é o ano-teste.
	"""
	informado = documento.get("br_ano_competencia")

	if informado:
		return int(informado)

	data = documento.get("posting_date") or documento.get("transaction_date")

	if data:
		# `posting_date` chega como `date` do Frappe ou como texto "AAAA-MM-DD".
		return ano_de_regime(date.fromisoformat(str(data)[:10]))

	return Operacao.ano


def operacao_de_documento(documento: dict) -> Operacao:
	"""Monta a `Operacao` a partir do cabeçalho do documento.

	O indicador de IE do destinatário decide se ele é contribuinte — é o mesmo campo que
	alimenta o `indIEDest` da NF-e, então não há dado novo a cadastrar.
	"""
	indicador = (documento.get("br_indicador_ie") or "").strip()

	return Operacao(
		destinatario_contribuinte=indicador == "Contribuinte ICMS",
		destinado_a_industrializacao_ou_comercio=bool(documento.get("br_destinado_a_revenda", True)),
		regime_pis_cofins=documento.get("br_regime_pis_cofins") or "cumulativo",
		ano=_ano_da_operacao(documento),
		excluir_icms_de_pis_cofins=bool(documento.get("br_excluir_icms_pis_cofins", True)),
		crt=documento.get("crt_empresa") or "",
		regime_ibs_cbs=documento.get("regime_ibs_cbs") or "",
		devolucao=bool(documento.get("is_return")),
		compra_publica=documento.get("compra_publica"),
	)


def resultado_para_campos(apuracao: ApuracaoItem) -> dict:
	"""Traduz a apuração nos campos gravados de volta na linha do item."""
	no_das = apuracao.ibs_cbs.simples
	st = apuracao.st

	return {
		**({"br_base_st": st.base, "br_valor_st": st.valor, "br_valor_fcp_st": st.fcp} if st else {}),
		"br_base_icms": apuracao.base_icms,
		"br_valor_icms": apuracao.icms.valor,
		"br_valor_difal": apuracao.valor_difal,
		"br_valor_fcp_destino": apuracao.valor_fcp_destino,
		"br_valor_ipi": apuracao.ipi.valor,
		"br_ipi_na_base_icms": 1 if apuracao.ipi_na_base_do_icms else 0,
		"br_base_pis_cofins": apuracao.pis_cofins.base,
		"br_valor_pis": apuracao.pis_cofins.pis,
		"br_valor_cofins": apuracao.pis_cofins.cofins,
		"br_base_ibs_cbs": apuracao.ibs_cbs.base,
		"br_valor_ibs": apuracao.ibs_cbs.ibs,
		"br_valor_cbs": apuracao.ibs_cbs.cbs,
		"br_valor_ibs_sn": no_das.ibs if no_das else ZERO,
		"br_valor_cbs_sn": no_das.cbs if no_das else ZERO,
	}
