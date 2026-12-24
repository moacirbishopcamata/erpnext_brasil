# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NF-e de devolução de venda que o próprio vendedor emite: o que ela tem de diferente e o que a impede.

Fontes
------
- **NT 2025.002-RTC v1.62** (12/2026, portal nacional da NF-e): I08-140 (rejeição 327, só CFOP de devolução), a do MEI
  (rejeição 1179, só os seis CFOP de `CFOP_DO_MEI`), a rejeição 321 (nota de origem no cabeçalho **ou** no item, nunca nos
  dois) e B25-40 (uma `NFref` só).
- **NT 2026.005**, item 2.4: o grupo do IBS e da CBS é espelho do item da nota devolvida. As regras de alíquota não se
  aplicam à devolução, então a SEFAZ **não** acusa a divergência: quem confere é `conferir_espelho`.
- **Convênio SINIEF s/nº de 1970, art. 54**: a nota de entrada é de quem recebe mercadoria de pessoa não obrigada a
  emitir documento. O contribuinte que devolve emite a nota dele. ⚠️ Lido em fonte secundária (Consulta Tributária
  16684/2017 da SEFAZ-SP e regulamentos estaduais que o citam): confiança média, e a UF pode dispensar ou detalhar.
- **`tPag` 90** (rejeição 871): fonte secundária, bases de conhecimento de emissores. Não está na NT lida.

Referência no cabeçalho, e não no item: a NT aceita as duas desde a v1.53, e uma devolução do ERPNext aponta uma nota só.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from erpnext_brasil.fiscal.documento.nfe import FINALIDADE_DEVOLUCAO
from erpnext_brasil.fiscal.documento.pagamento import montar_pag
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_DO_MEI

__all__ = [
	"CFOP_DE_DEVOLUCAO_DE_VENDA",
	"DevolucaoInvalida",
	"LinhaDaNota",
	"conferir_cfop",
	"conferir_espelho",
	"conferir_quem_emite",
	"identificacao_da_devolucao",
	"pagamento_da_devolucao",
]

ENTRADA = "0"
SEM_PAGAMENTO = "90"
CONTRIBUINTE = "1"
"""`indIEDest` de quem tem inscrição estadual e emite nota própria."""

CFOP_DE_DEVOLUCAO_DE_VENDA = frozenset({"1201", "2201", "1202", "2202", "1208", "2208", "1209", "2209"})
"""Os que `fiscal/cfop.py` determina para a mercadoria que volta. A tabela oficial (indDevol=1) tem outros."""

CFOP_DO_MEI = frozenset({"1202", "1553", "2202", "2553", "5202", "6202"})

TOLERANCIA = Decimal("0.01")
"""Arredondamento de centavo na linha. Escolha deste projeto; a SEFAZ tolera R$ 1,00 na nota inteira (rejeição 545)."""


class DevolucaoInvalida(ValueError):
	"""A devolução não pode virar NF-e deste emitente, ou não repete a nota que devolve."""


@dataclass(frozen=True)
class LinhaDaNota:
	"""O que a devolução tem de repetir da venda. Valores sempre positivos."""

	onde: str
	quantidade: Decimal
	valor: Decimal
	tributacao: Mapping[str, object]
	"""Rótulo legível -> valor. Em número, vazio e zero são iguais: o formulário grava ora um, ora outro."""


def conferir_quem_emite(indicador_ie: str) -> None:
	"""Do contribuinte, a nota de devolução é a dele: emitir outra aqui documentaria a mesma mercadoria duas vezes."""
	if indicador_ie == CONTRIBUINTE:
		raise DevolucaoInvalida(
			"o cliente é contribuinte do ICMS, e a NF-e de devolução é emitida por ele. Registre aqui a que receber"
		)


def conferir_cfop(cfop: str, crt: str, onde: str) -> None:
	if cfop not in CFOP_DE_DEVOLUCAO_DE_VENDA:
		raise DevolucaoInvalida(
			f"{onde} está com CFOP {cfop or 'vazio'}, que não é de devolução de venda. "
			"Refaça a devolução a partir da fatura original"
		)

	if crt == CRT_DO_MEI and cfop not in CFOP_DO_MEI:
		raise DevolucaoInvalida(f"{onde}: o MEI só devolve com os CFOP {', '.join(sorted(CFOP_DO_MEI))}")


def _iguais(um, outro) -> bool:
	"""Texto se compara como texto: CST "00" é tributado, e vazio é CST nenhum. Só o número aceita vazio como zero."""
	if all(isinstance(valor, str | None) for valor in (um, outro)):
		return (um or "").strip() == (outro or "").strip()

	return Decimal(str(um or 0)) == Decimal(str(outro or 0))


def conferir_espelho(devolvida: LinhaDaNota, original: LinhaDaNota) -> None:
	"""Recusa a linha que não repete a tributação da venda, ou que devolve mais do que foi vendido.

	A tela deixa editar a devolução, e o ERPNext só confere quantidade e preço.
	"""
	if devolvida.quantidade <= 0:
		raise DevolucaoInvalida(
			f"{devolvida.onde} não tem quantidade. Crédito sem volta de mercadoria não é NF-e de devolução"
		)

	diferentes = [
		f"{rotulo} era {original.tributacao.get(rotulo) or 'vazio'} e está {valor or 'vazio'}"
		for rotulo, valor in devolvida.tributacao.items()
		if not _iguais(valor, original.tributacao.get(rotulo))
	]

	if diferentes:
		raise DevolucaoInvalida(
			f"{devolvida.onde} tem de repetir a tributação da nota original: {'; '.join(diferentes)}"
		)

	if devolvida.quantidade > original.quantidade or devolvida.valor > original.valor + TOLERANCIA:
		raise DevolucaoInvalida(f"{devolvida.onde} devolve mais do que a nota original vendeu")


def identificacao_da_devolucao(chave_original: str) -> dict[str, str]:
	"""Os campos de `Identificacao` que mudam. Mercadoria que volta é entrada, embora saia da tela de vendas."""
	return {
		"tipo_operacao": ENTRADA,
		"finalidade": FINALIDADE_DEVOLUCAO,
		"nota_devolvida": chave_original,
	}


def pagamento_da_devolucao() -> dict:
	"""Sem pagamento: o que se devolve ao cliente é acerto financeiro, não meio de pagamento desta nota."""
	return montar_pag([{"forma": SEM_PAGAMENTO, "valor": None}])
