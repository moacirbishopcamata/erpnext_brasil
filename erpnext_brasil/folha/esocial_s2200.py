# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""eSocial S-2200 (evtAdmissao): Admissão de Trabalhador.

Segunda fatia não periódica do eSocial modelada neste projeto (depois de S-1010) —
pré-requisito lógico de qualquer S-1200: não existe folha de um trabalhador que
nunca foi admitido.

O que é montado
---------------
O evento inteiro de um celetista: dados pessoais, endereço no Brasil, vínculo, contrato por
prazo indeterminado ou determinado, e horário. Os domínios foram lidos em `tipos.xsd` e nas
tabelas da página oficial do leiaute S-1.3.

O que é só conferido por formato: país (Tabela 06), CBO e código IBGE do município.

`ideEvento` deste evento não é o do S-1200
------------------------------------------
`T_ideEvento_trab_admissao` não tem `perApur` nem `indApuracao`, porque o evento não é
periódico. E `procEmi` não aceita o valor `8` (`TS_procEmi_sem_8`).

O que fica de fora
------------------
- **`infoEstatutario`**: só o regime CLT é modelado.
- **Dependentes, deficiência, contato e nome social**: grupos opcionais.
- **Aprendiz, doméstico, temporário e intermitente**: recusados, ver `CATEGORIAS_MODELADAS`.
- **Transferência e mudança de CPF** (`tpAdmissao` 2 a 7): os grupos que elas exigem não são
  montados.

Fonte do XSD: mesma família já usada no resto do bloco eSocial
------------------------------------------------------------------------
`github.com/nfephp-org/sped-esocial`, `schemes/v_S_01_03_00/evtAdmissao.xsd` e
`tipos.xsd` — não a fonte primária oficial.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erpnext_brasil.folha.esocial_evento import montar_raiz, sem_vazios
from erpnext_brasil.folha.esocial_s1200 import IdeEmpregador

__all__ = [
	"INDICADOR_ADMISSAO_ACAO_FISCAL",
	"INDICADOR_ADMISSAO_DECISAO_JUDICIAL",
	"INDICADOR_ADMISSAO_NORMAL",
	"TIPO_ADMISSAO_ADMISSAO",
	"TIPO_ADMISSAO_MUDANCA_CPF",
	"TIPO_ADMISSAO_TRANSFERENCIA_CONSORCIO",
	"TIPO_ADMISSAO_TRANSFERENCIA_DOMESTICO",
	"TIPO_ADMISSAO_TRANSFERENCIA_EMPRESA_INAPTA",
	"TIPO_ADMISSAO_TRANSFERENCIA_GRUPO_ECONOMICO",
	"TIPO_ADMISSAO_TRANSFERENCIA_SUCESSAO_FUSAO",
	"Admissao",
	"Endereco",
	"EsocialS2200Invalido",
	"Horario",
	"IdeEvento",
	"InfoCeletista",
	"InfoContrato",
	"Trabalhador",
	"Vinculo",
	"montar_evento_s2200",
]

# tpAdmissao — enumeração citada literalmente do XSD (com xs:enumeration/xs:documentation).
TIPO_ADMISSAO_ADMISSAO = 1
TIPO_ADMISSAO_TRANSFERENCIA_GRUPO_ECONOMICO = 2
TIPO_ADMISSAO_TRANSFERENCIA_CONSORCIO = 3
TIPO_ADMISSAO_TRANSFERENCIA_SUCESSAO_FUSAO = 4
TIPO_ADMISSAO_TRANSFERENCIA_DOMESTICO = 5
TIPO_ADMISSAO_MUDANCA_CPF = 6
TIPO_ADMISSAO_TRANSFERENCIA_EMPRESA_INAPTA = 7

_TIPOS_ADMISSAO_VALIDOS = frozenset(range(1, 8))

# indAdmissao — mesma confiança de tpAdmissao (enumeração literal do XSD).
INDICADOR_ADMISSAO_NORMAL = 1
INDICADOR_ADMISSAO_ACAO_FISCAL = 2
INDICADOR_ADMISSAO_DECISAO_JUDICIAL = 3

_INDICADORES_ADMISSAO_VALIDOS = frozenset({1, 2, 3})

# tpRegPrev — confiança intermediária, ver docstring do módulo.
_TIPOS_REGIME_PREVIDENCIARIO_VALIDOS = frozenset({1, 2, 3, 4})


CATEGORIAS_MODELADAS = frozenset({101, 102, 105})
"""Empregados que cabem no que este módulo monta.

Tabela 01 do eSocial: 101 geral, 102 rural por pequeno prazo, 105 contrato a termo. Ficam de
fora, com recusa: aprendiz (103), doméstico (104), temporário (106) e intermitente (111). Cada um exige um grupo próprio (`aprend`, `trabTemporario`, `localTempDom`...), e
omiti-lo faria o evento ser recusado ou, pior, aceito com o vínculo errado.
"""

_TIPOS_JORNADA_VALIDOS = frozenset({2, 3, 4, 5, 6, 7, 9})

PAIS_BRASIL = "105"
"""Tabela 06 do eSocial. O próprio leiaute cita `105` como o Brasil (`paisResidExt`)."""


class EsocialS2200Invalido(ValueError):
	"""Dado que impede a montagem do evento — campo fora do padrão do XSD."""


def _validar_digito_unico(valor: int, campo: str) -> None:
	if not (0 <= valor <= 9):
		raise EsocialS2200Invalido(f"{campo} deve ser um dígito único (0-9), recebido {valor}")


@dataclass(frozen=True)
class IdeEvento:
	"""`ideEvento` do S-2200 (`T_ideEvento_trab_admissao`, lido em `tipos.xsd`) —
	sem `perApur`/`indApuracao` (evento não periódico). `proc_emi` aqui exclui o
	valor `8` (`TS_procEmi_sem_8`), diferente do `procEmi` livre do S-1200."""

	ind_retif: int
	proc_emi: int
	ver_proc: str
	tp_amb: int
	nr_recibo: str | None = None

	def __post_init__(self):
		if self.ind_retif not in (1, 2):
			raise EsocialS2200Invalido(
				f"indRetif deve ser 1 (original) ou 2 (retificação), recebido {self.ind_retif}"
			)

		if self.ind_retif == 2 and not self.nr_recibo:
			raise EsocialS2200Invalido("nrRecibo é obrigatório quando indRetif=2 (retificação)")

		if self.tp_amb not in (1, 2):
			raise EsocialS2200Invalido(
				f"tpAmb deve ser 1 (Produção) ou 2 (Produção Restrita), recebido {self.tp_amb}"
			)

		_validar_digito_unico(self.proc_emi, "procEmi")

		if self.proc_emi == 8:
			raise EsocialS2200Invalido("procEmi não aceita o valor 8 neste evento (TS_procEmi_sem_8)")

		if not (1 <= len(self.ver_proc) <= 20):
			raise EsocialS2200Invalido(
				f"verProc deve ter entre 1 e 20 caracteres, recebido {self.ver_proc!r}"
			)


@dataclass(frozen=True)
class Endereco:
	"""`endereco/brasil`: `cod_munic` é o código IBGE, com 7 algarismos."""

	logradouro: str
	numero: str
	cep: str
	cod_munic: str
	uf: str
	bairro: str | None = None
	complemento: str | None = None

	def __post_init__(self):
		if not self.logradouro.strip():
			raise EsocialS2200Invalido("dscLograd não pode ser vazio")

		if not self.numero.strip():
			raise EsocialS2200Invalido("nrLograd não pode ser vazio (use S/N)")

		if not re.fullmatch(r"\d{8}", self.cep):
			raise EsocialS2200Invalido(f"cep deve ter 8 dígitos, recebido {self.cep!r}")

		if not re.fullmatch(r"\d{7}", self.cod_munic):
			raise EsocialS2200Invalido(f"codMunic deve ter 7 dígitos, recebido {self.cod_munic!r}")

		if not re.fullmatch(r"[A-Z]{2}", self.uf):
			raise EsocialS2200Invalido(f"uf deve ter 2 letras, recebido {self.uf!r}")


@dataclass(frozen=True)
class Trabalhador:
	"""`trabalhador`: dados pessoais. Domínios lidos em `tipos.xsd` de `v_S_01_03_00`.

	`raca_cor` 6 (não informado) existe na tabela e é proibido neste evento."""

	cpf_trab: str
	nm_trab: str
	sexo: str
	raca_cor: int
	grau_instr: str
	dt_nascto: date
	endereco: Endereco
	pais_nascto: str = PAIS_BRASIL
	pais_nac: str = PAIS_BRASIL

	def __post_init__(self):
		if not self.cpf_trab.isdigit() or len(self.cpf_trab) != 11:
			raise EsocialS2200Invalido(
				f"cpfTrab deve ter exatamente 11 dígitos numéricos, recebido {self.cpf_trab!r}"
			)

		if not self.nm_trab.strip():
			raise EsocialS2200Invalido("nmTrab não pode ser vazio")

		if self.sexo not in ("M", "F"):
			raise EsocialS2200Invalido(f"sexo deve ser M ou F, recebido {self.sexo!r}")

		if self.raca_cor not in (1, 2, 3, 4, 5):
			raise EsocialS2200Invalido(f"racaCor deve estar entre 1 e 5, recebido {self.raca_cor}")

		if not re.fullmatch(r"0[1-9]|1[0-2]", self.grau_instr):
			raise EsocialS2200Invalido(f"grauInstr deve ir de 01 a 12, recebido {self.grau_instr!r}")

		for campo, valor in (("paisNascto", self.pais_nascto), ("paisNac", self.pais_nac)):
			if not re.fullmatch(r"\d{3}", valor):
				raise EsocialS2200Invalido(f"{campo} deve ter 3 dígitos, recebido {valor!r}")


@dataclass(frozen=True)
class Vinculo:
	"""`vinculo` — `tp_reg_prev` validado contra a faixa `1-4` (confiança
	intermediária, ver docstring do módulo); `tp_reg_trab` (regime CLT/estatutário)
	é tabela nacional não enumerada aqui. `cad_ini`: "S" (cadastramento inicial,
	vínculo já existente antes da obrigatoriedade) ou "N" (admissão de verdade)."""

	matricula: str
	tp_reg_trab: int
	tp_reg_prev: int
	cad_ini: str

	def __post_init__(self):
		if not (1 <= len(self.matricula) <= 30):
			raise EsocialS2200Invalido(
				f"matricula deve ter entre 1 e 30 caracteres, recebido {self.matricula!r}"
			)

		_validar_digito_unico(self.tp_reg_trab, "tpRegTrab")

		if self.tp_reg_prev not in _TIPOS_REGIME_PREVIDENCIARIO_VALIDOS:
			raise EsocialS2200Invalido(f"tpRegPrev deve ser 1, 2, 3 ou 4, recebido {self.tp_reg_prev}")

		if self.cad_ini not in ("S", "N"):
			raise EsocialS2200Invalido(f"cadIni deve ser 'S' ou 'N', recebido {self.cad_ini!r}")


@dataclass(frozen=True)
class InfoCeletista:
	"""`infoCeletista` (metade CLT do `choice` de `infoRegimeTrab` — a outra
	metade, `infoEstatutario`, não é modelada, ver docstring do módulo).

	`tp_admissao`/`ind_admissao` são os dois campos com enumeração literal
	confirmada nesta rodada — validados contra o domínio real, não só o formato.
	"""

	dt_adm: date
	tp_admissao: int
	ind_admissao: int
	cnpj_sind_categ_prof: str
	tp_reg_jor: int = 1
	nat_atividade: int = 1

	def __post_init__(self):
		if self.tp_admissao not in _TIPOS_ADMISSAO_VALIDOS:
			raise EsocialS2200Invalido(f"tpAdmissao deve estar entre 1 e 7, recebido {self.tp_admissao}")

		if self.ind_admissao not in _INDICADORES_ADMISSAO_VALIDOS:
			raise EsocialS2200Invalido(f"indAdmissao deve ser 1, 2 ou 3, recebido {self.ind_admissao}")

		if not self.cnpj_sind_categ_prof.isdigit() or len(self.cnpj_sind_categ_prof) != 14:
			raise EsocialS2200Invalido(
				f"cnpjSindCategProf deve ter exatamente 14 dígitos numéricos, "
				f"recebido {self.cnpj_sind_categ_prof!r}"
			)

		if self.tp_reg_jor not in (1, 2, 3, 4):
			raise EsocialS2200Invalido(f"tpRegJor deve estar entre 1 e 4, recebido {self.tp_reg_jor}")

		if self.nat_atividade not in (1, 2):
			raise EsocialS2200Invalido(f"natAtividade deve ser 1 ou 2, recebido {self.nat_atividade}")


@dataclass(frozen=True)
class Horario:
	"""`horContratual`: obrigatório para quem se submete a horário (`tpRegJor` 1)."""

	horas_semanais: Decimal
	tp_jornada: int
	descricao: str
	noturno: bool = False
	tempo_parcial: int = 0

	def __post_init__(self):
		if self.horas_semanais <= 0:
			raise EsocialS2200Invalido("qtdHrsSem deve ser maior que zero")

		if self.tp_jornada not in _TIPOS_JORNADA_VALIDOS:
			raise EsocialS2200Invalido(f"tpJornada fora da tabela, recebido {self.tp_jornada}")

		if self.tempo_parcial not in (0, 1, 2, 3):
			raise EsocialS2200Invalido(f"tmpParc deve estar entre 0 e 3, recebido {self.tempo_parcial}")

		if not (1 <= len(self.descricao.strip()) <= 999):
			raise EsocialS2200Invalido("dscJorn deve descrever os dias e horários, em até 999 caracteres")


@dataclass(frozen=True)
class InfoContrato:
	"""`infoContrato`: cargo, categoria, salário, duração e local de trabalho.

	`und_sal_fixo`: 1 hora, 2 dia, 3 semana, 4 quinzena, 5 mês. Tarefa (6) e salário só
	variável (7) exigem `dscSalVar` e não são modelados."""

	cod_categ: int
	nm_cargo: str
	cbo_cargo: str
	vr_sal_fx: Decimal
	cnpj_local: str
	und_sal_fixo: int = 5
	dt_term: date | None = None
	clausula_assecuratoria: bool = False
	horario: Horario | None = None

	def __post_init__(self):
		if self.cod_categ not in CATEGORIAS_MODELADAS:
			raise EsocialS2200Invalido(
				f"a categoria {self.cod_categ} não é montada por este módulo; "
				f"são aceitas {sorted(CATEGORIAS_MODELADAS)}"
			)

		if not (1 <= len(self.nm_cargo) <= 100):
			raise EsocialS2200Invalido(
				f"nmCargo deve ter entre 1 e 100 caracteres, recebido {self.nm_cargo!r}"
			)

		if not re.fullmatch(r"\d{6}", self.cbo_cargo):
			raise EsocialS2200Invalido(f"CBOCargo deve ter 6 dígitos, recebido {self.cbo_cargo!r}")

		if self.vr_sal_fx <= 0:
			raise EsocialS2200Invalido(f"vrSalFx deve ser maior que zero, recebido {self.vr_sal_fx}")

		if self.und_sal_fixo not in (1, 2, 3, 4, 5):
			raise EsocialS2200Invalido(f"undSalFixo deve estar entre 1 e 5, recebido {self.und_sal_fixo}")

		if not re.fullmatch(r"[A-Z0-9]{12}\d{2}", self.cnpj_local):
			raise EsocialS2200Invalido(f"CNPJ do local de trabalho inválido: {self.cnpj_local!r}")


@dataclass(frozen=True)
class Admissao:
	"""O vínculo inteiro: identificação, regime celetista e contrato."""

	vinculo: Vinculo
	celetista: InfoCeletista
	contrato: InfoContrato

	def __post_init__(self):
		if self.celetista.tp_reg_jor == 1 and self.contrato.horario is None:
			raise EsocialS2200Invalido("quem se submete a horário (tpRegJor 1) precisa de horContratual")

		if self.contrato.cod_categ == 102 and self.celetista.nat_atividade != 2:
			raise EsocialS2200Invalido("a categoria 102 exige natAtividade 2 (trabalho rural)")

		if self.contrato.dt_term is not None and self.contrato.dt_term < self.celetista.dt_adm:
			raise EsocialS2200Invalido("o contrato não pode terminar antes da admissão")


def _trabalhador(t: Trabalhador) -> dict:
	return {
		"cpfTrab": t.cpf_trab,
		"nmTrab": t.nm_trab,
		"sexo": t.sexo,
		"racaCor": t.raca_cor,
		"grauInstr": t.grau_instr,
		"nascimento": {
			"dtNascto": t.dt_nascto.isoformat(),
			"paisNascto": t.pais_nascto,
			"paisNac": t.pais_nac,
		},
		"endereco": {
			"brasil": sem_vazios(
				{
					"dscLograd": t.endereco.logradouro,
					"nrLograd": t.endereco.numero,
					"complemento": t.endereco.complemento,
					"bairro": t.endereco.bairro,
					"cep": t.endereco.cep,
					"codMunic": t.endereco.cod_munic,
					"uf": t.endereco.uf,
				}
			)
		},
	}


def _duracao(contrato: InfoContrato) -> dict:
	if contrato.dt_term is None:
		return {"tpContr": 1}

	return {
		"tpContr": 2,
		"dtTerm": contrato.dt_term.isoformat(),
		"clauAssec": "S" if contrato.clausula_assecuratoria else "N",
	}


def _horario(horario: Horario | None) -> dict | None:
	if horario is None:
		return None

	return {
		"qtdHrsSem": horario.horas_semanais.quantize(Decimal("0.01")),
		"tpJornada": horario.tp_jornada,
		"tmpParc": horario.tempo_parcial,
		"horNoturno": "S" if horario.noturno else "N",
		"dscJorn": horario.descricao,
	}


def montar_evento_s2200(
	id_evento: str,
	ide_evento: IdeEvento,
	ide_empregador: IdeEmpregador,
	trabalhador: Trabalhador,
	admissao: Admissao,
) -> dict:
	"""Monta `evtAdmissao` de um celetista das categorias em `CATEGORIAS_MODELADAS`."""
	vinculo, celetista, contrato = admissao.vinculo, admissao.celetista, admissao.contrato

	return montar_raiz(
		"evtAdmissao",
		id_evento,
		{
			"ideEvento": sem_vazios(
				{
					"indRetif": ide_evento.ind_retif,
					"nrRecibo": ide_evento.nr_recibo,
					"tpAmb": ide_evento.tp_amb,
					"procEmi": ide_evento.proc_emi,
					"verProc": ide_evento.ver_proc,
				}
			),
			"ideEmpregador": {"tpInsc": ide_empregador.tp_insc, "nrInsc": ide_empregador.nr_insc},
			"trabalhador": _trabalhador(trabalhador),
			"vinculo": {
				"matricula": vinculo.matricula,
				"tpRegTrab": vinculo.tp_reg_trab,
				"tpRegPrev": vinculo.tp_reg_prev,
				"cadIni": vinculo.cad_ini,
				"infoRegimeTrab": {
					"infoCeletista": {
						"dtAdm": celetista.dt_adm.isoformat(),
						"tpAdmissao": celetista.tp_admissao,
						"indAdmissao": celetista.ind_admissao,
						"tpRegJor": celetista.tp_reg_jor,
						"natAtividade": celetista.nat_atividade,
						"cnpjSindCategProf": celetista.cnpj_sind_categ_prof,
					}
				},
				"infoContrato": sem_vazios(
					{
						"nmCargo": contrato.nm_cargo,
						"CBOCargo": contrato.cbo_cargo,
						"codCateg": contrato.cod_categ,
						"remuneracao": {
							"vrSalFx": contrato.vr_sal_fx,
							"undSalFixo": contrato.und_sal_fixo,
						},
						"duracao": _duracao(contrato),
						"localTrabalho": {"localTrabGeral": {"tpInsc": 1, "nrInsc": contrato.cnpj_local}},
						"horContratual": _horario(contrato.horario),
					}
				),
			},
		},
	)
