# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que não pode mudar ao gerar de novo a NFC-e rejeitada depois da contingência.

O consumidor já levou o cupom. O Ajuste SINIEF 19/16 (cláusula décima primeira, § 1º, III, "a"; lido no portal do CONFAZ
em 2026-12-22) manda gerar de novo o arquivo com a mesma numeração e série, sanando a irregularidade, desde que não se
alterem as variáveis que determinam o valor do imposto, os dados que mudem o remetente ou o destinatário e a data.

Aqui se comparam as duas notas e se dizem as diferenças proibidas. O resto (NCM, descrição, CST de mesmo valor,
inscrição estadual) é o que se corrige.
"""

__all__ = ["mudancas_proibidas"]

_VARIAVEIS_DO_ITEM = (
	"cProd",
	"qCom",
	"vUnCom",
	"qTrib",
	"vUnTrib",
	"vProd",
	"vFrete",
	"vSeg",
	"vDesc",
	"vOutro",
)
_TRIBUTOS_COM_GRUPO_POR_CST = ("ICMS", "IPI", "PIS", "COFINS")


def _documento(parte: dict | None) -> str:
	"""CPF ou CNPJ de quem emite ou recebe. Consumidor não identificado é vazio, e identificá-lo depois o muda."""
	parte = parte or {}

	return str(parte.get("CNPJ") or parte.get("CPF") or parte.get("idEstrangeiro") or "")


def _valores_do_imposto(grupo: dict, caminho: tuple[str, ...] = ()) -> dict[tuple[str, ...], str]:
	"""Bases, alíquotas, reduções e valores diferentes de zero, pelo caminho da tag.

	O grupo do CST (`ICMS00`, `ICMS40`, `PISAliq`...) não entra no caminho: trocar o CST é permitido se nenhum número
	mudar.
	"""
	valores: dict[tuple[str, ...], str] = {}

	for tag, conteudo in grupo.items():
		if isinstance(conteudo, dict):
			grupo_do_cst = caminho and caminho[-1] in _TRIBUTOS_COM_GRUPO_POR_CST
			valores.update(_valores_do_imposto(conteudo, caminho if grupo_do_cst else (*caminho, tag)))
		elif tag[0] in "vpq" and float(conteudo or 0):
			valores[(*caminho, tag)] = str(conteudo)

	return valores


def _comparaveis(nota: dict) -> dict[str, object]:
	inf = nota["NFe"]["infNFe"]
	fatos = {
		"a chave de acesso": inf["@Id"],
		"a data de emissão": inf["ide"]["dhEmi"],
		"o emitente": _documento(inf["emit"]),
		"o destinatário": _documento(inf.get("dest")),
		"a quantidade de itens": len(inf["det"]),
		"os totais": _valores_do_imposto(inf["total"]),
	}

	for numero, item in enumerate(inf["det"], 1):
		produto = item["prod"]
		fatos[f"o produto, a quantidade ou o valor do item {numero}"] = {
			tag: str(produto[tag]) for tag in _VARIAVEIS_DO_ITEM if tag in produto
		}
		fatos[f"o imposto do item {numero}"] = _valores_do_imposto(item["imposto"])

	return fatos


def mudancas_proibidas(emitida: dict, nova: dict) -> list[str]:
	"""O que `nova` mudou e não podia, em palavras. Vazia, `nova` pode substituir `emitida`."""
	antes, depois = _comparaveis(emitida), _comparaveis(nova)

	return [fato for fato, valor in antes.items() if depois.get(fato) != valor]
