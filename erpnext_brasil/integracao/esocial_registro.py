# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê do site o histórico de eventos do eSocial. A decisão sobre ele é pura e está em
`folha/esocial_historico.py`.

O histórico é o próprio `Lote eSocial`: cada linha de `Evento do Lote eSocial` guarda a
referência, o período e, quando aceita, o recibo.
"""

import frappe

from erpnext_brasil.folha.esocial_historico import Envio
from erpnext_brasil.integracao.empregador_esocial import AMBIENTE_POR_CODIGO, EmpregadorEsocial

__all__ = ["envios_anteriores", "referencias_aceitas"]


def envios_anteriores(
	empregador: EmpregadorEsocial, tipos: tuple[str, ...], periodo: str, referencia: str | None = None
) -> list[Envio]:
	"""Os envios da mesma empresa e ambiente, do mais recente para o mais antigo.

	O ambiente faz parte da chave: recibo de produção restrita não vale em produção.
	A ordem é a de criação do lote, porque é ele que marca o envio."""
	filtros = {"parenttype": "Lote eSocial", "tipo_evento": ("in", tipos), "periodo": periodo}

	if referencia is not None:
		filtros["referencia"] = referencia

	linhas = frappe.get_all(
		"Evento do Lote eSocial",
		filters=filtros,
		fields=["parent", "tipo_evento", "referencia", "nr_recibo", "resumo"],
	)

	if not linhas:
		return []

	lotes = {
		lote.name: lote
		for lote in frappe.get_all(
			"Lote eSocial",
			filters={
				"name": ("in", list({linha.parent for linha in linhas})),
				"company": empregador.company,
				"ambiente": AMBIENTE_POR_CODIGO[empregador.ambiente],
			},
			fields=["name", "situacao", "creation"],
		)
	}
	desta_empresa = [linha for linha in linhas if linha.parent in lotes]
	desta_empresa.sort(key=lambda linha: (lotes[linha.parent].creation, linha.parent), reverse=True)

	return [
		Envio(
			lote=linha.parent,
			situacao_do_lote=lotes[linha.parent].situacao,
			tipo=linha.tipo_evento,
			referencia=linha.referencia or "",
			nr_recibo=linha.nr_recibo or None,
			resumo=linha.resumo or None,
		)
		for linha in desta_empresa
	]


def referencias_aceitas(empregador: EmpregadorEsocial, tipo: str, periodo: str) -> set[str]:
	"""As referências (CPF, na folha) com evento aceito no período."""
	return {envio.referencia for envio in envios_anteriores(empregador, (tipo,), periodo) if envio.nr_recibo}
