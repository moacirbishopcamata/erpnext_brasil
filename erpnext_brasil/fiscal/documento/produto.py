# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Grupos `prod` (produto do item) e `ICMSTot` (totais do documento).

`prod` — o que é vendido
------------------------
Descreve a mercadoria: código, descrição, NCM, CFOP, unidade, quantidade e valor. Não
contém imposto — o grupo `imposto` é irmão dele dentro de `det`.

Duas armadilhas que o layout guarda:

- **`cEAN` é obrigatório**, mas produto sem código de barras informa o literal
  ``SEM GTIN``. Deixar vazio é rejeição; inventar um EAN é pior.
- **Unidade comercial e tributável são campos distintos** (`uCom`/`qCom` e
  `uTrib`/`qTrib`). Quase sempre coincidem, e por isso quase sempre são preenchidas com o
  mesmo valor — mas quem vende em caixa e tributa em unidade precisa das duas, e o layout
  não deixa omitir.

`indTot` diz se o valor do item **compõe** o total da nota. Vale `0` em item acessório
que já está embutido em outro; o padrão é `1`.

`rastro` — rastreabilidade de lote
------------------------------------
Grupo confirmado no XSD (`nLote`, `qLote`, `dFab`, `dVal`, `cAgreg` opcional),
**opcional no layout mas obrigatório de fato** para produtos sob controle de lote —
medicamento, cosmético, saneante, alimento, agrotóxico, por regra da ANVISA/MAPA, não
do leiaute da NF-e em si. Repetível até 500 vezes por item (um mesmo item pode
combinar estoque de lotes diferentes na mesma nota).

Não confundir com o **SNCM** (Sistema Nacional de Controle de Medicamentos, RDC
319/2019 da ANVISA) — sistema à parte, baseado em código GS1 DataMatrix na embalagem
física, que **não se integra** com os campos da NF-e (os dados de rastreamento por
DataMatrix não alimentam `rastro`, e vice-versa). `rastro` é obrigação fiscal; SNCM é
obrigação sanitária. As duas correm em paralelo, cada uma com seu próprio registro.

`qLote` aceita de 1 a 3 casas decimais — não é fixo em 3 como a maioria dos valores
monetários deste app; por isso tem formatação própria (`_quantidade_lote`), separada de
`_valor`/`_quantidade`.

`ICMSTot` — os totais
---------------------
Somam-se os **valores já arredondados de cada item**, nunca se recalcula sobre a base
agregada: o validador confere o total contra a soma dos itens, e recalcular produz a
rejeição de "total diverge da soma".

Todos os campos são informados, **zerados quando não houver valor** — omitir campo de
total é rejeição, não economia.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from decimal import Decimal

from erpnext_brasil.fiscal.documento.ibs_cbs_xml import grupo_totais_ibscbs
from erpnext_brasil.fiscal.documento.texto import texto_do_leiaute
from erpnext_brasil.fiscal.impostos.icms import arredondar
from erpnext_brasil.fiscal.validators import limpar

__all__ = ["SEM_GTIN", "ProdutoInvalido", "montar_icmstot", "montar_prod", "montar_rastro", "montar_totais"]

MAXIMO_LOTES_POR_ITEM = 500

SEM_GTIN = "SEM GTIN"
ZERO = Decimal("0.00")

# Limites do `leiauteNFe_v4.00.xsd` (PL_010i).
MAXIMO_DO_CODIGO = 60
MAXIMO_DA_DESCRICAO = 120
MAXIMO_DA_UNIDADE = 6
_GTIN = re.compile(r"[0-9]{8}|[0-9]{12,14}")


class ProdutoInvalido(ValueError):
	"""Dado do produto que impediria a autorização."""

	def __init__(self, mensagem: str, campo: str = ""):
		super().__init__(mensagem)
		self.campo = campo


def _valor(quantia) -> str:
	"""Formata valor monetário com as duas casas do layout."""
	return str(arredondar(Decimal(str(quantia or 0))))


def _quantidade_lote(quantia) -> str:
	"""`qLote` (TDec_0803v): o padrão aceita de 1 a 3 casas decimais — não fixo em 3
	como a maioria dos valores deste app. Formatar sempre com 3 é seguro em qualquer
	caso não-zero (3 está dentro do intervalo aceito); zero exato usa o literal `"0"`,
	que é a outra alternativa do padrão."""
	valor = Decimal(str(quantia))

	if valor == 0:
		return "0"

	return str(valor.quantize(Decimal("0.001")))


def _quantidade(quantia) -> str:
	"""Quantidade admite quatro casas — o layout é mais preciso aqui que em valor."""
	return str(Decimal(str(quantia or 0)).quantize(Decimal("0.0001")))


def _preco_unitario(quantia) -> str:
	"""`TDec_1110v`: até dez casas. Duas bastariam para reais, mas não para `qCom` x `vUnCom` fechar com `vProd` (629)."""
	inteiro, casas = f"{Decimal(str(quantia or 0)):.10f}".split(".")

	return f"{inteiro}.{casas.rstrip('0').ljust(2, '0')}"


def _codigo_de_barras(ean: str) -> str:
	"""O GTIN, ou o literal que o leiaute exige quando o produto não tem um."""
	gtin = (ean or "").strip()

	if gtin and gtin != SEM_GTIN and not _GTIN.fullmatch(gtin):
		raise ProdutoInvalido(f"Código de barras deve ter 8, 12, 13 ou 14 dígitos, recebido {ean!r}", "ean")

	return gtin or SEM_GTIN


def _exigir(valor, campo: str) -> str:
	texto = str(valor or "").strip()

	if not texto:
		raise ProdutoInvalido(f"O campo {campo} é obrigatório no grupo prod", campo)

	return texto


def montar_rastro(
	numero_lote: str, quantidade_lote, data_fabricacao: str, data_validade: str, codigo_agregacao: str = ""
) -> dict:
	"""Um item do grupo `rastro` — um lote entre os até 500 que um item pode ter.

	`data_fabricacao`/`data_validade` já vêm formatadas (`AAAA-MM-DD`, `TData`) — este
	módulo não infere fuso nem formato de data, mesma disciplina de `montar_ide`.
	"""
	numero = (numero_lote or "").strip()

	if not (1 <= len(numero) <= 20):
		raise ProdutoInvalido(
			f"Número do lote deve ter de 1 a 20 caracteres, recebido {numero_lote!r}", "numero_lote"
		)

	if not data_fabricacao or not data_validade:
		raise ProdutoInvalido("Data de fabricação e de validade são obrigatórias no lote", "datas")

	grupo = {
		"nLote": numero,
		"qLote": _quantidade_lote(quantidade_lote),
		"dFab": data_fabricacao,
		"dVal": data_validade,
	}

	if codigo_agregacao:
		agregacao = codigo_agregacao.strip()

		if not (1 <= len(agregacao) <= 20):
			raise ProdutoInvalido(
				f"Código de agregação deve ter de 1 a 20 caracteres, recebido {codigo_agregacao!r}",
				"codigo_agregacao",
			)

		grupo["cAgreg"] = agregacao

	return grupo


def montar_prod(
	codigo: str,
	descricao: str,
	ncm: str,
	cfop: str,
	unidade: str,
	quantidade,
	valor_unitario,
	valor_total,
	ean: str = "",
	unidade_tributavel: str = "",
	quantidade_tributavel=None,
	valor_unitario_tributavel=None,
	cest: str = "",
	lotes: list[dict] | None = None,
	frete=None,
	seguro=None,
	desconto=None,
	outras_despesas=None,
	compoe_total: bool = True,
	atividade_sn: str = "",
) -> dict:
	"""Monta o grupo `prod` de um item.

	Unidade e quantidade tributáveis, quando omitidas, repetem as comerciais — que é o
	caso da esmagadora maioria dos itens. Repetir é obrigatório: o layout não admite
	omitir, e deixar o usuário preencher duas vezes o mesmo dado só produziria divergência.
	"""
	ncm_limpo = _exigir(ncm, "NCM").replace(".", "")

	if not ncm_limpo.isdigit() or len(ncm_limpo) != 8:
		raise ProdutoInvalido(f"NCM deve ter 8 dígitos, recebido {ncm!r}", "ncm")

	cfop_limpo = _exigir(cfop, "CFOP")

	if not cfop_limpo.isdigit() or len(cfop_limpo) != 4:
		raise ProdutoInvalido(f"CFOP deve ter 4 dígitos, recebido {cfop!r}", "cfop")

	codigo_limpo = _exigir(codigo, "código do produto")

	# Cortar o código poderia dar o mesmo a dois produtos; a descrição e a unidade, não.
	if len(codigo_limpo) > MAXIMO_DO_CODIGO:
		raise ProdutoInvalido(
			f"O código do produto tem no máximo {MAXIMO_DO_CODIGO} caracteres, recebidos {len(codigo_limpo)}",
			"codigo",
		)

	cest_limpo = limpar(cest)

	if cest_limpo and not (cest_limpo.isdigit() and len(cest_limpo) == 7):
		raise ProdutoInvalido(f"CEST deve ter 7 dígitos, recebido {cest!r}", "cest")

	if lotes and len(lotes) > MAXIMO_LOTES_POR_ITEM:
		raise ProdutoInvalido(
			f"Um item admite no máximo {MAXIMO_LOTES_POR_ITEM} lotes, recebidos {len(lotes)}", "lotes"
		)

	grupo = {
		"cProd": codigo_limpo,
		"cEAN": _codigo_de_barras(ean),
		"xProd": _exigir(texto_do_leiaute(descricao, MAXIMO_DA_DESCRICAO), "descrição do produto"),
		"NCM": ncm_limpo,
	}

	if cest_limpo:
		grupo["CEST"] = cest_limpo

	grupo["CFOP"] = cfop_limpo
	grupo["uCom"] = _exigir(texto_do_leiaute(unidade, MAXIMO_DA_UNIDADE), "unidade comercial")
	grupo["qCom"] = _quantidade(quantidade)
	grupo["vUnCom"] = _preco_unitario(valor_unitario)
	grupo["vProd"] = _valor(valor_total)

	grupo["cEANTrib"] = grupo["cEAN"]
	grupo["uTrib"] = texto_do_leiaute(unidade_tributavel, MAXIMO_DA_UNIDADE) or grupo["uCom"]
	grupo["qTrib"] = (
		_quantidade(quantidade_tributavel) if quantidade_tributavel is not None else grupo["qCom"]
	)
	grupo["vUnTrib"] = (
		_preco_unitario(valor_unitario_tributavel)
		if valor_unitario_tributavel is not None
		else grupo["vUnCom"]
	)

	# Acessórios entram apenas quando houver valor: campo zerado aqui é ruído, e o layout
	# os trata como opcionais no item (diferente do grupo de totais).
	for nome, quantia in (
		("vFrete", frete),
		("vSeg", seguro),
		("vDesc", desconto),
		("vOutro", outras_despesas),
	):
		if quantia:
			grupo[nome] = _valor(quantia)

	grupo["indTot"] = "1" if compoe_total else "0"

	if atividade_sn:
		grupo["cAtivSN"] = atividade_sn

	# Último dos grupos montados aqui: o `xs:sequence` o põe depois de todos os valores.
	if lotes:
		grupo["rastro"] = list(lotes)

	return grupo


def _totais_do_destino(apuracoes: list) -> dict[str, Decimal]:
	"""Os totais do DIFAL, que só existem na nota que leva o `ICMSUFDest` em algum item."""
	devidas = [a for a in apuracoes if a.difal]

	if not devidas:
		return {}

	return {
		"vFCPUFDest": sum((a.valor_fcp_destino for a in devidas), ZERO),
		"vICMSUFDest": sum((a.valor_difal for a in devidas), ZERO),
		"vICMSUFRemet": ZERO,
	}


def montar_icmstot(apuracoes: list, produtos: list[dict] | None = None) -> dict:
	"""Monta `ICMSTot` a partir das apurações dos itens.

	`produtos` permite somar valor, frete, seguro, desconto e outras despesas tal como foram
	informados no item — se recalculados aqui, divergiriam do que consta em cada `prod`.
	"""
	if not apuracoes:
		raise ProdutoInvalido("Não há itens para totalizar", "itens")

	def somar(extrair) -> Decimal:
		return sum((extrair(a) for a in apuracoes), ZERO)

	def somar_produto(campo: str) -> Decimal:
		if not produtos:
			return ZERO

		return sum((Decimal(p.get(campo, "0")) for p in produtos), ZERO)

	base_icms = somar(lambda a: a.icms.base)
	icms = somar(lambda a: a.icms.valor)
	ipi = somar(lambda a: a.ipi.valor)
	pis = somar(lambda a: a.pis_cofins.pis)
	cofins = somar(lambda a: a.pis_cofins.cofins)
	produtos_total = somar_produto("vProd") if produtos else somar(lambda a: a.item.valor_liquido)

	frete = somar_produto("vFrete")
	seguro = somar_produto("vSeg")
	desconto = somar_produto("vDesc")
	outras = somar_produto("vOutro")

	# O ICMS é por dentro e já está no preço; PIS e COFINS também. Só o que é por fora
	# se acrescenta ao total da nota.
	total_nota = produtos_total + frete + seguro + outras - desconto + ipi

	campos = {
		"vBC": base_icms,
		"vICMS": icms,
		"vICMSDeson": ZERO,
		**_totais_do_destino(apuracoes),
		"vFCP": ZERO,
		"vBCST": ZERO,
		"vST": ZERO,
		"vFCPST": ZERO,
		"vFCPSTRet": ZERO,
		"vProd": produtos_total,
		"vFrete": frete,
		"vSeg": seguro,
		"vDesc": desconto,
		"vII": ZERO,
		"vIPI": ipi,
		"vIPIDevol": ZERO,
		"vPIS": pis,
		"vCOFINS": cofins,
		"vOutro": outras,
		"vNF": total_nota,
	}

	return {"ICMSTot": {nome: _valor(quantia) for nome, quantia in campos.items()}}


def montar_totais(apuracoes: list, produtos: list[dict] | None = None, retencao: dict | None = None) -> dict:
	"""O grupo `total` inteiro: `ICMSTot`, `retTrib` se houver e `IBSCBSTot`, na ordem do leiaute."""
	return {
		**montar_icmstot(apuracoes, produtos),
		**({"retTrib": retencao} if retencao else {}),
		**grupo_totais_ibscbs([apuracao.ibs_cbs for apuracao in apuracoes]),
	}
