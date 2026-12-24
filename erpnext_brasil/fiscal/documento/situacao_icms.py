# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Qual código do ICMS vai no item: CST ou CSOSN, conforme o regime de quem emite.

Confere antes de transmitir o que a SEFAZ recusaria com certeza. Só lê a linha; não escolhe tributação por ninguém.

Fontes
------
Regras do MOC, Anexo I, e da NT 2024.001 (MEI), lidas em 2026-12-22 em bases de emissores (Focus NFe, Oobj, Omie), e
não no texto oficial:

- 590 e 591: CRT 1 e 4 informam CSOSN; CRT 2 e 3, CST;
- 782: o MEI só usa 102, 300, 400 e 900 na NF-e, e 102 e 300 na NFC-e;
- 600 (NF-e) e 383 (NFC-e): a não contribuinte, só 102, 103, 300, 400 e 500. O 101 transfere crédito, que ele não tem.

O CSOSN 900 não se escolhe na linha, e por isso não aparece nas listas: só a devolução de compra o usa (`devolucao.py`).
"""

from erpnext_brasil.fiscal.documento.imposto_item import CSOSN_COM_CREDITO, ImpostoInvalido
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN, CRT_DO_MEI
from erpnext_brasil.fiscal.tributacao_padrao import problemas_do_icms

__all__ = ["origem_da_mercadoria", "situacao_do_icms"]

CSOSN_DO_MEI = ("102", "300", "400")
CSOSN_DO_MEI_NA_NFCE = ("102", "300")


def origem_da_mercadoria(linha: dict, item: dict) -> str:
	"""O dígito da origem: o gravado na linha ou, em documento anterior ao campo, o do cadastro. Vazio se não houver.

	As telas guardam "1 - Estrangeira..."; o leiaute quer só o dígito.
	"""
	rotulo = linha.get("br_origem_mercadoria") or item.get("br_origem_mercadoria") or ""

	return str(rotulo).strip()[:1]


def situacao_do_icms(linha: dict, crt: str, nao_contribuinte: bool, modelo: str, onde: str) -> dict:
	"""`{"cst_icms": ...}` ou `{"csosn": ...}`, pronto para `montar_imposto_item`."""
	cst = str(linha.get("br_cst_icms") or "").strip()
	csosn = str(linha.get("br_csosn") or "").strip()

	if crt not in CRT_COM_CSOSN:
		if csosn:
			raise ImpostoInvalido(f"CSOSN em {onde}, mas o regime da empresa pede CST", "br_csosn")

		if not cst:
			raise ImpostoInvalido(f"CST do ICMS é obrigatório na nota e está vazio em {onde}", "br_cst_icms")

		# No Simples não se confere: a apuração já ignora a alíquota da linha.
		problemas = problemas_do_icms(cst, linha.get("br_aliquota_icms"), linha.get("br_reducao_icms"))

		if problemas:
			raise ImpostoInvalido(f"{onde}: {'; '.join(problemas)}", "br_cst_icms")

		return {"cst_icms": cst}

	if cst:
		raise ImpostoInvalido(
			f"CST do ICMS em {onde}, mas empresa do Simples Nacional ou MEI informa CSOSN", "br_cst_icms"
		)

	if not csosn:
		raise ImpostoInvalido(f"CSOSN é obrigatório na nota e está vazio em {onde}", "br_csosn")

	if crt == CRT_DO_MEI:
		permitidos = CSOSN_DO_MEI_NA_NFCE if modelo == MODELO_NFCE else CSOSN_DO_MEI

		if csosn not in permitidos:
			raise ImpostoInvalido(
				f"CSOSN {csosn} em {onde}: o MEI só pode usar {', '.join(permitidos)} nesta nota", "br_csosn"
			)

	if csosn == CSOSN_COM_CREDITO and (nao_contribuinte or modelo == MODELO_NFCE):
		raise ImpostoInvalido(
			f"CSOSN 101 em {onde}: só contribuinte do ICMS aproveita o crédito; use 102", "br_csosn"
		)

	return {"csosn": csosn}
