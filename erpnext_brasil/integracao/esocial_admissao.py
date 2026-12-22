# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Prepara o S-2200 (admissão) a partir do `Employee`.

O que já existe no ERPNext é lido de lá: nascimento, admissão, fim do contrato, cargo, o
`Address` ligado ao empregado e o salário da `Salary Structure Assignment`. Só o vocabulário
do eSocial virou campo novo (`setup/campos_folha.py`).
"""

import re
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext_brasil.folha.esocial_historico import EventoPreparado
from erpnext_brasil.folha.esocial_s1200 import IdeEmpregador
from erpnext_brasil.folha.esocial_s2200 import (
	INDICADOR_ADMISSAO_NORMAL,
	TIPO_ADMISSAO_ADMISSAO,
	Admissao,
	Endereco,
	Horario,
	IdeEvento,
	InfoCeletista,
	InfoContrato,
	Trabalhador,
	Vinculo,
	montar_evento_s2200,
)
from erpnext_brasil.integracao.empregador_esocial import (
	PROCESSO_EMISSOR,
	VERSAO_PROCESSO,
	EmpregadorEsocial,
)
from erpnext_brasil.integracao.folha_esocial import TIPO_INSCRICAO_CNPJ, matricula_do_empregado

__all__ = ["evento_de_admissao"]

_SEXO = {"Male": "M", "Masculino": "M", "Female": "F", "Feminino": "F"}

_OBRIGATORIOS = {
	"br_cpf": "CPF",
	"date_of_birth": "data de nascimento",
	"date_of_joining": "data de admissão",
	"br_cod_categoria": "categoria do trabalhador",
	"br_cod_cbo": "CBO",
	"br_raca_cor": "raça/cor",
	"br_grau_instrucao": "grau de instrução",
	"br_cnpj_sindicato": "CNPJ do sindicato",
	"br_regime_de_jornada": "regime de jornada",
	"designation": "cargo (Designation)",
}


def _digitos(valor) -> str:
	return re.sub(r"\D", "", str(valor or ""))


def _codigo(opcao: str | None) -> str:
	"""O código no começo de uma opção de `Select` (`"07 - Ensino médio completo"`)."""
	return (opcao or "").split(" - ")[0].strip()


def _endereco(empregado) -> Endereco:
	ligacao = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Employee", "link_name": empregado.name, "parenttype": "Address"},
		pluck="parent",
		limit=1,
	)

	if not ligacao:
		frappe.throw(_("O empregado {0} não tem endereço (Address) ligado a ele.").format(empregado.name))

	endereco = frappe.get_doc("Address", ligacao[0])

	return Endereco(
		logradouro=(endereco.address_line1 or "").strip(),
		numero=(endereco.get("br_numero_endereco") or "").strip(),
		complemento=(endereco.address_line2 or "").strip() or None,
		bairro=(endereco.get("br_bairro") or "").strip() or None,
		cep=_digitos(endereco.pincode),
		cod_munic=_digitos(endereco.get("br_codigo_municipio_ibge")),
		uf=(endereco.state or "").strip().upper(),
	)


def _salario(empregado) -> Decimal:
	"""`vrSalFx`: a base da atribuição de estrutura salarial, por mês.

	Admissão nova usa a primeira atribuição, que é o salário de contratação. Cadastramento
	inicial usa a vigente, porque declara o vínculo como ele está."""
	atribuicao = frappe.get_all(
		"Salary Structure Assignment",
		filters={"employee": empregado.name, "docstatus": 1},
		fields=["base", "salary_structure"],
		order_by=f"from_date {'desc' if empregado.br_cadastramento_inicial else 'asc'}",
		limit=1,
	)

	if not atribuicao or not atribuicao[0].base:
		frappe.throw(
			_("O empregado {0} não tem estrutura salarial atribuída com valor base.").format(empregado.name)
		)

	frequencia, por_hora = frappe.db.get_value(
		"Salary Structure",
		atribuicao[0].salary_structure,
		["payroll_frequency", "salary_slip_based_on_timesheet"],
	)

	if por_hora or frequencia != "Monthly":
		frappe.throw(
			_("O S-2200 só é montado para salário mensal; a estrutura {0} não é.").format(
				atribuicao[0].salary_structure
			)
		)

	return Decimal(str(atribuicao[0].base)).quantize(Decimal("0.01"))


def _trabalhador(empregado) -> Trabalhador:
	sexo = _SEXO.get(empregado.gender)

	if not sexo:
		frappe.throw(
			_("O leiaute do eSocial só aceita masculino ou feminino; {0} está com {1}.").format(
				empregado.name, empregado.gender or _("o campo vazio")
			)
		)

	return Trabalhador(
		cpf_trab=_digitos(empregado.br_cpf),
		nm_trab=empregado.employee_name,
		sexo=sexo,
		raca_cor=int(_codigo(empregado.br_raca_cor)),
		grau_instr=_codigo(empregado.br_grau_instrucao),
		dt_nascto=getdate(empregado.date_of_birth),
		endereco=_endereco(empregado),
		pais_nascto=empregado.br_pais_nascimento or "",
		pais_nac=empregado.br_pais_nacionalidade or "",
	)


def _horario(empregado) -> Horario | None:
	if _codigo(empregado.br_regime_de_jornada) != "1":
		return None

	return Horario(
		horas_semanais=Decimal(str(empregado.br_horas_semanais or 0)),
		tp_jornada=int(_codigo(empregado.br_tipo_jornada) or 0),
		descricao=(empregado.br_descricao_jornada or "").strip(),
		noturno=bool(empregado.br_horario_noturno),
		tempo_parcial=int(_codigo(empregado.br_tempo_parcial) or 0),
	)


def _admissao(empregado, empregador: EmpregadorEsocial, matricula: str) -> Admissao:
	return Admissao(
		vinculo=Vinculo(
			matricula=matricula,
			tp_reg_trab=1,
			tp_reg_prev=1,
			cad_ini="S" if empregado.br_cadastramento_inicial else "N",
		),
		celetista=InfoCeletista(
			dt_adm=getdate(empregado.date_of_joining),
			tp_admissao=TIPO_ADMISSAO_ADMISSAO,
			ind_admissao=INDICADOR_ADMISSAO_NORMAL,
			cnpj_sind_categ_prof=_digitos(empregado.br_cnpj_sindicato),
			tp_reg_jor=int(_codigo(empregado.br_regime_de_jornada)),
			nat_atividade=2 if empregado.br_trabalho_rural else 1,
		),
		contrato=InfoContrato(
			cod_categ=int(empregado.br_cod_categoria),
			nm_cargo=empregado.designation,
			cbo_cargo=_digitos(empregado.br_cod_cbo),
			vr_sal_fx=_salario(empregado),
			cnpj_local=empregador.cnpj,
			dt_term=getdate(empregado.contract_end_date) if empregado.contract_end_date else None,
			clausula_assecuratoria=bool(empregado.br_clausula_assecuratoria),
			horario=_horario(empregado),
		),
	)


def evento_de_admissao(nome: str, empregador: EmpregadorEsocial) -> EventoPreparado:
	"""O S-2200 de um `Employee`. Diz de uma vez **tudo** o que falta no cadastro."""
	empregado = frappe.get_doc("Employee", nome)
	empregado.check_permission("read")
	faltando = [rotulo for campo, rotulo in _OBRIGATORIOS.items() if not empregado.get(campo)]

	if faltando:
		frappe.throw(_("Complete o cadastro do empregado {0}: {1}.").format(nome, ", ".join(faltando)))

	matricula = matricula_do_empregado(empregado)

	try:
		trabalhador = _trabalhador(empregado)
		admissao = _admissao(empregado, empregador, matricula)
	except ValueError as e:
		frappe.throw(_("Empregado {0}: {1}").format(nome, e))

	def montar(id_evento, decisao):
		return montar_evento_s2200(
			id_evento,
			IdeEvento(
				ind_retif=decisao.ind_retif,
				nr_recibo=decisao.nr_recibo,
				tp_amb=empregador.ambiente,
				proc_emi=PROCESSO_EMISSOR,
				ver_proc=VERSAO_PROCESSO,
			),
			IdeEmpregador(tp_insc=TIPO_INSCRICAO_CNPJ, nr_insc=empregador.nr_insc),
			trabalhador,
			admissao,
		)

	return EventoPreparado("S-2200", matricula, montar)
