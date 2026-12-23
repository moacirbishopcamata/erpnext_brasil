# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê `Salary Slip` e prepara o S-1200. O S-1210 está em `esocial_pagamento.py`.

Um evento por CPF e período, não por holerite
---------------------------------------------
O eSocial aceita um só S-1200 por CPF e período. Quem tem dois holerites no mês vai num
evento com dois demonstrativos (`dmDev`). Se a seleção deixar um deles de fora, a montagem é
**recusada**: mandar metade faria o total do trabalhador sair errado, e aceito.

A rubrica é o centro de tudo
----------------------------
Cada verba vai por `codRubr`, da tabela do próprio empregador (S-1010). Componente sem código
**recusa a montagem**, dizendo qual é: pular a linha declararia remuneração a menos.

Ficam fora do evento o componente estatístico, o que não entra no total e o de valor zero
(`vrRubr` tem de ser maior que zero). Ganhos e descontos vão numa lista só: o que distingue
um do outro é o cadastro da rubrica.
"""

import re
from collections import defaultdict
from decimal import Decimal

import frappe
from frappe import _

from erpnext_brasil.folha.esocial_historico import EventoPreparado
from erpnext_brasil.folha.esocial_s1000 import TIPO_INSCRICAO_CNPJ
from erpnext_brasil.folha.esocial_s1010 import TABELA_DE_RUBRICAS_PADRAO
from erpnext_brasil.folha.esocial_s1200 import (
	CATEGORIAS_SEM_CADASTRO,
	DmDev,
	IdeEmpregador,
	IdeEstabLot,
	IdeEvento,
	IdeTrabalhador,
	InfoComplCont,
	InfoComplem,
	InfoPerApur,
	ItemRemuneracao,
	RemunPerApur,
	montar_evento_s1200,
)
from erpnext_brasil.integracao.empregador_esocial import (
	PROCESSO_EMISSOR,
	VERSAO_PROCESSO,
	EmpregadorEsocial,
)

__all__ = [
	"CAMPOS_DO_EMPREGADO",
	"TIPO_INSCRICAO_CNPJ",
	"carregar_holerites",
	"da_competencia",
	"empregado_do_holerite",
	"eventos_de_remuneracao",
	"holerites_por_cpf",
	"ide_empregador",
	"ide_evento_da_folha",
	"itens_do_holerite",
	"matricula_do_empregado",
	"periodo_de_apuracao",
	"valor_em_reais",
]

CAMPOS_DO_EMPREGADO = (
	"name",
	"employee_name",
	"employee_number",
	"date_of_birth",
	"br_cpf",
	"br_cod_categoria",
	"br_cod_cbo",
	"br_cod_lotacao",
	"br_dependentes_irrf",
)

_CENTAVOS = Decimal("0.01")


def _exigir(valor, mensagem: str):
	if not valor:
		frappe.throw(mensagem)

	return valor


def _digitos(valor: str | None) -> str:
	return re.sub(r"\D", "", valor or "")


def valor_em_reais(bruto) -> Decimal:
	"""`Decimal(str(...))`: `Decimal(float)` traria o erro de representação binária junto."""
	return Decimal(str(bruto or 0)).quantize(_CENTAVOS)


def matricula_do_empregado(empregado) -> str:
	"""`matricula`: tem de ser a mesma no S-2200 e no S-1200, e por isso sai de um lugar só."""
	return (empregado.get("employee_number") or empregado.get("name") or "").strip()


def empregado_do_holerite(nome: str) -> dict:
	"""Os dados do `Employee`, com o CPF só em dígitos."""
	dados = frappe.db.get_value("Employee", nome, list(CAMPOS_DO_EMPREGADO), as_dict=True)

	if not dados:
		frappe.throw(_("Empregado {0} não encontrado.").format(nome))

	dados.br_cpf = _digitos(_exigir(dados.br_cpf, _("O empregado {0} não tem CPF.").format(nome)))

	return dados


def periodo_de_apuracao(holerite) -> str:
	"""`perApur` (`AAAA-MM`), de `start_date`: a competência é a do mês em que o período começou."""
	inicio = _exigir(
		holerite.get("start_date"), _("O holerite {0} não tem data inicial.").format(holerite.name)
	)

	return str(inicio)[:7]


def carregar_holerites(nomes: list[str]) -> list:
	"""Lê os holerites, conferindo permissão, se estão enviados e a moeda."""
	holerites = []

	for nome in dict.fromkeys(nomes):
		holerite = frappe.get_doc("Salary Slip", nome)
		holerite.check_permission("read")

		if holerite.docstatus != 1:
			frappe.throw(_("O holerite {0} não está enviado (submetido).").format(nome))

		if (holerite.get("currency") or "BRL") != "BRL":
			frappe.throw(_("O holerite {0} não está em reais.").format(nome))

		holerites.append(holerite)

	return holerites


def holerites_por_cpf(company: str, filtros: dict) -> dict[str, set[str]]:
	"""CPF → holerites enviados da empresa que atendem a `filtros`.

	Sem filtro de permissão: serve para dizer que a seleção está incompleta, e quem não
	enxerga um dos holerites precisa saber disso do mesmo jeito."""
	linhas = frappe.get_all(
		"Salary Slip", filters={"company": company, "docstatus": 1, **filtros}, fields=["name", "employee"]
	)
	por_cpf = defaultdict(set)
	cpfs = {}

	for linha in linhas:
		if linha.employee not in cpfs:
			cpfs[linha.employee] = empregado_do_holerite(linha.employee).br_cpf

		por_cpf[cpfs[linha.employee]].add(linha.name)

	return por_cpf


def da_competencia(periodo: str) -> dict:
	"""Filtro dos holerites que começam no mês `AAAA-MM`."""
	return {"start_date": ("between", [f"{periodo}-01", frappe.utils.get_last_day(f"{periodo}-01")])}


def _exigir_todos(cpf: str, periodo: str, selecionados: set[str], existentes: set[str]) -> None:
	faltando = sorted(existentes - selecionados)

	if faltando:
		frappe.throw(
			_(
				"O eSocial aceita um evento por CPF e período. Selecione também {0}, do mesmo "
				"trabalhador em {1}."
			).format(", ".join(faltando), periodo)
		)


def itens_do_holerite(holerite) -> tuple[ItemRemuneracao, ...]:
	"""As linhas de `itensRemun`. Componente sem código de rubrica **recusa a montagem**."""
	itens: list[ItemRemuneracao] = []

	for linha in list(holerite.get("earnings") or []) + list(holerite.get("deductions") or []):
		if linha.get("statistical_component") or linha.get("do_not_include_in_total"):
			continue

		valor = valor_em_reais(linha.get("amount"))

		if not valor:
			continue

		componente = linha.get("salary_component")
		codigo, tabela = frappe.get_cached_value(
			"Salary Component", componente, ["br_cod_rubrica", "br_ide_tab_rubr"]
		) or (None, None)

		if not codigo:
			frappe.throw(
				_(
					"O componente salarial {0} não tem código de rubrica do eSocial. "
					"Preencha-o: sem ele a verba não pode ser declarada."
				).format(componente)
			)

		if valor < 0:
			frappe.throw(
				_(
					"O componente {0} está negativo no holerite {1}; o eSocial só aceita valor positivo."
				).format(componente, holerite.name)
			)

		itens.append(
			ItemRemuneracao(cod_rubr=codigo, vr_rubr=valor, ide_tab_rubr=tabela or TABELA_DE_RUBRICAS_PADRAO)
		)

	if not itens:
		frappe.throw(_("O holerite {0} não tem nenhuma verba declarável.").format(holerite.name))

	return tuple(itens)


def _demonstrativo(holerite, empregado, empregador: EmpregadorEsocial) -> DmDev:
	categoria = _exigir(
		empregado.br_cod_categoria,
		_("O empregado {0} não tem categoria do eSocial (codCateg).").format(empregado.name),
	).strip()
	lotacao = _exigir(
		empregado.br_cod_lotacao,
		_("O empregado {0} não tem código de lotação tributária.").format(empregado.name),
	)
	sem_cadastro = int(categoria) in CATEGORIAS_SEM_CADASTRO
	remuneracao = RemunPerApur(
		itens_remun=itens_do_holerite(holerite),
		matricula=None if sem_cadastro else matricula_do_empregado(empregado),
	)
	complemento = None

	if sem_cadastro:
		complemento = InfoComplCont(
			cod_cbo=_digitos(
				_exigir(empregado.br_cod_cbo, _("O trabalhador {0} não tem CBO.").format(empregado.name))
			)
		)

	return DmDev(
		# O nome do holerite leva o evento de volta ao documento que o originou, e é o que o
		# S-1210 cita para dizer o que foi pago.
		ide_dm_dev=holerite.name,
		cod_categ=int(categoria),
		info_per_apur=InfoPerApur(
			ide_estab_lot=(
				IdeEstabLot(
					tp_insc=TIPO_INSCRICAO_CNPJ,
					nr_insc=empregador.cnpj,
					cod_lotacao=lotacao,
					remun_per_apur=(remuneracao,),
				),
			)
		),
		info_compl_cont=complemento,
	)


def ide_evento_da_folha(empregador: EmpregadorEsocial, periodo: str, decisao) -> IdeEvento:
	return IdeEvento(
		ind_retif=decisao.ind_retif,
		nr_recibo=decisao.nr_recibo,
		ind_apuracao=1,
		per_apur=periodo,
		tp_amb=empregador.ambiente,
		proc_emi=PROCESSO_EMISSOR,
		ver_proc=VERSAO_PROCESSO,
	)


def ide_empregador(empregador: EmpregadorEsocial) -> IdeEmpregador:
	return IdeEmpregador(tp_insc=TIPO_INSCRICAO_CNPJ, nr_insc=empregador.nr_insc)


def eventos_de_remuneracao(holerites: list, empregador: EmpregadorEsocial) -> list[EventoPreparado]:
	"""Um S-1200 por CPF e competência."""
	grupos = defaultdict(list)

	for holerite in holerites:
		empregado = empregado_do_holerite(holerite.employee)
		grupos[(empregado.br_cpf, periodo_de_apuracao(holerite))].append((holerite, empregado))

	existentes = {
		periodo: holerites_por_cpf(empregador.company, da_competencia(periodo)) for _cpf, periodo in grupos
	}
	eventos = []

	for (cpf, periodo), pares in grupos.items():
		_exigir_todos(cpf, periodo, {h.name for h, _e in pares}, existentes[periodo][cpf])

		empregado = pares[0][1]
		demonstrativos = tuple(_demonstrativo(h, e, empregador) for h, e in pares)
		complemento = None

		if demonstrativos[0].cod_categ in CATEGORIAS_SEM_CADASTRO:
			complemento = InfoComplem(nm_trab=empregado.employee_name, dt_nascto=empregado.date_of_birth)

		trabalhador = IdeTrabalhador(cpf_trab=cpf, info_complem=complemento)

		def montar(
			id_evento, decisao, periodo=periodo, trabalhador=trabalhador, demonstrativos=demonstrativos
		):
			return montar_evento_s1200(
				id_evento,
				ide_evento_da_folha(empregador, periodo, decisao),
				ide_empregador(empregador),
				trabalhador,
				demonstrativos,
			)

		eventos.append(EventoPreparado("S-1200", cpf, montar, periodo))

	return eventos
