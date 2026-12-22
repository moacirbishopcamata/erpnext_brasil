# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Campos que o eSocial exige e o ERPNext/hrms não têm.

Separado de `custom_fields.py` porque depende de outro app: `Salary Component` vem do
`hrms`, que é **opcional** neste projeto (o bloco fiscal roda sem RH nenhum). Misturá-los
faria a instalação fiscal depender de um app que ela não usa.

O que **não** se declarou, e por quê
-------------------------------------------
A regra é a mesma que evitou um `br_conta` no `Bank Account` e um `br_taxa_depreciacao` no
`Asset`: **não criar segunda verdade sobre o mesmo dado**.

| Dado do eSocial | De onde vem | Por que não virou campo |
|---|---|---|
| `dtNascto` | `Employee.date_of_birth` | já existe, e é o que o resto do RH usa |
| `matricula` | `Employee.employee_number` | idem — o eSocial aceita a matrícula do empregador |
| `nmTrab` | `Employee.employee_name` | idem |

Um campo novo ao lado de qualquer um desses produziria duas datas de nascimento, e a
divergência apareceria no dia em que alguém corrigisse uma e não a outra.

⚠️ O que **precisou** de campo novo
------------------------------------------
Tudo o que é vocabulário do eSocial e não existe em lugar nenhum do ERPNext: CPF, NIS,
categoria do trabalhador, CBO, lotação e — do lado da folha — o código da rubrica.

**A rubrica é a peça central.** O S-1200 declara cada verba por `codRubr`, e esse código
vem da **tabela de rubricas do próprio empregador** (evento S-1010) — não há tabela
nacional a consultar. Sem ele, um `Salary Component` não tem como virar linha de
`itensRemun`, e a folha inteira fica sem como ser declarada.
"""

__all__ = ["get_custom_fields"]

_RACAS = "\n1 - Branca\n2 - Preta\n3 - Parda\n4 - Amarela\n5 - Indígena"
"""`racaCor`. O 6 (não informado) existe na tabela e é proibido na admissão."""

_GRAUS_DE_INSTRUCAO = "\n".join(
	[
		"",
		"01 - Analfabeto",
		"02 - Até o 5º ano incompleto do fundamental",
		"03 - 5º ano completo do fundamental",
		"04 - Do 6º ao 9º ano incompleto do fundamental",
		"05 - Fundamental completo",
		"06 - Médio incompleto",
		"07 - Médio completo",
		"08 - Superior incompleto",
		"09 - Superior completo",
		"10 - Pós-graduação completa",
		"11 - Mestrado completo",
		"12 - Doutorado completo",
	]
)

_REGIMES_DE_JORNADA = "\n".join(
	[
		"",
		"1 - Submetido a horário de trabalho",
		"2 - Atividade externa (CLT, art. 62, I)",
		"3 - Cargo de gestão (CLT, art. 62, II)",
		"4 - Teletrabalho (CLT, art. 62, III)",
	]
)

_TIPOS_DE_JORNADA = "\n".join(
	[
		"",
		"2 - 12 x 36",
		"3 - Horário fixo e folga variável",
		"4 - Horário fixo e folga fixa no domingo",
		"5 - Horário fixo e folga fixa em outro dia",
		"6 - Horário fixo, folga em outro dia e domingo periódico",
		"7 - Turno ininterrupto de revezamento",
		"9 - Demais tipos",
	]
)

_TEMPO_PARCIAL = "\n".join(
	["0 - Não é tempo parcial", "2 - Limitado a 30 horas semanais", "3 - Limitado a 26 horas semanais"]
)
"""`tmpParc`. O 1 (25 horas) só vale para empregado doméstico."""

CATEGORIAS_COMUNS = "\n".join(
	[
		"",
		"101 - Empregado - Geral",
		"102 - Empregado - Trabalhador rural por pequeno prazo",
		"103 - Empregado - Aprendiz",
		"104 - Empregado - Doméstico",
		"105 - Empregado - Contrato a termo firmado nos termos da Lei 9.601/98",
		"111 - Empregado - Contrato de trabalho intermitente",
		"701 - Contribuinte individual - Autônomo em geral",
		"721 - Contribuinte individual - Diretor não empregado com FGTS",
	]
)
"""Recorte da **Tabela 01** do eSocial, não a tabela inteira.

⚠️ Declarado como recorte de propósito: a tabela oficial tem dezenas de categorias, e uma
lista fechada aqui recusaria contratações legítimas. O campo é `Data` com sugestões, não um
`Select` — quem tem categoria fora desta lista digita o código, e o eSocial valida.

As acima cobrem a folha comum de uma empresa; os rótulos são abreviados para caber na
tela, e o que vale é o código de 3 dígitos antes do hífen.
"""


_COM_HORARIO = "eval:(doc.br_regime_de_jornada || '').startsWith('1')"
"""Só quem se submete a horário tem jornada contratual a declarar."""


def get_custom_fields() -> dict[str, list[dict]]:
	"""Mapa {DocType: campos} do bloco de folha.

	`Salary Component` só existe com o `hrms` instalado — quem chama filtra os DocTypes
	ausentes antes de criar (ver `setup/install.py`).
	"""
	return {
		"Employee": [
			{
				"fieldname": "br_secao_esocial_br",
				"label": "eSocial (Brasil)",
				"fieldtype": "Section Break",
				"insert_after": "date_of_birth",
				"collapsible": 1,
			},
			{
				"fieldname": "br_cpf",
				"label": "CPF",
				"fieldtype": "Data",
				"length": 14,
				"insert_after": "br_secao_esocial_br",
				"description": (
					"Identifica o trabalhador em todo evento do eSocial (`cpfTrab`). "
					"Sem ele o S-1200 não pode ser montado."
				),
			},
			{
				"fieldname": "br_nis",
				"label": "NIS (PIS/PASEP/NIT)",
				"fieldtype": "Data",
				"length": 11,
				"insert_after": "br_cpf",
				"description": (
					"O leiaute S-1.3 do eSocial não o recebe mais: quem identifica é o CPF. "
					"Fica no cadastro para outros usos."
				),
			},
			{
				"fieldname": "br_cod_categoria",
				"label": "Categoria do Trabalhador",
				"fieldtype": "Data",
				"length": 3,
				"insert_after": "br_nis",
				"description": (
					"Código de 3 dígitos da Tabela 01 do eSocial (`codCateg`). "
					f"Comuns: {CATEGORIAS_COMUNS.strip().splitlines()[0]}."
				),
			},
			{
				"fieldname": "br_coluna_esocial_br",
				"fieldtype": "Column Break",
				"insert_after": "br_cod_categoria",
			},
			{
				"fieldname": "br_cod_cbo",
				"label": "CBO",
				"fieldtype": "Data",
				"length": 6,
				"insert_after": "br_coluna_esocial_br",
				"description": (
					"Classificação Brasileira de Ocupações, 6 dígitos (Code List, lista CBO). Fica no `Employee` e "
					"não na `Designation` porque dois empregados com o mesmo cargo podem ter "
					"CBO diferente."
				),
			},
			{
				"fieldname": "br_dependentes_irrf",
				"label": "Dependentes para o IRRF",
				"fieldtype": "Int",
				"non_negative": 1,
				"insert_after": "br_cod_cbo",
				"description": "Só os declarados à empresa para dedução do Imposto de Renda.",
			},
			{
				"fieldname": "br_cod_lotacao",
				"label": "Código da Lotação Tributária",
				"fieldtype": "Data",
				"length": 30,
				"insert_after": "br_dependentes_irrf",
				"description": (
					"`codLotacao` do S-1200, definido pelo empregador no evento S-1020. "
					"Não há tabela nacional: é cadastro de quem declara."
				),
			},
			{
				"fieldname": "br_secao_jornada_br",
				"label": "Jornada contratual (Brasil)",
				"fieldtype": "Section Break",
				"insert_after": "br_cod_lotacao",
				"collapsible": 1,
			},
			{
				"fieldname": "br_horas_semanais",
				"label": "Horas semanais",
				"fieldtype": "Float",
				"insert_after": "br_secao_jornada_br",
				"description": "Zero significa não informado.",
			},
			{
				"fieldname": "br_dias_de_descanso",
				"label": "Dias de repouso por semana",
				"fieldtype": "Int",
				"insert_after": "br_horas_semanais",
				"description": "Zero significa não informado.",
			},
			{
				"fieldname": "br_fora_da_regra_de_jornada",
				"label": "Fora das regras de duração do trabalho",
				"fieldtype": "Check",
				"insert_after": "br_dias_de_descanso",
				"description": (
					"EC 141/2026, art. 8º: diploma superior e remuneração de ao menos 2,5 vezes o "
					"teto do RGPS, ou outro regime que a lei excepcione."
				),
			},
			{
				"fieldname": "br_coluna_jornada_br",
				"fieldtype": "Column Break",
				"insert_after": "br_fora_da_regra_de_jornada",
			},
			{
				"fieldname": "br_regime_de_jornada",
				"label": "Regime de Jornada",
				"fieldtype": "Select",
				"options": _REGIMES_DE_JORNADA,
				"insert_after": "br_coluna_jornada_br",
				"description": "tpRegJor do S-2200.",
			},
			{
				"fieldname": "br_tipo_jornada",
				"label": "Tipo de Jornada",
				"fieldtype": "Select",
				"options": _TIPOS_DE_JORNADA,
				"insert_after": "br_regime_de_jornada",
				"depends_on": _COM_HORARIO,
				"description": "tpJornada do S-2200.",
			},
			{
				"fieldname": "br_tempo_parcial",
				"label": "Tempo Parcial",
				"fieldtype": "Select",
				"options": _TEMPO_PARCIAL,
				"default": "0 - Não é tempo parcial",
				"insert_after": "br_tipo_jornada",
				"depends_on": _COM_HORARIO,
			},
			{
				"fieldname": "br_horario_noturno",
				"label": "Tem horário noturno",
				"fieldtype": "Check",
				"insert_after": "br_tempo_parcial",
				"depends_on": _COM_HORARIO,
			},
			{
				"fieldname": "br_descricao_jornada",
				"label": "Descrição da Jornada",
				"fieldtype": "Small Text",
				"insert_after": "br_horario_noturno",
				"depends_on": _COM_HORARIO,
				"description": "Dias e horários. Exemplo: segunda a sexta, das 8h às 12h e das 13h às 17h.",
			},
			{
				"fieldname": "br_secao_admissao_br",
				"label": "Admissão no eSocial (S-2200)",
				"fieldtype": "Section Break",
				"insert_after": "br_descricao_jornada",
				"collapsible": 1,
			},
			{
				"fieldname": "br_raca_cor",
				"label": "Raça/Cor",
				"fieldtype": "Select",
				"options": _RACAS,
				"insert_after": "br_secao_admissao_br",
				"description": "Por autodeclaração (Lei 12.288/2010, art. 39, § 8º).",
			},
			{
				"fieldname": "br_grau_instrucao",
				"label": "Grau de Instrução",
				"fieldtype": "Select",
				"options": _GRAUS_DE_INSTRUCAO,
				"insert_after": "br_raca_cor",
			},
			{
				"fieldname": "br_pais_nascimento",
				"label": "País de Nascimento (código)",
				"fieldtype": "Data",
				"length": 3,
				"default": "105",
				"insert_after": "br_grau_instrucao",
				"description": "Tabela 06 do eSocial. 105 é o Brasil.",
			},
			{
				"fieldname": "br_pais_nacionalidade",
				"label": "País de Nacionalidade (código)",
				"fieldtype": "Data",
				"length": 3,
				"default": "105",
				"insert_after": "br_pais_nascimento",
			},
			{
				"fieldname": "br_coluna_admissao_br",
				"fieldtype": "Column Break",
				"insert_after": "br_pais_nacionalidade",
			},
			{
				"fieldname": "br_cnpj_sindicato",
				"label": "CNPJ do Sindicato da Categoria",
				"fieldtype": "Data",
				"length": 18,
				"insert_after": "br_coluna_admissao_br",
			},
			{
				"fieldname": "br_trabalho_rural",
				"label": "Trabalho rural",
				"fieldtype": "Check",
				"insert_after": "br_cnpj_sindicato",
			},
			{
				"fieldname": "br_clausula_assecuratoria",
				"label": "Contrato a prazo com cláusula de rescisão antecipada",
				"fieldtype": "Check",
				"insert_after": "br_trabalho_rural",
				"depends_on": "eval:doc.contract_end_date",
				"description": "clauAssec: direito recíproco de rescisão antecipada (CLT, art. 481).",
			},
			{
				"fieldname": "br_cadastramento_inicial",
				"label": "Cadastramento inicial",
				"fieldtype": "Check",
				"insert_after": "br_clausula_assecuratoria",
				"description": (
					"Marque se a admissão é anterior à obrigatoriedade dos eventos não periódicos "
					"para esta empresa."
				),
			},
		],
		"Salary Component": [
			{
				"fieldname": "br_secao_esocial_br",
				"label": "eSocial (Brasil)",
				"fieldtype": "Section Break",
				"insert_after": "type",
				"collapsible": 1,
			},
			{
				"fieldname": "br_cod_rubrica",
				"label": "Código da Rubrica (eSocial)",
				"fieldtype": "Data",
				"length": 30,
				"insert_after": "br_secao_esocial_br",
				"description": (
					"`codRubr` do S-1200, da tabela de rubricas do empregador (evento S-1010). "
					"Não há tabela nacional. Componente sem código não entra no evento — e "
					"isso é recusado alto, não ignorado."
				),
			},
			{
				"fieldname": "br_ide_tab_rubr",
				"label": "Identificador da Tabela de Rubricas",
				"fieldtype": "Data",
				"length": 8,
				"insert_after": "br_cod_rubrica",
				"description": (
					"`ideTabRubr`: a tabela de rubricas a que o código acima pertence. "
					"Em branco, vai ERPNEXT, no S-1010 e no S-1200."
				),
			},
			{
				"fieldname": "br_nat_rubrica",
				"label": "Natureza da Rubrica",
				"fieldtype": "Data",
				"length": 4,
				"insert_after": "br_ide_tab_rubr",
				"description": "natRubr, 4 dígitos da Tabela 03 do eSocial. 1000 é salário.",
			},
			{
				"fieldname": "br_coluna_esocial_br",
				"fieldtype": "Column Break",
				"insert_after": "br_nat_rubrica",
			},
			{
				"fieldname": "br_inc_cp",
				"label": "Incidência: Previdência",
				"fieldtype": "Data",
				"length": 2,
				"insert_after": "br_coluna_esocial_br",
				"description": "codIncCP, 2 dígitos. 00 não incide, 11 salário, 12 13º salário, 31 desconto do segurado.",
			},
			{
				"fieldname": "br_inc_irrf",
				"label": "Incidência: IRRF",
				"fieldtype": "Data",
				"length": 4,
				"insert_after": "br_inc_cp",
				"description": "codIncIRRF, Tabela 21 do eSocial. 11 é remuneração mensal.",
			},
			{
				"fieldname": "br_inc_fgts",
				"label": "Incidência: FGTS",
				"fieldtype": "Data",
				"length": 2,
				"insert_after": "br_inc_irrf",
				"description": "codIncFGTS, 2 dígitos. 00 não incide, 11 mensal, 12 13º salário.",
			},
		],
		"Salary Slip": [
			{
				"fieldname": "br_data_pagamento",
				"label": "Data do Pagamento (Brasil)",
				"fieldtype": "Date",
				"insert_after": "posting_date",
				"allow_on_submit": 1,
				"no_copy": 1,
				"description": "Dia em que o salário foi pago. O IRRF e o S-1210 do eSocial são deste mês.",
			},
		],
		"Company": [
			{
				"fieldname": "br_esocial_inicio_validade",
				"label": "Início de Validade no eSocial",
				"fieldtype": "Data",
				"length": 7,
				"insert_after": "br_esocial_ambiente",
				"description": (
					"AAAA-MM. Mês desde o qual a empresa declara por este sistema. Não mude depois de "
					"enviar as tabelas: é parte da chave delas."
				),
			},
			{
				"fieldname": "br_esocial_fpas",
				"label": "FPAS",
				"fieldtype": "Data",
				"length": 3,
				"insert_after": "br_esocial_inicio_validade",
				"description": "Tabela 04 do eSocial, 3 dígitos. Vai na lotação tributária (S-1020).",
			},
			{
				"fieldname": "br_esocial_terceiros",
				"label": "Código de Terceiros",
				"fieldtype": "Data",
				"length": 4,
				"insert_after": "br_esocial_fpas",
				"description": "Tabela 04, 4 dígitos. Classificação tributária 01 a 04: 0000.",
			},
			{
				"fieldname": "br_esocial_desoneracao",
				"label": "Desoneração da folha (CPRB)",
				"fieldtype": "Check",
				"insert_after": "br_esocial_terceiros",
				"description": "indDesFolha do S-1000.",
			},
		],
	}
