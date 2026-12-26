# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""MDF-e: modal aéreo (`infModal/aereo`), com a aeronave, o voo e os aeródromos.

`mdfeModalAereo_v3.00.xsd`, lido inteiro no espelho `nfephp-org/sped-mdfe` (`PL_MDFe_300b`), fonte **secundária**: ver
`docs/cte-modais.md`. Os seis campos são obrigatórios. O esquema pede o código IATA do aeroporto e, na falta dele, o da OACI:
aqui só o formato é conferido, porque nenhuma das duas tabelas vem com ele.
"""

from dataclasses import dataclass
from datetime import date

from erpnext_brasil.fiscal.modal_comum import data, padrao, texto

__all__ = ["AereoMdfe", "montar_aereo"]


@dataclass(frozen=True)
class AereoMdfe:
	"""Dados do modal aéreo do MDF-e, já extraídos do cadastro."""

	nacionalidade: str
	"""Marca de nacionalidade da aeronave, como `PR`."""
	matricula: str
	"""Marca de matrícula, como `ABC`."""
	voo: str
	"""Designação da empresa e número, como `AB1234`."""
	aerodromo_embarque: str
	aerodromo_destino: str
	data_voo: date | str | None


def _aerodromo(valor: str, campo: str, rotulo: str) -> str:
	return padrao(
		valor, campo, rotulo, r"[A-Z0-9]{3,4}", "o código IATA (3 posições) ou OACI (4)", maiusculas=True
	)


def montar_aereo(dados: AereoMdfe) -> dict:
	"""O grupo `infModal/aereo`, na ordem do XSD. Levanta `ModalInvalido` nomeando o dado."""
	return {
		"nac": texto(dados.nacionalidade, "nacionalidade", "a marca de nacionalidade da aeronave", 1, 4),
		"matr": texto(dados.matricula, "matricula", "a matrícula da aeronave", 1, 6),
		"nVoo": texto(dados.voo, "voo", "o número do voo (como AB1234)", 5, 9),
		"cAerEmb": _aerodromo(dados.aerodromo_embarque, "aerodromo_embarque", "o aeródromo de embarque"),
		"cAerDes": _aerodromo(dados.aerodromo_destino, "aerodromo_destino", "o aeródromo de destino"),
		"dVoo": data(dados.data_voo, "data_voo", "a data do voo"),
	}
