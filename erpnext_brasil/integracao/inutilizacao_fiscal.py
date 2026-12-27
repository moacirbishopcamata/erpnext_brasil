# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Inutiliza uma faixa de numeração de uma série e **grava o resultado** em `Transmissao Fiscal`.

`TransporteSefaz.inutilizar` já enviava o pedido; faltava quem o chamasse e transformasse a resposta em registro. Sem o
registro, o relatório `Lacunas de Numeracao` não tinha como saber que a faixa foi inutilizada.

O documento da transmissão é a **série** (`Numeracao Fiscal`), não uma nota: inutilizar é declarar que números
daquela série não foram usados, e não existe documento nem chave (`transmissao_registro`).

Falha antes de gastar a chamada: faixa acima do contador, ou com número que já tem desfecho, é recusada aqui
(`validar_faixa_a_inutilizar`). A tentativa é gravada antes do envio, e a falta de resposta a deixa Pendente.
Rejeição da SEFAZ é gravada **e commitada** antes de virar erro — `throw` desfaz a transação, e ela ficaria sem rastro (mesma disciplina de `registro_de_transmissao.recusar_nao_autorizado`).

Estado de verificação: o envio real depende de certificado A1 e homologação; o bench exercita tudo com transporte
falso (`tests_bench/test_inutilizacao_fiscal.py`).
"""

from functools import partial

import frappe
from frappe import _

from erpnext_brasil.fiscal.documento.inutilizacao import InutilizacaoInvalida, validar_faixa_a_inutilizar
from erpnext_brasil.fiscal.documento.porta import ResultadoInutilizacao
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_AUTORIZADO,
	SITUACAO_PENDENTE,
	SITUACAO_REJEITADO,
	TIPO_INUTILIZACAO,
)
from erpnext_brasil.integracao.certificado_a1 import (
	ambiente_sefaz_da_empresa,
	carregar_certificado_da_empresa,
)
from erpnext_brasil.integracao.configuracao_fiscal import agora_da_emissao
from erpnext_brasil.integracao.consumo_indevido import garantir_liberado, registrar_resposta
from erpnext_brasil.integracao.nfe_documento import emitente_da_empresa
from erpnext_brasil.integracao.registro_de_transmissao import ficou_sem_resposta, resposta_da_sefaz
from erpnext_brasil.integracao.serie_fiscal import numeros_fechados
from erpnext_brasil.integracao.tentativa_fiscal import (
	abrir_tentativa,
	tentativas_em_aberto,
	transmitir_tentativa,
	travar_documento,
)
from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz

__all__ = ["inutilizar_faixa"]

JA_EXISTE_PEDIDO = "563"
"""Já existe pedido de inutilização da mesma faixa. Fonte secundária: tabela de rejeições em bibliotecas de terceiros."""


def _emissor(company: str) -> tuple[str, str]:
	"""`(CNPJ, UF)` do emitente — o mesmo cadastro que a NF-e usa."""
	emitente, endereco = emitente_da_empresa(company)

	return emitente.cnpj, endereco["UF"]


def _transporte(company: str, ambiente: str, cnpj: str, uf: str) -> TransporteSefaz:
	pfx, senha = carregar_certificado_da_empresa(company)

	return TransporteSefaz(
		pfx=pfx,
		senha=senha,
		uf=uf,
		cnpj_emitente=cnpj,
		ambiente=ambiente,
		guarda=garantir_liberado,
		registrador=partial(registrar_resposta, company=company),
	)


@frappe.whitelist(methods=["POST"])
def inutilizar_faixa(numeracao: str, numero_inicial: int, numero_final: int, justificativa: str) -> dict:
	"""Inutiliza `numero_inicial`–`numero_final` da série `numeracao` (`Numeracao Fiscal`).

	Devolve `{"situacao", "protocolo", "registro"}`. A justificativa (15 a 255 caracteres) é validada pelo domínio
	puro (`montar_inutilizacao`).
	"""
	serie = travar_documento("Numeracao Fiscal", numeracao)
	serie.check_permission("write")

	inicio, fim = int(numero_inicial), int(numero_final)

	try:
		validar_faixa_a_inutilizar(
			inicio,
			fim,
			int(serie.ultimo_numero or 0),
			numeros_fechados(serie.company, serie.modelo, serie.serie, serie.name),
		)
	except InutilizacaoInvalida as erro:
		frappe.throw(str(erro))

	ambiente = ambiente_sefaz_da_empresa(serie.company)
	cnpj, uf = _emissor(serie.company)

	try:
		with _transporte(serie.company, ambiente, cnpj, uf) as transporte:
			registro, repetida = _tentativa_da_faixa(serie, ambiente, inicio, fim, justificativa)
			# Solta a série durante a espera: travada, nenhum caixa conseguiria número. A tentativa gravada já protege.
			frappe.db.commit()

			def enviar():
				return transporte.inutilizar(
					ano=agora_da_emissao().strftime("%y"),
					cnpj=cnpj,
					modelo=serie.modelo,
					serie=serie.serie,
					numero_inicial=str(inicio),
					numero_final=str(fim),
					justificativa=justificativa,
				)

			# A repetida pode já ter chegado à SEFAZ: ela não se apaga, nem quando este envio nem sai.
			resposta = resposta_da_sefaz(enviar) if repetida else transmitir_tentativa(registro, enviar)
	except InutilizacaoInvalida as erro:
		frappe.throw(str(erro))

	return _concluir(serie, registro.name, resposta, repetida)


def _tentativa_da_faixa(serie, ambiente: str, inicio: int, fim: int, justificativa: str):
	"""`(registro, repetida)`: a tentativa que ficou sem resposta, se for desta mesma faixa, ou uma nova.

	A inutilização não tem chave nem consulta. O que permite repeti-la é o próprio pedido: a SEFAZ o identifica pela
	faixa, e recusa o segundo igual (563). Outra faixa que cruze com a pendente é recusada aqui.
	"""
	for aberta in tentativas_em_aberto(serie, TIPO_INUTILIZACAO):
		if (aberta.numero_inicial, aberta.numero_final) == (inicio, fim):
			return aberta, True

		if aberta.numero_inicial <= fim and inicio <= aberta.numero_final:
			frappe.throw(
				_(
					"A inutilização da faixa {0} a {1} ficou sem resposta da SEFAZ. Repita essa mesma faixa antes de "
					"inutilizar outra que a inclua."
				).format(aberta.numero_inicial, aberta.numero_final)
			)

	campos = {"numero_inicial": inicio, "numero_final": fim, "justificativa": justificativa}

	return abrir_tentativa(serie, TIPO_INUTILIZACAO, ambiente, **campos), False


def _concluir(serie, nome: str, resposta, repetida: bool) -> dict:
	# A falta de resposta chega como `RespostaTransmissao`, que não tem homologação.
	homologada = isinstance(resposta, ResultadoInutilizacao) and resposta.homologada
	travar_documento(serie.doctype, serie.name)
	registro = frappe.get_doc("Transmissao Fiscal", nome, for_update=True)

	if registro.situacao == SITUACAO_AUTORIZADO:
		# Outra requisição repetiu a mesma faixa e já trouxe o protocolo: este 563 só o confirma.
		return {"situacao": registro.situacao, "protocolo": registro.protocolo, "registro": nome}

	if homologada:
		situacao = SITUACAO_AUTORIZADO
	elif ficou_sem_resposta(resposta) or (repetida and resposta.codigo == JA_EXISTE_PEDIDO):
		situacao = SITUACAO_PENDENTE
	else:
		situacao = SITUACAO_REJEITADO

	registro.update(
		{
			"situacao": situacao,
			"codigo_status": resposta.codigo,
			"mensagem": resposta.mensagem,
			"protocolo": resposta.protocolo if homologada else "",
		}
	)
	registro.save(ignore_permissions=True)

	if homologada:
		return {"situacao": situacao, "protocolo": resposta.protocolo, "registro": nome}

	frappe.db.commit()
	mensagem = _("A SEFAZ recusou a inutilização ({0}): {1}. Detalhes no registro {2}.")

	if situacao == SITUACAO_PENDENTE:
		mensagem = _(
			"A inutilização ficou sem desfecho ({0}): {1}. Ela pode ter sido aceita: repita a mesma faixa ou confira no "
			"portal da SEFAZ. Registro {2}."
		)

	# Queda e tempo esgotado não trazem código.
	frappe.throw(mensagem.format(resposta.codigo or _("sem resposta"), resposta.mensagem, nome))
