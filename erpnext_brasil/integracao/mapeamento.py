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
from erpnext_brasil.fiscal.impostos.transicao_reforma import ano_de_regime

__all__ = [
	"CAMPOS_RESULTADO",
	"MARCA_AUTOMATICA",
	"fracao",
	"item_fiscal_de_linha",
	"linhas_de_imposto",
	"operacao_de_documento",
	"percentual",
	"reconciliar_tabela_de_impostos",
	"resultado_para_campos",
	"valores_do_produto",
]

# Marca as linhas criadas por este app, para distingui-las das lançadas à mão.
MARCA_AUTOMATICA = "br_gerado_automaticamente"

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

	return {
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


def linhas_de_imposto(
	apuracoes: list[ApuracaoItem], contas: dict[str, str], conta_de_deducao: str = ""
) -> list[dict]:
	"""Monta as linhas da tabela `taxes` a partir da apuração do documento.

	`contas` mapeia o tributo à conta contábil: `{"ICMS": "ICMS a Recolher - _TC", ...}`.
	Tributo sem conta configurada é **omitido**, não gravado numa conta genérica — lançar
	imposto em conta errada é pior que não lançar, porque some na conciliação.

	ICMS, DIFAL, FCP, PIS e COFINS já estão no preço: saem em par, o tributo a recolher e a dedução da receita pelo mesmo valor,
	que se anulam no total (`docs/lancamentos-contabeis.md`). `included_in_print_rate` não serve: o ERPNext recusa a
	marca em linha de valor fixo, e a venda não passava da segunda gravação. Sem `conta_de_deducao` o par é omitido;
	é o caso da compra, em que o direito ao crédito não é decidido aqui.

	IBS e CBS de 2026 são informativos: não há recolhimento, e somá-los cobraria do cliente um valor que não é devido.
	"""
	if not apuracoes:
		return []

	def soma(extrair) -> Decimal:
		return sum((extrair(a) for a in apuracoes), ZERO)

	def devido(extrair) -> Decimal:
		return sum((extrair(a.ibs_cbs) for a in apuracoes if not a.ibs_cbs.informativo), ZERO)

	candidatos = [
		("ICMS", soma(lambda a: a.icms.valor), True),
		("DIFAL", soma(lambda a: a.valor_difal), True),
		("FCP do destino", soma(lambda a: a.valor_fcp_destino), True),
		("IPI", soma(lambda a: a.ipi.valor), False),
		("PIS", soma(lambda a: a.pis_cofins.pis), True),
		("COFINS", soma(lambda a: a.pis_cofins.cofins), True),
		("IBS", devido(lambda r: r.ibs), False),
		("CBS", devido(lambda r: r.cbs), False),
	]

	linhas = []

	for tributo, valor, por_dentro in candidatos:
		conta = contas.get(tributo)

		if not conta or valor == ZERO or (por_dentro and not conta_de_deducao):
			continue

		linhas.append(_linha_de_imposto(conta, tributo, valor))

		if por_dentro:
			descricao = f"{tributo} sobre vendas (dedução da receita)"
			linhas.append(_linha_de_imposto(conta_de_deducao, descricao, -valor))

	return linhas


def _linha_de_imposto(conta: str, descricao: str, valor: Decimal) -> dict:
	return {
		"charge_type": "Actual",
		"account_head": conta,
		"description": descricao,
		"tax_amount": valor,
		"included_in_print_rate": 0,
	}


def reconciliar_tabela_de_impostos(existentes: list[dict], geradas: list[dict]) -> list[dict]:
	"""Decide a nova tabela de impostos preservando o que o usuário lançou à mão.

	Regra: linhas **sem** a marca automática são de autoria do usuário e sobrevivem
	intactas, na ordem original; as marcadas são descartadas e substituídas pelas recém
	apuradas. Apagar a tabela inteira e regravar destruiria uma linha de frete ou de
	desconto lançada manualmente — e o usuário só perceberia ao conferir o total.

	Está aqui, e não na camada Frappe, para ser testável sem bench: é uma decisão de
	regra, não de persistência.
	"""
	manuais = [linha for linha in existentes if not linha.get(MARCA_AUTOMATICA)]
	novas = [{**linha, MARCA_AUTOMATICA: 1} for linha in geradas]

	return manuais + novas
