# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""MDF-e: modal aquaviário (`infModal/aquav`) — embarcação, viagem, portos e comboio.

Fonte e confiança
-----------------
`mdfeModalAquaviario_v3.00.xsd`, lido inteiro (288 linhas), pelo espelho `nfephp-org/sped-mdfe`
(`schemes/PL_MDFe_300b`), fonte **secundária** — ver `docs/cte-modais.md`. A página de documentos do
MDF-e lista um pacote mais novo ("Schemas NT 2025.001 v 1.04", 2026-04-25); os grupos de modal não
foram reconferidos nele.

Diferenças em relação ao aquaviário do CT-e (`cte_aquaviario.py`)
------------------------------------------------------------------
O MDF-e descreve a **viagem**, não o frete: não há `vPrest`, `vAFRMM`, `direc` nem contêineres com
documentos. Em troca, exige o tipo e o código da embarcação, os **portos** de embarque e destino, e
o **número da viagem é obrigatório** (no CT-e é opcional).

Tabelas externas que o XSD cita e este módulo **não** confere
-------------------------------------------------------------
`tpEmb` (tipo de embarcação), `cPrtEmb`/`cPrtDest` (portos) e `cTermCarreg`/`cTermDescarreg`
(terminais) saem de tabelas do Ministério dos Transportes que não estão nos XSD. Aqui só o formato é
validado; o código existir na tabela é responsabilidade de quem cadastra, e a mensagem de recusa não
finge o contrário.

O IRIN é obrigatório e não há alternativa no leiaute (mesma observação do CT-e).
"""

from dataclasses import dataclass

from erpnext_brasil.fiscal.modal_comum import ModalInvalido, opcao, padrao, texto

__all__ = [
	"TIPOS_NAVEGACAO",
	"TIPOS_UNIDADE_CARGA_VAZIA",
	"TIPOS_UNIDADE_TRANSPORTE_VAZIA",
	"AquaviarioMdfe",
	"EmbarcacaoDoComboio",
	"TerminalMdfe",
	"UnidadeVazia",
	"montar_aquav",
]

TIPOS_NAVEGACAO = {"0": "interior", "1": "cabotagem"}
TIPOS_UNIDADE_CARGA_VAZIA = {"1": "contêiner", "2": "ULD", "3": "pallet", "4": "outros"}
TIPOS_UNIDADE_TRANSPORTE_VAZIA = {"1": "rodoviário tração (caminhão)", "2": "rodoviário reboque (carreta)"}

_MAX_TERMINAIS = 5
_MAX_COMBOIO = 30
_CONTAINER = r"[A-Z0-9]{1,20}"
_CONTAINER_FORMATO = "1 a 20 letras maiúsculas ou números"


@dataclass(frozen=True)
class TerminalMdfe:
	"""Terminal de carregamento ou de descarregamento: código da tabela e nome."""

	codigo: str
	nome: str


@dataclass(frozen=True)
class EmbarcacaoDoComboio:
	"""Embarcação de um comboio: o código e o identificador da balsa."""

	codigo: str
	balsa: str


@dataclass(frozen=True)
class UnidadeVazia:
	"""Unidade de carga ou de transporte vazia: identificação e tipo (o tipo depende do grupo)."""

	identificacao: str
	tipo: str


@dataclass(frozen=True)
class AquaviarioMdfe:
	"""Dados do modal aquaviário do MDF-e, já extraídos do cadastro."""

	irin: str
	tipo_embarcacao: str
	"""`tpEmb`: 2 dígitos da tabela de tipo de embarcação do Ministério dos Transportes."""
	codigo_embarcacao: str
	nome_embarcacao: str
	numero_viagem: str
	porto_embarque: str
	porto_destino: str
	porto_transbordo: str = ""
	tipo_navegacao: str = ""
	terminais_carregamento: tuple[TerminalMdfe, ...] = ()
	terminais_descarregamento: tuple[TerminalMdfe, ...] = ()
	comboio: tuple[EmbarcacaoDoComboio, ...] = ()
	unidades_carga_vazias: tuple[UnidadeVazia, ...] = ()
	unidades_transporte_vazias: tuple[UnidadeVazia, ...] = ()
	mmsi: str = ""


def _limitado(itens: tuple, maximo: int, campo: str, rotulo: str) -> None:
	if len(itens) > maximo:
		raise ModalInvalido(f"há {len(itens)} {rotulo}; o leiaute aceita até {maximo}", campo)


def _terminais(
	itens: tuple[TerminalMdfe, ...], campo: str, tag_codigo: str, tag_nome: str, rotulo: str
) -> list[dict]:
	_limitado(itens, _MAX_TERMINAIS, campo, f"terminais de {rotulo}")

	return [
		{
			tag_codigo: texto(t.codigo, campo, f"o código do terminal de {rotulo}", 1, 8),
			tag_nome: texto(t.nome, campo, f"o nome do terminal de {rotulo}", 1, 60),
		}
		for t in itens
	]


def montar_aquav(dados: AquaviarioMdfe) -> dict:
	"""O grupo `infModal/aquav`, na ordem do XSD. Levanta `ModalInvalido` nomeando o dado."""
	grupo = {
		"irin": texto(dados.irin, "irin", "o IRIN da embarcação (sempre obrigatório no leiaute)", 1, 10),
		"tpEmb": padrao(
			dados.tipo_embarcacao,
			"tipo_embarcacao",
			"o tipo de embarcação",
			r"[0-9]{2}",
			"2 dígitos da tabela de tipo de embarcação do Ministério dos Transportes",
		),
		"cEmbar": texto(dados.codigo_embarcacao, "codigo_embarcacao", "o código da embarcação", 1, 10),
		"xEmbar": texto(dados.nome_embarcacao, "nome_embarcacao", "o nome da embarcação", 1, 60),
		"nViag": padrao(
			dados.numero_viagem,
			"numero_viagem",
			"o número da viagem (obrigatório no MDF-e)",
			r"[1-9][0-9]{0,9}",
			"um número de 1 a 10 dígitos sem zero à esquerda",
		),
		"cPrtEmb": texto(dados.porto_embarque, "porto_embarque", "o código do porto de embarque", 1, 5),
		"cPrtDest": texto(dados.porto_destino, "porto_destino", "o código do porto de destino", 1, 5),
	}

	if str(dados.porto_transbordo or "").strip():
		grupo["prtTrans"] = texto(dados.porto_transbordo, "porto_transbordo", "o porto de transbordo", 1, 60)

	if str(dados.tipo_navegacao or "").strip():
		grupo["tpNav"] = opcao(dados.tipo_navegacao, "tipo_navegacao", "o tipo de navegação", TIPOS_NAVEGACAO)

	if dados.terminais_carregamento:
		grupo["infTermCarreg"] = _terminais(
			dados.terminais_carregamento,
			"terminais_carregamento",
			"cTermCarreg",
			"xTermCarreg",
			"carregamento",
		)

	if dados.terminais_descarregamento:
		grupo["infTermDescarreg"] = _terminais(
			dados.terminais_descarregamento,
			"terminais_descarregamento",
			"cTermDescarreg",
			"xTermDescarreg",
			"descarregamento",
		)

	if dados.comboio:
		_limitado(dados.comboio, _MAX_COMBOIO, "comboio", "embarcações no comboio")
		grupo["infEmbComb"] = [
			{
				"cEmbComb": texto(e.codigo, "comboio", "o código da embarcação do comboio", 1, 10),
				"xBalsa": texto(e.balsa, "comboio", "o identificador da balsa", 1, 60),
			}
			for e in dados.comboio
		]

	if dados.unidades_carga_vazias:
		grupo["infUnidCargaVazia"] = [
			{
				"idUnidCargaVazia": padrao(
					u.identificacao,
					"unidades_carga_vazias",
					"a unidade de carga vazia",
					_CONTAINER,
					_CONTAINER_FORMATO,
					maiusculas=True,
				),
				"tpUnidCargaVazia": opcao(
					u.tipo,
					"unidades_carga_vazias",
					"o tipo da unidade de carga vazia",
					TIPOS_UNIDADE_CARGA_VAZIA,
				),
			}
			for u in dados.unidades_carga_vazias
		]

	if dados.unidades_transporte_vazias:
		grupo["infUnidTranspVazia"] = [
			{
				"idUnidTranspVazia": padrao(
					u.identificacao,
					"unidades_transporte_vazias",
					"a unidade de transporte vazia",
					_CONTAINER,
					_CONTAINER_FORMATO,
					maiusculas=True,
				),
				"tpUnidTranspVazia": opcao(
					u.tipo,
					"unidades_transporte_vazias",
					"o tipo da unidade de transporte vazia",
					TIPOS_UNIDADE_TRANSPORTE_VAZIA,
				),
			}
			for u in dados.unidades_transporte_vazias
		]

	if str(dados.mmsi or "").strip():
		grupo["MMSI"] = padrao(dados.mmsi, "mmsi", "o MMSI", r"[0-9]{9}", "9 dígitos (Anatel)")

	return grupo
