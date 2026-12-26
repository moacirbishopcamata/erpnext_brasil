# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os cadastros do Bloco 0 que o restante do arquivo cita: participantes (`0150`), unidades (`0190`) e itens (`0200`).

O guia exige os dois lados: todo código citado tem de estar no Bloco 0, e o Bloco 0 não pode trazer o que ninguém cita
("somente devem ser apresentados itens referenciados nos demais blocos"). Por isso as chaves saem dos registros já
montados, e não de uma segunda varredura dos documentos, que poderia discordar deles.

Fonte: Guia Prático EFD-ICMS/IPI 3.2.5, registros 0150, 0190 e 0200 (lido em 2026-12-24).

Funções puras: nenhuma dependência do Frappe.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from typing import TypeVar

from erpnext_brasil.contabil.efd_bloco_0 import (
	MAXIMO_DO_CODIGO,
	PERFIS_QUE_EXIGEM_CONTABILISTA,
	Contabilista,
	DadosComplementares,
	Identificacao,
	Item,
	Participante,
	montar_0000,
	montar_0001,
	montar_0002,
	montar_0005,
	montar_0100,
	montar_0150,
	montar_0190,
	montar_0200,
	montar_0990,
)
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido
from erpnext_brasil.fiscal.documento.texto import texto_livre

__all__ = [
	"Referencias",
	"codigo_do_participante",
	"montar_bloco_0",
	"referencias_dos_blocos",
	"reunir",
	"tabela_de_unidades",
	"texto_do_cadastro",
]

T = TypeVar("T")

_CAMPOS_DE_ITEM = ("COD_ITEM", "COD_ITEM_ORI", "COD_ITEM_DEST", "COD_INS_SUBST")
"""Todo campo dos Blocos H e K que aponta para o `0200`: o `K220` cita dois itens na mesma linha."""

_TAMANHO_DO_CNPJ = 14
_TAMANHO_DO_RESUMO = 8


@dataclass(frozen=True)
class Referencias:
	"""Os códigos que os demais blocos citam e que o Bloco 0 precisa declarar."""

	participantes: frozenset[str]
	itens: frozenset[str]
	unidades: frozenset[str]


def referencias_dos_blocos(blocos: Iterable[list[dict]]) -> Referencias:
	"""O que os registros citam. Campo vazio não é citação: a NFC-e e a nota cancelada não têm participante."""
	registros = [registro for bloco in blocos for registro in bloco]

	def citados(*campos: str) -> frozenset[str]:
		return frozenset(registro[campo] for registro in registros for campo in campos if registro.get(campo))

	return Referencias(
		participantes=citados("COD_PART"), itens=citados(*_CAMPOS_DE_ITEM), unidades=citados("UNID")
	)


def texto_do_cadastro(valor, maximo: int | None = None) -> str:
	"""Texto descritivo em uma linha e sem `|`, que é o separador do arquivo: um nome com ele pararia a geração."""
	return texto_livre(str(valor or "").replace("|", " "))[:maximo].strip()


def codigo_do_participante(tipo: str, nome: str, documento: str) -> str:
	"""`COD_PART`: o CNPJ ou, sem ele, o nome do cadastro com a letra do tipo na frente.

	O código "deve ser único para o participante", e a mesma empresa costuma ser cliente e fornecedor: pelo CNPJ ela é
	uma só. O CPF não serve de chave, porque o guia prevê a mesma pessoa com mais de um endereço, um código para cada.

	Cliente e fornecedor podem ter o mesmo nome, daí a letra. O nome que não cabe no campo, ou que perderia algum
	caractere, leva um resumo dele no fim: só cortar juntaria dois cadastros parecidos num código só.
	"""
	if len(documento) == _TAMANHO_DO_CNPJ:
		return documento

	codigo = f"{tipo}-{nome}"
	limpo = texto_do_cadastro(codigo)

	if limpo == codigo and len(codigo) <= MAXIMO_DO_CODIGO:
		return codigo

	resumo = sha256(nome.encode()).hexdigest()[:_TAMANHO_DO_RESUMO]

	return f"{limpo[: MAXIMO_DO_CODIGO - _TAMANHO_DO_RESUMO - 1]}-{resumo}"


def tabela_de_unidades(pares: Iterable[tuple[str, str]]) -> dict[str, str]:
	"""`{código: nome}` das unidades. Dois nomes no mesmo código são recusados.

	O campo tem 6 posições: "Metro Cúbico" e "Metro Quadrado" sem símbolo viram os dois "Metro", e o arquivo declararia
	volume e área como a mesma unidade.
	"""
	tabela: dict[str, str] = {}

	for codigo, nome in pares:
		if tabela.setdefault(codigo, nome) != nome:
			raise EfdInvalido(
				f"as unidades {tabela[codigo]!r} e {nome!r} ficam com o mesmo código {codigo!r} no arquivo; "
				"preencha o símbolo no cadastro delas"
			)

	return tabela


def reunir(montagens: Iterable[tuple[str, Callable[[], T]]]) -> tuple[list[T], list[str]]:
	"""Executa cada montagem e separa o que saiu do que falta corrigir, dizendo onde.

	Parar no primeiro erro obrigaria a gerar o arquivo uma vez por item sem cadastro.
	"""
	prontos, faltas = [], []

	for onde, montar in montagens:
		try:
			prontos.append(montar())
		except EfdInvalido as erro:
			faltas.append(f"{onde}: {erro}")

	return prontos, faltas


def _conferir(registro: str, declarados: Iterable[str], citados: Iterable[str]) -> None:
	"""Pós-condição do bloco: cada código citado aparece uma vez, e nada além dele."""
	# `iter`: de um dicionário, o `Counter` tomaria os valores como contagem.
	contagem = Counter(iter(declarados))
	citados = set(citados)
	problemas = {
		"sem cadastro": citados - set(contagem),
		"não citados": set(contagem) - citados,
		"repetidos": {codigo for codigo, vezes in contagem.items() if vezes > 1},
	}
	achados = "; ".join(f"{tipo}: {sorted(codigos)}" for tipo, codigos in problemas.items() if codigos)

	if achados:
		raise EfdInvalido(f"o registro {registro} não corresponde ao que o arquivo cita: {achados}")


def montar_bloco_0(
	identificacao: Identificacao,
	complemento: DadosComplementares,
	contabilista: Contabilista | None,
	participantes: list[Participante],
	unidades: Mapping[str, str],
	itens: list[Item],
	citados: Referencias,
) -> list[dict]:
	"""O Bloco 0 na ordem do guia, conferido contra o que os demais blocos citam."""
	if contabilista is None and identificacao.perfil in PERFIS_QUE_EXIGEM_CONTABILISTA:
		raise EfdInvalido(f"o perfil {identificacao.perfil} exige o contabilista (registro 0100)")

	_conferir("0150", (p.codigo for p in participantes), citados.participantes)
	_conferir("0190", unidades, citados.unidades | {item.unidade_inventario for item in itens})
	_conferir("0200", (item.codigo for item in itens), citados.itens)

	linhas = [
		montar_0000(identificacao),
		montar_0001(tem_dados=True),
		*([montar_0002(classificacao)] if (classificacao := identificacao.classificacao_industrial) else []),
		montar_0005(complemento),
		*([montar_0100(contabilista)] if contabilista else []),
		*(montar_0150(p) for p in sorted(participantes, key=lambda p: p.codigo)),
		*(montar_0190(codigo, nome) for codigo, nome in sorted(unidades.items())),
		*(montar_0200(item) for item in sorted(itens, key=lambda item: item.codigo)),
	]

	return [*linhas, montar_0990(len(linhas) + 1)]
