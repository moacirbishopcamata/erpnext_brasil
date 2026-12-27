# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Emissão do CT-e: o adaptador que liga o mapeador, a assinatura e o transporte à fatura.

Irmão de `emissao_nfe.py` (tarefa 3.2 de `fechar-laco-cte-mdfe`) e com a mesma disciplina:

```text
cte_documento.montar_cte_do_documento   árvore do CT-e + chave (número alocado só depois de validar)
certificado_a1.carregar_certificado…    PKCS#12 + senha da Company
cte.assinar_cte                         assinatura enveloped
qrcode_transporte.anexar_qrcode_cte     infCTeSupl, sem o qual a SEFAZ rejeita (850)
TransporteSefaz.transmitir_cte          CTeRecepcaoSincV4, uma chamada
Transmissao Fiscal                      o que aconteceu, persistido
```

O registro é gravado em **todos os desfechos** (autorizado, rejeitado, denegado), antes de
qualquer `throw` — o motivo está em `emissao_nfe.py` e vale igual aqui: emissão que falha sem
deixar rastro obriga o usuário a adivinhar o que a SEFAZ respondeu.

O que difere da NF-e
----------------------
- Não há lote nem recibo: a resposta vem na própria chamada, então não há o que reconsultar.
- A chave e o **protocolo** vão para o documento de origem (`br_chave_acesso`,
  `br_protocolo_autorizacao`), só quando autorizado. Rejeitado não grava nenhum dos dois na
  fatura: a chave de um CT-e que a SEFAZ recusou não identifica documento nenhum.
- **Não reenvia o que já foi autorizado.** Autorizar de novo o mesmo número volta como
  duplicidade (539) e, pior, esconderia que a fatura já tem CT-e. A recusa sai antes de alocar
  número, montar ou chamar a SEFAZ.
- A recusa de cadastro (`CteInvalido`, códigos 1206/1207) sai com `mensagem_com_codigo` e **sem**
  `Transmissao Fiscal`: nada foi enviado, não há desfecho da SEFAZ a registrar.

- **Sem resposta da SEFAZ** o registro fica `Pendente`, com a chave: o CT-e pode ter sido autorizado.

Estado de verificação: camada Frappe, exercitada por `tests_bench/test_emissao_cte.py` com o
transporte trocado por um duplo; **não** testada contra a SEFAZ (falta a prova em homologação da 3.1).
"""

from functools import partial

import frappe

from erpnext_brasil.fiscal.codigos.uf import sigla_da_uf
from erpnext_brasil.fiscal.cte import CteInvalido, assinar_cte
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.qrcode_transporte import anexar_qrcode_cte
from erpnext_brasil.fiscal.documento.situacao_fiscal import FAMILIA_CTE
from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_AUTORIZADO
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.integracao.certificado_a1 import (
	ambiente_sefaz_da_empresa,
	carregar_certificado_da_empresa,
)
from erpnext_brasil.integracao.consumo_indevido import garantir_liberado, registrar_resposta
from erpnext_brasil.integracao.cte_documento import MODELO_CTE, montar_cte_do_documento
from erpnext_brasil.integracao.documento_corrigido import recusar_segunda_nota
from erpnext_brasil.integracao.emissao_unica import Emissao, Transmitida, retomar, transmitir_uma_vez
from erpnext_brasil.integracao.guarda_de_relogio import garantir_relogio_confiavel
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.registro_de_transmissao import recusar_ja_autorizado, recusar_nao_autorizado
from erpnext_brasil.integracao.tentativa_fiscal import travar_documento
from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz

__all__ = ["emitir_cte"]


@frappe.whitelist(methods=["POST"])
def emitir_cte(doctype: str, name: str) -> dict:
	"""Monta, assina, transmite e registra o CT-e de uma `Sales Invoice` de transporte.

	Devolve `{"situacao", "chave_acesso", "protocolo", "registro"}`. Rejeição e denegação
	**também** são gravadas antes de virarem erro — ver docstring do módulo.
	"""
	# Primeira instrução, de propósito: antes de ler o documento e **antes de alocar número**. Um
	# relógio comprovadamente errado recusa aqui, sem queimar número da série nem chamar a SEFAZ.
	garantir_relogio_confiavel()

	# Com trava: dois cliques são duas requisições. A segunda espera e já encontra a chave gravada.
	doc = travar_documento(doctype, name)
	doc.check_permission("submit")
	recusar_ja_autorizado(doc, MODELO_CTE, "CT-e")

	ambiente = ambiente_sefaz_da_empresa(doc.company)
	emissao = Emissao(
		doc,
		MODELO_CTE,
		"CT-e",
		ambiente,
		doc.company,
		lambda transporte, nota: transporte.transmitir_cte(nota),
	)
	anterior = retomar(emissao, lambda chave: _transporte_da_chave(chave, doc.company, ambiente))

	if anterior:
		return _gravar_desfecho(doc, anterior)

	recusar_segunda_nota(doc, FAMILIA_CTE, ambiente)

	instante = instante_de_emissao()

	try:
		arvore, chave = montar_cte_do_documento(doc, ambiente, instante.momento)
	except CteInvalido as erro:
		frappe.throw(erro.mensagem_com_codigo)

	pfx, senha = carregar_certificado_da_empresa(doc.company)
	assinada = anexar_qrcode_cte(assinar_cte(arvore, AssinadorLocal(pfx, senha)))

	emitente = arvore["CTe"]["infCte"]["emit"]

	# UF e CNPJ saem da própria árvore transmitida, não de uma segunda leitura do cadastro — mesma
	# razão de `emitir_nfe`: o autorizador é necessariamente o da UF declarada no documento.
	transporte = _transporte(doc.company, ambiente, pfx, senha, emitente["enderEmit"]["UF"], emitente["CNPJ"])

	return _gravar_desfecho(
		doc, transmitir_uma_vez(emissao, transporte, assinada, chave, instante.deslocamento_ms)
	)


def _transporte(company: str, ambiente: str, pfx: bytes, senha: str, uf: str, cnpj: str) -> TransporteSefaz:
	return TransporteSefaz(
		pfx=pfx,
		senha=senha,
		uf=uf,
		cnpj_emitente=cnpj,
		ambiente=ambiente,
		guarda=garantir_liberado,
		registrador=partial(registrar_resposta, company=company),
	)


def _transporte_da_chave(chave: str, company: str, ambiente: str) -> TransporteSefaz:
	lida = ler_chave(chave)
	pfx, senha = carregar_certificado_da_empresa(company)

	return _transporte(company, ambiente, pfx, senha, sigla_da_uf(lida.uf), lida.cnpj)


def _gravar_desfecho(doc, transmitida: Transmitida) -> dict:
	resposta = transmitida.resposta
	recusar_nao_autorizado(resposta, transmitida.registro, "CT-e")

	doc.db_set("br_chave_acesso", transmitida.chave)
	doc.db_set("br_protocolo_autorizacao", resposta.autorizacao.protocolo)

	return {
		"situacao": SITUACAO_AUTORIZADO,
		"chave_acesso": transmitida.chave,
		"protocolo": resposta.autorizacao.protocolo,
		"registro": transmitida.registro,
	}
