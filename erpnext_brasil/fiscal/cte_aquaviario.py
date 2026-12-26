# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CT-e: modal aquaviário (`infModal/aquav`) — navio, balsas, AFRMM e contêineres.

Fonte e confiança
-----------------
`cteModalAquaviario_v4.00.xsd`, lido inteiro (208 linhas), pelo espelho `nfephp-org/sped-cte`
(`schemes/PL_CTe_400`), fonte **secundária** — ver `docs/cte-modais.md`. O espelho pode estar atrás do
pacote do portal (a página do CT-e lista pacotes mais novos); os grupos de modal não foram
reconferidos neles.

O que o leiaute exige (na ordem do XSD, que é a ordem do XML)
-------------------------------------------------------------
`vPrest` e `vAFRMM` (`TDec_1302`), `xNavio` (1 a 60), `balsa` (até 3, `xBalsa` de 1 a 60), `nViag`
(opcional, `[1-9][0-9]{0,9}`), `direc` (`N`, `L`, `S` ou `O`), `irin` (1 a 10, **sempre**), `detCont`
(contêineres, opcional) e `tpNav` (opcional, `0` interior ou `1` cabotagem).

Escolhas que não vêm do XSD, e por isso ficam declaradas
--------------------------------------------------------
- `infDoc` de cada contêiner é uma **escolha** do XSD: ou notas (`infNF`) ou NF-e (`infNFe`), nunca as
  duas. Misturar é recusado aqui.
- `detCont` é, segundo a documentação do próprio XSD, "somente para Redespacho Intermediário e
  Serviço Vinculado a Multimodal". O XSD não impõe isso; a regra mora em `cte_montagem`, que conhece o
  tipo de serviço.
- AFRMM zero só é aceito quando declarado (`sem_afrmm`): o campo esquecido não vira declaração de zero.
- O IRIN é obrigatório e não há alternativa no leiaute: embarcação sem IRIN não emite por aqui, e a
  mensagem diz isso em vez de preencher um valor qualquer.
"""

from dataclasses import dataclass
from decimal import Decimal

from erpnext_brasil.fiscal.documento.chave_acesso import ChaveInvalida, validar_chave
from erpnext_brasil.fiscal.modal_comum import ModalInvalido, decimal, opcao, padrao, texto

__all__ = [
	"DIRECOES",
	"TIPOS_NAVEGACAO",
	"AquaviarioCte",
	"ContainerCte",
	"NfeContainer",
	"NotaContainer",
	"montar_aquav",
]

DIRECOES = {"N": "norte", "L": "leste", "S": "sul", "O": "oeste"}
TIPOS_NAVEGACAO = {"0": "interior", "1": "cabotagem"}

_MAX_BALSAS = 3
_MAX_LACRES = 3


@dataclass(frozen=True)
class NotaContainer:
	"""Nota (não eletrônica) dentro de um contêiner: `infNF`."""

	serie: str
	numero: str
	unidade_rateada: Decimal | None = None


@dataclass(frozen=True)
class NfeContainer:
	"""NF-e dentro de um contêiner: `infNFe`, pela chave de 44 dígitos."""

	chave: str
	unidade_rateada: Decimal | None = None


@dataclass(frozen=True)
class ContainerCte:
	numero: str
	lacres: tuple[str, ...] = ()
	notas: tuple[NotaContainer, ...] = ()
	nfes: tuple[NfeContainer, ...] = ()


@dataclass(frozen=True)
class AquaviarioCte:
	"""Dados do modal aquaviário, já extraídos do cadastro."""

	valor_base_afrmm: Decimal
	"""`vPrest`: valor da prestação, base de cálculo do AFRMM."""
	afrmm: Decimal
	"""`vAFRMM`: adicional de frete para renovação da marinha mercante."""
	navio: str
	direcao: str
	irin: str
	sem_afrmm: bool = False
	"""Declara que não há AFRMM. Sem isto, zero é tratado como valor que faltou."""
	balsas: tuple[str, ...] = ()
	numero_viagem: str = ""
	containers: tuple[ContainerCte, ...] = ()
	tipo_navegacao: str = ""


def _unidade_rateada(valor, campo: str) -> str:
	return decimal(valor, campo, "a unidade de medida rateada", inteiros=3, casas=3)


def _container(c: ContainerCte, posicao: int) -> dict:
	rotulo = f"contêiner {posicao}"
	grupo = {
		"nCont": padrao(
			c.numero,
			f"containers[{posicao}].numero",
			f"o número do {rotulo}",
			r"[A-Z0-9]{1,20}",
			"1 a 20 letras maiúsculas ou números",
			maiusculas=True,
		)
	}

	if len(c.lacres) > _MAX_LACRES:
		raise ModalInvalido(
			f"o {rotulo} tem {len(c.lacres)} lacres; o leiaute aceita até {_MAX_LACRES}",
			f"containers[{posicao}].lacres",
		)

	if c.lacres:
		grupo["lacre"] = [
			{"nLacre": texto(lacre, f"containers[{posicao}].lacres", f"o lacre do {rotulo}", 1, 20)}
			for lacre in c.lacres
		]

	if c.notas and c.nfes:
		raise ModalInvalido(
			f"o {rotulo} mistura nota e NF-e; o leiaute aceita só um dos dois tipos por contêiner",
			f"containers[{posicao}].documentos",
		)

	if c.notas:
		grupo["infDoc"] = {"infNF": [_nota(n, posicao) for n in c.notas]}
	elif c.nfes:
		grupo["infDoc"] = {"infNFe": [_nfe(n, posicao) for n in c.nfes]}

	return grupo


def _nota(n: NotaContainer, posicao: int) -> dict:
	campo = f"containers[{posicao}].notas"
	item = {
		"serie": texto(n.serie, campo, "a série da nota", 1, 3),
		"nDoc": texto(n.numero, campo, "o número da nota", 1, 20),
	}

	if n.unidade_rateada is not None:
		item["unidRat"] = _unidade_rateada(n.unidade_rateada, campo)

	return item


def _nfe(n: NfeContainer, posicao: int) -> dict:
	campo = f"containers[{posicao}].nfes"

	try:
		chave = validar_chave(n.chave)
	except ChaveInvalida as e:
		raise ModalInvalido(f"chave de NF-e inválida no contêiner {posicao}: {e}", campo) from e

	if not chave.isdigit():
		raise ModalInvalido(
			f"a chave de NF-e do contêiner {posicao} tem letras (CNPJ alfanumérico), que o XSD do CT-e "
			"4.00 ainda exige só com dígitos (`TChDFe`, `[0-9]{44}`); confira o pacote de esquemas vigente",
			campo,
		)

	item = {"chave": chave}

	if n.unidade_rateada is not None:
		item["unidRat"] = _unidade_rateada(n.unidade_rateada, campo)

	return item


def _conferir_afrmm(dados: AquaviarioCte) -> None:
	"""O leiaute exige os dois valores e aceita zero. Exigir que o zero seja declarado é escolha do projeto."""
	for valor, campo, rotulo in (
		(dados.valor_base_afrmm, "valor_base_afrmm", "o valor da prestação (base do AFRMM)"),
		(dados.afrmm, "afrmm", "o AFRMM"),
	):
		if dados.sem_afrmm and valor:
			raise ModalInvalido(
				f"{rotulo} está preenchido, mas a prestação foi marcada como sem AFRMM", campo
			)

		if not dados.sem_afrmm and valor == 0:
			raise ModalInvalido(
				f"{rotulo} não foi informado; se não há AFRMM nesta prestação, marque 'Sem AFRMM'",
				campo,
				ausente=True,
			)


def montar_aquav(dados: AquaviarioCte) -> dict:
	"""O grupo `infModal/aquav`, na ordem do XSD. Levanta `ModalInvalido` nomeando o dado."""
	_conferir_afrmm(dados)
	grupo = {
		"vPrest": decimal(
			dados.valor_base_afrmm, "valor_base_afrmm", "o valor da prestação (base do AFRMM)", 13, 2
		),
		"vAFRMM": decimal(dados.afrmm, "afrmm", "o AFRMM", 13, 2),
		"xNavio": texto(dados.navio, "navio", "o nome do navio", 1, 60),
	}

	if len(dados.balsas) > _MAX_BALSAS:
		raise ModalInvalido(f"há {len(dados.balsas)} balsas; o leiaute aceita até {_MAX_BALSAS}", "balsas")

	if dados.balsas:
		grupo["balsa"] = [
			{"xBalsa": texto(b, "balsas", "o identificador da balsa", 1, 60)} for b in dados.balsas
		]

	if str(dados.numero_viagem or "").strip():
		grupo["nViag"] = padrao(
			dados.numero_viagem,
			"numero_viagem",
			"o número da viagem",
			r"[1-9][0-9]{0,9}",
			"um número de 1 a 10 dígitos sem zero à esquerda",
		)

	grupo["direc"] = opcao(dados.direcao, "direcao", "a direção", DIRECOES)
	grupo["irin"] = texto(dados.irin, "irin", "o IRIN do navio (sempre obrigatório no leiaute)", 1, 10)

	if dados.containers:
		grupo["detCont"] = [_container(c, i) for i, c in enumerate(dados.containers, start=1)]

	if str(dados.tipo_navegacao or "").strip():
		grupo["tpNav"] = opcao(dados.tipo_navegacao, "tipo_navegacao", "o tipo de navegação", TIPOS_NAVEGACAO)

	return grupo
