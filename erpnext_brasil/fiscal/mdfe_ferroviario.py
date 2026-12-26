# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""MDF-e: modal ferroviário (`infModal/ferrov`), com o trem e os vagões carregados.

`mdfeModalFerroviario_v3.00.xsd`, lido inteiro no espelho `nfephp-org/sped-mdfe` (`PL_MDFe_300b`), fonte **secundária**: ver
`docs/cte-modais.md`. Os pesos são em **toneladas**, até 999,999 por vagão; abaixo de 1 tonelada o esquema aceita só 2 casas.

Escolhas do projeto
-------------------
- A lista traz só os vagões carregados, e `qVag`, "quantidade de vagões carregados", é o tamanho dela. Assim os dois nunca
  divergem, e peso zero é campo esquecido.
- O mesmo vagão, com série e número iguais, não entra duas vezes.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from erpnext_brasil.fiscal.modal_comum import ModalInvalido, decimal, padrao, texto

__all__ = ["FerroviarioMdfe", "Vagao", "montar_ferrov"]

_MAX_VAGOES = 999


@dataclass(frozen=True)
class Vagao:
	"""Um vagão carregado: `vag`. Pesos em toneladas."""

	serie: str
	numero: str
	peso_base_calculo: Decimal
	peso_real: Decimal
	tonelada_util: Decimal
	"""Só o peso da carga."""
	tipo: str = ""
	posicao: int | str = ""
	"""O lugar do vagão na composição."""


@dataclass(frozen=True)
class FerroviarioMdfe:
	"""Dados do modal ferroviário do MDF-e, já extraídos do cadastro."""

	prefixo: str
	estacao_origem: str
	estacao_destino: str
	vagoes: tuple[Vagao, ...]
	liberacao: datetime | None = None
	"""Quando o trem foi liberado na origem, com fuso."""


def _peso(valor, campo: str, rotulo: str, casas_abaixo_de_um: int | None = None) -> str:
	peso = decimal(valor, campo, f"{rotulo}, em toneladas,", 3, 3, casas_abaixo_de_um)

	if not Decimal(peso):
		raise ModalInvalido(f"{rotulo}, em toneladas, não foi informado", campo, ausente=True)

	return peso


def _vagao(vagao: Vagao, posicao: int) -> dict:
	campo = f"vagoes[{posicao}]"
	rotulo = f"do vagão {posicao}"
	grupo = {
		"pesoBC": _peso(vagao.peso_base_calculo, campo, f"o peso base de cálculo {rotulo}", 2),
		"pesoR": _peso(vagao.peso_real, campo, f"o peso real {rotulo}", 2),
	}

	if str(vagao.tipo or "").strip():
		grupo["tpVag"] = texto(vagao.tipo, campo, f"o tipo {rotulo}", 3, 3)

	grupo["serie"] = texto(vagao.serie, campo, f"a série {rotulo}", 3, 3)
	grupo["nVag"] = padrao(
		vagao.numero,
		campo,
		f"o número {rotulo}",
		r"[1-9][0-9]{0,7}",
		"um número de 1 a 8 dígitos sem zero à esquerda",
	)

	if str(vagao.posicao or "").strip():
		grupo["nSeq"] = padrao(
			vagao.posicao, campo, f"a posição {rotulo} na composição", r"[1-9][0-9]{0,2}", "de 1 a 999"
		)

	grupo["TU"] = _peso(vagao.tonelada_util, campo, f"a tonelada útil {rotulo}")

	return grupo


def _vagoes(vagoes: tuple[Vagao, ...]) -> list[dict]:
	if not vagoes:
		raise ModalInvalido("nenhum vagão carregado foi informado", "vagoes", ausente=True)

	if len(vagoes) > _MAX_VAGOES:
		raise ModalInvalido(f"há {len(vagoes)} vagões; o leiaute aceita até {_MAX_VAGOES}", "vagoes")

	grupos = [_vagao(vagao, i) for i, vagao in enumerate(vagoes, start=1)]
	vistos = {}

	for posicao, grupo in enumerate(grupos, start=1):
		identidade = (grupo["serie"], grupo["nVag"])

		if identidade in vistos:
			raise ModalInvalido(
				f"o vagão {' '.join(identidade)} está nas linhas {vistos[identidade]} e {posicao}",
				f"vagoes[{posicao}]",
			)

		vistos[identidade] = posicao

	return grupos


def _liberacao(momento: datetime) -> str:
	deslocamento = momento.utcoffset()

	if deslocamento is None:
		raise ModalInvalido("a liberação do trem precisa trazer o fuso horário", "liberacao")

	if deslocamento % timedelta(hours=1):
		raise ModalInvalido(
			"o leiaute só aceita a liberação do trem em fuso de hora cheia; confira o fuso horário nas "
			"configurações do sistema",
			"liberacao",
		)

	return momento.isoformat(timespec="seconds")


def montar_ferrov(dados: FerroviarioMdfe) -> dict:
	"""O grupo `infModal/ferrov`, na ordem do XSD. Levanta `ModalInvalido` nomeando o dado."""
	vagoes = _vagoes(dados.vagoes)
	trem = {"xPref": texto(dados.prefixo, "prefixo", "o prefixo do trem", 1, 10)}

	if dados.liberacao:
		trem["dhTrem"] = _liberacao(dados.liberacao)

	trem["xOri"] = texto(dados.estacao_origem, "estacao_origem", "a sigla da estação de origem", 1, 3)
	trem["xDest"] = texto(dados.estacao_destino, "estacao_destino", "a sigla da estação de destino", 1, 3)
	trem["qVag"] = str(len(vagoes))

	return {"trem": trem, "vag": vagoes}
