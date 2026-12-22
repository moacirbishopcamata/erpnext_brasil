# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ECF: das respostas guardadas pela empresa (DocType `Respostas ECF`) aos dados que montam o Bloco 0.

Por que existe
--------------
`0010`, `0020` e `0021` são declarações da empresa, sem padrão possível (`ecf_parametros.py`). O DocType é
onde essas respostas moram, uma ficha por empresa e ano-calendário. Este módulo é a costura entre as duas
formas do mesmo objeto: o dicionário de campos da ficha (nomes em minúsculas) e as `dataclass` que a regra
pura consome. Fica na camada pura para ser testado sem bench, e `tests/test_respostas_ecf_doctype.py` confere
que o JSON do DocType declara exatamente os campos que este módulo lê.

Convenções
----------
- O nome do campo de um indicador é o nome do leiaute em minúsculas, com `-` trocado por `_`
  (`IND_E-COM_TI` → `ind_e_com_ti`).
- Campo vazio continua vazio: nada é completado. Quem decide o que falta é a regra de `ecf_parametros.py`,
  que recusa com `ausente=True`.
- As respostas de aplicabilidade são `Sim`/`Não`/vazio; vazio vira `None` e `verificar_aplicabilidade` recusa.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from erpnext_brasil.contabil.ecf_aplicabilidade import exigir_suportada
from erpnext_brasil.contabil.ecf_arquivo import validar_signatarios
from erpnext_brasil.contabil.ecf_bloco_0 import QUALIFICACAO_CONTADOR, SignatarioEcf
from erpnext_brasil.contabil.ecf_campos import EcfInvalida
from erpnext_brasil.contabil.ecf_parametros import (
	INDICADORES_0020,
	INDICADORES_0021,
	Parametros0010,
	Parametros0020,
	Programas0021,
	montar_parametros,
)

__all__ = [
	"CAMPOS_DA_FICHA",
	"ETAPAS_FORA_DO_SISTEMA",
	"RespostasEcf",
	"nome_do_campo",
	"periodo_do_ano",
	"respostas_de",
	"validar_respostas",
]

CAMPOS_0010 = (
	"optante_refis",
	"forma_tributacao",
	"forma_apuracao",
	"qualificacao_pj",
	"forma_tributacao_periodo",
	"meses_balanco_reducao",
	"tipo_escrituracao",
	"tipo_entidade",
	"forma_apuracao_imune",
	"apuracao_csll_imune",
	"criterio_receita",
	"hash_ecf_anterior",
)
"""Os campos de `Parametros0010`, na ordem da `dataclass`."""

CAMPOS_DO_REPRESENTANTE = (
	"representante_nome",
	"representante_cpf_cnpj",
	"representante_qualificacao",
	"representante_email",
	"representante_telefone",
)
CAMPOS_DO_CONTADOR = (
	"contador_nome",
	"contador_cpf",
	"contador_crc",
	"contador_email",
	"contador_telefone",
)

CAMPOS_DE_APLICABILIDADE = ("orgao_publico", "inativa_o_ano_todo")


def nome_do_campo(indicador: str) -> str:
	"""`IND_E-COM_TI` → `ind_e_com_ti`: o nome do indicador do leiaute como campo da ficha."""
	return indicador.lower().replace("-", "_")


CAMPOS_DA_FICHA = (
	"company",
	"ano_calendario",
	"indicador_situacao_inicio_periodo",
	*CAMPOS_DE_APLICABILIDADE,
	*CAMPOS_0010,
	"aliquota_csll",
	*(nome_do_campo(i) for i in INDICADORES_0020),
	"possui_cebas",
	"cebas",
	*(nome_do_campo(i) for i in INDICADORES_0021),
	*CAMPOS_DO_REPRESENTANTE,
	*CAMPOS_DO_CONTADOR,
	"confirmado",
)
"""Todo campo de resposta da ficha. A ficha declara estes e só estes (conferido por teste)."""

ETAPAS_FORA_DO_SISTEMA = (
	"Importar o arquivo gerado no PVA da ECF (Programa Validador e Assinador), que recupera a ECD "
	"transmitida e calcula o resto da escrituração.",
	"Transmitir a ECD do ano-calendário antes: o PVA recupera dela os saldos e as demonstrações (Bloco C).",
	"Se a empresa foi tributada pelo Lucro Real no ano anterior, ter a ECF anterior transmitida: o PVA recupera "
	"dela a Parte B do e-Lalur/e-Lacs (Bloco E).",
	"Informar no PVA os registros facultativos que este projeto não gera (lançamentos do e-Lalur/e-Lacs, "
	"apuração do Lucro Presumido, Blocos L, M, N e P).",
	"Assinar com o certificado digital e transmitir pelo PVA; este projeto não transmite a ECF.",
)
"""O que o arquivo gerado deixa para fora do sistema, listado ao usuário a cada geração."""


@dataclass(frozen=True)
class RespostasEcf:
	"""As respostas da ficha já nas formas que a regra pura consome."""

	ano_calendario: int
	indicador_situacao_inicio_periodo: str
	orgao_publico: bool | None
	inativa_o_ano_todo: bool | None
	p10: Parametros0010
	p20: Parametros0020
	p21: Programas0021 | None
	signatarios: tuple[SignatarioEcf, ...]
	confirmado: bool


def _texto(dados: Mapping, campo: str) -> str:
	return str(dados.get(campo) or "").strip()


def _sim_nao_para_bool(valor: str, campo: str) -> bool | None:
	if not valor:
		return None

	if valor == "Sim":
		return True

	if valor == "Não":
		return False

	raise EcfInvalida(f"{campo} deve ser Sim ou Não, recebido {valor!r}", campo)


def periodo_do_ano(ano_calendario: int) -> tuple[date, date]:
	"""O ano-calendário inteiro: 1º de janeiro a 31 de dezembro (período regular, `IND_SIT_INI_PER` = 0)."""
	return date(ano_calendario, 1, 1), date(ano_calendario, 12, 31)


def _indicadores(dados: Mapping, nomes: tuple[str, ...]) -> dict[str, str]:
	return {nome: _texto(dados, nome_do_campo(nome)) for nome in nomes}


def _signatario(dados: Mapping, prefixo: str, qualificacao: str | None) -> SignatarioEcf | None:
	nome = _texto(dados, f"{prefixo}_nome")

	if not nome:
		return None

	return SignatarioEcf(
		nome=nome,
		cpf_cnpj=_texto(dados, f"{prefixo}_cpf_cnpj" if prefixo == "representante" else f"{prefixo}_cpf"),
		qualificacao=qualificacao or _texto(dados, f"{prefixo}_qualificacao"),
		email=_texto(dados, f"{prefixo}_email"),
		telefone=_texto(dados, f"{prefixo}_telefone"),
		crc=_texto(dados, f"{prefixo}_crc") if prefixo == "contador" else "",
	)


def validar_respostas(respostas: RespostasEcf) -> None:
	"""Confere as respostas entre si e com o período, sem precisar de identificação nem de endereço.

	Levanta `EcfInvalida` com `ausente=True` no que falta responder. É o que a ficha roda ao ser confirmada;
	a geração repete tudo, mais o cadastro, em `montar_bloco_0`.
	"""
	exigir_suportada("0", respostas.p10.forma_tributacao)
	inicio, fim = periodo_do_ano(respostas.ano_calendario)
	parametros = montar_parametros(respostas.p10, respostas.p20, respostas.p21, "0", inicio, fim)
	validar_signatarios(respostas.signatarios, respostas.p10.forma_tributacao, parametros[0]["TIP_ESC_PRE"])


def respostas_de(dados: Mapping) -> RespostasEcf:
	"""Converte os campos da ficha. Não valida o conteúdo: isso é de `montar_bloco_0`.

	Recusa só o que impede a conversão: ano-calendário ausente ou não inteiro.
	"""
	try:
		ano = int(dados.get("ano_calendario") or 0)
	except (TypeError, ValueError) as e:
		raise EcfInvalida("o ano-calendário deve ser um número inteiro", "ano_calendario") from e

	if ano <= 0:
		raise EcfInvalida("falta o ano-calendário", "ano_calendario", ausente=True)

	p20 = Parametros0020(
		aliquota_csll=_texto(dados, "aliquota_csll"),
		indicadores=_indicadores(dados, INDICADORES_0020),
		possui_cebas=_texto(dados, "possui_cebas"),
		cebas=_texto(dados, "cebas"),
	)
	habilitada = p20.indicadores["IND_PJ_HAB"].upper() == "S"
	representante = _signatario(dados, "representante", None)
	contador = _signatario(dados, "contador", QUALIFICACAO_CONTADOR)

	return RespostasEcf(
		ano_calendario=ano,
		indicador_situacao_inicio_periodo=_texto(dados, "indicador_situacao_inicio_periodo"),
		orgao_publico=_sim_nao_para_bool(_texto(dados, "orgao_publico"), "orgao_publico"),
		inativa_o_ano_todo=_sim_nao_para_bool(_texto(dados, "inativa_o_ano_todo"), "inativa_o_ano_todo"),
		p10=Parametros0010(**{campo: _texto(dados, campo) for campo in CAMPOS_0010}),
		p20=p20,
		p21=Programas0021(indicadores=_indicadores(dados, INDICADORES_0021)) if habilitada else None,
		signatarios=tuple(s for s in (representante, contador) if s is not None),
		confirmado=bool(dados.get("confirmado")),
	)
