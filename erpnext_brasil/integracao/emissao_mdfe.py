# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Emissão do MDF-e: o adaptador que liga o mapeador, a assinatura e o transporte ao `Shipment`.

Irmão de `emissao_cte.py` (tarefa 5.2 de `fechar-laco-cte-mdfe`) e com a mesma disciplina:

```text
mdfe_documento.montar_mdfe_do_documento   árvore do MDF-e + chave (número alocado só depois de validar)
certificado_a1.carregar_certificado…      PKCS#12 + senha da Company
mdfe.assinar_mdfe                         assinatura enveloped
qrcode_transporte.anexar_qrcode_mdfe      infMDFeSupl, sem o qual a SEFAZ rejeita (480)
TransporteSefaz.transmitir_mdfe           MDFeRecepcao + MDFeRetRecepcao (lote e recibo)
Transmissao Fiscal                        o que aconteceu, persistido
```

O registro é gravado em **todos os desfechos** (autorizado e rejeitado), antes de qualquer `throw` — o
motivo está em `emissao_nfe.py` e vale igual aqui: emissão que falha sem deixar rastro obriga o usuário a
adivinhar o que a SEFAZ respondeu.

O que difere do CT-e
---------------------
- **Lote e recibo**, não chamada síncrona: o `idLote` é o número do MDF-e (9 dígitos, único por emitente
  e série) e o `nRec` é consultado dentro do transporte. Lote ainda em processamento depois das
  tentativas **não** é rejeição: o registro fica `Pendente`, com a chave e o recibo na mensagem.
- **A empresa vem de `pickup_company`**: o `Shipment` do core não tem `company`, mas o
  `Transmissao Fiscal` exige (`empresa_do_shipment`).
- **Sem denegação**: só o `cStat` 100 autoriza (ver `resposta_mdfe.py`); qualquer outro é rejeição.
- Chave e protocolo vão para o `Shipment` (`br_chave_acesso`, `br_protocolo_autorizacao`) só quando
  autorizado; a chave de um manifesto que a SEFAZ recusou não identifica documento nenhum.
- **Não reenvia o que já foi autorizado**: autorizar de novo o mesmo número volta como duplicidade e
  esconderia que o `Shipment` já tem manifesto. A recusa sai antes de alocar número ou chamar a SEFAZ.
- A recusa de cadastro (`MdfeInvalido`) sai com a mensagem que nomeia o dado e **sem**
  `Transmissao Fiscal`: nada foi enviado, não há desfecho da SEFAZ a registrar.

⚠️ `throw` faz rollback: sem o `commit` antes dele o `Transmissao Fiscal` da rejeição some junto.

Estado de verificação: camada Frappe, exercitada por `tests_bench/test_emissao_mdfe.py` com o transporte
trocado por um duplo; **não** testada contra a SEFAZ real (falta a prova em homologação da 5.1, que
depende do certificado A1).
"""

from functools import partial

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos.uf import sigla_da_uf
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.porta import NadaEnviado
from erpnext_brasil.fiscal.documento.qrcode_transporte import anexar_qrcode_mdfe
from erpnext_brasil.fiscal.documento.situacao_fiscal import FAMILIA_NFE
from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_AUTORIZADO
from erpnext_brasil.fiscal.mdfe import MdfeInvalido, assinar_mdfe
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.integracao.certificado_a1 import (
	ambiente_sefaz_da_empresa,
	carregar_certificado_da_empresa,
)
from erpnext_brasil.integracao.consumo_indevido import garantir_liberado, registrar_resposta
from erpnext_brasil.integracao.documento_corrigido import recusar_segunda_nota
from erpnext_brasil.integracao.emissao_unica import Emissao, Transmitida, retomar, transmitir_uma_vez
from erpnext_brasil.integracao.guarda_de_relogio import garantir_relogio_confiavel
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.mdfe_documento import (
	MODELO_MDFE,
	empresa_do_shipment,
	montar_mdfe_do_documento,
)
from erpnext_brasil.integracao.registro_de_transmissao import recusar_ja_autorizado, recusar_nao_autorizado
from erpnext_brasil.integracao.tentativa_fiscal import travar_documento
from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz

__all__ = ["emitir_mdfe"]


@frappe.whitelist(methods=["POST"])
def emitir_mdfe(doctype: str, name: str) -> dict:
	"""Monta, assina, transmite e registra o MDF-e de um `Shipment`.

	Devolve `{"situacao", "chave_acesso", "protocolo", "registro"}`. A rejeição **também** é gravada
	antes de virar erro — ver a docstring do módulo.
	"""
	# Primeira instrução, de propósito: antes de ler o documento e **antes de alocar número**. Um
	# relógio comprovadamente errado recusa aqui, sem queimar número da série nem chamar a SEFAZ.
	garantir_relogio_confiavel()

	# Com trava: dois cliques são duas requisições. A segunda espera e já encontra a chave gravada.
	doc = travar_documento(doctype, name)
	doc.check_permission("submit")
	recusar_ja_autorizado(doc, MODELO_MDFE, "MDF-e")

	try:
		company = empresa_do_shipment(doc)
		ambiente = ambiente_sefaz_da_empresa(company)
		emissao = Emissao(doc, MODELO_MDFE, "MDF-e", ambiente, company, _enviar)
		anterior = retomar(emissao, lambda chave: _transporte_da_chave(chave, company, ambiente))

		if anterior:
			return _gravar_desfecho(doc, anterior)

		recusar_segunda_nota(doc, FAMILIA_NFE, ambiente)

		instante = instante_de_emissao()
		arvore, chave = montar_mdfe_do_documento(doc, ambiente, instante.momento)
	except MdfeInvalido as erro:
		frappe.throw(str(erro))

	pfx, senha = carregar_certificado_da_empresa(company)
	assinada = anexar_qrcode_mdfe(assinar_mdfe(arvore, AssinadorLocal(pfx, senha)))

	emitente = arvore["MDFe"]["infMDFe"]["emit"]

	# UF e CNPJ saem da própria árvore transmitida, não de uma segunda leitura do cadastro — mesma razão
	# de `emitir_cte`. O MDF-e tem um autorizador nacional, mas o `cUF` do cabeçalho SOAP é o do emitente.
	transporte = _transporte(company, ambiente, pfx, senha, emitente["enderEmit"]["UF"], emitente["CNPJ"])

	try:
		transmitida = transmitir_uma_vez(emissao, transporte, assinada, chave, instante.deslocamento_ms)
	except NadaEnviado as erro:
		# Não há para onde enviar: nada saiu daqui, e não há desfecho a registrar.
		frappe.throw(_("O MDF-e não foi enviado: {0}").format(erro))

	return _gravar_desfecho(doc, transmitida)


def _enviar(transporte: TransporteSefaz, nota: dict):
	"""O lote leva o número do próprio manifesto."""
	chave = nota["MDFe"]["infMDFe"]["@Id"].removeprefix("MDFe")

	return transporte.transmitir_mdfe(nota, ler_chave(chave).numero)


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
	recusar_nao_autorizado(resposta, transmitida.registro, "MDF-e")

	doc.db_set("br_chave_acesso", transmitida.chave)
	doc.db_set("br_protocolo_autorizacao", resposta.autorizacao.protocolo)

	return {
		"situacao": SITUACAO_AUTORIZADO,
		"chave_acesso": transmitida.chave,
		"protocolo": resposta.autorizacao.protocolo,
		"registro": transmitida.registro,
	}
