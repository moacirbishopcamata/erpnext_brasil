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
emissao_unica.transmitir_uma_vez        grava a tentativa, envia, grava o desfecho
TransporteSefaz.transmitir              TLS, envio e resolução do recibo
```

Quem monta o `ContextoSefaz` é o `TransporteSefaz`, não este módulo
--------------------------------------------------------------------------
O contexto carrega os **arquivos PEM do TLS mútuo**, extraídos do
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

Estado de verificação: exercitada em site real por `tests_bench/test_emissao_nfe.py`.
A SEFAZ é um duplo: nada foi transmitido de verdade.
"""

from functools import partial

import frappe
from frappe import _

from erpnext_brasil.fiscal.codigos.uf import sigla_da_uf
from erpnext_brasil.fiscal.codigos_de_erro import (
	DOCUMENTO_CONSOLIDADO_NAO_EMITE,
	formatar,
)
from erpnext_brasil.fiscal.documento.chave_acesso import ler_chave
from erpnext_brasil.fiscal.documento.devolucao import pagamento_da_devolucao
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFE, assinar_nfe
from erpnext_brasil.fiscal.documento.situacao_fiscal import FAMILIA_NFE
from erpnext_brasil.fiscal.documento.transmissao_registro import SITUACAO_AUTORIZADO
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.integracao.certificado_a1 import (
	ambiente_sefaz_da_empresa,
	carregar_certificado_da_empresa,
)
from erpnext_brasil.integracao.cobranca_documento import montar_cobranca_do_documento
from erpnext_brasil.integracao.configuracao_fiscal import serie_padrao
from erpnext_brasil.integracao.consumo_indevido import garantir_liberado, registrar_resposta
from erpnext_brasil.integracao.devolucao_nfe import em_valores_positivos, nota_devolvida
from erpnext_brasil.integracao.documento_corrigido import recusar_segunda_nota
from erpnext_brasil.integracao.emissao_unica import Emissao, Transmitida, retomar, transmitir_uma_vez
from erpnext_brasil.integracao.guarda_de_relogio import garantir_relogio_confiavel
from erpnext_brasil.integracao.informacoes_complementares import conferir_informacoes_complementares
from erpnext_brasil.integracao.instante_de_emissao import instante_de_emissao
from erpnext_brasil.integracao.nfe_documento import montar_nfe_do_documento
from erpnext_brasil.integracao.numeracao_fiscal import numero_do_documento
from erpnext_brasil.integracao.registro_de_transmissao import ficou_sem_resposta, recusar_nao_autorizado
from erpnext_brasil.integracao.tentativa_fiscal import travar_documento
from erpnext_brasil.integracao.transporte_pagamento import pag_do_documento, transp_do_documento
from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz

__all__ = [
	"assinar_nota",
	"concluir_emissao",
	"emitir_nfe",
	"gravar_desfecho",
	"recusar_consolidada",
	"recusar_fatura_de_transporte",
	"recusar_ja_emitido",
	"retomar_nota",
]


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


def recusar_fatura_de_transporte(doc) -> None:
	"""Chamada depois de resolver a nota sem resposta: a transmitida antes desta recusa pode ter sido autorizada."""
	if doc.get("br_natureza_transporte"):
		frappe.throw(_("{0} é fatura de transporte: emita CT-e, e não NF-e nem NFC-e.").format(doc.name))


def _recusar_venda_publica_do_caixa(doc) -> None:
	"""O `POS Invoice` não tem empenho, operação nem retenção, que a nota ao ente público leva."""
	if doc.doctype == "POS Invoice" and doc.get("br_ente_publico"):
		frappe.throw(
			_("{0} é venda a ente público: fature por Sales Invoice, fora do caixa.").format(doc.name)
		)


def recusar_ja_emitido(doc) -> None:
	"""Uma venda tem um documento fiscal só: NF-e, NFC-e **ou** NFS-e. A SEFAZ aceitaria as duas, e o imposto dobraria."""
	chave = doc.get("br_chave_acesso") or doc.get("br_chave_nfse")

	if chave:
		frappe.throw(_("{0} já tem documento fiscal emitido, com a chave {1}.").format(doc.name, chave))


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

	# Com trava: dois cliques são duas requisições. A segunda espera e já encontra a chave gravada.
	doc = travar_documento(doctype, name)
	doc.check_permission("submit")
	recusar_consolidada(doc)
	recusar_ja_emitido(doc)
	_recusar_venda_publica_do_caixa(doc)
	devolvida = nota_devolvida(doc)

	ambiente = ambiente_sefaz_da_empresa(doc.company)
	anterior = retomar_nota(doc, MODELO_NFE, ambiente)

	if anterior:
		return gravar_desfecho(doc, anterior, "NF-e")

	recusar_segunda_nota(doc, FAMILIA_NFE, ambiente)
	recusar_fatura_de_transporte(doc)
	conferir_informacoes_complementares(doc)

	serie = serie_padrao(doc.company, MODELO_NFE)
	instante = instante_de_emissao()

	# Aloca antes de montar: o `nNF` entra na chave de acesso, que é derivada do `ide`.
	# Fica na mesma transação do request, para que a trava da linha do contador só solte
	# quando o documento estiver gravado — ver `numeracao_fiscal`.
	numero_do_documento(doc, MODELO_NFE, serie)

	doc_da_nota = doc

	if devolvida:
		# Cobrança e pagamento abaixo descrevem uma venda. Na devolução não há parcela a cobrar nem pagamento a declarar.
		doc_da_nota, pag, cobr = em_valores_positivos(doc), pagamento_da_devolucao(), {}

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
		doc_da_nota,
		serie=serie,
		ambiente=ambiente,
		transp=transp,
		pag=pag,
		cobr=cobr,
		agora=instante.momento,
		devolvida=devolvida,
	)

	return concluir_emissao(doc, arvore, ambiente, instante)


def assinar_nota(arvore: dict, company: str) -> tuple[dict, bytes, str]:
	"""A árvore assinada com o certificado da empresa, e o certificado, que a transmissão também usa."""
	pfx, senha = carregar_certificado_da_empresa(company)

	return assinar_nfe(arvore, AssinadorLocal(pfx, senha)), pfx, senha


def _transporte(company: str, ambiente: str, pfx: bytes, senha: str, uf: str, cnpj: str) -> TransporteSefaz:
	return TransporteSefaz(
		pfx=pfx,
		senha=senha,
		uf=uf,
		cnpj_emitente=cnpj,
		ambiente=ambiente,
		# A proteção contra consumo indevido é injetada aqui, e não importada dentro de
		# `transporte_sefaz`: aquele módulo não conhece `frappe`, e é isso que o mantém
		# testável sem bench. Ver a nota na docstring dele.
		guarda=garantir_liberado,
		registrador=partial(registrar_resposta, company=company),
	)


def concluir_emissao(
	doc,
	arvore: dict,
	ambiente: str,
	instante,
	ao_assinar=None,
	sigla: str = "NF-e",
	ao_faltar_resposta=None,
	ao_responder=None,
) -> dict:
	"""Assina, transmite, registra e grava a chave. O trecho que a NF-e e a NFC-e têm em comum.

	`ao_assinar` recebe a árvore assinada e devolve a que será enviada (na NFC-e, com o QR Code).
	`ao_faltar_resposta` recebe `(chave, resposta)` e assume quando a SEFAZ não respondeu (a contingência da NFC-e).
	Sem ele, a falta de resposta é erro para quem clicou, e o registro fica como pendente.
	`ao_responder` recebe toda resposta, inclusive a falta dela (o disjuntor da NFC-e).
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
	transporte = _transporte(doc.company, ambiente, pfx, senha, emitente["enderEmit"]["UF"], emitente["CNPJ"])
	modelo = arvore["NFe"]["infNFe"]["ide"]["mod"]
	emissao = _emissao(doc, modelo, sigla, ambiente)
	transmitida = transmitir_uma_vez(emissao, transporte, assinada, chave, instante.deslocamento_ms)

	return gravar_desfecho(doc, transmitida, sigla, ao_faltar_resposta, ao_responder)


def _emissao(doc, modelo: str, sigla: str, ambiente: str) -> Emissao:
	return Emissao(
		doc, modelo, sigla, ambiente, doc.company, lambda transporte, nota: transporte.transmitir(nota)
	)


def retomar_nota(doc, modelo: str, ambiente: str, sigla: str = "NF-e") -> Transmitida | None:
	"""O desfecho da NF-e ou NFC-e que ficou sem resposta, ou `None` se a venda pode ser emitida."""

	def abrir(chave: str) -> TransporteSefaz:
		lida = ler_chave(chave)
		pfx, senha = carregar_certificado_da_empresa(doc.company)

		return _transporte(doc.company, ambiente, pfx, senha, sigla_da_uf(lida.uf), lida.cnpj)

	return retomar(_emissao(doc, modelo, sigla, ambiente), abrir)


def gravar_desfecho(
	doc, transmitida: Transmitida, sigla: str, ao_faltar_resposta=None, ao_responder=None
) -> dict:
	"""Grava a chave da nota autorizada. O que não foi autorizado vira erro, ou contingência se faltou resposta."""
	resposta = transmitida.resposta

	if ao_responder:
		ao_responder(resposta)

	# Antes de qualquer `commit`, que soltaria a trava da venda e deixaria um segundo clique emitir outra nota.
	if ao_faltar_resposta and ficou_sem_resposta(resposta):
		return ao_faltar_resposta(transmitida.chave, resposta)

	recusar_nao_autorizado(resposta, transmitida.registro, sigla)
	doc.db_set("br_chave_acesso", transmitida.chave)

	return {
		"situacao": SITUACAO_AUTORIZADO,
		"chave_acesso": transmitida.chave,
		"protocolo": resposta.autorizacao.protocolo,
		"registro": transmitida.registro,
	}
