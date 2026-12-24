# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Identificadores da NFS-e nacional: o da DPS (45) e o da própria NFS-e (53).

Primeira peça do bloco NFS-e — ver `docs/nfse-estado.md` para o dimensionamento inteiro e
por que esta foi a fatia escolhida para começar.

Fonte
--------
Esquemas XSD oficiais do Sistema Nacional NFS-e, baixados de `gov.br/nfse` e lidos localmente:
**1.01 de 09/02/2026** e **1.02 de 08/12/2026** (NT 009), os dois em produção (ver
`fiscal/leiaute_nfse.py`). Arquivos `tiposSimples_v*.xsd`, tipos `TSIdDPS`, `TSIdNFSe`,
`TSSerieDPS`, `TSNumDPS`, `TSNNFSe`, `TSCNPJ` e `TSCodMunIBGE`; e o Anexo I de cada versão.
Nada aqui vem de blog nem de memória.

⚠️ Isto **não** é a chave de acesso da NF-e
--------------------------------------------------
Parece, e não é. A chave da NF-e tem 44 posições e prefixo `NFe`. A da NFS-e tem **50**, com
prefixo `NFS` (53 no total), campos diferentes, e um DV cujo cálculo **a documentação não
descreve por inteiro**. Reaproveitar o da NF-e aqui seria a analogia entre documentos irmãos
que este projeto já pagou caro para não repetir.

Composição, literal da documentação do XSD
-------------------------------------------------
```text
DPS   "DPS" + Cód.Mun(7) + Tipo Insc.(1) + Insc. Federal(14) + Série(5) + Núm.(15)   = 45

NFS-e "NFS" + Cód.Mun(7) + Amb.Ger(1) + Tipo Insc.(1) + Insc. Federal(14)
            + Nº NFS-e(13) + AnoMês(4) + [ 9 posições ] + DV(1)                      = 53

      as 9 posições:   1.01   Cód.Num(9), só dígitos
                       1.02   Série da DPS(5) + Cód. aleatório(4), dígitos e letras
```

⚠️ O leiaute não se deduz do identificador
------------------------------------------------
Uma chave só com dígitos cabe nos dois leiautes, e as mesmas 9 posições significam coisas
diferentes em cada um (NT 009 v1.02, seção 2.17). Por isso `leiaute` é obrigatório em tudo
aqui: adivinhar devolveria uma série que não existe.

O que muda no 1.02, além disso: o CNPJ admite letras (seção 2.1), e a série vai até 89999.

Inscrição federal
-----------------
Ocupa 14 posições, e o XSD diz como preencher quando é CPF: *"CPF completar com 000 à
esquerda"*. Quem lê recebe o CPF de volta com 11 dígitos: os três zeros são da posição, não do
CPF. Quem monta **não** aceita 14 dígitos como CPF, porque `00000000000191` é um CNPJ real que
também se leria assim.

⚠️ O `pattern` da série no 1.01
------------------------------------------------------------------------------
`TSSerieDPS` traz ali `pattern value="^0{0,4}\\d{1,5}$"`. Em XML Schema, `^` e `$` não são
âncoras: são **caracteres literais**. Aplica-se a intenção (1 a 5 dígitos). O 1.02 corrigiu
para `[0-9]{1,4}|[0-8][0-9]{4}`, sem os dois.

O que este módulo **não** faz
-----------------------------------
- **Não calcula o dígito verificador da NFS-e.** O XSD 1.02 passou a dizer que ele é "baseado
  no módulo 11", com as letras pela representação numérica, mas nem ele nem o Anexo I dão os
  pesos ou o tratamento do resto. `montar_identificador_nfse` **exige** o DV de quem chama,
  que o obtém da própria NFS-e devolvida pela Sefin.
- **Não confere a faixa da série ao montar ou ler** (regra `E0010`: 1 a 49999 para aplicativo
  próprio). Um identificador lido pode vir do emissor web; a faixa é regra de quem emite, e
  está em `serie_do_aplicativo`, que o cadastro da empresa usa.
- **Não valida o código do município** contra a tabela oficial, nem o DV do CNPJ ou do CPF —
  para isso já existe `fiscal/validators.py`.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass

from erpnext_brasil.fiscal.leiaute_nfse import LeiauteNfse
from erpnext_brasil.fiscal.validators import limpar

__all__ = [
	"PREFIXO_DPS",
	"PREFIXO_NFSE",
	"SERIE_MAXIMA_DO_APLICATIVO",
	"TAMANHO_DPS",
	"TAMANHO_NFSE",
	"TIPOS_INSCRICAO",
	"IdentificadorDps",
	"IdentificadorInvalido",
	"IdentificadorNfse",
	"ler_identificador_dps",
	"ler_identificador_nfse",
	"montar_identificador_dps",
	"montar_identificador_nfse",
	"serie_do_aplicativo",
]

PREFIXO_DPS = "DPS"
PREFIXO_NFSE = "NFS"

TAMANHO_DPS = 42
"""Posições do identificador da DPS, sem o prefixo. Com ele, 45 — `TSIdDPS`."""

TAMANHO_NFSE = 50
"""Posições do identificador da NFS-e, sem o prefixo. Com ele, 53 — `TSIdNFSe`."""

TIPO_INSCRICAO_CPF = "1"
TIPO_INSCRICAO_CNPJ = "2"

TIPOS_INSCRICAO = (TIPO_INSCRICAO_CPF, TIPO_INSCRICAO_CNPJ)
"""Domínio do campo de 1 posição: 1 = CPF, 2 = CNPJ (Anexo I, regra `E0004`)."""

SERIE_MAXIMA_DO_APLICATIVO = 49999
"""De 50000 em diante a série é dos emissores do governo (Anexo I, regra `E0010`)."""

_MUNICIPIO = re.compile(r"[0-9]{7}")
"""`TSCodMunIBGE`."""

_NUMERO_DPS = re.compile(r"[1-9][0-9]{0,14}")
"""`TSNumDPS`: até 15 dígitos. Aplicado ao número **sem** o enchimento posicional."""

_NUMERO_NFSE = re.compile(r"[1-9][0-9]{0,12}")
"""`TSNNFSe`: até 13 dígitos — mais curto que o da DPS. Dois documentos, dois limites."""

_CPF = re.compile(r"[0-9]{11}")


@dataclass(frozen=True)
class _Regras:
	"""O que difere entre os leiautes."""

	cnpj: re.Pattern
	serie: re.Pattern
	codigo_aleatorio: re.Pattern
	id_dps: re.Pattern
	id_nfse: re.Pattern
	serie_na_nfse: bool


_REGRAS = {
	LeiauteNfse.V1_01: _Regras(
		cnpj=re.compile(r"[0-9]{14}"),
		serie=re.compile(r"[0-9]{1,5}"),
		codigo_aleatorio=re.compile(r"[0-9]{9}"),
		id_dps=re.compile(r"[0-9]{42}"),
		id_nfse=re.compile(r"[0-9]{50}"),
		serie_na_nfse=False,
	),
	LeiauteNfse.V1_02: _Regras(
		cnpj=re.compile(r"[0-9A-Z]{14}"),
		serie=re.compile(r"[0-9]{1,4}|[0-8][0-9]{4}"),
		codigo_aleatorio=re.compile(r"[0-9A-Z]{4}"),
		id_dps=re.compile(r"[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}"),
		id_nfse=re.compile(r"[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]"),
		serie_na_nfse=True,
	),
}


class IdentificadorInvalido(ValueError):
	"""Dado que produziria um identificador que a Sefin recusa."""

	def __init__(self, mensagem: str, campo: str = ""):
		super().__init__(mensagem)
		self.campo = campo


@dataclass(frozen=True)
class IdentificadorDps:
	"""Um identificador de DPS decomposto. Série e número vêm com o enchimento posicional."""

	codigo_municipio: str
	tipo_inscricao: str
	inscricao_federal: str
	serie: str
	numero: str


@dataclass(frozen=True)
class IdentificadorNfse:
	"""Um identificador de NFS-e decomposto. Os campos são os de `montar_identificador_nfse`."""

	codigo_municipio: str
	ambiente_gerador: str
	tipo_inscricao: str
	inscricao_federal: str
	numero: str
	ano_mes: str
	serie_dps: str
	"""Vazia no leiaute 1.01, em que a chave não a carrega."""
	codigo_aleatorio: str
	digito_verificador: str


def _exigir(condicao: bool, mensagem: str, campo: str) -> None:
	if not condicao:
		raise IdentificadorInvalido(mensagem, campo)


def _exigir_digitos(valor: str, quantidade: int, rotulo: str, campo: str) -> None:
	_exigir(
		bool(re.fullmatch(rf"[0-9]{{{quantidade}}}", valor or "")),
		f"{rotulo} deve ter {quantidade} dígito(s), recebido {valor!r}",
		campo,
	)


def _exigir_municipio(codigo: str) -> None:
	_exigir(
		bool(_MUNICIPIO.fullmatch(codigo or "")),
		f"código do município deve ter 7 dígitos, recebido {codigo!r}",
		"codigo_municipio",
	)


def _exigir_tipo(tipo_inscricao: str) -> None:
	_exigir(
		tipo_inscricao in TIPOS_INSCRICAO,
		f"tipo de inscrição deve ser um de {TIPOS_INSCRICAO}, recebido {tipo_inscricao!r}",
		"tipo_inscricao",
	)


def _inscricao_em_14(inscricao: str, tipo_inscricao: str, leiaute: LeiauteNfse) -> str:
	"""Normaliza a inscrição federal para as 14 posições do identificador.

	A conferência é do formato **por tipo**, não um `rjust(14)` que aceitaria qualquer coisa
	curta.
	"""
	_exigir_tipo(tipo_inscricao)
	limpa = limpar(inscricao)

	if tipo_inscricao == TIPO_INSCRICAO_CPF:
		_exigir(
			bool(_CPF.fullmatch(limpa)),
			f"CPF deve ter 11 dígitos, recebido {inscricao!r}",
			"inscricao_federal",
		)
	else:
		_exigir(
			bool(_REGRAS[leiaute].cnpj.fullmatch(limpa)),
			f"CNPJ inválido para o leiaute {leiaute.value}: {inscricao!r}. São 14 posições, e letras só a partir do 1.02",
			"inscricao_federal",
		)

	return limpa.rjust(14, "0")


def _inscricao_lida(posicoes: str, tipo_inscricao: str) -> str:
	"""O inverso de `_inscricao_em_14`: devolve o CPF sem os três zeros da posição."""
	_exigir_tipo(tipo_inscricao)

	if tipo_inscricao == TIPO_INSCRICAO_CNPJ:
		return posicoes

	_exigir(
		posicoes.startswith("000") and bool(_CPF.fullmatch(posicoes[3:])),
		f"CPF no identificador deve vir completado com 000 à esquerda, recebido {posicoes!r}",
		"inscricao_federal",
	)

	return posicoes[3:]


def _serie_em_5(serie: str, leiaute: LeiauteNfse, campo: str) -> str:
	limpa = (serie or "").strip()
	_exigir(
		bool(_REGRAS[leiaute].serie.fullmatch(limpa)),
		f"série da DPS inválida para o leiaute {leiaute.value}: {serie!r}. "
		"São de 1 a 5 dígitos, e até 89999 a partir do 1.02",
		campo,
	)

	return limpa.rjust(5, "0")


def serie_do_aplicativo(serie: str) -> str:
	"""A série da DPS emitida por este app, sem zeros à esquerda; recusa a que está fora da faixa.

	Tirar os zeros não é estética: a numeração é controlada por série, e `1` e `00001` são a mesma
	série para a Sefin. Guardadas como duas, repetiriam o número da DPS.
	"""
	limpa = (serie or "").strip()
	_exigir(
		bool(re.fullmatch(r"[0-9]{1,5}", limpa)) and 1 <= int(limpa) <= SERIE_MAXIMA_DO_APLICATIVO,
		f"a série da DPS deve ser um número de 1 a {SERIE_MAXIMA_DO_APLICATIVO}, recebido {serie!r}",
		"serie",
	)

	return str(int(limpa))


def _numero_sem_enchimento(numero: str, largura: int, padrao: re.Pattern, rotulo: str) -> str:
	"""Tira os zeros de enchimento posicional e confere o número contra o leiaute.

	Existe por causa de um ciclo que não fechava: `ler_identificador_dps` devolve o número
	**como está no identificador** — com zeros à esquerda —, e remontar a partir dele falhava,
	porque `TSNumDPS` recusa número começado em zero. Montar → ler → montar tem de dar no
	mesmo identificador; se não dá, um dos dois lados mente.

	O que **não** se aceita é um número que seja só zeros: ali não há enchimento a tirar, e
	o documento não teria número nenhum.
	"""
	digitos = (numero or "").strip()

	_exigir(
		bool(re.fullmatch(r"[0-9]+", digitos)),
		f"{rotulo} deve conter apenas dígitos, recebido {numero!r}",
		"numero",
	)

	essencial = digitos.lstrip("0")

	_exigir(bool(essencial), f"{rotulo} não pode ser zero", "numero")
	_exigir(
		bool(padrao.fullmatch(essencial)),
		f"{rotulo} admite de 1 a {largura} dígitos, recebido {numero!r}",
		"numero",
	)

	return essencial.rjust(largura, "0")


def _conferir_montado(corpo: str, padrao: re.Pattern) -> None:
	"""Pós-condição: o leiaute é posicional, e um campo fora de largura desloca todos os
	seguintes sem que nada mais acuse. Falhar aqui é falhar antes de transmitir."""
	_exigir(bool(padrao.fullmatch(corpo)), f"identificador montado fora do padrão do leiaute: {corpo!r}", "")


def montar_identificador_dps(
	codigo_municipio: str,
	tipo_inscricao: str,
	inscricao_federal: str,
	serie: str,
	numero: str,
	*,
	leiaute: LeiauteNfse,
) -> str:
	"""Monta o `Id` da DPS — o valor do atributo `Id` de `infDPS`, com o prefixo `DPS`.

	Série e número são normalizados com zeros à esquerda para as larguras do leiaute (5 e
	15). Zeros à esquerda são a causa mais comum de identificador recusado, porque planilha
	e banco os removem — mesma razão de `chave_acesso.montar_chave` normalizar.
	"""
	_exigir_municipio(codigo_municipio)
	inscricao = _inscricao_em_14(inscricao_federal, tipo_inscricao, leiaute)
	serie_posicional = _serie_em_5(serie, leiaute, "serie")
	numero_posicional = _numero_sem_enchimento(numero, 15, _NUMERO_DPS, "número da DPS")

	corpo = f"{codigo_municipio}{tipo_inscricao}{inscricao}{serie_posicional}{numero_posicional}"
	_conferir_montado(corpo, _REGRAS[leiaute].id_dps)

	return f"{PREFIXO_DPS}{corpo}"


def montar_identificador_nfse(
	codigo_municipio: str,
	ambiente_gerador: str,
	tipo_inscricao: str,
	inscricao_federal: str,
	numero: str,
	ano_mes: str,
	codigo_aleatorio: str,
	digito_verificador: str,
	serie_dps: str = "",
	*,
	leiaute: LeiauteNfse,
) -> str:
	"""Monta o `Id` da NFS-e, com o prefixo `NFS`.

	`codigo_aleatorio` tem 9 dígitos no 1.01 e 4 posições alfanuméricas no 1.02, que exige
	também a `serie_dps`; no 1.01 a chave não a carrega, e informá-la é erro.

	⚠️ **O dígito verificador é exigido, não calculado** — ver a docstring do módulo. Serve,
	portanto, para **remontar e conferir** um identificador recebido, não para inventar um:
	quem gera NFS-e é a Sefin, não o contribuinte.
	"""
	regras = _REGRAS[leiaute]

	_exigir_municipio(codigo_municipio)
	_exigir_digitos(ambiente_gerador, 1, "ambiente gerador", "ambiente_gerador")
	inscricao = _inscricao_em_14(inscricao_federal, tipo_inscricao, leiaute)
	numero_posicional = _numero_sem_enchimento(numero, 13, _NUMERO_NFSE, "número da NFS-e")
	_exigir_digitos(ano_mes, 4, "ano/mês (AAMM)", "ano_mes")

	if regras.serie_na_nfse:
		serie_posicional = _serie_em_5(serie_dps, leiaute, "serie_dps")
	else:
		_exigir(not serie_dps, f"a chave do leiaute {leiaute.value} não carrega a série da DPS", "serie_dps")
		serie_posicional = ""

	_exigir(
		bool(regras.codigo_aleatorio.fullmatch(codigo_aleatorio or "")),
		f"código aleatório inválido para o leiaute {leiaute.value}: {codigo_aleatorio!r}. "
		"São 9 dígitos no 1.01 e 4 posições de dígitos ou letras maiúsculas no 1.02",
		"codigo_aleatorio",
	)
	_exigir_digitos(digito_verificador, 1, "dígito verificador", "digito_verificador")

	corpo = (
		f"{codigo_municipio}{ambiente_gerador}{tipo_inscricao}{inscricao}"
		f"{numero_posicional}{ano_mes}{serie_posicional}{codigo_aleatorio}{digito_verificador}"
	)
	_conferir_montado(corpo, regras.id_nfse)

	return f"{PREFIXO_NFSE}{corpo}"


def _corpo(identificador: str, prefixo: str, padrao: re.Pattern, leiaute: LeiauteNfse) -> str:
	corpo = (identificador or "").strip().upper().removeprefix(prefixo)

	_exigir(
		bool(padrao.fullmatch(corpo)),
		f"identificador fora do padrão {prefixo} do leiaute {leiaute.value}: {identificador!r}",
		"identificador",
	)

	return corpo


def ler_identificador_dps(identificador: str, *, leiaute: LeiauteNfse) -> IdentificadorDps:
	"""Decompõe um `Id` de DPS nos campos do leiaute.

	Aceita com ou sem o prefixo `DPS`: quem lê um XML recebe com prefixo, quem lê um
	relatório costuma receber sem.
	"""
	corpo = _corpo(identificador, PREFIXO_DPS, _REGRAS[leiaute].id_dps, leiaute)

	return IdentificadorDps(
		codigo_municipio=corpo[0:7],
		tipo_inscricao=corpo[7:8],
		inscricao_federal=_inscricao_lida(corpo[8:22], corpo[7:8]),
		serie=corpo[22:27],
		numero=corpo[27:42],
	)


def ler_identificador_nfse(identificador: str, *, leiaute: LeiauteNfse) -> IdentificadorNfse:
	"""Decompõe um `Id` ou uma chave de acesso de NFS-e (a chave é o `Id` sem o prefixo).

	Não confere o dígito verificador — ver a docstring do módulo.
	"""
	regras = _REGRAS[leiaute]
	corpo = _corpo(identificador, PREFIXO_NFSE, regras.id_nfse, leiaute)
	inicio_do_codigo = 45 if regras.serie_na_nfse else 40

	return IdentificadorNfse(
		codigo_municipio=corpo[0:7],
		ambiente_gerador=corpo[7:8],
		tipo_inscricao=corpo[8:9],
		inscricao_federal=_inscricao_lida(corpo[9:23], corpo[8:9]),
		numero=corpo[23:36],
		ano_mes=corpo[36:40],
		serie_dps=corpo[40:inicio_do_codigo],
		codigo_aleatorio=corpo[inicio_do_codigo:49],
		digito_verificador=corpo[49:50],
	)
