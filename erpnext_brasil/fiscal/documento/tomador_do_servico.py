# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Quem é o tomador da NFS-e: o cliente da fatura ou a operadora de saúde que a paga.

No Marley Health a fatura do atendimento fica no nome do paciente, pelo valor cheio, mesmo com convênio: cada linha guarda
a operadora e o valor que ela cobre (`healthcare` 16.6.1, `custom_doctype/sales_invoice.py`). O cliente da fatura, sozinho,
não diz quem paga.

A nota tem um tomador só. Quando a operadora paga tudo, é ela, pelo CNPJ. Quando paga uma parte, a nota inteira no nome de
qualquer um dos dois declararia um valor que ele não pagou, e a emissão é recusada.

Fonte: requisito "O tomador é o paciente ou a operadora, conforme a cobrança", da change `nfse-e-modais-de-transporte`. A
recusa da conta dividida é escolha do projeto, e não regra lida em norma.

Funções puras: nenhuma dependência do Frappe.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from erpnext_brasil.fiscal.documento.dps_dados import DpsInvalida
from erpnext_brasil.fiscal.validators import limpar

__all__ = ["LinhaCobrada", "conferir_documento_da_operadora", "quem_paga"]

_CENTAVO = Decimal("0.01")


@dataclass(frozen=True)
class LinhaCobrada:
	item: str
	valor: Decimal
	coberto: Decimal = Decimal(0)
	operadora: str = ""
	cliente_da_operadora: str = ""
	"""O `Customer` da operadora, de onde saem o CNPJ e o endereço."""


def quem_paga(cliente: str, linhas: Sequence[LinhaCobrada]) -> str:
	"""O cliente que será o tomador. Levanta `DpsInvalida` se quem paga não é um só, ou não se identifica."""
	cobertas = [linha for linha in linhas if linha.coberto > 0]

	for linha in cobertas:
		if not linha.operadora:
			raise DpsInvalida(
				f"O item {linha.item} tem valor coberto por convênio, mas não diz qual é a operadora",
				"tomador",
			)

		if not linha.cliente_da_operadora:
			raise DpsInvalida(
				f"A operadora {linha.operadora} não tem cliente vinculado, de onde sai o CNPJ dela", "tomador"
			)

	# Sem convênio, ou já faturado à operadora: quem deve é o próprio cliente.
	if {linha.cliente_da_operadora for linha in cobertas} <= {cliente}:
		return cliente

	operadoras = sorted({linha.operadora for linha in cobertas})

	if len(operadoras) > 1:
		raise DpsInvalida(
			f"A fatura é paga por mais de uma operadora ({' e '.join(operadoras)}), e a NFS-e tem um tomador só. "
			"Fature cada uma em separado",
			"tomador",
		)

	# Menos de um centavo é arredondamento do percentual de cobertura.
	if any(linha.valor - linha.coberto >= _CENTAVO for linha in linhas):
		coberto = sum(linha.coberto for linha in cobertas)
		total = sum(linha.valor for linha in linhas)

		raise DpsInvalida(
			f"A operadora {operadoras[0]} paga {_reais(coberto)} de {_reais(total)}, e o resto é do cliente {cliente}. "
			"A NFS-e tem um tomador só: fature a parte de cada um em separado",
			"tomador",
		)

	return cobertas[0].cliente_da_operadora


def conferir_documento_da_operadora(operadora: str, documento: str) -> None:
	"""Operadora de saúde é pessoa jurídica. O dígito é conferido na montagem da DPS."""
	if len(limpar(documento or "")) != 14:
		raise DpsInvalida(f"A operadora {operadora} precisa de CNPJ no cadastro de cliente", "tomador")


def _reais(valor: Decimal) -> str:
	return f"{valor:.2f}".replace(".", ",")
