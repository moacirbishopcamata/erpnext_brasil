# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Prepara as tabelas do eSocial a partir dos cadastros: S-1000, S-1005, S-1010 e S-1020.

| Evento | De onde vem |
|---|---|
| S-1000 empregador | `Company` |
| S-1005 estabelecimento | CNPJ e CNAE da `Company` |
| S-1010 rubrica | cada `Salary Component` com código de rubrica |
| S-1020 lotação | cada código de lotação usado por um `Employee` ativo |

O S-1000 vai **sozinho** e primeiro. O Manual do Desenvolvedor (v1.15, seção 7.9.7) manda
enviar as tabelas lote a lote, começando por ele, e esperar o resultado de cada um.
"""

import re

import frappe
from frappe import _

from erpnext_brasil.folha.esocial_historico import EventoPreparado
from erpnext_brasil.folha.esocial_s1000 import (
	INDICADOR_CONSTRUTORA_NAO,
	INDICADOR_COOPERATIVA_NAO,
	INDICADOR_DESONERACAO_EMPRESA,
	INDICADOR_DESONERACAO_NAO_APLICAVEL,
	InfoCadastro,
	montar_alteracao,
	montar_evento_s1000,
	montar_inclusao,
)
from erpnext_brasil.folha.esocial_s1005 import DadosEstabelecimento, montar_evento_s1005
from erpnext_brasil.folha.esocial_s1010 import (
	TABELA_DE_RUBRICAS_PADRAO,
	TIPO_RUBRICA_DESCONTO,
	TIPO_RUBRICA_VENCIMENTO,
	DadosRubrica,
	IdeRubrica,
	montar_evento_s1010,
)
from erpnext_brasil.folha.esocial_s1020 import (
	CLASSIFICACOES_SEM_TERCEIROS,
	DadosLotacao,
	montar_evento_s1020,
)
from erpnext_brasil.integracao.empregador_esocial import EmpregadorEsocial
from erpnext_brasil.integracao.esocial_registro import referencias_aceitas

__all__ = ["eventos_das_tabelas"]

_CAMPOS_DA_RUBRICA = {
	"br_nat_rubrica": "natureza da rubrica",
	"br_inc_cp": "incidência na contribuição previdenciária",
	"br_inc_irrf": "incidência no IRRF",
	"br_inc_fgts": "incidência no FGTS",
}


def eventos_das_tabelas(empregador: EmpregadorEsocial) -> list[EventoPreparado]:
	"""O S-1000 enquanto ele não foi aceito; depois, ele e as demais tabelas.

	Devolve todos, mesmo os já enviados: quem descarta o que não mudou é a montagem do lote."""
	empregador_evento = _s1000(empregador)

	if not referencias_aceitas(empregador, "S-1000", empregador.inicio):
		return [empregador_evento]

	return [empregador_evento, _s1005(empregador), *_s1010(empregador), *_s1020(empregador)]


def _s1000(empregador: EmpregadorEsocial) -> EventoPreparado:
	validade = empregador.validade
	desonerada = frappe.db.get_value("Company", empregador.company, "br_esocial_desoneracao")

	def montar(id_evento, decisao):
		cadastro = InfoCadastro(
			class_trib=empregador.class_trib,
			ind_des_folha=INDICADOR_DESONERACAO_EMPRESA
			if desonerada
			else INDICADOR_DESONERACAO_NAO_APLICAVEL,
			ind_coop=INDICADOR_COOPERATIVA_NAO,
			ind_constr=INDICADOR_CONSTRUTORA_NAO,
		)
		operacao = montar_inclusao if decisao.operacao == "inclusao" else montar_alteracao

		return montar_evento_s1000(
			id_evento, empregador.ide_evento, empregador.ide_empregador, operacao(validade, cadastro)
		)

	return EventoPreparado("S-1000", empregador.nr_insc, montar, empregador.inicio)


def _s1005(empregador: EmpregadorEsocial) -> EventoPreparado:
	cnae = re.sub(r"\D", "", frappe.db.get_value("Company", empregador.company, "br_cnae_principal") or "")

	def montar(id_evento, decisao):
		return montar_evento_s1005(
			id_evento,
			empregador.ide_evento,
			empregador.ide_empregador,
			empregador.validade,
			DadosEstabelecimento(cnpj=empregador.cnpj, cnae=cnae),
			decisao.operacao,
		)

	return EventoPreparado("S-1005", empregador.cnpj, montar, empregador.inicio)


def _s1010(empregador: EmpregadorEsocial) -> list[EventoPreparado]:
	componentes = frappe.get_all(
		"Salary Component",
		filters={"br_cod_rubrica": ("is", "set"), "disabled": 0},
		fields=["name", "type", "br_cod_rubrica", "br_ide_tab_rubr", *_CAMPOS_DA_RUBRICA],
		order_by="br_cod_rubrica",
	)
	eventos = {}

	for componente in componentes:
		faltando = [rotulo for campo, rotulo in _CAMPOS_DA_RUBRICA.items() if not componente[campo]]

		if faltando:
			frappe.throw(
				_("Complete o eSocial do componente salarial {0}: falta {1}.").format(
					componente.name, ", ".join(faltando)
				)
			)

		codigo = componente.br_cod_rubrica.strip()

		if codigo in eventos:
			frappe.throw(_("O código de rubrica {0} está em mais de um componente salarial.").format(codigo))

		eventos[codigo] = EventoPreparado(
			"S-1010", codigo, _montador_da_rubrica(empregador, componente, codigo), empregador.inicio
		)

	return list(eventos.values())


def _montador_da_rubrica(empregador: EmpregadorEsocial, componente, codigo: str):
	def montar(id_evento, decisao):
		return montar_evento_s1010(
			id_evento,
			empregador.ide_evento,
			empregador.ide_empregador,
			IdeRubrica(
				cod_rubr=codigo,
				ide_tab_rubr=componente.br_ide_tab_rubr or TABELA_DE_RUBRICAS_PADRAO,
				ini_valid=empregador.inicio,
			),
			DadosRubrica(
				dsc_rubr=componente.name[:100],
				nat_rubr=componente.br_nat_rubrica,
				tp_rubr=TIPO_RUBRICA_VENCIMENTO if componente.type == "Earning" else TIPO_RUBRICA_DESCONTO,
				cod_inc_cp=componente.br_inc_cp,
				cod_inc_irrf=componente.br_inc_irrf,
				cod_inc_fgts=componente.br_inc_fgts,
			),
			decisao.operacao,
		)

	return montar


def _s1020(empregador: EmpregadorEsocial) -> list[EventoPreparado]:
	codigos = frappe.get_all(
		"Employee",
		filters={"company": empregador.company, "status": "Active", "br_cod_lotacao": ("is", "set")},
		pluck="br_cod_lotacao",
		distinct=True,
		order_by="br_cod_lotacao",
	)
	fpas, terceiros = frappe.db.get_value(
		"Company", empregador.company, ["br_esocial_fpas", "br_esocial_terceiros"]
	)

	if empregador.class_trib in CLASSIFICACOES_SEM_TERCEIROS:
		terceiros = terceiros or "0000"

	def montador(codigo):
		def montar(id_evento, decisao):
			return montar_evento_s1020(
				id_evento,
				empregador.ide_evento,
				empregador.ide_empregador,
				empregador.validade,
				DadosLotacao(
					cod_lotacao=codigo,
					fpas=fpas or "",
					cod_tercs=terceiros or "",
					class_trib=empregador.class_trib,
				),
				decisao.operacao,
			)

		return montar

	return [EventoPreparado("S-1020", codigo, montador(codigo), empregador.inicio) for codigo in codigos]
