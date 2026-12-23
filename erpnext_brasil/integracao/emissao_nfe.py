# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Emissão da NF-e: o método que faltava para tornar a cadeia alcançável.

Fecha a outra metade do gap 1.3 de `docs/gaps.md`. Antes deste módulo o app **montava,
assinava e transmitia** — e nada disso podia ser acionado num site real: os únicos quatro
métodos expostos eram dois importadores, o Pix e a prontidão do EFD. Do ponto de vista de
quem usa o sistema, o app não emitia nota, por falta de um adaptador.

`emitir_nfe` é esse adaptador e não faz nada além de encadear o que já existe:

```text
nfe_documento.montar_nfe_do_documento   árvore da NF-e
certificado_a1.carregar_certificado…    PKCS#12 + senha da Company
nfe.assinar_nfe                         assinatura enveloped
TransporteSefaz.transmitir              TLS, envio e resolução do recibo
Transmissao Fiscal                      o que aconteceu, persistido
```

Quem monta o `ContextoSefaz` é o `TransporteSefaz`, não este módulo
--------------------------------------------------------------------------
A primeira versão deste arquivo construía um `ContextoSefaz` à mão. A docstring de
`contexto_sefaz.py` diz o contrário, com todas as letras: *"`TransporteSefaz` é quem monta
— os módulos extraídos só recebem e usam, nunca constroem um `ContextoSefaz` sozinhos."*

O motivo é concreto: o contexto carrega os **arquivos PEM do TLS mútuo**, extraídos do
PKCS#12 num diretório temporário que só o `TransporteSefaz` sabe criar e limpar. Montá-lo
de fora significaria duplicar esse ciclo de vida — e vazar arquivo de chave privada em
disco quando algo desse errado no meio.

O registro é gravado **em todos os desfechos**, não só no sucesso
--------------------------------------------------------------------------
Rejeição e denegação são resultados, não erros de programa. Emissão que falha sem deixar
rastro obriga o usuário a adivinhar o que a SEFAZ respondeu — o tipo de silêncio que este
projeto trata como pior que um erro alto.

Por isso o `Transmissao Fiscal` é gravado **antes** de qualquer `throw`, com a situação
real, o código de status, a mensagem e os dois XML. Só depois a rejeição vira mensagem de
erro para quem clicou, citando o registro onde os detalhes ficaram.

O que ainda **não** está aqui, e por quê
------------------------------------------------
- **Contingência da NF-e (SVC).** `ativar_contingencia_svc` existe no módulo puro e ninguém a chama. A da NFC-e,
  que é off-line, está em `contingencia_nfce.py`.

Estado de verificação: camada Frappe, **não** exercitada contra bench real.
"""

from functools import partial

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_CONSOLIDADO_NAO_EMITE, formatar
from erpnext_brasil.fiscal.contingencia_nfce import Resultado, classificar_codigo
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFE, assinar_nfe
from erpnext_brasil.fiscal.documento.porta import RespostaTransmissao, SefazSemResposta
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_AUTORIZADO,
	SITUACAO_DENEGADO,
	SITUACAO_PENDENTE,
	SITUACAO_REJEITADO,
	TIPO_AUTORIZACAO,
)
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.integracao.certificado_a1 import (
	ambiente_sefaz_da_empresa,
	carregar_certificado_da_empresa,
)
from erpnext_brasil.integracao.cobranca_documento import montar_cobranca_do_documento
from erpnext_brasil.integracao.configuracao_fiscal import no_fuso_do_site, serie_padrao
from erpnext_brasil.integracao.consumo_indevido import garantir_liberado, registrar_resposta
from erpnext_brasil.integracao.guarda_de_relogio import garantir_relogio_confiavel
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.nfe_documento import montar_nfe_do_documento
from erpnext_brasil.integracao.numeracao_fiscal import numero_do_documento
from erpnext_brasil.integracao.transporte_pagamento import pag_do_documento, transp_do_documento
from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz

__all__ = [
	"AMBIENTE_POR_CHAVE",
	"assinar_nota",
	"concluir_emissao",
	"emitir_nfe",
	"recusar_consolidada",
	"recusar_ja_emitido",
	"registrar_autorizacao",
	"situacao_da_resposta",
]

AMBIENTE_POR_CHAVE = {"producao": "Produção", "homologacao": "Homologação"}
"""Chave interna (`certificado_a1`) → rótulo do DocType `Transmissao Fiscal`."""


def situacao_da_resposta(resposta) -> str:
	"""Traduz a resposta da SEFAZ para o domínio de `Transmissao Fiscal`.

	Denegação **não** é rejeição: a SEFAZ recebeu e recusou por irregularidade do
	destinatário, e o documento passa a existir com número consumido. Tratar as duas como
	a mesma coisa esconderia essa diferença de quem precisa reemitir.
	"""
	if resposta.autorizada:
		return SITUACAO_AUTORIZADO

	if resposta.denegado:
		return SITUACAO_DENEGADO

	# Sem resposta não é recusa: a nota pode ter sido autorizada, e só a consulta dirá.
	return SITUACAO_PENDENTE if _sem_resposta(resposta) else SITUACAO_REJEITADO


def _sem_resposta(resposta) -> bool:
	return classificar_codigo(resposta.codigo) is Resultado.SEM_RESPOSTA


def registrar_autorizacao(
	doc, arvore: dict, resposta, ambiente: str, chave: str, deslocamento_ms: float | None = None
) -> str:
	"""Grava o `Transmissao Fiscal` em qualquer desfecho. Devolve o nome do registro."""
	autorizacao = resposta.autorizacao

	registro = frappe.get_doc(
		{
			"doctype": "Transmissao Fiscal",
			"documento_tipo": doc.doctype,
			"documento": doc.name,
			"chave_acesso": chave,
			"tipo": TIPO_AUTORIZACAO,
			"ambiente": AMBIENTE_POR_CHAVE[ambiente],
			"company": doc.company,
			"situacao": situacao_da_resposta(resposta),
			"codigo_status": resposta.codigo,
			"mensagem": resposta.mensagem,
			"protocolo": autorizacao.protocolo if autorizacao else "",
			"recebido_em": no_fuso_do_site(autorizacao.recebido_em) if autorizacao else None,
			"xml_enviado": para_xml(arvore),
			"xml_retorno": frappe.as_json(resposta.bruto),
			"deslocamento_relogio_ms": deslocamento_ms,
			"instante_corrigido": 0 if deslocamento_ms is None else 1,
		}
	)
	registro.insert(ignore_permissions=True)

	return registro.name


def recusar_consolidada(doc) -> None:
	"""A fatura que o fechamento do caixa consolida repete vendas que já têm cupom: emitir tributaria duas vezes."""
	if doc.get("is_consolidated"):
		frappe.throw(
			formatar(
				DOCUMENTO_CONSOLIDADO_NAO_EMITE,
				_(
					"A fatura {0} consolida vendas do ponto de venda. O documento fiscal é o de cada venda, não o dela."
				).format(doc.name),
			)
		)


def recusar_ja_emitido(doc) -> None:
	"""Uma venda tem um documento fiscal só: NF-e **ou** NFC-e. A SEFAZ aceitaria as duas, e o imposto dobraria."""
	if doc.get("br_chave_acesso"):
		frappe.throw(
			_("{0} já tem documento fiscal emitido, com a chave {1}.").format(doc.name, doc.br_chave_acesso)
		)


@frappe.whitelist(methods=["POST"])
def emitir_nfe(
	doctype: str,
	name: str,
	transp: dict | None = None,
	pag: dict | None = None,
	cobr: dict | None = None,
) -> dict:
	"""Monta, assina, transmite e registra a NF-e de um documento do ERPNext.

	Chamável só com `doctype` e `name`: os três grupos são derivados do próprio documento
	quando não informados. Continuam como parâmetro para quem precise sobrescrever — uma
	tela que pergunte o frete ao usuário, por exemplo.

	Devolve `{"situacao", "chave_acesso", "protocolo", "registro"}`. Rejeição e denegação
	**também** são gravadas antes de virarem erro — ver docstring do módulo.
	"""
	# Primeira instrução, de propósito: antes de ler o documento e **antes de alocar número**. Um
	# relógio comprovadamente errado recusa aqui, sem queimar número da série nem chamar a SEFAZ.
	garantir_relogio_confiavel()

	doc = frappe.get_doc(doctype, name)
	doc.check_permission("submit")
	recusar_consolidada(doc)
	recusar_ja_emitido(doc)

	ambiente = ambiente_sefaz_da_empresa(doc.company)
	serie = serie_padrao(doc.company, MODELO_NFE)
	instante = instante_de_emissao()

	# Aloca antes de montar: o `nNF` entra na chave de acesso, que é derivada do `ide`.
	# Fica na mesma transação do request, para que a trava da linha do contador só solte
	# quando o documento estiver gravado — ver `numeracao_fiscal`.
	numero_do_documento(doc, MODELO_NFE, serie)

	# A cobrança é **derivada**, não recebida: as duplicatas saem do `Payment Schedule`,
	# que já é o parcelamento acordado. Diferente de `transp` e `pag`, aqui não há
	# afirmação a inventar — ou o documento tem parcelas, ou não tem, e
	# `montar_cobranca_do_documento` devolve `None` no segundo caso. O parâmetro segue
	# existindo para quem precise sobrescrever.
	if cobr is None:
		cobr = montar_cobranca_do_documento(doc)

	# `transp` e `pag` também derivam do documento quando não vêm prontos. A diferença é
	# que a derivação deles **pode falhar alto**: `transp_do_documento` recusa documento
	# sem modalidade de frete escolhida, porque "sem ocorrência de transporte" é afirmação,
	# não padrão. É o comportamento certo — melhor recusar aqui, com mensagem que diz o
	# campo, do que declarar ao Fisco algo que ninguém disse.
	if transp is None:
		transp = transp_do_documento(doc)

	if pag is None:
		pag = pag_do_documento(doc)

	arvore = montar_nfe_do_documento(
		doc,
		serie=serie,
		ambiente=ambiente,
		transp=transp,
		pag=pag,
		cobr=cobr,
		agora=instante.momento,
	)

	return concluir_emissao(doc, arvore, ambiente, instante)


def assinar_nota(arvore: dict, company: str) -> tuple[dict, bytes, str]:
	"""A árvore assinada com o certificado da empresa, e o certificado, que a transmissão também usa."""
	pfx, senha = carregar_certificado_da_empresa(company)

	return assinar_nfe(arvore, AssinadorLocal(pfx, senha)), pfx, senha


def concluir_emissao(
	doc,
	arvore: dict,
	ambiente: str,
	instante,
	ao_assinar=None,
	sigla: str = "NF-e",
	ao_faltar_resposta=None,
) -> dict:
	"""Assina, transmite, registra e grava a chave. O trecho que a NF-e e a NFC-e têm em comum.

	`ao_assinar` recebe a árvore assinada e devolve a que será enviada (na NFC-e, com o QR Code).
	`ao_faltar_resposta` recebe `(chave, resposta)` e assume quando a SEFAZ não respondeu (a contingência da NFC-e).
	Sem ele, a falta de resposta é erro para quem clicou, e o registro fica como pendente.
	"""
	chave = arvore["NFe"]["infNFe"]["@Id"].removeprefix("NFe")
	assinada, pfx, senha = assinar_nota(arvore, doc.company)

	if ao_assinar:
		assinada = ao_assinar(assinada)

	emitente = arvore["NFe"]["infNFe"]["emit"]

	# UF e CNPJ saem da **própria árvore** que será transmitida, não de uma segunda
	# leitura do cadastro: assim o autorizador para onde se envia é necessariamente o da
	# UF declarada no documento. Reler a Company abriria a hipótese de o cadastro ter
	# mudado entre a montagem e o envio — e a nota iria para a SEFAZ errada, em silêncio.
	transporte = TransporteSefaz(
		pfx=pfx,
		senha=senha,
		uf=emitente["enderEmit"]["UF"],
		cnpj_emitente=emitente["CNPJ"],
		ambiente=ambiente,
		# A proteção contra consumo indevido é injetada aqui, e não importada dentro de
		# `transporte_sefaz`: aquele módulo não conhece `frappe`, e é isso que o mantém
		# testável sem bench. Ver a nota na docstring dele.
		guarda=garantir_liberado,
		registrador=partial(registrar_resposta, company=doc.company),
	)

	try:
		resposta = transporte.transmitir(assinada)
	except SefazSemResposta as falha:
		resposta = RespostaTransmissao(codigo="", mensagem=str(falha))

	registro = registrar_autorizacao(doc, assinada, resposta, ambiente, chave, instante.deslocamento_ms)

	# Antes de qualquer `commit`, que soltaria a trava da venda e deixaria um segundo clique emitir outra nota.
	if ao_faltar_resposta and _sem_resposta(resposta):
		return ao_faltar_resposta(chave, resposta)

	if not resposta.autorizada:
		# `commit` explícito: `throw` desfaz a transação do request/worker e levaria o registro
		# junto, deixando a rejeição sem rastro — o oposto do que a docstring do módulo promete.
		# Mesmo motivo de `consumo_indevido.registrar_resposta`.
		frappe.db.commit()
		mensagem = _("A SEFAZ recusou a {3} ({0}): {1}. Detalhes no registro {2}.")

		if _sem_resposta(resposta):
			mensagem = _("A {3} ficou sem resposta da SEFAZ {0}: {1}. Detalhes no registro {2}.")

		frappe.throw(mensagem.format(resposta.codigo, resposta.mensagem, registro, sigla))

	doc.db_set("br_chave_acesso", chave)

	return {
		"situacao": SITUACAO_AUTORIZADO,
		"chave_acesso": chave,
		"protocolo": resposta.autorizacao.protocolo,
		"registro": registro,
	}
