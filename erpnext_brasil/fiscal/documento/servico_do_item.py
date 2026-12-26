# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os códigos de serviço do item, conferidos nas tabelas oficiais quando ele é cadastrado.

O emissor rejeita código fora das tabelas (Anexo I v1.02: `E0310` serviço, `E0315` municipal, `E0316` NBS). A emissão
confere tudo de novo; aqui a recusa vem antes, para quem está com o cadastro aberto.

**Nenhum código é sugerido nem completado.** Na saúde, 4.02 (análises clínicas) e 4.03 (laboratórios, clínicas e
hospitais) se sobrepõem, e o certo depende do caso e do município. Por isso o app mostra o nome oficial do código
escolhido, e a escolha é do contribuinte.

Funções puras: nenhuma dependência do Frappe.
"""

import re

from erpnext_brasil.fiscal.codigos.tabelas_nfse import CodigoForaDaTabela, TabelaNfse, consultar
from erpnext_brasil.fiscal.documento.fatura_de_servico import edicao_do_indicador

__all__ = [
	"codigo_municipal_valido",
	"conferir_indicador",
	"conferir_municipal",
	"conferir_nacional",
	"conferir_nbs",
	"nome_do_servico",
]


def conferir_nacional(codigo: str) -> None:
	"""Levanta `ValueError` se o código não está na lista nacional de serviços, como as demais conferências daqui."""
	consultar(TabelaNfse.SERVICOS, codigo)


def conferir_nbs(codigo: str) -> None:
	consultar(TabelaNfse.NBS, codigo)


def conferir_indicador(codigo: str) -> None:
	consultar(edicao_do_indicador(codigo), codigo)


def conferir_municipal(codigo: str) -> None:
	"""Só o formato: não há tabela nacional dos códigos que cada município cria."""
	if not codigo_municipal_valido(codigo):
		raise ValueError(f"O código municipal do serviço tem 3 dígitos e não é 000, recebido {codigo!r}.")


def codigo_municipal_valido(codigo: str) -> bool:
	return bool(re.fullmatch(r"[0-9]{3}", codigo)) and codigo != "000"


def nome_do_servico(codigo: str) -> str:
	"""O nome na lista nacional, ou vazio se o código não está nela."""
	try:
		return consultar(TabelaNfse.SERVICOS, codigo).titulo
	except CodigoForaDaTabela:
		return ""
