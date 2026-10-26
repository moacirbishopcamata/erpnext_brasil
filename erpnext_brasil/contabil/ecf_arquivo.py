# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ECF: o arquivo de **importação** para o PVA — Bloco 0, `C` e `E` vazios, Bloco 9.

Fonte e confiança
-----------------
Manual de Orientação do Leiaute 12 da ECF (maio/2026), lido do portal oficial (`docs/ecf-fontes.md`):
tabela de registros 4.2 (p. 42-57), formato do arquivo 2.2 e 2.3 (p. 31-33), Bloco 9 (p. 614-617).

Por que só isto
---------------
Na entrada (arquivo importado), só `0000`, `0001`, `0010`, `0020`, `0030`, `0990`, `C001`, `E001` e o Bloco 9
são obrigatórios; os Blocos J a Y são facultativos (p. 43-57). "O bloco C não é preenchido pela empresa. O
sistema preencherá o bloco C no momento da recuperação das [ECD]" (p. 108); o Bloco E idem (p. 121). O manual
manda ainda **não** incluir `L100`/`L300`/`P100`/`P150`/`U100`/`U150` no arquivo de quem recupera a ECD
(seção 1.12, p. 16). Este módulo, portanto, não apura nada: monta o que o PVA pede e deixa o cálculo para ele.

`C001`/`C990` e `E001`/`E990` saem com `IND_DAD` = `1` (sem dados informados): o PVA os preenche.

O Bloco 9 não é passado, é calculado
------------------------------------
Cada `9900` conta um tipo de registro, **inclusive o próprio `9900`** (p. 615); `9990` conta as linhas do
Bloco 9; `9999` conta as do arquivo. Tudo é derivado das linhas montadas, nunca informado: não há como passar
um número errado.

Uma escolha que o texto do manual não declara, mas o exemplo fecha: o `9990` conta o Bloco 9 **inclusive o
`9999`**? O texto só diz "quantidade total de registros do Bloco 9". Os exemplos do manual dão
`|9900|9900|43|||` (43 linhas `9900`) e `|9990|46|`: 1 (`9001`) + 43 + 1 (`9990`) + 1 (`9999`) = 46; sem o
`9999` seriam 45. Segue-se o exemplo. A EFD deste projeto (`efd_bloco_9.py`) adota a convenção oposta, e
nenhuma das duas foi confrontada com o PVA: **validar no PVA** antes de uso real.

Formato (p. 31-33)
------------------
Texto ISO‑8859‑1; cada registro numa linha que começa e termina em `|`; **CR LF ao fim de todas as linhas**,
inclusive a última. `serializar_arquivo_ecf` produz esse texto e `codificar_arquivo_ecf` o converte para
bytes, recusando o que o Latin‑1 não representa em vez de trocar. (A EFD junta com `\\n`; a ECF não, e as duas
serializações não se misturam.)
"""

from collections import Counter

from erpnext_brasil.contabil.ecf_aplicabilidade import exigir_suportada
from erpnext_brasil.contabil.ecf_bloco_0 import (
	QUALIFICACAO_CONTADOR,
	DadosCadastrais,
	IdentificacaoEcf,
	SignatarioEcf,
	montar_0000,
	montar_0001,
	montar_0030,
	montar_0930,
	montar_0990,
)
from erpnext_brasil.contabil.ecf_campos import EcfInvalida
from erpnext_brasil.contabil.ecf_parametros import (
	Parametros0010,
	Parametros0020,
	Programas0021,
	montar_parametros,
)
from erpnext_brasil.contabil.sped_texto import montar_linha

__all__ = [
	"LAYOUT",
	"codificar_arquivo_ecf",
	"montar_arquivo_ecf",
	"montar_bloco_0",
	"serializar_arquivo_ecf",
	"validar_estrutura",
	"validar_signatarios",
]

FIM_DE_LINHA = "\r\n"
"""CR LF ao fim de todas as linhas (p. 31)."""

_REGISTROS_DO_BLOCO_9 = ("9001", "9990", "9999", "9900")
"""Ordem dos tipos no `9900` depois dos demais, como no exemplo do manual (p. 616); `9900` por último."""

LAYOUT: dict[str, tuple[str, ...]] = {
	"0000": (
		"REG", "NOME_ESC", "COD_VER", "CNPJ", "NOME", "IND_SIT_INI_PER", "SIT_ESPECIAL", "PAT_REMAN_CIS",
		"DT_SIT_ESP", "DT_INI", "DT_FIN", "RETIFICADORA", "NUM_REC", "TIP_ECF", "COD_SCP",
	),
	"0001": ("REG", "IND_DAD"),
	"0010": (
		"REG", "HASH_ECF_ANTERIOR", "OPT_REFIS", "FORMA_TRIB", "FORMA_APUR", "COD_QUALIF_PJ", "FORMA_TRIB_PER",
		"MES_BAL_RED", "TIP_ESC_PRE", "TIP_ENT", "FORMA_APUR_I", "APUR_CSLL", "IND_REC_RECEITA",
	),
	"0020": (
		"REG", "IND_ALIQ_CSLL", "IND_QTE_SCP", "IND_ADM_FUN_CLU", "IND_PART_CONS", "IND_OP_EXT", "IND_OP_VINC",
		"IND_PJ_ENQUAD", "IND_PART_EXT", "IND_ATIV_RURAL", "IND_LUC_EXP", "IND_RED_ISEN", "IND_FIN",
		"IND_PART_COLIG", "IND_REC_EXT", "IND_ATIV_EXT", "IND_PGTO_EXT", "IND_E-COM_TI", "IND_ROY_REC",
		"IND_ROY_PAG", "IND_REND_SERV", "IND_PGTO_REM", "IND_INOV_TEC", "IND_CAP_INF", "IND_PJ_HAB",
		"IND_POLO_AM", "IND_ZON_EXP", "IND_AREA_COM", "IND_PAIS_A_PAIS", "IND_DEREX", "POSSUI_CEBAS", "CEBAS",
	),
	"0021": (
		"REG", "IND_REPES", "IND_RECAP", "IND_PADIS", "IND_REIDI", "IND_RECINE", "IND_RETID", "IND_OLEO_BUNKER",
		"IND_REPORTO", "IND_RET_II", "IND_RET_PMCMV", "IND_RET_EEI", "IND_EBAS", "IND_REPETRO_INDUSTRIALIZACAO",
		"IND_REPETRO_NACIONAL", "IND_REPETRO_PERMANENTE", "IND_REPETRO_TEMPORARIO", "IND_REDATA",
	),
	"0030": (
		"REG", "COD_NAT", "CNAE_FISCAL", "ENDERECO", "NUM", "COMPL", "BAIRRO", "UF", "COD_MUN", "CEP", "NUM_TEL",
		"EMAIL",
	),
	"0930": ("REG", "IDENT_NOM", "IDENT_CPF_CNPJ", "IDENT_QUALIF", "IND_CRC", "EMAIL", "FONE"),
	"0990": ("REG", "QTD_LIN"),
	"C001": ("REG", "IND_DAD"),
	"C990": ("REG", "QTD_LIN"),
	"E001": ("REG", "IND_DAD"),
	"E990": ("REG", "QTD_LIN"),
	"9001": ("REG", "IND_DAD"),
	"9900": ("REG", "REG_BLC", "QTD_REG_BLC", "VERSAO", "ID_TAB_DIN"),
	"9990": ("REG", "QTD_LIN"),
	"9999": ("REG", "QTD_LIN"),
}  # fmt: skip
"""Os campos de cada registro do arquivo mínimo, na ordem do manual — lidos do manual, não dos `montar_*`.

Os testes cruzam este dicionário com o que cada `montar_*` produz: se um dos dois divergir do outro, falha.
"""

_BLOCO_DE_ABERTURA = {"C": ("C001", "C990"), "E": ("E001", "E990")}


def validar_signatarios(
	signatarios: tuple[SignatarioEcf, ...], tributacao: str, tipo_escrituracao: str
) -> None:
	"""`REGRA_OCORRENCIA_0930` e `REGRA_OBRIGATORIO_ASSIN_CONTADOR` (p. 105)."""
	if not signatarios:
		return

	if len(signatarios) > 2:
		raise EcfInvalida(
			f"o registro 0930 tem no máximo 2 ocorrências, recebidas {len(signatarios)}", "signatarios"
		)

	contadores = sum(1 for s in signatarios if s.qualificacao == QUALIFICACAO_CONTADOR)
	outros = len(signatarios) - contadores
	sem_contador = tributacao in ("8", "9") and tipo_escrituracao != "C"

	if outros < 1:
		raise EcfInvalida(
			"falta o signatário representante da pessoa jurídica (qualificação diferente de 900)",
			"signatarios",
			ausente=True,
		)

	if contadores < 1 and not sem_contador:
		raise EcfInvalida(
			"falta o signatário contador (qualificação 900); só a imune ou isenta que não entrega ECD "
			"dispensa a assinatura do contador (p. 104)",
			"signatarios",
			ausente=True,
		)


def montar_bloco_0(
	identificacao: IdentificacaoEcf,
	p10: Parametros0010,
	p20: Parametros0020,
	cadastro: DadosCadastrais,
	p21: Programas0021 | None = None,
	signatarios: tuple[SignatarioEcf, ...] = (),
) -> list[dict]:
	"""O Bloco 0 completo e validado em conjunto: `0000` a `0990`, com a contagem do `0990` derivada."""
	exigir_suportada(identificacao.tipo_ecf, p10.forma_tributacao)

	zero_zero_zero_zero = montar_0000(identificacao)
	parametros = montar_parametros(
		p10, p20, p21, identificacao.tipo_ecf, identificacao.data_inicio, identificacao.data_fim
	)
	validar_signatarios(signatarios, p10.forma_tributacao, parametros[0]["TIP_ESC_PRE"])

	linhas = [
		zero_zero_zero_zero,
		montar_0001(tem_dados=True),
		*parametros,
		montar_0030(cadastro),
		*(montar_0930(s) for s in signatarios),
	]

	return [*linhas, montar_0990(len(linhas) + 1)]


def montar_bloco_9(linhas: list[dict]) -> list[dict]:
	"""`9001`, os `9900`, `9990` e `9999`, tudo derivado de `linhas` (que não pode conter registros do Bloco 9)."""
	presentes = [linha["REG"] for linha in linhas]

	if any(reg.startswith("9") for reg in presentes):
		raise EcfInvalida(
			"o Bloco 9 é calculado, não informado: as linhas já trazem registros do Bloco 9", "bloco_9"
		)

	tipos = list(dict.fromkeys(presentes)) + list(_REGISTROS_DO_BLOCO_9)
	contagem = Counter(presentes)
	contagem.update({"9001": 1, "9990": 1, "9999": 1, "9900": len(tipos)})

	nove_nove_zero_zero = [
		{"REG": "9900", "REG_BLC": tipo, "QTD_REG_BLC": str(contagem[tipo]), "VERSAO": "", "ID_TAB_DIN": ""}
		for tipo in tipos
	]
	bloco = [{"REG": "9001", "IND_DAD": "0"}, *nove_nove_zero_zero]
	# O 9990 conta o Bloco 9 inteiro, inclusive ele mesmo e o 9999 (ver a docstring do módulo).
	bloco.append({"REG": "9990", "QTD_LIN": str(len(bloco) + 2)})
	total = len(linhas) + len(bloco) + 1
	bloco.append({"REG": "9999", "QTD_LIN": str(total)})

	return bloco


def montar_arquivo_ecf(bloco_0: list[dict]) -> list[dict]:
	"""O arquivo de importação inteiro: Bloco 0, `C` e `E` vazios, Bloco 9.

	`bloco_0` vem de `montar_bloco_0`. A ordem é a dos blocos (0, C, E, 9) e o `9` conta os demais.
	"""
	if not bloco_0 or bloco_0[0]["REG"] != "0000" or bloco_0[-1]["REG"] != "0990":
		raise EcfInvalida("o Bloco 0 deve começar em 0000 e terminar em 0990", "bloco_0")

	if any(not linha["REG"].startswith("0") for linha in bloco_0):
		raise EcfInvalida("o Bloco 0 só aceita registros 0xxx", "bloco_0")

	corpo = [*bloco_0]

	for abertura, encerramento in _BLOCO_DE_ABERTURA.values():
		corpo.append({"REG": abertura, "IND_DAD": "1"})
		corpo.append({"REG": encerramento, "QTD_LIN": "2"})

	return [*corpo, *montar_bloco_9(corpo)]


def validar_estrutura(linhas: list[dict]) -> None:
	"""Confere cada linha contra `LAYOUT`: registro conhecido, campos na ordem do manual, nem a mais nem a menos."""
	problemas = []

	for numero, linha in enumerate(linhas, start=1):
		reg = linha.get("REG")
		esperado = LAYOUT.get(reg)

		if esperado is None:
			problemas.append(f"linha {numero}: registro {reg!r} fora do arquivo mínimo de importação")
		elif tuple(linha) != esperado:
			faltam = [c for c in esperado if c not in linha]
			sobram = [c for c in linha if c not in esperado]
			problemas.append(
				f"linha {numero} ({reg}): campos fora do layout do manual"
				+ (f"; faltam {faltam}" if faltam else "")
				+ (f"; sobram {sobram}" if sobram else "")
				+ ("" if faltam or sobram else "; a ordem difere")
			)

	if problemas:
		raise EcfInvalida("; ".join(problemas), "estrutura")


def serializar_arquivo_ecf(linhas: list[dict]) -> str:
	"""O texto do arquivo: uma linha por registro, **CR LF ao fim de todas**, inclusive a última (p. 31)."""
	return "".join(montar_linha(linha) + FIM_DE_LINHA for linha in linhas)


def codificar_arquivo_ecf(texto: str) -> bytes:
	"""O arquivo em bytes ISO‑8859‑1; recusa o caractere sem representação em vez de trocá-lo."""
	try:
		return texto.encode("latin-1")
	except UnicodeEncodeError as e:
		raise EcfInvalida(
			f"o caractere {texto[e.start]!r} não existe em ISO-8859-1 (posição {e.start}); o arquivo da ECF não "
			"o representa",
			"codificacao",
		) from e
