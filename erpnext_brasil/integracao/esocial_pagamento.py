# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê `Salary Slip` e prepara o S-1210: o que foi pago, e quando.

O ERPNext não guarda a data do pagamento no holerite, e o IRRF depende dela. O campo
`br_data_pagamento` guarda, e é por ele que se acham **todos** os pagamentos do mês: o eSocial
aceita um só S-1210 por CPF e mês, e uma retificação que esquecesse o primeiro pagamento o
apagaria.
"""

from datetime import date
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import getdate, today

from erpnext_brasil.folha.esocial_historico import EventoPreparado
from erpnext_brasil.folha.esocial_s1210 import Pagamento, montar_evento_s1210
from erpnext_brasil.integracao.empregador_esocial import EmpregadorEsocial
from erpnext_brasil.integracao.esocial_registro import referencias_aceitas
from erpnext_brasil.integracao.folha_esocial import (
	empregado_do_holerite,
	holerites_por_cpf,
	ide_empregador,
	ide_evento_da_folha,
	periodo_de_apuracao,
	valor_em_reais,
)

__all__ = ["avisos_do_irrf", "eventos_de_pagamento", "pagos_no_mes"]


def pagos_no_mes(periodo: str) -> dict:
	"""Filtro dos holerites pagos no mês `AAAA-MM`."""
	return {"br_data_pagamento": ("between", [f"{periodo}-01", frappe.utils.get_last_day(f"{periodo}-01")])}


def avisos_do_irrf(holerites: list) -> list[str]:
	"""Trabalhadores cuja dedução por dependente **não** vai no evento.

	`dedDepen` pede o CPF de cada dependente, que o ERPNext não guarda. Sem isso o eSocial
	calcula o IRRF sem a dedução, e o total dele difere do da folha."""
	com_dependentes = sorted(
		{
			e.employee_name
			for e in (empregado_do_holerite(h.employee) for h in holerites)
			if e.br_dependentes_irrf
		}
	)

	if not com_dependentes:
		return []

	return [
		_(
			"A dedução por dependente no IRRF não é enviada (falta o CPF dos dependentes). "
			"Confira o IRRF no eSocial para: {0}."
		).format(", ".join(com_dependentes))
	]


def _liquido(holerite) -> Decimal:
	"""`vrLiq`: o líquido do holerite, se for mesmo ganhos menos descontos.

	Parcela de empréstimo do ERPNext sai do líquido sem ser componente salarial. O evento
	diria um pagamento que o S-1200 não explica, e por isso é recusado."""
	liquido = valor_em_reais(holerite.net_pay)

	if liquido != valor_em_reais(holerite.gross_pay) - valor_em_reais(holerite.total_deduction):
		frappe.throw(
			_(
				"O líquido do holerite {0} não é igual a ganhos menos descontos. Há um desconto "
				"fora dos componentes salariais, como empréstimo; lance-o como componente."
			).format(holerite.name)
		)

	return liquido


def _data_do_pagamento(holerite, informada: date | None) -> date:
	"""A data gravada no holerite manda; a informada só preenche a que falta."""
	gravada = holerite.get("br_data_pagamento")

	if gravada and informada and getdate(gravada) != informada:
		frappe.throw(
			_("O holerite {0} já tem pagamento em {1}. Corrija a data no próprio holerite.").format(
				holerite.name, frappe.utils.formatdate(gravada)
			)
		)

	data = getdate(gravada) if gravada else informada

	if not data:
		frappe.throw(_("Informe a data de pagamento do holerite {0}.").format(holerite.name))

	if data > getdate(today()):
		frappe.throw(_("A data de pagamento {0} ainda não chegou.").format(frappe.utils.formatdate(data)))

	return data


def eventos_de_pagamento(
	holerites: list, empregador: EmpregadorEsocial, data_pagamento: date | None
) -> list[EventoPreparado]:
	"""Um S-1210 por CPF e mês de pagamento, com **todos** os pagamentos do mês.

	Grava a data no holerite que não a tem: é ela que permite, numa retificação, repetir os
	pagamentos já declarados em vez de apagá-los."""
	datas = {h.name: _data_do_pagamento(h, data_pagamento) for h in holerites}
	alvos = set()

	for holerite in holerites:
		if not holerite.get("br_data_pagamento"):
			holerite.check_permission("write")
			holerite.db_set("br_data_pagamento", datas[holerite.name])

		cpf = empregado_do_holerite(holerite.employee).br_cpf
		alvos.add((cpf, datas[holerite.name].strftime("%Y-%m")))

	pagos = {mes: holerites_por_cpf(empregador.company, pagos_no_mes(mes)) for _cpf, mes in alvos}
	aceitos: dict[str, set[str]] = {}
	eventos = []

	for cpf, mes in sorted(alvos):
		pagamentos = []

		for nome in sorted(pagos[mes][cpf]):
			holerite = frappe.get_doc("Salary Slip", nome)
			referencia = periodo_de_apuracao(holerite)

			if referencia not in aceitos:
				aceitos[referencia] = referencias_aceitas(empregador, "S-1200", referencia)

			if cpf not in aceitos[referencia]:
				frappe.throw(
					_(
						"O S-1200 de {0} do holerite {1} ainda não foi aceito; envie-o antes do pagamento."
					).format(referencia, nome)
				)

			pagamentos.append(
				Pagamento(getdate(holerite.br_data_pagamento), referencia, nome, _liquido(holerite))
			)

		def montar(id_evento, decisao, cpf=cpf, mes=mes, pagamentos=tuple(pagamentos)):
			return montar_evento_s1210(
				id_evento,
				ide_evento_da_folha(empregador, mes, decisao),
				ide_empregador(empregador),
				cpf,
				pagamentos,
			)

		eventos.append(EventoPreparado("S-1210", cpf, montar, mes))

	return eventos
