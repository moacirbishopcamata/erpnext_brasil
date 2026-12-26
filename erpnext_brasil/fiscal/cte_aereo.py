# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CT-e: modal aéreo (`infModal/aereo`), com previsão de entrega, natureza da carga, tarifa e artigos perigosos.

Fonte e confiança
-----------------
`cteModalAereo_v4.00.xsd`, lido inteiro no espelho `nfephp-org/sped-cte` (`PL_CTe_400` e `PL_CTe_400_RTC`), fonte
**secundária**: ver `docs/cte-modais.md`.

O que vem da documentação do XSD, e que o esquema não cobra
-----------------------------------------------------------
- O último dígito do `nOCA` é o resto da divisão por 7 do número de série, os sete dígitos do meio.
- Sem as dimensões (`xDime`), a cubagem em m³ é obrigatória na carga. Quem confere é `cte_montagem`, que conhece a carga.
- Os códigos de manuseio de `MANUSEIOS_COM_OBSERVACAO` mandam detalhar no campo de observações.

Escolhas do projeto
-------------------
- Tarifa zero só vale na tarifa mínima. A documentação diz "valor da tarifa por kg quando for o caso", e nas outras
  classes o zero é campo esquecido.
- Os códigos que pedem observação são recusados: o app ainda não gera `compl/xObs`, e o CT-e sairia sem o detalhe.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erpnext_brasil.fiscal.modal_comum import ModalInvalido, data, decimal, opcao, padrao, texto

__all__ = [
	"CLASSES_DE_TARIFA",
	"MANUSEIOS",
	"MANUSEIOS_COM_OBSERVACAO",
	"UNIDADES_DO_ARTIGO_PERIGOSO",
	"AereoCte",
	"ArtigoPerigoso",
	"montar_aereo",
]

TARIFA_MINIMA = "M"
CLASSES_DE_TARIFA = {TARIFA_MINIMA: "mínima", "G": "geral", "E": "específica"}
MANUSEIOS = {
	"01": "certificado do expedidor para animal vivo",
	"02": "artigo perigoso conforme declaração do expedidor anexa",
	"03": "somente em aeronave cargueira",
	"04": "artigo perigoso, declaração do expedidor não requerida",
	"05": "artigo perigoso em quantidade isenta",
	"10": "baterias de íons de lítio, Seção II da PI965, CAO",
	"11": "baterias de íons de lítio, Seção II da PI966",
	"12": "baterias de íons de lítio, Seção II da PI967",
	"13": "baterias de metal lítio, Seção II da PI968, CAO",
	"14": "baterias de metal lítio, Seção II da PI969",
	"15": "baterias de metal lítio, Seção II da PI970",
}
MANUSEIOS_COM_OBSERVACAO = {
	"06": "gelo seco para refrigeração",
	"07": "não restrito",
	"08": "artigo perigoso em carga consolidada",
	"09": "autorização da autoridade governamental anexa",
	"99": "outro",
}
UNIDADES_DO_ARTIGO_PERIGOSO = {
	"1": "kg",
	"2": "kg bruto",
	"3": "litros",
	"4": "índice de transporte (radioativos)",
	"5": "unidades",
}


@dataclass(frozen=True)
class ArtigoPerigoso:
	"""Produto que a ONU classifica como perigoso: `peri`."""

	numero_onu: str
	"""Quatro dígitos, ou `ND`."""
	volumes: int | str
	"""Embalagens com o artigo, e não ULD, pallets nem contêineres."""
	quantidade: Decimal
	unidade: str


@dataclass(frozen=True)
class AereoCte:
	"""Dados do modal aéreo do CT-e, já extraídos do cadastro."""

	previsao_entrega: date | str | None
	classe_tarifa: str
	valor_tarifa: Decimal
	codigo_tarifa: str = ""
	minuta: str = ""
	conhecimento: str = ""
	"""`nOCA`, o número operacional do conhecimento aéreo. Hífen e espaço são aceitos."""
	dimensoes: str = ""
	"""Em centímetros, como `120X80X100`."""
	manuseios: tuple[str, ...] = ()
	artigos_perigosos: tuple[ArtigoPerigoso, ...] = ()


def _conhecimento(valor: str) -> str:
	numero = padrao(
		str(valor).replace("-", "").replace(" ", ""),
		"conhecimento",
		"o número do conhecimento aéreo",
		r"[0-9]{11}",
		"11 dígitos: 3 do operador, 7 da série e 1 verificador",
	)
	esperado = int(numero[3:10]) % 7

	if int(numero[10]) != esperado:
		raise ModalInvalido(
			f"o dígito verificador do conhecimento aéreo {numero} deveria ser {esperado}; confira o número",
			"conhecimento",
		)

	return numero


def _manuseio(codigo: str) -> str:
	codigo = str(codigo or "").strip()

	if codigo in MANUSEIOS_COM_OBSERVACAO:
		raise ModalInvalido(
			f"o manuseio {codigo} ({MANUSEIOS_COM_OBSERVACAO[codigo]}) exige detalhe no campo de observações do CT-e, "
			"que o sistema ainda não envia",
			"manuseios",
		)

	return opcao(codigo, "manuseios", "o código de manuseio", MANUSEIOS)


def _natureza(dados: AereoCte) -> dict | str:
	"""`natCarga` é obrigatória mesmo sem nada dentro. O serializador omite o grupo vazio, e o texto vazio, não."""
	natureza = {}

	if str(dados.dimensoes or "").strip():
		natureza["xDime"] = padrao(
			dados.dimensoes,
			"dimensoes",
			"as dimensões da carga",
			r"[0-9]{1,4}X[0-9]{1,4}X[0-9]{1,4}",
			"três medidas em centímetros, como 120X80X100",
			maiusculas=True,
		)

	if dados.manuseios:
		natureza["cInfManu"] = [_manuseio(codigo) for codigo in dados.manuseios]

	return natureza or ""


def _tarifa(dados: AereoCte) -> dict:
	tarifa = {"CL": opcao(dados.classe_tarifa, "classe_tarifa", "a classe da tarifa", CLASSES_DE_TARIFA)}

	if str(dados.codigo_tarifa or "").strip():
		tarifa["cTar"] = texto(dados.codigo_tarifa, "codigo_tarifa", "o código da tarifa", 1, 4)

	tarifa["vTar"] = decimal(dados.valor_tarifa, "valor_tarifa", "o valor da tarifa", 13, 2)

	if tarifa["CL"] != TARIFA_MINIMA and not Decimal(tarifa["vTar"]):
		raise ModalInvalido(
			"o valor da tarifa por kg não foi informado; ele só pode ficar em zero na tarifa mínima",
			"valor_tarifa",
			ausente=True,
		)

	return tarifa


def _artigo_perigoso(artigo: ArtigoPerigoso, posicao: int) -> dict:
	campo = f"artigos_perigosos[{posicao}]"
	quantidade = decimal(artigo.quantidade, campo, f"a quantidade do artigo perigoso {posicao}", 11, 4)

	if not Decimal(quantidade):
		raise ModalInvalido(
			f"a quantidade do artigo perigoso {posicao} não foi informada", campo, ausente=True
		)

	return {
		"nONU": padrao(
			artigo.numero_onu,
			campo,
			f"o número ONU do artigo perigoso {posicao}",
			r"[0-9]{4}|ND",
			"4 dígitos, ou ND",
			maiusculas=True,
		),
		"qTotEmb": padrao(
			artigo.volumes,
			campo,
			f"a quantidade de volumes do artigo perigoso {posicao}",
			r"[1-9][0-9]{0,19}",
			"um número inteiro maior que zero",
		),
		"infTotAP": {
			"qTotProd": quantidade,
			"uniAP": opcao(
				artigo.unidade,
				campo,
				f"a unidade do artigo perigoso {posicao}",
				UNIDADES_DO_ARTIGO_PERIGOSO,
			),
		},
	}


def montar_aereo(dados: AereoCte) -> dict:
	"""O grupo `infModal/aereo`, na ordem do XSD. Levanta `ModalInvalido` nomeando o dado."""
	grupo = {}

	if str(dados.minuta or "").strip():
		grupo["nMinu"] = padrao(dados.minuta, "minuta", "o número da minuta", r"[0-9]{9}", "9 dígitos")

	if str(dados.conhecimento or "").strip():
		grupo["nOCA"] = _conhecimento(dados.conhecimento)

	grupo["dPrevAereo"] = data(dados.previsao_entrega, "previsao_entrega", "a data prevista de entrega")
	grupo["natCarga"] = _natureza(dados)
	grupo["tarifa"] = _tarifa(dados)

	if dados.artigos_perigosos:
		grupo["peri"] = [_artigo_perigoso(a, i) for i, a in enumerate(dados.artigos_perigosos, start=1)]

	return grupo
