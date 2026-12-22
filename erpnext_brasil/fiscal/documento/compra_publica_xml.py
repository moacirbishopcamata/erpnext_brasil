# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os grupos da NF-e próprios da venda a ente público.

Posições conferidas em `leiauteNFe_v4.00.xsd` e `DFeTiposBasicos_v1.00.xsd` (PL_010):

- `ide/gCompraGov`: último grupo do `ide` que este app usa;
- `gRed` antes do valor e `gTribCompraGov` no fim de `gIBSCBS`, em cada item;
- `total/retTrib`: entre `ICMSTot` e `IBSCBSTot`;
- `compra`: depois de `infAdic`, com `xNEmp` (22), `xPed` (60) e `xCont` (60).
"""

from decimal import Decimal

from erpnext_brasil.fiscal.documento.chave_acesso import calcular_dv
from erpnext_brasil.fiscal.impostos.compra_publica import CompraPublica, ResultadoCompraPublica

__all__ = ["detalhar_item", "grupo_compra", "grupo_compra_governamental", "grupo_retencao"]

TAMANHOS_DA_COMPRA = {"xNEmp": 22, "xPed": 60, "xCont": 60}


def _percentual(fracao: Decimal) -> str:
	return f"{fracao * 100:.4f}"


def _valor(quantia: Decimal) -> str:
	return f"{quantia:.2f}"


def _conferir_chave(chave: str, cnpj_emitente: str) -> None:
	"""Regras BB05-60 a BB05-180, no que dá para saber sem consultar a SEFAZ."""
	if len(chave) != 44 or calcular_dv(chave[:-1]) != chave[-1]:
		raise ValueError(f"Chave de NF-e anterior inválida: {chave!r}")

	if chave[20:22] != "55":
		raise ValueError("A NF-e anterior da compra pública tem de ser modelo 55")

	if chave[6:14] != cnpj_emitente[:8]:
		raise ValueError("A NF-e anterior da compra pública tem de ser do mesmo emitente (raiz do CNPJ)")


def grupo_compra_governamental(compra: CompraPublica, redutor: Decimal, cnpj_emitente: str) -> dict:
	"""`gCompraGov`: quem compra, o redutor e a relação entre fornecimento e pagamento."""
	chaves = compra.documentos_anteriores

	for chave in chaves:
		_conferir_chave(chave, cnpj_emitente)

	if len(set(chaves)) != len(chaves):
		raise ValueError("NF-e anterior repetida na compra pública")

	grupo = {
		"tpEnteGov": compra.tipo_ente,
		"pRedutor": _percentual(redutor),
		"tpOperGov": compra.operacao,
	}

	return {**grupo, "refDFeAnt": list(chaves)} if chaves else grupo


def detalhar_item(grupo: dict, resultado: ResultadoCompraPublica) -> dict:
	"""`gIBSCBS` com `gRed` em cada tributo e `gTribCompraGov` no fim."""
	detalhado = dict(grupo)

	for nome, efetiva in zip(("gIBSUF", "gIBSMun", "gCBS"), resultado.efetivas, strict=True):
		(tag_aliquota, aliquota), (tag_valor, montante) = grupo[nome].items()
		detalhado[nome] = {
			tag_aliquota: aliquota,
			"gRed": {"pRedAliq": _percentual(Decimal(0)), "pAliqEfet": _percentual(efetiva)},
			tag_valor: montante,
		}

	composicao = {}

	for sufixo, aliquota, montante in zip(
		("IBSUF", "IBSMun", "CBS"), resultado.originais, resultado.valores_originais, strict=True
	):
		composicao[f"pAliq{sufixo}"] = _percentual(aliquota)
		composicao[f"vTrib{sufixo}"] = _valor(montante)

	return {**detalhado, "gTribCompraGov": composicao}


def grupo_retencao(base: Decimal, ir: Decimal, csll: Decimal) -> dict | None:
	"""`retTrib`: a IN RFB 2.356/2026 (art. 21) manda a nota informar cada retenção."""
	grupo = {}

	if csll:
		grupo["vRetCSLL"] = _valor(csll)

	if ir:
		grupo["vBCIRRF"] = _valor(base)
		grupo["vIRRF"] = _valor(ir)

	return grupo or None


def grupo_compra(empenho: str = "", pedido: str = "", contrato: str = "") -> dict | None:
	"""`compra`: nota de empenho, pedido e contrato. Texto longo é recusado, nunca cortado."""
	grupo = {}

	for tag, texto in zip(TAMANHOS_DA_COMPRA, (empenho, pedido, contrato), strict=True):
		texto = str(texto or "").strip()

		if len(texto) > TAMANHOS_DA_COMPRA[tag]:
			raise ValueError(f"{tag} aceita até {TAMANHOS_DA_COMPRA[tag]} caracteres, recebido {len(texto)}")

		if texto:
			grupo[tag] = texto

	return grupo or None
