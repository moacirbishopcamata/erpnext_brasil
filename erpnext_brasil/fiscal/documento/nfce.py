# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a NFC-e (modelo 65) exige além da NF-e, conferido **antes** de transmitir.

As duas dividem o leiaute (`nfe.montar_infnfe`); o que muda é o que a nota do consumidor não pode ser. Conferir aqui
evita consumir número da série e uma requisição à SEFAZ para descobrir uma recusa certa.

Fontes
------
Ajuste SINIEF 19/16, texto consolidado no portal do CONFAZ, lido em 2026-12-22:

- cláusula quarta, VII: destinatário identificado por CNPJ ou CPF a partir de R$ 10.000,00, ou quando ele pedir. A
  redação do Ajuste 11/25, que tirava o CNPJ, ficou **sem efeitos** (revogada pelo Ajuste 12/26);
- cláusula quarta, § 4º: vedada a partir de R$ 200.000,00, caso em que a NF-e é obrigatória;
- cláusula quarta, § 5º: a UF pode **reduzir** os dois valores. Limite menor não é conhecido aqui: a SEFAZ recusa (750).

Regras de validação do MOC, Anexo I, conferidas em bases de conhecimento de emissores (Oobj, Linx, NCM Buscador), e não
no texto oficial, que o portal nacional não entrega às ferramentas: 706, 707, 709, 715, 716, 717, 753, 789, 865, 866 e
391 (cartão sem o grupo `card`).

O que fica de fora
------------------
- **Entrega em domicílio** (`indPres=4`): exige endereço e admite frete. Recusada por ora; a venda sai em NF-e.
- **CFOP permitido** (725): só se confere que é interno. A lista encontrada é de 2015. Recusar por uma lista velha barraria venda legítima, então
  quem responde é a SEFAZ.
"""

from decimal import Decimal

from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE, NFeInvalida

__all__ = ["LIMITE_DA_NFCE", "LIMITE_SEM_IDENTIFICACAO", "conferir_nfce"]

LIMITE_SEM_IDENTIFICACAO = Decimal("10000.00")
LIMITE_DA_NFCE = Decimal("200000.00")

NAO_CONTRIBUINTE = "9"
SEM_FRETE = "9"

_VALORES_FIXOS_DO_IDE = (
	("mod", MODELO_NFCE, "o modelo"),
	("tpNF", "1", "só operação de saída (706)"),
	("idDest", "1", "só operação dentro do estado (707)"),
	("tpImp", "4", "o formato de impressão do cupom (709)"),
	("finNFe", "1", "só finalidade normal (715)"),
	("indFinal", "1", "só venda a consumidor final (716)"),
	("indPres", "1", "só venda presencial (717)"),
)


def conferir_nfce(arvore: dict) -> None:
	"""Recusa a árvore `NFe` que a SEFAZ rejeitaria como NFC-e. Não devolve nem altera nada."""
	inf = arvore["NFe"]["infNFe"]

	for tag, esperado, motivo in _VALORES_FIXOS_DO_IDE:
		if inf["ide"][tag] != esperado:
			raise NFeInvalida(f"NFC-e exige {tag}={esperado}: {motivo}; recebido {inf['ide'][tag]!r}", tag)

	total = Decimal(inf["total"]["ICMSTot"]["vNF"])
	_conferir_destinatario(inf.get("dest"), total)

	if inf["transp"]["modFrete"] != SEM_FRETE:
		raise NFeInvalida("NFC-e no balcão não tem frete (753). Com entrega, emita NF-e.", "modFrete")

	_conferir_cfop(inf["det"])
	_conferir_pagamento(inf["pag"], total)


def _conferir_cfop(itens: list[dict]) -> None:
	"""Só o grupo 5 (saída interna): é consequência de `idDest=1`, e vale para qualquer versão da lista da 725."""
	for item in itens:
		cfop = item["prod"]["CFOP"]

		if not cfop.startswith("5"):
			raise NFeInvalida(
				f"NFC-e não aceita o CFOP {cfop}, que não é de venda dentro do estado. Se o cliente é de outro estado, "
				"emita NF-e.",
				"CFOP",
			)


def _conferir_destinatario(dest: dict | None, total: Decimal) -> None:
	if total >= LIMITE_DA_NFCE:
		raise NFeInvalida(
			f"Venda de R$ {total} não pode sair em NFC-e: a partir de R$ {LIMITE_DA_NFCE} a NF-e é obrigatória",
			"vNF",
		)

	if dest is None:
		if total >= LIMITE_SEM_IDENTIFICACAO:
			raise NFeInvalida(
				f"Venda de R$ {total} exige CPF ou CNPJ do consumidor: a identificação é obrigatória a partir de "
				f"R$ {LIMITE_SEM_IDENTIFICACAO}",
				"dest",
			)

		return

	if dest["indIEDest"] != NAO_CONTRIBUINTE:
		raise NFeInvalida("NFC-e não atende contribuinte do ICMS (789). Emita NF-e.", "indIEDest")


def _conferir_pagamento(pag: dict, total: Decimal) -> None:
	"""`vTroco` = soma de `vPag` − `vNF`. Abaixo é a rejeição 865; acima sem troco, a 866."""
	pago = sum((Decimal(forma["vPag"]) for forma in pag["detPag"]), Decimal(0))
	troco = Decimal(pag.get("vTroco", "0"))

	if pago - troco != total:
		raise NFeInvalida(
			f"Os pagamentos (R$ {pago}, troco R$ {troco}) não fecham com o total da NFC-e (R$ {total}). "
			"Venda a prazo ou com total arredondado não é atendida pela NFC-e deste app.",
			"pag",
		)
