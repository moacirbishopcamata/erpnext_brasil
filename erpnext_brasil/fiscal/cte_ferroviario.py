# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CT-e: modal ferroviário (`infModal/ferrov`), com o tipo de tráfego, o fluxo e o tráfego mútuo.

Fonte e confiança
-----------------
`cteModalFerroviario_v4.00.xsd`, lido inteiro no espelho `nfephp-org/sped-cte` (`PL_CTe_400` e `PL_CTe_400_RTC`), fonte
**secundária**: ver `docs/cte-modais.md`.

O esquema deixa `trafMut` opcional, e a SEFAZ não. As regras abaixo são do MOC do CT-e (pág. 8), lidas em 2026-12-26 na
transcrição de `buscadorncm.com.br/cte/rejeicoes`, e **não** no manual oficial:

- G029 (rejeição 582): tráfego mútuo exige o grupo;
- G030 (583): faturamento da ferrovia de origem exige que a emitente seja a de origem;
- G031 (584): faturamento da ferrovia de destino exige a chave do CT-e emitido pela de origem;
- G032 (842): essa chave tem de ser de um CT-e, modelo 57, com dígito válido.

Escolhas do projeto
-------------------
- Dados de tráfego mútuo com outro tipo de tráfego são recusados: um dos dois está errado.
- Ferrovia sem CNPJ vai com zeros, como manda a documentação do XSD, mas só quando declarada (`sem_cnpj`).
"""

from dataclasses import dataclass
from decimal import Decimal

from erpnext_brasil.fiscal.documento.chave_acesso import ChaveInvalida, ler_chave, validar_chave
from erpnext_brasil.fiscal.documento.texto import endereco_do_transporte, texto_do_leiaute
from erpnext_brasil.fiscal.modal_comum import ModalInvalido, decimal, opcao, texto
from erpnext_brasil.fiscal.validators import ValidacaoFiscalError, limpar, validar_cnpj

__all__ = [
	"FERROVIAS",
	"TIPOS_DE_TRAFEGO",
	"TRAFEGO_MUTUO",
	"FerroviaEnvolvida",
	"FerroviarioCte",
	"TrafegoMutuo",
	"montar_ferrov",
]

TRAFEGO_MUTUO = "1"
TIPOS_DE_TRAFEGO = {"0": "próprio", TRAFEGO_MUTUO: "mútuo", "2": "rodoferroviário", "3": "rodoviário"}
ORIGEM = "1"
DESTINO = "2"
FERROVIAS = {ORIGEM: "ferrovia de origem", DESTINO: "ferrovia de destino"}

_MODELO_CTE = "57"
_CNPJ_ZERADO = "0" * 14


@dataclass(frozen=True)
class FerroviaEnvolvida:
	"""Ferrovia que participa do tráfego mútuo: `ferroEnv`."""

	nome: str
	endereco: dict
	cnpj: str = ""
	sem_cnpj: bool = False
	"""Declara que a ferrovia não é inscrita no CNPJ."""
	codigo_interno: str = ""
	inscricao_estadual: str = ""


@dataclass(frozen=True)
class TrafegoMutuo:
	"""`trafMut`. O responsável pelo faturamento e a emitente são códigos de `FERROVIAS`."""

	responsavel_faturamento: str
	ferrovia_emitente: str
	valor_frete: Decimal
	chave_cte_origem: str = ""
	ferrovias: tuple[FerroviaEnvolvida, ...] = ()


@dataclass(frozen=True)
class FerroviarioCte:
	"""Dados do modal ferroviário do CT-e, já extraídos do cadastro."""

	tipo_trafego: str
	fluxo: str
	"""O número que identifica o contrato com o cliente."""
	trafego_mutuo: TrafegoMutuo | None = None


def _cnpj(ferrovia: FerroviaEnvolvida, campo: str, rotulo: str) -> str:
	informado = limpar(ferrovia.cnpj)

	if ferrovia.sem_cnpj:
		if informado:
			raise ModalInvalido(f"a {rotulo} tem CNPJ, mas foi marcada como sem CNPJ", campo)

		return _CNPJ_ZERADO

	if not informado:
		raise ModalInvalido(
			f"a {rotulo} não tem CNPJ; se ela não é inscrita, marque 'Sem CNPJ'", campo, ausente=True
		)

	try:
		return validar_cnpj(informado)
	except ValidacaoFiscalError as e:
		raise ModalInvalido(f"o CNPJ da {rotulo} é inválido: {e}", campo) from e


def _ferrovia(ferrovia: FerroviaEnvolvida, posicao: int) -> dict:
	campo = f"trafego_mutuo.ferrovias[{posicao}]"
	rotulo = f"ferrovia envolvida {posicao}"
	grupo = {"CNPJ": _cnpj(ferrovia, campo, rotulo)}

	if str(ferrovia.codigo_interno or "").strip():
		grupo["cInt"] = texto(ferrovia.codigo_interno, campo, f"o código interno da {rotulo}", 1, 10)

	inscricao = "".join(c for c in str(ferrovia.inscricao_estadual or "") if c.isdigit())

	if inscricao:
		if not 2 <= len(inscricao) <= 14:
			raise ModalInvalido(f"a inscrição estadual da {rotulo} deve ter de 2 a 14 dígitos", campo)

		grupo["IE"] = inscricao

	grupo["xNome"] = texto(texto_do_leiaute(ferrovia.nome, 60), campo, f"o nome da {rotulo}", 2, 60)
	grupo["enderFerro"] = endereco_do_transporte(ferrovia.endereco)

	return grupo


def _chave_de_origem(chave: str) -> str:
	campo = "trafego_mutuo.chave_cte_origem"

	try:
		limpa = validar_chave(chave)
		modelo = ler_chave(limpa).modelo
	except ChaveInvalida as e:
		raise ModalInvalido(f"a chave do CT-e da ferrovia de origem é inválida: {e}", campo) from e

	if modelo != _MODELO_CTE:
		raise ModalInvalido(
			f"a chave da ferrovia de origem é de um documento modelo {modelo}, e não de um CT-e", campo
		)

	return limpa


def _trafego_mutuo(dados: TrafegoMutuo) -> dict:
	responsavel = opcao(
		dados.responsavel_faturamento,
		"trafego_mutuo.responsavel_faturamento",
		"o responsável pelo faturamento",
		FERROVIAS,
	)
	emitente = opcao(
		dados.ferrovia_emitente, "trafego_mutuo.ferrovia_emitente", "a ferrovia emitente do CT-e", FERROVIAS
	)
	com_chave = bool(str(dados.chave_cte_origem or "").strip())

	if responsavel == ORIGEM and emitente != ORIGEM:
		raise ModalInvalido(
			"quando a ferrovia de origem é a responsável pelo faturamento, a emitente do CT-e tem de ser a de "
			"origem (rejeição 583)",
			"trafego_mutuo.ferrovia_emitente",
		)

	if responsavel == DESTINO and not com_chave:
		raise ModalInvalido(
			"quando a ferrovia de destino é a responsável pelo faturamento, informe a chave do CT-e emitido pela "
			"ferrovia de origem (rejeição 584)",
			"trafego_mutuo.chave_cte_origem",
			ausente=True,
		)

	grupo = {
		"respFat": responsavel,
		"ferrEmi": emitente,
		"vFrete": decimal(
			dados.valor_frete, "trafego_mutuo.valor_frete", "o valor do frete do tráfego mútuo", 13, 2
		),
	}

	if not Decimal(grupo["vFrete"]):
		raise ModalInvalido(
			"o valor do frete do tráfego mútuo não foi informado", "trafego_mutuo.valor_frete", ausente=True
		)

	if com_chave:
		grupo["chCTeFerroOrigem"] = _chave_de_origem(dados.chave_cte_origem)

	if dados.ferrovias:
		grupo["ferroEnv"] = [_ferrovia(f, i) for i, f in enumerate(dados.ferrovias, start=1)]

	return grupo


def montar_ferrov(dados: FerroviarioCte) -> dict:
	"""O grupo `infModal/ferrov`, na ordem do XSD. Levanta `ModalInvalido` nomeando o dado."""
	tipo = opcao(dados.tipo_trafego, "tipo_trafego", "o tipo de tráfego", TIPOS_DE_TRAFEGO)
	grupo = {"tpTraf": tipo}

	if tipo == TRAFEGO_MUTUO:
		if dados.trafego_mutuo is None:
			raise ModalInvalido(
				"o tráfego mútuo exige o responsável pelo faturamento, a ferrovia emitente e o valor do frete "
				"(rejeição 582)",
				"trafego_mutuo",
				ausente=True,
			)

		grupo["trafMut"] = _trafego_mutuo(dados.trafego_mutuo)
	elif dados.trafego_mutuo is not None:
		raise ModalInvalido(
			f"há dados de tráfego mútuo, mas o tráfego é {TIPOS_DE_TRAFEGO[tipo]}", "trafego_mutuo"
		)

	grupo["fluxo"] = texto(dados.fluxo, "fluxo", "o fluxo ferroviário (número do contrato)", 1, 10)

	return grupo
