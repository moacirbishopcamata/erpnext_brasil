# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ECF: Bloco 0 (Abertura, Identificação e Referências) — `0000`, `0001`, `0030`, `0930`, `0990`.

Fonte e confiança
-----------------
Manual de Orientação do Leiaute 12 da ECF (Anexo ao ADE Cofis nº 02/2026, atualização de maio/2026),
**lido do portal oficial** (`docs/ecf-fontes.md`, `docs/ecf-bloco-0.md`). Cada regra abaixo cita a página.
Antes desta reescrita o módulo se apoiava em documentação de ERP e emitia um arquivo que o PVA recusaria:
`NOME_ESC` saía `ECF` (o manual fixa **`LECF`**, p. 61) e os padrões `retificadora="0"` e
`situacao_especial=""` não são valores válidos (`S`/`N`/`F` e `0`-`9`, p. 62-63).

O que este módulo recusa antes do PVA
--------------------------------------
As regras de validação do manual que se decidem **só com o próprio registro** (p. 64-66): data de
início maior que 01/01/2014 e igual a 01/01 no início regular; data de fim no mesmo ano, em 31/12 se a
situação é normal, na data do evento (extinção, fusão, incorporação, cisão) ou na véspera dele
(mudança de qualificação, desenquadramento, inclusão no Simples); recibo anterior só para ECF
retificadora; `PAT_REMAN_CIS` só na cisão parcial; SCP com CNPJ de 14 dígitos diferente do declarante.
As regras que dependem de outros registros (`0010`, `0020`) estão em `ecf_parametros.py`.

Divergência interna do manual, registrada e não resolvida
---------------------------------------------------------
`IND_SIT_INI_PER`: a coluna "valores válidos" lista `0`-`4`; a descrição lista `0`-`7`. Aceitam-se
`0`-`7` e o PVA decide.

Escopo
------
`0035` (identificação de SCP) não é gerado: a ECF de sócio ostensivo de SCP (`TIP_ECF` = `1`) é
recusada em `ecf_aplicabilidade`, em vez de sair sem os registros que a acompanham.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from erpnext_brasil.contabil.ecf_campos import (
	EcfInvalida,
	alfanumerico,
	data,
	digitos,
	opcao,
	percentual,
)
from erpnext_brasil.fiscal.codigos.uf import UfDesconhecida, codigo_da_uf
from erpnext_brasil.fiscal.validators import ValidacaoFiscalError, validar_cnpj, validar_cpf

__all__ = [
	"NOME_ESC",
	"DadosCadastrais",
	"IdentificacaoEcf",
	"SignatarioEcf",
	"montar_0000",
	"montar_0001",
	"montar_0030",
	"montar_0930",
	"montar_0990",
	"versao_do_leiaute",
]

NOME_ESC = "LECF"
"""`0000.NOME_ESC`: texto fixo, 4 caracteres (p. 61)."""

QUALIFICACAO_CONTADOR = "900"
"""`0930.IDENT_QUALIF` do contador ou contabilista (regra `REGRA_OBRIGATORIO_ASSIN_CONTADOR`, p. 105)."""

QUALIFICACOES_ASSINANTE = {
	"203", "204", "205", "206", "207", "220", "222", "223", "226",
	"309", "312", "313", "315", "401", "801", QUALIFICACAO_CONTADOR, "999",
}  # fmt: skip
"""Códigos listados na tabela de `0930` (p. 105); as descrições vieram desalinhadas no PDF."""

INDICADORES_DE_INICIO = {
	"0": "regular, início no primeiro dia do ano",
	"1": "abertura, início de atividades no ano-calendário",
	"2": "resultante de fusão ou cisão total",
	"3": "resultante de mudança de qualificação",
	"4": "início de obrigatoriedade no ano (exclusão do Simples)",
	"5": "resultante de desenquadramento como imune ou isenta",
	"6": "realizou incorporação ou remanescente de cisão parcial",
	"7": "retorno às atividades de empresa inativa",
}

SITUACOES_ESPECIAIS = {
	"0": "normal",
	"1": "extinção",
	"2": "fusão",
	"3": "incorporação (incorporada)",
	"4": "incorporação (incorporadora)",
	"5": "cisão total",
	"6": "cisão parcial",
	"7": "mudança de qualificação da pessoa jurídica",
	"8": "desenquadramento de imune ou isenta",
	"9": "inclusão no Simples Nacional",
}

RETIFICADORAS = {
	"S": "ECF retificadora",
	"N": "ECF original",
	"F": "ECF original com mudança de forma de tributação",
}

TIPOS_DE_ECF = {
	"0": "empresa não participante de SCP como sócio ostensivo",
	"1": "empresa participante de SCP como sócio ostensivo",
	"2": "ECF da SCP",
}

_EVENTOS_NO_DIA = {"1", "2", "3", "4", "5", "6"}
_EVENTOS_NA_VESPERA = {"7", "8", "9"}
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[A-Za-z]{2,4}")


def versao_do_leiaute(data_inicio: date, situacao_especial: str = "0") -> str:
	"""`0000.COD_VER`: `0012` para o ano-calendário 2025 e situações especiais de 2026 (p. 61).

	Outros anos não têm leiaute conhecido por este projeto (só o manual do leiaute 12 foi lido), e a
	função recusa em vez de supor.
	"""
	if data_inicio.year == 2025 or (data_inicio.year == 2026 and situacao_especial not in ("", "0")):
		return "0012"

	raise EcfInvalida(
		f"o projeto só conhece o leiaute 12, do ano-calendário 2025 (e situações especiais de 2026); "
		f"não há leiaute conhecido para {data_inicio.year}",
		"data_inicio",
	)


def _cnpj(valor, campo: str, rotulo: str) -> str:
	try:
		return validar_cnpj(valor)
	except ValidacaoFiscalError as e:
		raise EcfInvalida(f"{rotulo}: {e}", campo) from e


@dataclass(frozen=True)
class IdentificacaoEcf:
	"""Dados de `0000` — abertura do arquivo e identificação do contribuinte."""

	cnpj: str
	nome_empresarial: str
	data_inicio: date
	data_fim: date
	indicador_situacao_inicio_periodo: str
	tipo_ecf: str
	codigo_versao_leiaute: str = ""
	"""Vazio: derivado do ano-calendário. Informado: precisa coincidir com a versão derivada."""
	retificadora: str = "N"
	numero_recibo_anterior: str = ""
	situacao_especial: str = "0"
	data_situacao_especial: date | None = None
	patrimonio_remanescente_cisao: Decimal | str | None = None
	codigo_scp: str = ""


@dataclass(frozen=True)
class DadosCadastrais:
	"""Dados de `0030` — cadastro complementar (natureza jurídica, CNAE, endereço, contato)."""

	natureza_juridica: str
	cnae_fiscal: str
	endereco: str
	numero: str
	bairro: str
	uf: str
	codigo_municipio: str
	cep: str
	email: str
	complemento: str = ""
	telefone: str = ""


@dataclass(frozen=True)
class SignatarioEcf:
	"""Dados de `0930` — signatário da escrituração (representante da empresa ou contador)."""

	nome: str
	cpf_cnpj: str
	qualificacao: str
	email: str
	telefone: str
	crc: str = ""


def _datas_do_periodo(
	inicio: date, fim: date, indicador_inicio: str, situacao: str, dt_sit_esp: date | None
) -> None:
	"""Regras `REGRA_DATA_MINIMA`, `REGRA_DT_INICIO_ESCRITURACAO`, `REGRA_DATA_INI_MAIOR`,
	`REGRA_ANO_DIFERENTE`, `REGRA_DT_FINAL_ESCRITURACAO` e `REGRA_EVENTO_ACONTECIMENTO` (p. 64-65)."""
	if inicio <= date(2014, 1, 1):
		raise EcfInvalida(
			f"a data de início deve ser maior que 01/01/2014, recebida {inicio:%d/%m/%Y}", "data_inicio"
		)

	if indicador_inicio == "0" and (inicio.month, inicio.day) != (1, 1):
		raise EcfInvalida(
			"com início de período regular (0), a data de início deve ser 01/01 do ano-calendário; "
			f"recebida {inicio:%d/%m/%Y}",
			"data_inicio",
		)

	if fim <= inicio:
		raise EcfInvalida("a data de fim deve ser maior que a data de início", "data_fim")

	if fim.year != inicio.year:
		raise EcfInvalida("as datas de início e de fim devem ser do mesmo ano", "data_fim")

	if situacao == "0" and (fim.month, fim.day) != (12, 31):
		raise EcfInvalida(f"em situação normal a data de fim é 31/12, recebida {fim:%d/%m/%Y}", "data_fim")

	if situacao in _EVENTOS_NO_DIA and fim != dt_sit_esp:
		raise EcfInvalida(
			f"na situação especial {situacao} ({SITUACOES_ESPECIAIS[situacao]}) a data de fim é a data do evento",
			"data_fim",
		)

	if situacao in _EVENTOS_NA_VESPERA and fim != dt_sit_esp - timedelta(days=1):
		raise EcfInvalida(
			f"na situação especial {situacao} ({SITUACOES_ESPECIAIS[situacao]}) a data de fim é a véspera "
			"da data do evento",
			"data_fim",
		)


def montar_0000(identificacao: IdentificacaoEcf) -> dict:
	"""Monta `0000`. Levanta `EcfInvalida` nomeando o campo que o leiaute recusa."""
	i = identificacao
	cnpj = _cnpj(i.cnpj, "cnpj", "o CNPJ do declarante")
	situacao = opcao(
		i.situacao_especial or "0", "situacao_especial", "a situação especial", SITUACOES_ESPECIAIS
	)
	inicio_periodo = opcao(
		i.indicador_situacao_inicio_periodo,
		"indicador_situacao_inicio_periodo",
		"o indicador de situação de início de período",
		INDICADORES_DE_INICIO,
	)
	retificadora = opcao(i.retificadora, "retificadora", "o indicador de retificação", RETIFICADORAS)
	tipo_ecf = opcao(i.tipo_ecf, "tipo_ecf", "o tipo da ECF", TIPOS_DE_ECF)
	inicio = data(i.data_inicio, "data_inicio", "a data de início")
	fim = data(i.data_fim, "data_fim", "a data de fim")
	dt_sit_esp = data(
		i.data_situacao_especial, "data_situacao_especial", "a data da situação especial", False
	)

	versao = versao_do_leiaute(inicio, situacao)

	if i.codigo_versao_leiaute and i.codigo_versao_leiaute != versao:
		raise EcfInvalida(
			f"o código da versão do leiaute para {inicio.year} é {versao}, recebido {i.codigo_versao_leiaute!r}",
			"codigo_versao_leiaute",
		)

	if situacao == "0" and dt_sit_esp is not None:
		raise EcfInvalida(
			"a data da situação especial não se preenche em situação normal", "data_situacao_especial"
		)

	if situacao != "0" and dt_sit_esp is None:
		raise EcfInvalida(
			"a data da situação especial é obrigatória fora da situação normal", "data_situacao_especial"
		)

	_datas_do_periodo(inicio, fim, inicio_periodo, situacao, dt_sit_esp)

	patrimonio = percentual(
		i.patrimonio_remanescente_cisao, "patrimonio_remanescente_cisao", "o patrimônio remanescente"
	)

	if situacao == "6" and patrimonio is None:
		raise EcfInvalida(
			"na cisão parcial o patrimônio remanescente (%) é obrigatório",
			"patrimonio_remanescente_cisao",
			True,
		)

	if situacao != "6" and patrimonio is not None:
		raise EcfInvalida(
			"o patrimônio remanescente só se preenche na cisão parcial", "patrimonio_remanescente_cisao"
		)

	recibo = str(i.numero_recibo_anterior or "").strip()

	if retificadora in ("S", "F") and not recibo:
		raise EcfInvalida(
			"a ECF retificadora (ou com mudança de forma de tributação) exige o número do recibo da ECF anterior",
			"numero_recibo_anterior",
			True,
		)

	if retificadora == "N" and recibo:
		raise EcfInvalida("a ECF original não leva número de recibo anterior", "numero_recibo_anterior")

	if recibo:
		recibo = alfanumerico(recibo, "numero_recibo_anterior", "o recibo da ECF anterior", maximo=40)

	scp = str(i.codigo_scp or "").strip()

	if tipo_ecf == "2":
		scp = digitos(scp, "codigo_scp", "o CNPJ da SCP", 14)

		if scp == cnpj:
			raise EcfInvalida("o CNPJ da SCP deve ser diferente do CNPJ do declarante", "codigo_scp")
	elif scp:
		raise EcfInvalida("o CNPJ da SCP só se preenche na ECF da própria SCP (tipo 2)", "codigo_scp")

	return {
		"REG": "0000",
		"NOME_ESC": NOME_ESC,
		"COD_VER": versao,
		"CNPJ": cnpj,
		"NOME": alfanumerico(i.nome_empresarial, "nome_empresarial", "o nome empresarial"),
		"IND_SIT_INI_PER": inicio_periodo,
		"SIT_ESPECIAL": situacao,
		"PAT_REMAN_CIS": patrimonio,
		"DT_SIT_ESP": dt_sit_esp,
		"DT_INI": inicio,
		"DT_FIN": fim,
		"RETIFICADORA": retificadora,
		"NUM_REC": recibo,
		"TIP_ECF": tipo_ecf,
		"COD_SCP": scp,
	}


def montar_0001(tem_dados: bool) -> dict:
	"""Monta `0001` — abertura do Bloco 0 (`IND_DAD`: `0` com dados, `1` sem; p. 69)."""
	return {"REG": "0001", "IND_DAD": "0" if tem_dados else "1"}


def montar_0030(dados: DadosCadastrais) -> dict:
	"""Monta `0030` — dados cadastrais (p. 100-101). `EMAIL` é obrigatório e validado."""
	try:
		codigo_da_uf(dados.uf)
	except UfDesconhecida as e:
		raise EcfInvalida(f"a UF do endereço é desconhecida: {e}", "uf") from e

	email = alfanumerico(dados.email, "email", "o e-mail", maximo=115)

	if not _EMAIL.fullmatch(email):
		raise EcfInvalida(
			f"o e-mail {email!r} não tem a forma exigida (sem espaço, com '@' e domínio terminado em ponto e 2 a 4 letras)",
			"email",
		)

	return {
		"REG": "0030",
		"COD_NAT": digitos(dados.natureza_juridica, "natureza_juridica", "a natureza jurídica", 4),
		"CNAE_FISCAL": digitos(
			dados.cnae_fiscal, "cnae_fiscal", "o CNAE fiscal (atividade de maior faturamento)", 7
		),
		"ENDERECO": alfanumerico(dados.endereco, "endereco", "o endereço", maximo=150),
		"NUM": alfanumerico(dados.numero, "numero", "o número do endereço", maximo=6),
		"COMPL": alfanumerico(dados.complemento, "complemento", "o complemento", maximo=50, minimo=0),
		"BAIRRO": alfanumerico(dados.bairro, "bairro", "o bairro", maximo=50),
		"UF": dados.uf.strip().upper(),
		"COD_MUN": digitos(dados.codigo_municipio, "codigo_municipio", "o código do município", 7),
		"CEP": digitos(dados.cep, "cep", "o CEP", 8),
		"NUM_TEL": digitos(
			dados.telefone, "telefone", "o telefone (DDD e número)", (1, 15), obrigatorio=False
		),
		"EMAIL": email,
	}


def montar_0930(signatario: SignatarioEcf) -> dict:
	"""Monta `0930` — signatário (p. 103-106). Contador (`900`): CPF de 11 dígitos e CRC obrigatório."""
	s = signatario
	qualificacao = opcao(
		s.qualificacao, "qualificacao", "a qualificação do assinante", QUALIFICACOES_ASSINANTE
	)
	documento = "".join(ch for ch in str(s.cpf_cnpj or "") if ch.isalnum())

	try:
		documento = validar_cpf(documento) if len(documento) == 11 else validar_cnpj(documento)
	except ValidacaoFiscalError as e:
		raise EcfInvalida(f"o CPF ou CNPJ do signatário: {e}", "cpf_cnpj") from e

	if qualificacao == QUALIFICACAO_CONTADOR:
		if len(documento) != 11:
			raise EcfInvalida("o contador é identificado por CPF (11 caracteres)", "cpf_cnpj")

		crc = alfanumerico(s.crc, "crc", "a inscrição do contabilista no CRC")
	else:
		crc = alfanumerico(s.crc, "crc", "a inscrição no CRC", minimo=0)

	return {
		"REG": "0930",
		"IDENT_NOM": alfanumerico(s.nome, "nome", "o nome do signatário"),
		"IDENT_CPF_CNPJ": documento,
		"IDENT_QUALIF": qualificacao,
		"IND_CRC": crc,
		"EMAIL": alfanumerico(s.email, "email", "o e-mail do signatário", maximo=60),
		"FONE": digitos(s.telefone, "telefone", "o telefone do signatário (DDD e número)", (1, 14)),
	}


def montar_0990(quantidade_linhas: int) -> dict:
	"""Monta `0990` — encerramento do Bloco 0, com a contagem de linhas do próprio bloco (p. 107)."""
	return {"REG": "0990", "QTD_LIN": str(quantidade_linhas)}
