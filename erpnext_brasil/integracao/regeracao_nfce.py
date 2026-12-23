# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Gera de novo, com o mesmo número e a mesma chave, a NFC-e rejeitada depois da contingência.

Quem usa corrige o cadastro (NCM do item, inscrição estadual, CSC) e clica em "Gerar a nota de novo" na `Pendencia
Nfce`. A nota volta para a fila, que a transmite como transmitiria a original.

O que a correção não pode mudar é de `fiscal/documento/regeracao_nfce.py`. O que veio da venda enviada, como quantidade
e tributação da linha, já não muda no ERPNext: se o erro estiver ali, a saída é outra, e com o contador.
"""

from datetime import datetime

import frappe
from frappe import _

from erpnext_brasil.fiscal.contingencia_nfce import SituacaoDaPendencia
from erpnext_brasil.fiscal.documento.regeracao_nfce import mudancas_proibidas
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_json
from erpnext_brasil.integracao.configuracao_fiscal import csc_da_empresa
from erpnext_brasil.integracao.contingencia_nfce import DOCTYPE, JUSTIFICATIVA, assinar_em_contingencia
from erpnext_brasil.integracao.nfce_documento import montar_nfce_do_documento

__all__ = ["gerar_de_novo"]


@frappe.whitelist(methods=["POST"])
def gerar_de_novo(name: str) -> dict:
	"""Substitui a nota guardada na pendência `name` pela corrigida e a devolve à fila. Não transmite."""
	# Com trava: o agendador e o botão "Transmitir agora" leem a mesma nota.
	pendencia = frappe.get_doc(DOCTYPE, name, for_update=True)
	venda = frappe.get_doc(pendencia.tipo_documento, pendencia.documento)
	venda.check_permission("submit")

	# A denegada fica registrada no Fisco e não se corrige (cláusula oitava, § 4º); a pendente ainda pode ser aceita.
	if pendencia.situacao != SituacaoDaPendencia.REJEITADA.value:
		frappe.throw(
			_("Só a nota rejeitada pode ser gerada de novo. Esta está {0}.").format(_(pendencia.situacao))
		)

	emitida = de_json(pendencia.nota)
	ide = emitida["NFe"]["infNFe"]["ide"]
	emissao = datetime.fromisoformat(ide["dhEmi"])
	arvore = montar_nfce_do_documento(
		venda,
		serie=ide["serie"],
		ambiente=pendencia.ambiente,
		agora=emissao,
		contingencia=ide.get("xJust") or JUSTIFICATIVA,
		codigo_numerico=ide["cNF"],
	)
	proibidas = mudancas_proibidas(emitida, arvore)

	if proibidas:
		aviso = _("A nota corrigida não pode mudar {0}. O cupom já foi entregue: leve o caso ao contador.")
		frappe.throw(aviso.format(", ".join(proibidas)))

	csc = csc_da_empresa(venda.company)
	nota = assinar_em_contingencia(arvore, venda.company, pendencia.ambiente, csc, emissao)
	pendencia.update(
		{
			"nota": para_json(nota),
			"situacao": SituacaoDaPendencia.PENDENTE.value,
			"codigo_status": "",
			"mensagem": "",
		}
	)
	pendencia.save(ignore_permissions=True)

	return {"situacao": pendencia.situacao, "chave_acesso": pendencia.chave_acesso}
