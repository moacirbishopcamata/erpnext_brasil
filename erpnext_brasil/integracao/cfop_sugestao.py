# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Sugestão de CFOP em Pedidos de Compra/Venda e Subcontratação.

Fecha a lacuna registrada em `docs/pcp-estado.md`: `fiscal/cfop.py` já sabia
calcular o código certo, mas nenhum documento chamava. Este módulo é a costura —
lê `mesmo_estado` (comparando a UF da empresa com a da outra parte, reaproveitando
`integracao/party.uf_da_parte`) e a finalidade/produção-própria (campos novos no
`Item`, nunca inferidos de outro campo) e escreve o resultado como **sugestão**,
não como valor final.

Dois campos novos no `Item`, propositalmente separados de campos já existentes
------------------------------------------------------------------------------------------
`Item.producao_propria` (venda) e `Item.finalidade_compra` (compra) — nenhum dos
dois reaproveita `br_destinado_a_revenda`/`Operacao.destinado_a_industrializacao_
ou_comercio`, que decide uma coisa diferente (IPI na base do ICMS, consumo final ×
não consumo final). Ver `docs/pcp-estado.md` para o processo que evitou esse erro.

Por que "sugestão" nunca sobrescreve nada de errado aqui
------------------------------------------------------------------------
`br_cfop_sugerido` é um campo só de leitura, recalculado a cada `validate` — não
existe um "valor confirmado pelo usuário" para essa coluna, então recalcular
sempre é seguro (diferente de um campo que o usuário edita e salva, que uma
sugestão jamais deveria pisar). Sem dado suficiente (item sem `producao_propria`
marcado, ou sem `finalidade_compra` escolhida, ou UF que não pôde ser
determinada), o campo fica vazio — nunca um CFOP inventado.

Subcontratação usa uma regra mais simples: não depende de nenhum campo do Item
------------------------------------------------------------------------------------------
`Subcontracting Order` (remessa) e `Subcontracting Receipt` (retorno) usam
`cfop_remessa_para_industrializacao`/`cfop_retorno_de_industrializacao` — só
precisam de `mesmo_estado`, sem finalidade nem produção própria (o insumo enviado
para industrializar não é nem venda nem compra no sentido comercial).

Estado de verificação: exercitada em site real por `tests_bench/test_cfop_sugestao.py`.
"""

import frappe

from erpnext_brasil.fiscal.cfop import (
	FINALIDADE_COMERCIALIZACAO,
	FINALIDADE_INDUSTRIALIZACAO,
	cfop_compra,
	cfop_devolucao_compra,
	cfop_devolucao_transferencia_entrada,
	cfop_devolucao_transferencia_saida,
	cfop_devolucao_venda,
	cfop_remessa_para_industrializacao,
	cfop_retorno_de_industrializacao,
	cfop_transferencia_entrada,
	cfop_transferencia_saida,
	cfop_venda,
)
from erpnext_brasil.fiscal.transferencia import mesmo_titular
from erpnext_brasil.integracao.party import uf_da_parte

__all__ = [
	"sugerir_cfop_compra_venda",
	"sugerir_cfop_subcontratacao",
	"ufs_da_venda_interestadual",
	"venda_dentro_do_estado",
]

# doctype do documento -> (campo da outra parte, doctype da outra parte, "compra"|"venda")
_DOCUMENTOS_COMPRA_VENDA = {
	"Sales Order": ("customer", "Customer", "venda"),
	"Sales Invoice": ("customer", "Customer", "venda"),
	"POS Invoice": ("customer", "Customer", "venda"),
	"Delivery Note": ("customer", "Customer", "venda"),
	"Purchase Order": ("supplier", "Supplier", "compra"),
	"Purchase Invoice": ("supplier", "Supplier", "compra"),
	"Purchase Receipt": ("supplier", "Supplier", "compra"),
}

_MAPA_FINALIDADE_COMPRA = {
	"Industrialização": FINALIDADE_INDUSTRIALIZACAO,
	"Comercialização": FINALIDADE_COMERCIALIZACAO,
}


def _mesmo_estado(doc, campo_parte: str, doctype_parte: str) -> bool | None:
	"""`None` quando a UF de qualquer um dos dois lados não pôde ser determinada —
	nunca assume `mesmo_estado` por omissão."""
	nome_parte = doc.get(campo_parte)

	if not nome_parte or not doc.get("company"):
		return None

	uf_empresa = uf_da_parte(frappe.get_cached_doc("Company", doc.company))
	uf_parte = uf_da_parte(frappe.get_cached_doc(doctype_parte, nome_parte))

	# Consumidor de balcão não tem endereço, e a mercadoria sai dali com ele: a venda do caixa é interna. Sem isto a
	# linha ficava sem CFOP e a NFC-e nunca podia ser emitida. Com UF conhecida, vale a do cadastro.
	if uf_empresa and not uf_parte and doc.get("is_pos"):
		return True

	if not uf_empresa or not uf_parte:
		return None

	return uf_empresa == uf_parte


_CAMPO_INTERNO = {"Customer": "is_internal_customer", "Supplier": "is_internal_supplier"}
"""O campo que marca a parte como pertencente ao próprio grupo, por DocType.

Nomes distintos para a mesma ideia: o ERPNext chama `is_internal_customer` no `Customer` e
`is_internal_supplier` no `Supplier`. Lidos nos JSON, não deduzidos de um pelo outro.
"""


def _transferencia_do_mesmo_titular(doc, parte) -> bool:
	"""A operação é transferência entre estabelecimentos do **mesmo titular**?

	⚠️ Duas condições, e a segunda é a que quase se esquece. Ser "interno" no ERPNext
	significa apenas que a contraparte representa outra `Company` do mesmo cadastro — o que
	inclui **grupo econômico**, cujas empresas têm raízes de CNPJ diferentes e vendem umas
	às outras com incidência normal. A não incidência do art. 12, § 4º da LC 87/1996 vale só
	para o mesmo titular, e é `mesmo_titular` quem afirma isso.

	Sem os dois CNPJ, `mesmo_titular` devolve `False` e a operação segue como venda — a
	degradação segura, porque é a que mantém o imposto.
	"""
	campo = _CAMPO_INTERNO.get(parte.doctype)

	if not campo or not parte.get(campo) or not parte.get("represents_company"):
		return False

	representada = frappe.get_cached_doc("Company", parte.represents_company)
	empresa = frappe.get_cached_doc("Company", doc.company)

	return mesmo_titular(empresa.get("tax_id"), representada.get("tax_id"))


def venda_dentro_do_estado(doc) -> bool:
	"""Venda comum entre partes da mesma UF; UF desconhecida e transferência respondem `False`."""
	return bool(_mesmo_estado(doc, "customer", "Customer")) and not _transferencia_do_mesmo_titular(
		doc, frappe.get_cached_doc("Customer", doc.customer)
	)


def ufs_da_venda_interestadual(doc) -> tuple[str, str] | None:
	"""UF da empresa e do cliente na venda comum a outro estado. Exportação, UF desconhecida e transferência: `None`."""
	if _mesmo_estado(doc, "customer", "Customer") is not False:
		return None

	cliente = frappe.get_cached_doc("Customer", doc.customer)

	if _transferencia_do_mesmo_titular(doc, cliente):
		return None

	return uf_da_parte(frappe.get_cached_doc("Company", doc.company)), uf_da_parte(cliente)


# (é transferência, é devolução) -> quem monta o CFOP. A venda pede a origem da mercadoria; a compra, a finalidade.
_CFOP_DE_VENDA = {
	(False, False): cfop_venda,
	(True, False): cfop_transferencia_saida,
	(False, True): cfop_devolucao_venda,
	(True, True): cfop_devolucao_transferencia_saida,
}
_CFOP_DE_COMPRA = {
	(False, False): cfop_compra,
	(True, False): cfop_transferencia_entrada,
	(False, True): cfop_devolucao_compra,
	(True, True): cfop_devolucao_transferencia_entrada,
}


def sugerir_cfop_compra_venda(doc, method=None):
	"""`doc_event` de `validate` para pedidos/documentos de compra e venda —
	escreve `br_cfop_sugerido` em cada linha de item, quando há dado suficiente."""
	config = _DOCUMENTOS_COMPRA_VENDA.get(doc.doctype)

	if not config:
		return

	campo_parte, doctype_parte, direcao = config
	mesmo_estado = _mesmo_estado(doc, campo_parte, doctype_parte)

	if mesmo_estado is None:
		return

	parte = frappe.get_cached_doc(doctype_parte, doc.get(campo_parte))
	operacao = (bool(_transferencia_do_mesmo_titular(doc, parte)), bool(doc.get("is_return")))
	# O do documento prevalece: é o que vai ao `indIEDest`. Pedido e rascunho ainda sem ele usam o do cadastro.
	nao_contribuinte = (doc.get("br_indicador_ie") or parte.get("br_indicador_ie")) == "Não Contribuinte"

	for linha in doc.get("items", []):
		item = frappe.get_cached_doc("Item", linha.item_code) if linha.get("item_code") else None

		if not item:
			continue

		if direcao == "venda":
			producao_propria = item.get("br_producao_propria")

			if producao_propria is None:
				continue

			montar = _CFOP_DE_VENDA[operacao]
			# Só a venda tem código próprio conforme quem compra; a volta de 6107/6108 é 2201/2202.
			destinatario = {"nao_contribuinte": nao_contribuinte} if montar is cfop_venda else {}
			linha.br_cfop_sugerido = montar(
				mesmo_estado=mesmo_estado, producao_propria=bool(producao_propria), **destinatario
			)
		else:
			finalidade_bruta = item.get("br_finalidade_compra")
			finalidade = _MAPA_FINALIDADE_COMPRA.get(finalidade_bruta)

			if not finalidade:
				continue

			# ⚠️ Na entrada a transferência classifica pela **finalidade**, não pela origem —
			# o oposto da saída. Ver a nota de assimetria em `fiscal/cfop.py`.
			montar = _CFOP_DE_COMPRA[operacao]
			linha.br_cfop_sugerido = montar(mesmo_estado=mesmo_estado, finalidade=finalidade)


def sugerir_cfop_subcontratacao(doc, method=None):
	"""`doc_event` de `validate` para `Subcontracting Order`/`Subcontracting
	Receipt` — não depende de campo nenhum do `Item`, só de `mesmo_estado`."""
	if not doc.get("supplier") or not doc.get("company"):
		return

	mesmo_estado = _mesmo_estado(doc, "supplier", "Supplier")

	if mesmo_estado is None:
		return

	if doc.doctype == "Subcontracting Order":
		cfop = cfop_remessa_para_industrializacao(mesmo_estado=mesmo_estado)
	elif doc.doctype == "Subcontracting Receipt":
		cfop = cfop_retorno_de_industrializacao(mesmo_estado=mesmo_estado)
	else:
		return

	for linha in doc.get("items", []):
		linha.br_cfop_sugerido = cfop
