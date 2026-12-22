# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""eSocial: o que é igual em todo evento — raiz, namespace, `Id`, empregador e grupo do lote.

Por que existe
--------------
Cada evento montava a própria raiz, e as cópias divergiram: o S-1000 e o S-1200 punham o
`Id` como **elemento** e não declaravam o namespace. O assinador procura o atributo `Id`, não
o achava, e nenhum evento montado pela tela podia ser assinado. Com a raiz num lugar só, o
defeito não tem como voltar em um evento e não no outro.

Fontes
------
- Namespace, `Id` e `nrInsc`: XSD do leiaute S-1.3 (`v_S_01_03_00`), lido em
  `github.com/nfephp-org/sped-esocial`.
- `nrInsc` do empregador com 8 posições: validação do campo em `evtInfoEmpregador.xsd`.
- Um S-1200 e um S-1210 por CPF e período: `REGRA_CONTROLE_DUPLICIDADE`, página oficial de
  regras do leiaute S-1.3 (gov.br/esocial, consolidada até a NT 06/2026).
- Grupos do lote: `Common/Tools.php` do mesmo repositório (implementação de referência, não
  o manual do desenvolvedor).

Funções puras: nenhuma dependência do Frappe.
"""

import re

__all__ = [
	"GRUPO_NAO_PERIODICOS",
	"GRUPO_PERIODICOS",
	"GRUPO_TABELAS",
	"NATUREZAS_COM_CNPJ_COMPLETO",
	"VERSAO_LEIAUTE",
	"EsocialEventoInvalido",
	"grupo_do_evento",
	"montar_raiz",
	"namespace_do_evento",
	"normalizar_inscricao",
	"nr_insc_do_empregador",
	"sem_vazios",
]

VERSAO_LEIAUTE = "v_S_01_03_00"

GRUPO_TABELAS = 1
GRUPO_NAO_PERIODICOS = 2
GRUPO_PERIODICOS = 3

_GRUPO_POR_EVENTO = {
	"S-1000": GRUPO_TABELAS,
	"S-1005": GRUPO_TABELAS,
	"S-1010": GRUPO_TABELAS,
	"S-1020": GRUPO_TABELAS,
	"S-2200": GRUPO_NAO_PERIODICOS,
	"S-2299": GRUPO_NAO_PERIODICOS,
	"S-1200": GRUPO_PERIODICOS,
	"S-1210": GRUPO_PERIODICOS,
	"S-1298": GRUPO_PERIODICOS,
	"S-1299": GRUPO_PERIODICOS,
}

NATUREZAS_COM_CNPJ_COMPLETO = frozenset({"1015", "1040", "1074", "1163", "1341"})
"""Naturezas jurídicas que informam o CNPJ com 14 posições em `ideEmpregador`.

São órgãos da administração pública federal. Todos os demais informam só a raiz.
"""

_PADRAO_CNPJ = re.compile(r"[A-Z0-9]{12}\d{2}")


class EsocialEventoInvalido(ValueError):
	"""Dado que impede a montagem da raiz do evento."""


def sem_vazios(grupo: dict) -> dict:
	"""Tira as chaves de valor `None`: no leiaute, ausente é diferente de vazio."""
	return {chave: valor for chave, valor in grupo.items() if valor is not None}


def normalizar_inscricao(valor: str | None) -> str:
	"""Tira a máscara e **mantém as letras**: o CNPJ pode ser alfanumérico."""
	return re.sub(r"[^0-9A-Z]", "", (valor or "").upper())


def nr_insc_do_empregador(cnpj: str, natureza_juridica: str | None = None) -> str:
	"""`nrInsc` de `ideEmpregador`: a raiz de 8 posições, salvo nas naturezas de exceção."""
	numero = normalizar_inscricao(cnpj)

	if not _PADRAO_CNPJ.fullmatch(numero):
		raise EsocialEventoInvalido(f"CNPJ deve ter 14 posições, recebido {cnpj!r}")

	if normalizar_inscricao(natureza_juridica) in NATUREZAS_COM_CNPJ_COMPLETO:
		return numero

	return numero[:8]


def namespace_do_evento(elemento: str) -> str:
	"""Namespace do evento, a partir do nome do elemento (`evtRemun`, `evtPgtos`...)."""
	return f"http://www.esocial.gov.br/schema/evt/{elemento}/{VERSAO_LEIAUTE}"


def grupo_do_evento(tipo: str) -> int:
	"""Grupo do lote a que o evento pertence. Um lote só aceita eventos de um grupo."""
	if tipo not in _GRUPO_POR_EVENTO:
		raise EsocialEventoInvalido(f"grupo do evento {tipo!r} não está mapeado")

	return _GRUPO_POR_EVENTO[tipo]


def montar_raiz(elemento: str, id_evento: str, corpo: dict) -> dict:
	"""`eSocial > <elemento>` com o namespace e o `Id` como atributos, sem assinatura."""
	if not id_evento:
		raise EsocialEventoInvalido("o Id do evento não pode ser vazio")

	return {
		"eSocial": {
			"@xmlns": namespace_do_evento(elemento),
			elemento: {"@Id": id_evento, **corpo},
		}
	}
