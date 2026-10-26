# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ECF: `0010` (parâmetros de tributação), `0020` (parâmetros complementares) e `0021` (programas).

Fonte e confiança
-----------------
Manual de Orientação do Leiaute 12 da ECF (maio/2026), lido do portal oficial: `0010` p. 70-79,
`0020` p. 80-94, `0021` p. 95-99 (`docs/ecf-bloco-0.md`). Cada regra cita a sua `REGRA_*`.

Por que sem valor padrão
------------------------
Cada indicador é uma declaração fiscal da empresa ("opera com o exterior?", "é habilitada num
programa de incentivo?"). "Não" errado é tão incorreto quanto "sim" errado, e o projeto não tem cadastro
que responda isso. Por isso nenhum campo tem padrão: o que falta é recusado com `ausente=True`, e a camada
de cima mostra "falta responder X" em vez de inventar.

O que é decidido aqui e o que fica para o PVA
---------------------------------------------
Decidem-se as regras que dependem só de `0010`/`0020`/`0021` e do período de `0000`. As que dependem de
registros que o app não gera (por exemplo, `IND_QTE_SCP` × número de `0035`) são evitadas recusando o caso na
porta de aplicabilidade. A validação final é sempre a do PVA.

Interpretações declaradas
-------------------------
- `E` (Real por estimativa) conta como Real para a regra "o regime existe no ano" (`REGRA_FORMA_TRIB_EXISTENTE`).
- `FORMA_APUR` é exigida para `FORMA_TRIB` 1 a 7 (a tabela do manual a marca "não" mas toda regra de período
  depende dela).
- `TIP_ENT` = `16` (saúde) é aceito: a seção 1.4 e a regra do CEBAS o citam, embora a lista do campo no `0010`
  termine em `15`/`99` (inconsistência interna do manual, `docs/ecf-bloco-0.md`).
- TEF/SAF (`FORMA_TRIB` = `10`, Bloco S) não é suportado e é recusado.
"""

from dataclasses import dataclass, field
from datetime import date

from erpnext_brasil.contabil.ecf_campos import EcfInvalida, alfanumerico, opcao, sim_nao

__all__ = [
	"FORMAS_DE_TRIBUTACAO",
	"INDICADORES_0020",
	"INDICADORES_0021",
	"Parametros0010",
	"Parametros0020",
	"Programas0021",
	"montar_0010",
	"montar_0020",
	"montar_0021",
	"montar_parametros",
]

FORMAS_DE_TRIBUTACAO = {
	"1": "Lucro Real",
	"2": "Lucro Real/Arbitrado",
	"3": "Lucro Presumido/Real",
	"4": "Lucro Presumido/Real/Arbitrado",
	"5": "Lucro Presumido",
	"6": "Lucro Arbitrado",
	"7": "Lucro Presumido/Arbitrado",
	"8": "Imune do IRPJ",
	"9": "Isenta do IRPJ",
	"10": "TEF - Tributação Específica do Futebol",
}
FORMAS_DE_APURACAO = {"T": "trimestral", "A": "anual"}
QUALIFICACOES_PJ = {
	"01": "PJ em geral",
	"02": "PJ componente do sistema financeiro",
	"03": "seguradora, capitalização ou previdência complementar aberta",
	"04": "SAF - Sociedade Anônima de Futebol",
}
TIPOS_DE_ESCRITURACAO = {
	"C": "obrigada à ECD ou entrega facultativa (haverá recuperação dos dados)",
	"L": "não obrigada à ECD / Livro Caixa",
}
TIPOS_DE_ENTIDADE = {
	"01": "Assistência Social",
	"02": "Educacional",
	"03": "Sindicato de Trabalhadores",
	"04": "Associação Civil",
	"05": "Cultural",
	"06": "Entidade Fechada de Previdência Complementar",
	"07": "Filantrópica",
	"08": "Sindicato",
	"09": "Recreativa",
	"10": "Científica",
	"11": "Associação de Poupança e Empréstimo",
	"12": "Entidade Aberta de Previdência Complementar (sem fins lucrativos)",
	"13": "Fifa e entidades relacionadas",
	"14": "CIO e entidades relacionadas",
	"15": "Partidos políticos",
	"16": "Saúde",
	"99": "Outras",
}
APURACOES_IMUNE = {"A": "anual", "T": "trimestral", "D": "desobrigada"}
CRITERIOS_DE_RECEITA = {"1": "regime de caixa", "2": "regime de competência"}
ALIQUOTAS_CSLL = {
	"1": "alíquota de 9%",
	"3": "alíquota de 20%",
	"4": "alíquota de 15%",
	"7": "alíquota de 9% a 12%",
	"8": "alíquota de 15% a 17,5%",
}

TIPOS_QUE_INFORMAM_CEBAS = {"01", "02", "16"}
"""Assistência social, educacional e saúde: habilitam `POSSUI_CEBAS` (p. 93 e seção 1.4)."""

INDICADORES_0020 = (
	"IND_ADM_FUN_CLU", "IND_PART_CONS", "IND_OP_EXT", "IND_OP_VINC", "IND_PJ_ENQUAD", "IND_PART_EXT",
	"IND_ATIV_RURAL", "IND_LUC_EXP", "IND_RED_ISEN", "IND_FIN", "IND_PART_COLIG", "IND_REC_EXT",
	"IND_ATIV_EXT", "IND_PGTO_EXT", "IND_E-COM_TI", "IND_ROY_REC", "IND_ROY_PAG", "IND_REND_SERV",
	"IND_PGTO_REM", "IND_INOV_TEC", "IND_CAP_INF", "IND_PJ_HAB", "IND_POLO_AM", "IND_ZON_EXP",
	"IND_AREA_COM", "IND_PAIS_A_PAIS", "IND_DEREX",
)  # fmt: skip
"""Os 27 indicadores `S`/`N` de `0020`, na ordem do leiaute (campos 4 a 30)."""

INDICADORES_0021 = (
	"IND_REPES", "IND_RECAP", "IND_PADIS", "IND_REIDI", "IND_RECINE", "IND_RETID", "IND_OLEO_BUNKER",
	"IND_REPORTO", "IND_RET_II", "IND_RET_PMCMV", "IND_RET_EEI", "IND_EBAS",
	"IND_REPETRO_INDUSTRIALIZACAO", "IND_REPETRO_NACIONAL", "IND_REPETRO_PERMANENTE",
	"IND_REPETRO_TEMPORARIO", "IND_REDATA",
)  # fmt: skip
"""Os 17 indicadores `S`/`N` de `0021`, na ordem da tabela do manual (p. 96-98)."""

_FIFA_SO_ADMITE_NAO = (
	"IND_PART_CONS", "IND_PART_COLIG", "IND_REC_EXT", "IND_ATIV_EXT", "IND_PGTO_EXT", "IND_E-COM_TI",
	"IND_ROY_REC", "IND_ROY_PAG", "IND_REND_SERV", "IND_PGTO_REM",
)  # fmt: skip
"""`REGRA_PREENCHIMENTO_ATIV_13`: para `TIP_ENT` = 13 (Fifa e relacionadas) estes indicadores são `N` (p. 92)."""

_PRESUMIDOS = {"3", "4", "5", "7"}
_REAIS = {"1", "2", "3", "4"}
_IMUNES = {"8", "9"}
_PERMITIDOS_NO_PERIODO = {
	"1": {"0", "R"},
	"2": {"0", "R", "A"},
	"5": {"0", "P"},
	"6": {"0", "A"},
	"7": {"0", "A", "P"},
}
_EXIGIDOS_NO_ANO = {"2": {"R", "A"}, "3": {"P", "R"}, "4": {"P", "R", "A"}, "7": {"P", "A"}}


@dataclass(frozen=True)
class Parametros0010:
	"""Respostas de `0010`. Sem padrão: o que a empresa não respondeu fica vazio e é recusado."""

	optante_refis: str
	forma_tributacao: str
	forma_apuracao: str = ""
	qualificacao_pj: str = ""
	forma_tributacao_periodo: str = ""
	meses_balanco_reducao: str = ""
	tipo_escrituracao: str = ""
	tipo_entidade: str = ""
	forma_apuracao_imune: str = ""
	apuracao_csll_imune: str = ""
	criterio_receita: str = ""
	hash_ecf_anterior: str = ""


@dataclass(frozen=True)
class Parametros0020:
	"""Respostas de `0020`: a alíquota da CSLL, os 27 indicadores e, para entidades, o CEBAS."""

	aliquota_csll: str
	indicadores: dict[str, str] = field(default_factory=dict)
	possui_cebas: str = ""
	cebas: str = ""


@dataclass(frozen=True)
class Programas0021:
	"""Respostas de `0021`: os 17 indicadores de programas de incentivo."""

	indicadores: dict[str, str] = field(default_factory=dict)


def _vazio(valor) -> bool:
	return not str(valor or "").strip()


def _nao_preencher(valor, campo: str, motivo: str) -> None:
	if not _vazio(valor):
		raise EcfInvalida(f"{campo} não se preenche {motivo}", campo)


def _trimestres_do_periodo(inicio: date, fim: date) -> list[bool]:
	"""Quais dos quatro trimestres o período compreende (qualquer dia dentro do trimestre conta)."""
	compreendidos = []

	for trimestre in range(4):
		primeiro = date(inicio.year, trimestre * 3 + 1, 1)
		ultimo_mes = trimestre * 3 + 3
		ultimo = date(inicio.year, ultimo_mes, 31 if ultimo_mes in (3, 12) else 30)
		compreendidos.append(inicio <= ultimo and fim >= primeiro)

	return compreendidos


def _forma_tributacao_no_periodo(
	p: Parametros0010, tributacao: str, inicio: date | None, fim: date | None
) -> str:
	"""`FORMA_TRIB_PER` (4 trimestres): domínio por forma de tributação e `REGRA_TRIBUT_PER_*`."""
	per = str(p.forma_tributacao_periodo or "").strip().upper()

	if len(per) != 4 or any(c not in "0RPAES" for c in per):
		raise EcfInvalida(
			f"a forma de tributação por trimestre deve ter 4 caracteres de 0, R, P, A, E ou S, recebida {per!r}",
			"forma_tributacao_periodo",
			ausente=not per,
		)

	if "R" in per and "E" in per:
		raise EcfInvalida(
			"R e E não podem aparecer juntos na forma de tributação por trimestre", "forma_tributacao_periodo"
		)

	if "P" in per:
		ultimo_p = max(i for i, c in enumerate(per) if c == "P")

		if any(c in "RE" for c in per[:ultimo_p]):
			raise EcfInvalida(
				"o Lucro Presumido (P) vem antes do Lucro Real (R ou E) na forma de tributação por trimestre",
				"forma_tributacao_periodo",
			)

	if tributacao in _PERMITIDOS_NO_PERIODO:
		permitidos = _PERMITIDOS_NO_PERIODO[tributacao]
	elif tributacao in ("3", "4"):
		refis = p.optante_refis == "S"
		anual = p.forma_apuracao == "A"
		base = {"0", "P"} | ({"E"} if refis and anual else {"R"})
		permitidos = base | ({"A"} if tributacao == "4" else set())
	else:
		permitidos = set("0RPAES")

	fora = sorted(set(per) - permitidos)

	if fora:
		raise EcfInvalida(
			f"para {FORMAS_DE_TRIBUTACAO[tributacao]} a forma de tributação por trimestre só admite "
			f"{', '.join(sorted(permitidos))}; recebida {per!r} (tem {', '.join(fora)})",
			"forma_tributacao_periodo",
		)

	faltando = {
		letra
		for letra in _EXIGIDOS_NO_ANO.get(tributacao, set())
		if letra not in per and not (letra == "R" and "E" in per)
	}

	if faltando:
		raise EcfInvalida(
			f"para {FORMAS_DE_TRIBUTACAO[tributacao]} a forma de tributação por trimestre deve conter "
			f"{', '.join(sorted(_EXIGIDOS_NO_ANO[tributacao]))}; falta {', '.join(sorted(faltando))}",
			"forma_tributacao_periodo",
		)

	if inicio is not None and fim is not None:
		for numero, (compreendido, letra) in enumerate(
			zip(_trimestres_do_periodo(inicio, fim), per, strict=True), start=1
		):
			if not compreendido and letra != "0":
				raise EcfInvalida(
					f"o {numero}º trimestre está fora do período da escrituração e deve ser 0 (recebido {letra})",
					"forma_tributacao_periodo",
				)

			if compreendido and letra == "0":
				raise EcfInvalida(
					f"o {numero}º trimestre está dentro do período da escrituração e não pode ser 0",
					"forma_tributacao_periodo",
				)

	return per


def _meses_balanco_reducao(p: Parametros0010, per: str) -> str:
	"""`MES_BAL_RED` (12 meses): obrigatório se anual, proibido se trimestral, coerente com o trimestre."""
	meses = str(p.meses_balanco_reducao or "").strip().upper()

	if p.forma_apuracao == "T":
		_nao_preencher(meses, "meses_balanco_reducao", "na apuração trimestral")
		return ""

	if not meses:
		raise EcfInvalida(
			"a forma de apuração das estimativas mensais é obrigatória na apuração anual",
			"meses_balanco_reducao",
			ausente=True,
		)

	if len(meses) != 12 or any(c not in "0EB" for c in meses):
		raise EcfInvalida(
			f"a forma de apuração das estimativas deve ter 12 caracteres de 0, E ou B, recebida {meses!r}",
			"meses_balanco_reducao",
		)

	for indice, letra in enumerate(meses):
		trimestre = per[indice // 3]

		if trimestre in "RE" and letra == "0":
			raise EcfInvalida(
				f"o mês {indice + 1} pertence a trimestre tributado pelo Lucro Real e deve ser E ou B",
				"meses_balanco_reducao",
			)

		if trimestre not in "RE" and letra != "0":
			raise EcfInvalida(
				f"o mês {indice + 1} não pertence a trimestre tributado pelo Lucro Real e deve ser 0",
				"meses_balanco_reducao",
			)

	return meses


def montar_0010(p: Parametros0010, inicio: date | None = None, fim: date | None = None) -> dict:
	"""Monta `0010`. `inicio`/`fim` (do `0000`) permitem conferir os trimestres fora do período."""
	refis = sim_nao(p.optante_refis, "optante_refis", "o indicador de optante pelo Refis")
	tributacao = opcao(p.forma_tributacao, "forma_tributacao", "a forma de tributação", FORMAS_DE_TRIBUTACAO)

	if tributacao == "10":
		raise EcfInvalida(
			"TEF - Tributação Específica do Futebol (Bloco S) não é suportada por este projeto",
			"forma_tributacao",
		)

	linha = {"REG": "0010", "HASH_ECF_ANTERIOR": "", "OPT_REFIS": refis, "FORMA_TRIB": tributacao}

	if p.hash_ecf_anterior:
		linha["HASH_ECF_ANTERIOR"] = alfanumerico(
			p.hash_ecf_anterior, "hash_ecf_anterior", "o hash da ECF anterior", 40
		)

	if tributacao in _IMUNES:
		return linha | _imune(p)

	return linha | _tributada(p, refis, tributacao, inicio, fim)


def _tributada(p: Parametros0010, refis: str, tributacao: str, inicio: date | None, fim: date | None) -> dict:
	apuracao = opcao(
		p.forma_apuracao, "forma_apuracao", "a forma de apuração do IRPJ e da CSLL", FORMAS_DE_APURACAO
	)

	if apuracao == "A" and not (tributacao in ("1", "2") or (tributacao in ("3", "4") and refis == "S")):
		raise EcfInvalida(
			"a apuração anual só vale para Lucro Real, ou Presumido/Real com opção pelo Refis (REGRA_FORMA_APUR_VALIDA)",
			"forma_apuracao",
		)

	qualificacao = opcao(
		p.qualificacao_pj, "qualificacao_pj", "a qualificação da pessoa jurídica", QUALIFICACOES_PJ
	)

	if tributacao in _PRESUMIDOS and qualificacao not in ("01", "02"):
		raise EcfInvalida(
			"no Lucro Presumido a qualificação da pessoa jurídica é 01 (em geral) ou 02 (sistema financeiro)",
			"qualificacao_pj",
		)

	if qualificacao == "04":
		raise EcfInvalida(
			"a qualificação SAF (04) pertence à tributação do futebol, não suportada", "qualificacao_pj"
		)

	_nao_preencher(p.tipo_entidade, "tipo_entidade", "para quem não é imune nem isenta")
	_nao_preencher(p.forma_apuracao_imune, "forma_apuracao_imune", "para quem não é imune nem isenta")
	_nao_preencher(p.apuracao_csll_imune, "apuracao_csll_imune", "para quem não é imune nem isenta")

	periodo = _forma_tributacao_no_periodo(
		Parametros0010(**{**p.__dict__, "forma_apuracao": apuracao}), tributacao, inicio, fim
	)
	meses = _meses_balanco_reducao(Parametros0010(**{**p.__dict__, "forma_apuracao": apuracao}), periodo)
	escrituracao = _escrituracao(p, tributacao)
	criterio = _criterio_de_receita(p, tributacao, escrituracao)

	return {
		"FORMA_APUR": apuracao,
		"COD_QUALIF_PJ": qualificacao,
		"FORMA_TRIB_PER": periodo,
		"MES_BAL_RED": meses,
		"TIP_ESC_PRE": escrituracao,
		"TIP_ENT": "",
		"FORMA_APUR_I": "",
		"APUR_CSLL": "",
		"IND_REC_RECEITA": criterio,
	}


def _escrituracao(p: Parametros0010, tributacao: str) -> str:
	if tributacao in _PRESUMIDOS:
		return opcao(
			p.tipo_escrituracao, "tipo_escrituracao", "o tipo de escrituração", TIPOS_DE_ESCRITURACAO
		)

	_nao_preencher(
		p.tipo_escrituracao, "tipo_escrituracao", "no Lucro Real ou Arbitrado (só Presumido, imune e isenta)"
	)
	return ""


def _criterio_de_receita(p: Parametros0010, tributacao: str, escrituracao: str) -> str:
	if tributacao not in _PRESUMIDOS:
		# O exemplo do próprio manual (p. 78) traz o critério (1, regime de caixa) num 0010 de Lucro Real:
		# fora do Presumido é opcional e aceito, não proibido.
		return opcao(
			p.criterio_receita,
			"criterio_receita",
			"o critério de reconhecimento de receitas",
			CRITERIOS_DE_RECEITA,
			False,
		)

	criterio = opcao(
		p.criterio_receita,
		"criterio_receita",
		"o critério de reconhecimento de receitas",
		CRITERIOS_DE_RECEITA,
	)

	if criterio == "2" and escrituracao != "C":
		raise EcfInvalida(
			"no Lucro Presumido com receitas pelo regime de competência a escrituração é C: a ECD é obrigatória "
			"(IN RFB 1.700/2017, art. 215, § 9º, citada no manual)",
			"tipo_escrituracao",
		)

	return criterio


def _imune(p: Parametros0010) -> dict:
	"""Imune ou isenta: `TIP_ENT`, `FORMA_APUR_I`, `APUR_CSLL` e `TIP_ESC_PRE`; sem período nem qualificação."""
	for valor, campo in (
		(p.forma_apuracao, "forma_apuracao"),
		(p.qualificacao_pj, "qualificacao_pj"),
		(p.forma_tributacao_periodo, "forma_tributacao_periodo"),
		(p.meses_balanco_reducao, "meses_balanco_reducao"),
	):
		_nao_preencher(valor, campo, "para entidade imune ou isenta (REGRA_NAO_PREENCHER_IMUNE)")

	forma_i = opcao(
		p.forma_apuracao_imune,
		"forma_apuracao_imune",
		"a apuração do IRPJ da imune ou isenta",
		APURACOES_IMUNE,
	)
	csll = opcao(
		p.apuracao_csll_imune, "apuracao_csll_imune", "a apuração da CSLL da imune ou isenta", APURACOES_IMUNE
	)

	if csll != "D" and forma_i != csll:
		raise EcfInvalida(
			"a apuração do IRPJ e a da CSLL da imune ou isenta devem coincidir, salvo CSLL desobrigada (REGRA_APUR_IGUAL)",
			"apuracao_csll_imune",
		)

	return {
		"FORMA_APUR": "",
		"COD_QUALIF_PJ": "",
		"FORMA_TRIB_PER": "",
		"MES_BAL_RED": "",
		"TIP_ESC_PRE": opcao(
			p.tipo_escrituracao, "tipo_escrituracao", "o tipo de escrituração", TIPOS_DE_ESCRITURACAO
		),
		"TIP_ENT": opcao(
			p.tipo_entidade, "tipo_entidade", "o tipo de entidade imune ou isenta", TIPOS_DE_ENTIDADE
		),
		"FORMA_APUR_I": forma_i,
		"APUR_CSLL": csll,
		"IND_REC_RECEITA": opcao(
			p.criterio_receita,
			"criterio_receita",
			"o critério de reconhecimento de receitas",
			CRITERIOS_DE_RECEITA,
			False,
		),
	}


def _indicadores(dados: dict[str, str], nomes: tuple[str, ...], registro: str) -> dict[str, str]:
	"""Os indicadores `S`/`N` de um registro, na ordem do leiaute, sem faltar nem sobrar nome."""
	desconhecidos = sorted(set(dados) - set(nomes))

	if desconhecidos:
		raise EcfInvalida(
			f"indicadores desconhecidos em {registro}: {', '.join(desconhecidos)}", desconhecidos[0]
		)

	return {nome: str(dados.get(nome, "")).strip().upper() for nome in nomes}


def _exigir_nao(indicadores: dict[str, str], nomes: tuple[str, ...], motivo: str) -> None:
	for nome in nomes:
		if indicadores[nome] != "N":
			raise EcfInvalida(f"{nome} deve ser N {motivo}", nome)


def montar_0020(p: Parametros0020, p10: Parametros0010, tipo_ecf: str = "0") -> dict:
	"""Monta `0020`, conferindo as regras de coerência com `0010` (p. 91-93)."""
	tributacao = p10.forma_tributacao
	imune = tributacao in _IMUNES
	tipo_entidade = p10.tipo_entidade
	ind = _indicadores(p.indicadores, INDICADORES_0020, "0020")

	ind_adm = ind["IND_ADM_FUN_CLU"]
	administra_fundos_nao_se_aplica = imune and tipo_entidade not in ("06", "11", "12")

	if administra_fundos_nao_se_aplica:
		_nao_preencher(
			ind_adm, "IND_ADM_FUN_CLU", "para esta entidade imune (REGRA_PREENCHIMENTO_IND_ADM_FUN_CLU)"
		)
	else:
		sim_nao(ind_adm, "IND_ADM_FUN_CLU", "o indicador IND_ADM_FUN_CLU")

	for nome in INDICADORES_0020:
		if nome == "IND_ADM_FUN_CLU":
			continue

		sim_nao(ind[nome], nome, f"o indicador {nome}")

	_coerencia_do_0020(ind, p10, tipo_ecf)
	cebas = _cebas(p, p10)

	return {
		"REG": "0020",
		"IND_ALIQ_CSLL": opcao(p.aliquota_csll, "aliquota_csll", "a alíquota da CSLL", ALIQUOTAS_CSLL),
		"IND_QTE_SCP": "0" if tipo_ecf != "1" else "",
		**ind,
		"POSSUI_CEBAS": cebas[0],
		"CEBAS": cebas[1],
	}


def _coerencia_do_0020(ind: dict[str, str], p10: Parametros0010, tipo_ecf: str) -> None:
	tributacao, qualificacao = p10.forma_tributacao, p10.qualificacao_pj
	imune = tributacao in _IMUNES

	if ind["IND_OP_EXT"] == "N" and ind["IND_OP_VINC"] != "N":
		raise EcfInvalida("IND_OP_VINC deve ser N quando IND_OP_EXT é N", "IND_OP_VINC")

	if imune:
		_exigir_nao(
			ind,
			(
				"IND_OP_EXT",
				"IND_PART_EXT",
				"IND_INOV_TEC",
				"IND_CAP_INF",
				"IND_POLO_AM",
				"IND_ZON_EXP",
				"IND_AREA_COM",
			),
			"para entidade imune ou isenta",
		)

		if p10.tipo_entidade != "14":
			_exigir_nao(
				ind, ("IND_PJ_HAB",), "para entidade imune ou isenta (salvo CIO e entidades relacionadas)"
			)

	if tributacao in ("5", "7") and p10.optante_refis == "N":
		_exigir_nao(ind, ("IND_PART_EXT",), "no Lucro Presumido sem opção pelo Refis")

	if qualificacao in ("02", "03"):
		_exigir_nao(ind, ("IND_ATIV_RURAL",), "para sistema financeiro, seguradoras e afins")

	if qualificacao != "01" or tributacao not in _REAIS:
		_exigir_nao(ind, ("IND_LUC_EXP",), "fora do Lucro Real com qualificação em geral")

	if not (p10.optante_refis == "S" and qualificacao == "01" and tributacao in ("5", "7")):
		_exigir_nao(ind, ("IND_RED_ISEN",), "sem Refis no Lucro Presumido com qualificação em geral")

	if tributacao not in _REAIS:
		_exigir_nao(ind, ("IND_FIN",), "fora do Lucro Real")

	if qualificacao and qualificacao != "01":
		_exigir_nao(ind, ("IND_ATIV_EXT",), "para qualificação diferente de 01 (em geral)")

	if p10.tipo_entidade == "13":
		_exigir_nao(ind, _FIFA_SO_ADMITE_NAO, "para a Fifa e entidades relacionadas")

	if tipo_ecf == "2":
		_exigir_nao(ind, ("IND_PAIS_A_PAIS",), "na ECF de SCP")


def _cebas(p: Parametros0020, p10: Parametros0010) -> tuple[str, str]:
	"""`POSSUI_CEBAS`/`CEBAS`: só para entidade imune ou isenta de assistência social, educação ou saúde."""
	habilitado = p10.forma_tributacao in _IMUNES and p10.tipo_entidade in TIPOS_QUE_INFORMAM_CEBAS

	if not habilitado:
		_nao_preencher(
			p.possui_cebas,
			"possui_cebas",
			"fora de entidade imune ou isenta de assistência social, educação ou saúde",
		)
		_nao_preencher(
			p.cebas, "cebas", "fora de entidade imune ou isenta de assistência social, educação ou saúde"
		)
		return "", ""

	possui = sim_nao(p.possui_cebas, "possui_cebas", "a resposta sobre possuir o CEBAS")

	if possui == "N":
		_nao_preencher(p.cebas, "cebas", "quando a entidade não possui o CEBAS")
		return "N", ""

	return "S", alfanumerico(p.cebas, "cebas", "o número do CEBAS", maximo=30)


def montar_0021(p: Programas0021) -> dict:
	"""Monta `0021` (p. 96-98). Pelo menos um indicador deve ser `S` (`REGRA_0021_PREENCHIDO`)."""
	ind = _indicadores(p.indicadores, INDICADORES_0021, "0021")

	for nome in INDICADORES_0021:
		sim_nao(ind[nome], nome, f"o indicador {nome}")

	if "S" not in ind.values():
		raise EcfInvalida("com IND_PJ_HAB = S, ao menos um programa do 0021 deve ser S", "IND_REPES")

	return {"REG": "0021", **ind}


def montar_parametros(
	p10: Parametros0010,
	p20: Parametros0020,
	p21: Programas0021 | None = None,
	tipo_ecf: str = "0",
	inicio: date | None = None,
	fim: date | None = None,
) -> list[dict]:
	"""`0010`, `0020` e, se `IND_PJ_HAB` = `S`, `0021`, validados em conjunto."""
	linhas = [montar_0010(p10, inicio, fim), montar_0020(p20, p10, tipo_ecf)]
	habilitada = linhas[1]["IND_PJ_HAB"] == "S"

	if habilitada and p21 is None:
		raise EcfInvalida(
			"IND_PJ_HAB = S exige o registro 0021 com os programas de incentivo", "IND_PJ_HAB", ausente=True
		)

	if not habilitada and p21 is not None:
		raise EcfInvalida("o registro 0021 só existe com IND_PJ_HAB = S", "IND_PJ_HAB")

	if p21 is not None:
		linhas.append(montar_0021(p21))

	return linhas
