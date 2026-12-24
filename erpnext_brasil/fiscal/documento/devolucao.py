# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NF-e de devolução que esta empresa emite: o que ela tem de diferente e o que a impede.

Duas notas. A de **venda** é entrada (a mercadoria volta a quem vendeu), e só sai daqui se o cliente não emite a dele. A de
**compra** é saída, para o fornecedor.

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
- **NT 2025.002-RTC v1.62**, VC02-70 (rejeição 1194) e VC02-72 (1330): na saída de devolução, o destinatário é o emitente
  da nota devolvida ou, se ela foi uma nota de entrada nossa, o emitente é o mesmo. As regras são da referência por item;
  aqui valem também para a do cabeçalho, por escolha deste projeto.
- **CST 49 no PIS e na COFINS** da devolução de compra: pergunta 57 da EFD-Contribuições (Receita). ⚠️ Lida em fonte
  secundária (reprodução em fórum): confiança média. O crédito se estorna na escrituração, então o grupo vai zerado.
- **`impostoDevol`** (NT 2013/005; UA01-10, rejeição 354): o IPI que quem não é contribuinte dele devolve. ⚠️ Quem é, este
  projeto deduz da finalidade da compra: industrialização destaca, comercialização devolve. O importador ou atacadista
  equiparado a industrial destacaria, e não há campo que o diga.
- **CSOSN 900 com base e ICMS** quando o optante devolve ao fornecedor do regime normal: Resolução CGSN 140/2018, art. 59,
  § 9º (base e ICMS nos campos próprios da NF-e; lida no Legisweb), e Resposta à Consulta SEFAZ-SP 18616/2018. Em 2027 o
  § 7º, na redação da Resolução 196/2026, diz o mesmo. As fontes não citam o código: 900 ("Outros") é o único CSOSN cujo
  grupo tem `vBC` e `vICMS` sem ser de ST. Para o CST 60 vai 500, que tem a mesma descrição.
- **IBS e CBS são espelho** da nota do fornecedor: NT 2026.005, item 2.4. O MEI não informa o grupo (item 2.3).
- **O inverso não é montado**: do regime normal para o fornecedor do Simples não se destaca ICMS (Resposta à Consulta
  SEFAZ-SP 29976/2024, lida em resumo), mas não se achou fonte para o CST a usar.
- **`tPag` 90** (rejeição 871): fonte secundária, bases de conhecimento de emissores. Não está na NT lida.

Referência no cabeçalho, e não no item: a NT aceita as duas desde a v1.53, e uma devolução do ERPNext aponta uma nota só.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.nfe import FINALIDADE_DEVOLUCAO
from erpnext_brasil.fiscal.documento.pagamento import montar_pag
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN, CRT_COM_FEDERAIS_NO_DAS, CRT_DO_MEI

__all__ = [
	"CFOP_DE_DEVOLUCAO_DE_COMPRA",
	"CFOP_DE_DEVOLUCAO_DE_VENDA",
	"DevolucaoInvalida",
	"LinhaDaNota",
	"NotaDevolvida",
	"conferir_cfop",
	"conferir_espelho",
	"conferir_fornecedor",
	"conferir_quem_emite",
	"conferir_regime",
	"identificacao_da_devolucao",
	"pagamento_da_devolucao",
	"tributos_da_devolucao_de_compra",
]

ENTRADA = "0"
SAIDA = "1"
SEM_PAGAMENTO = "90"
CONTRIBUINTE = "1"
"""`indIEDest` de quem tem inscrição estadual e emite nota própria."""

CFOP_DE_DEVOLUCAO_DE_VENDA = frozenset({"1201", "2201", "1202", "2202", "1208", "2208", "1209", "2209"})
"""Os que `fiscal/cfop.py` determina para a mercadoria que volta. A tabela oficial (indDevol=1) tem outros."""

_DEVOLVE_O_QUE_REVENDERIA = frozenset({"5202", "6202", "5209", "6209"})
CFOP_DE_DEVOLUCAO_DE_COMPRA = _DEVOLVE_O_QUE_REVENDERIA | {"5201", "6201", "5208", "6208"}
"""Os que `fiscal/cfop.py` determina para o que volta ao fornecedor."""

SERIES_DE_NOTA_AVULSA = range(890, 920)
"""Na nota avulsa a chave pode trazer o CNPJ da SEFAZ, e não o de quem vendeu (NT 2025.002, C22-20 e VC02-70)."""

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


@dataclass(frozen=True)
class NotaDevolvida:
	"""A nota que a devolução desfaz."""

	chave: str
	de_compra: bool = False
	percentuais: tuple[Decimal, ...] = ()
	"""Quanto de cada linha volta, de 0 a 100, na ordem dos itens (`pDevol`). Só a de compra usa."""
	crt: str = ""
	"""O regime desta empresa. Decide como a de compra declara os tributos do fornecedor."""


def conferir_fornecedor(chave: str, cnpj_cpf: str, cnpj_da_empresa: str) -> None:
	"""A mercadoria volta para quem emitiu a nota dela. A nossa nota de entrada (compra de produtor rural) também serve."""
	lida = ler_chave(chave)

	if int(lida.serie) in SERIES_DE_NOTA_AVULSA:
		return

	emitente = lida.cnpj
	# A chave de pessoa física traz o CPF com zeros à esquerda; no CNPJ, basta a raiz (a matriz recebe a volta da filial).
	mesmo = emitente == cnpj_cpf.zfill(14) if len(cnpj_cpf) == 11 else emitente[:8] == cnpj_cpf[:8]

	if not mesmo and emitente[:8] != cnpj_da_empresa[:8]:
		raise DevolucaoInvalida(
			f"a nota original foi emitida por {emitente}, que não é o fornecedor ({cnpj_cpf or 'sem CNPJ'})"
		)


def conferir_regime(crt: str, tributacao: Mapping[str, object], onde: str) -> None:
	"""Recusa o que não tem código conhecido quando o fornecedor é de outro regime. Do CST para o Simples há (`_no_simples`)."""
	if crt not in CRT_COM_CSOSN:
		if tributacao.get("CSOSN") and not tributacao.get("CST do ICMS"):
			raise DevolucaoInvalida(
				f"{onde} foi comprada de fornecedor do Simples Nacional (CSOSN), e esta empresa emite com CST. "
				"Essa devolução ainda não é montada"
			)

	# Rejeição 782: o 500, equivalente ao CST 60, não está entre os CSOSN do MEI.
	elif crt == CRT_DO_MEI and tributacao.get("CST do ICMS") == "60":
		raise DevolucaoInvalida(
			f"{onde} foi comprada com ICMS retido por ST (CST 60), e o MEI não emite CSOSN 500"
		)


def conferir_quem_emite(indicador_ie: str) -> None:
	"""Do contribuinte, a nota de devolução é a dele: emitir outra aqui documentaria a mesma mercadoria duas vezes."""
	if indicador_ie == CONTRIBUINTE:
		raise DevolucaoInvalida(
			"o cliente é contribuinte do ICMS, e a NF-e de devolução é emitida por ele. Registre aqui a que receber"
		)


def conferir_cfop(cfop: str, crt: str, onde: str, de_compra: bool = False) -> None:
	aceitos, operacao = (
		(CFOP_DE_DEVOLUCAO_DE_COMPRA, "compra") if de_compra else (CFOP_DE_DEVOLUCAO_DE_VENDA, "venda")
	)

	if cfop not in aceitos:
		raise DevolucaoInvalida(
			f"{onde} está com CFOP {cfop or 'vazio'}, que não é de devolução de {operacao}. "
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
		raise DevolucaoInvalida(f"{devolvida.onde} devolve mais do que a nota original")


def identificacao_da_devolucao(nota: NotaDevolvida) -> dict[str, str]:
	"""Os campos de `Identificacao` que mudam. O que o cliente devolve entra, embora seja documento de venda; o nosso sai."""
	return {
		"tipo_operacao": SAIDA if nota.de_compra else ENTRADA,
		"finalidade": FINALIDADE_DEVOLUCAO,
		"nota_devolvida": nota.chave,
	}


def _contribuicao(tributo: str) -> dict:
	return {f"{tributo}Outr": {"CST": "49", "vBC": "0.00", f"p{tributo}": "0.0000", f"v{tributo}": "0.00"}}


def _no_simples(icms: dict) -> dict:
	"""O grupo do ICMS como o optante o declara, com a base e o imposto da nota do fornecedor."""
	((_nome, grupo),) = icms.items()

	if "CST" not in grupo:
		return icms

	if grupo["CST"] == "60":
		return {"ICMSSN500": {"orig": grupo["orig"], "CSOSN": "500"}}

	# Ordem do XSD: no `ICMSSN900` a redução vem depois da base, ao contrário do `ICMS20`.
	destacado = {tag: grupo[tag] for tag in ("modBC", "vBC", "pRedBC", "pICMS", "vICMS") if tag in grupo}

	return {"ICMSSN900": {"orig": grupo["orig"], "CSOSN": "900", **destacado}}


def _item_devolvido(item: dict, percentual: Decimal, crt: str) -> dict:
	imposto = dict(item["imposto"])

	if crt in CRT_COM_CSOSN and "ICMS" in imposto:
		imposto["ICMS"] = _no_simples(imposto["ICMS"])

	if crt == CRT_DO_MEI:
		imposto.pop("IBSCBS", None)

	# Sem o grupo, a contribuição já estava extinta na compra: não há o que declarar.
	for tributo in ("PIS", "COFINS"):
		if tributo in imposto:
			imposto[tributo] = _contribuicao(tributo)

	ipi = imposto.get("IPI", {}).get("IPITrib")

	# O optante recolhe o IPI dele no DAS: o do fornecedor ele só devolve, ainda que seja indústria.
	devolve = item["prod"]["CFOP"] in _DEVOLVE_O_QUE_REVENDERIA or crt in CRT_COM_FEDERAIS_NO_DAS

	if not ipi or not devolve:
		return {**item, "imposto": imposto}

	del imposto["IPI"]

	return {
		**item,
		"imposto": imposto,
		"impostoDevol": {"pDevol": f"{percentual:.2f}", "IPI": {"vIPIDevol": ipi["vIPI"]}},
	}


def tributos_da_devolucao_de_compra(
	itens: Sequence[dict], totais: dict, percentuais: Sequence[Decimal], crt: str
) -> tuple[list[dict], dict]:
	"""Os itens e os totais já montados, com o que a saída para o fornecedor declara de outro jeito.

	Eles chegam apurados como a compra foi. `crt` é o desta empresa, que emite.

	O valor da nota não muda: o IPI só troca de campo, e PIS e COFINS estão dentro do preço.
	"""
	devolvidos = [_item_devolvido(*par, crt) for par in zip(itens, percentuais, strict=True)]
	ipi_devolvido = sum(
		(Decimal(item["impostoDevol"]["IPI"]["vIPIDevol"]) for item in devolvidos if "impostoDevol" in item),
		Decimal("0.00"),
	)
	icmstot = totais["ICMSTot"]

	return devolvidos, {
		**{
			grupo: valor
			for grupo, valor in totais.items()
			if not (crt == CRT_DO_MEI and grupo == "IBSCBSTot")
		},
		"ICMSTot": {
			**icmstot,
			"vIPI": str(Decimal(icmstot["vIPI"]) - ipi_devolvido),
			"vIPIDevol": str(ipi_devolvido),
			"vPIS": "0.00",
			"vCOFINS": "0.00",
		},
	}


def pagamento_da_devolucao() -> dict:
	"""Sem pagamento: o que se devolve ao cliente é acerto financeiro, não meio de pagamento desta nota."""
	return montar_pag([{"forma": SEM_PAGAMENTO, "valor": None}])
