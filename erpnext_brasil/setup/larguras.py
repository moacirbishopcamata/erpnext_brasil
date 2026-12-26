# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Largura real dos campos curtos da `Company`, para a linha caber no MariaDB.

O InnoDB recusa a tabela cuja linha passe de 65.535 bytes, e cada `Data`, `Select` ou `Link` sem `length` reserva 140
posições de 4 bytes, mesmo que guarde "1". Medido em 2026-12-24 no bench (Frappe 16.68, ERPNext 16.64, HRMS 16.61): a
`Company` ocupava 64.538 bytes, 18.454 deles deste app. Os dois campos da 0.242.0 derrubaram o `migrate` com o erro 1118.
O PostgreSQL não tem esse limite, e por isso só o MariaDB mostrou.

O Frappe não aceita menos de 64 posições (`database/schema.py`, `get_definition`), e daí o número.

Ficam de fora a chave PIX (até 77 posições), o nome do ente público (texto livre) e as contas (nome de até 140).
"""

LARGURA = 64
BYTES_POR_POSICAO = 4
"""`utf8mb4`."""

CURTOS_DA_EMPRESA = (
	"br_ambiente_sefaz",
	"br_apuracao_simples_nfse",
	"br_caminho_nfse",
	"br_cnae_principal",
	"br_csc_id_nfce",
	"br_efd_atividade",
	"br_efd_inventario",
	"br_efd_perfil",
	"br_efd_versao_leiaute",
	"br_esfera_estatal",
	"br_esocial_ambiente",
	"br_esocial_classificacao_tributaria",
	"br_esocial_transmissor",
	"br_inscricao_estadual",
	"br_inscricao_municipal",
	"br_natureza_juridica",
	"br_regime_especial_iss",
	"br_regime_ibs_cbs",
	"br_regime_tributario",
	"br_rntrc",
	"br_serie_cte",
	"br_serie_mdfe",
	"br_serie_nfce",
	"br_serie_nfe",
	"br_suframa",
)


def limitar_larguras(campos: dict[str, list[dict]]) -> dict[str, list[dict]]:
	"""Os mesmos campos, com `length` nos curtos da `Company`."""
	empresa = [
		{**campo, "length": LARGURA} if campo["fieldname"] in CURTOS_DA_EMPRESA else campo
		for campo in campos.get("Company", ())
	]

	return {**campos, "Company": empresa} if empresa else campos
