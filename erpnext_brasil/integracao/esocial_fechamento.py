# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Prepara o fechamento (S-1299) e a reabertura (S-1298) da folha de um mês.

Fechar gera a DCTFWeb com o que o eSocial tem. Por isso o fechamento é **recusado** enquanto
houver holerite do mês sem S-1200 aceito, pagamento do mês sem S-1210 aceito, ou lote do
período sem resposta: seria declarar e recolher a menos.
"""

import re

import frappe
from frappe import _

from erpnext_brasil.folha.esocial_historico import EventoPreparado, periodo_fechado
from erpnext_brasil.folha.esocial_lote_registro import SITUACOES_SEM_RESPOSTA
from erpnext_brasil.folha.esocial_s1200 import IdeEmpregador
from erpnext_brasil.folha.esocial_s1299 import (
	IdeEventoFechamento,
	InfoFechamento,
	montar_evento_s1298,
	montar_evento_s1299,
)
from erpnext_brasil.integracao.empregador_esocial import (
	PROCESSO_EMISSOR,
	VERSAO_PROCESSO,
	EmpregadorEsocial,
)
from erpnext_brasil.integracao.esocial_pagamento import pagos_no_mes
from erpnext_brasil.integracao.esocial_registro import envios_anteriores, referencias_aceitas
from erpnext_brasil.integracao.folha_esocial import (
	TIPO_INSCRICAO_CNPJ,
	da_competencia,
	holerites_por_cpf,
)

__all__ = ["evento_de_fechamento", "evento_de_reabertura", "exigir_periodo_aberto"]

_FECHAMENTO = ("S-1298", "S-1299")
_CLASSIFICACAO_COM_DCTFWEB = "04"
"""`classTrib` em que o leiaute obriga a informar `transDCTFWeb`."""


def _conferir_periodo(periodo: str) -> str:
	if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", periodo or ""):
		frappe.throw(_("Informe o período no formato AAAA-MM."))

	return periodo


def _esta_fechado(empregador: EmpregadorEsocial, periodo: str) -> bool:
	return periodo_fechado(envios_anteriores(empregador, _FECHAMENTO, periodo))


def exigir_periodo_aberto(empregador: EmpregadorEsocial, periodos: set[str]) -> None:
	"""Recusa folha de período fechado: o eSocial a rejeitaria."""
	fechados = sorted(periodo for periodo in periodos if _esta_fechado(empregador, periodo))

	if fechados:
		frappe.throw(_("O período {0} está fechado no eSocial. Reabra-o antes.").format(", ".join(fechados)))


def _ide(empregador: EmpregadorEsocial, periodo: str) -> tuple[IdeEventoFechamento, IdeEmpregador]:
	return (
		IdeEventoFechamento(
			ind_apuracao=1,
			per_apur=periodo,
			tp_amb=empregador.ambiente,
			proc_emi=PROCESSO_EMISSOR,
			ver_proc=VERSAO_PROCESSO,
		),
		IdeEmpregador(tp_insc=TIPO_INSCRICAO_CNPJ, nr_insc=empregador.nr_insc),
	)


def _faltantes(empregador: EmpregadorEsocial, tipo: str, periodo: str, filtros: dict) -> list[str]:
	aceitas = referencias_aceitas(empregador, tipo, periodo)
	existentes = holerites_por_cpf(empregador.company, filtros)

	return sorted(nome for cpf, nomes in existentes.items() if cpf not in aceitas for nome in nomes)


def evento_de_fechamento(empregador: EmpregadorEsocial, periodo: str) -> EventoPreparado:
	"""O S-1299 do período, se nada estiver faltando."""
	_conferir_periodo(periodo)
	exigir_periodo_aberto(empregador, {periodo})

	folha = envios_anteriores(empregador, ("S-1200", "S-1210"), periodo)
	pendentes = sorted({envio.lote for envio in folha if envio.situacao_do_lote in SITUACOES_SEM_RESPOSTA})

	if pendentes:
		frappe.throw(_("Há lote do período sem resposta: {0}.").format(", ".join(pendentes)))

	for tipo, filtros in (("S-1200", da_competencia(periodo)), ("S-1210", pagos_no_mes(periodo))):
		faltantes = _faltantes(empregador, tipo, periodo, filtros)

		if faltantes:
			frappe.throw(
				_("Não dá para fechar {0}: falta {1} aceito de {2}.").format(
					periodo, tipo, ", ".join(faltantes)
				)
			)

	aceitos = {envio.tipo for envio in folha if envio.nr_recibo}
	info = InfoFechamento(
		evt_remun="S-1200" in aceitos,
		evt_pgtos="S-1210" in aceitos,
		evt_com_prod=False,
		evt_contrat_av_np=False,
		evt_info_compl_per=False,
		trans_dctfweb=empregador.class_trib == _CLASSIFICACAO_COM_DCTFWEB,
		# "N" manda o eSocial executar a validação do fechamento (REGRA_VALIDA_FECHAMENTO_FOPAG).
		nao_valid=False,
	)

	def montar(id_evento, _decisao):
		return montar_evento_s1299(id_evento, *_ide(empregador, periodo), info)

	return EventoPreparado("S-1299", empregador.nr_insc, montar, periodo)


def evento_de_reabertura(empregador: EmpregadorEsocial, periodo: str) -> EventoPreparado:
	"""O S-1298 do período, se ele estiver fechado."""
	_conferir_periodo(periodo)

	if not _esta_fechado(empregador, periodo):
		frappe.throw(_("O período {0} não está fechado por este sistema.").format(periodo))

	def montar(id_evento, _decisao):
		return montar_evento_s1298(id_evento, *_ide(empregador, periodo))

	return EventoPreparado("S-1298", empregador.nr_insc, montar, periodo)
