# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Monta, assina e grava um `Lote eSocial`. São os pontos de entrada das telas.

Cada método lê um cadastro diferente e termina em `gravar_lote`, que decide o destino de cada
evento (`folha/esocial_historico.py`): incluir, alterar, retificar, ou não enviar o que já foi
aceito igual.

O certificado é aberto **uma vez** por lote: o `with` fica em volta do laço. Dentro dele, a
chave privada seria decifrada uma vez por empregado.

Montar não transmite
--------------------
O lote nasce "Montado". O que foi transmitido ao eSocial não se desfaz, só se retifica, e
separar as duas ações dá o momento de conferir.

O lote não é fatiado
--------------------
Acima do limite do leiaute a montagem é recusada, com o número. Fatiar sem pedir produziria
vários lotes de um clique, e quem transmitisse o primeiro acharia que transmitiu tudo.
"""

from datetime import datetime

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext_brasil.folha.esocial_evento import grupo_do_evento, normalizar_inscricao
from erpnext_brasil.folha.esocial_historico import EventoPreparado, decidir, resumo_do_evento
from erpnext_brasil.folha.esocial_id import TIPO_INSCRICAO_CNPJ, gerar_id_evento
from erpnext_brasil.folha.esocial_lote import (
	LIMITE_MAXIMO_EVENTOS_POR_LOTE,
	EventoLote,
	IdeEmpregadorLote,
	IdeTransmissorLote,
	LoteEventos,
	montar_xml_lote,
)
from erpnext_brasil.folha.esocial_lote_registro import SITUACAO_MONTADO
from erpnext_brasil.folha.esocial_montagem import montar_evento_assinado
from erpnext_brasil.integracao.certificado_a1 import carregar_certificado_da_empresa
from erpnext_brasil.integracao.configuracao_fiscal import transmissor_esocial_da_empresa
from erpnext_brasil.integracao.empregador_esocial import (
	AMBIENTE_POR_CODIGO,
	EmpregadorEsocial,
	empregador_da_empresa,
)
from erpnext_brasil.integracao.esocial_admissao import evento_de_admissao
from erpnext_brasil.integracao.esocial_fechamento import (
	evento_de_fechamento,
	evento_de_reabertura,
	exigir_periodo_aberto,
)
from erpnext_brasil.integracao.esocial_pagamento import avisos_do_irrf, eventos_de_pagamento
from erpnext_brasil.integracao.esocial_registro import envios_anteriores
from erpnext_brasil.integracao.esocial_tabelas import eventos_das_tabelas
from erpnext_brasil.integracao.folha_esocial import carregar_holerites, eventos_de_remuneracao
from erpnext_brasil.integracao.transporte_esocial import TransporteEsocial

__all__ = [
	"gravar_lote",
	"montar_admissao",
	"montar_fechamento",
	"montar_lote",
	"montar_pagamentos",
	"montar_reabertura",
	"montar_tabelas",
]

_SEMPRE_NOVOS = frozenset({"S-1298", "S-1299"})
"""Eventos sem retificação: fechar de novo, depois de reabrir, é outro fechamento."""


def _destinos(empregador: EmpregadorEsocial, eventos: list[EventoPreparado]) -> list[tuple]:
	"""`(evento, resumo, decisão)` do que há para enviar. Recusa se houver envio sem resposta."""
	destinos, pendentes = [], set()

	for evento in eventos:
		try:
			resumo = resumo_do_evento(evento)
		except ValueError as e:
			frappe.throw(_("{0} de {1}: {2}").format(evento.tipo, evento.referencia, e))

		anteriores = envios_anteriores(empregador, (evento.tipo,), evento.periodo, evento.referencia)

		if evento.tipo in _SEMPRE_NOVOS:
			anteriores = [envio for envio in anteriores if not envio.nr_recibo]

		decisao = decidir(anteriores, resumo)

		if decisao.lote_pendente:
			pendentes.add(decisao.lote_pendente)
		elif not decisao.repetido:
			destinos.append((evento, resumo, decisao))

	if pendentes:
		frappe.throw(
			_(
				"Já há lote com estes eventos, sem resposta: {0}. Transmita, consulte ou exclua-o antes."
			).format(", ".join(sorted(pendentes)))
		)

	if not destinos:
		frappe.throw(_("Nada a enviar: tudo já foi aceito pelo eSocial, sem mudança desde então."))

	if len(destinos) > LIMITE_MAXIMO_EVENTOS_POR_LOTE:
		frappe.throw(
			_("São {0} eventos, e o lote aceita {1}. Selecione menos registros.").format(
				len(destinos), LIMITE_MAXIMO_EVENTOS_POR_LOTE
			)
		)

	return destinos


def gravar_lote(
	empregador: EmpregadorEsocial, eventos: list[EventoPreparado], momento: datetime | None = None
) -> dict:
	"""Assina os eventos e grava o `Lote eSocial`. Devolve `{"lote", "eventos", "retificacoes"}`.

	`momento` é injetável para que o `Id` dos eventos seja determinístico em teste."""
	destinos = _destinos(empregador, eventos)
	grupo = grupo_do_evento(destinos[0][0].tipo)
	quando = momento or datetime.now()
	transmissor = normalizar_inscricao(transmissor_esocial_da_empresa(empregador.company))
	pfx, senha = carregar_certificado_da_empresa(empregador.company)
	assinados, linhas = [], []

	with TransporteEsocial(pfx=pfx, senha=senha, ambiente=empregador.ambiente) as transporte:
		for sequencial, (evento, resumo, decisao) in enumerate(destinos, start=1):
			id_evento = gerar_id_evento(
				tp_insc=TIPO_INSCRICAO_CNPJ,
				nr_insc=empregador.nr_insc,
				momento=quando,
				sequencial=sequencial,
			)
			arvore = evento.montar(id_evento, decisao)
			assinados.append(
				EventoLote(
					id_evento=id_evento,
					xml_assinado=montar_evento_assinado(arvore, id_evento, transporte.assinador),
				)
			)
			linhas.append(
				{
					"id_evento": id_evento,
					"tipo_evento": evento.tipo,
					"referencia": evento.referencia,
					"periodo": evento.periodo,
					"resumo": resumo,
				}
			)

	lote = LoteEventos(
		grupo=grupo,
		ide_empregador=IdeEmpregadorLote(tp_insc=TIPO_INSCRICAO_CNPJ, nr_insc=empregador.nr_insc),
		ide_transmissor=IdeTransmissorLote(tp_insc=TIPO_INSCRICAO_CNPJ, nr_insc=transmissor),
		eventos=tuple(assinados),
	)
	registro = frappe.get_doc(
		{
			"doctype": "Lote eSocial",
			"company": empregador.company,
			"grupo": grupo,
			"ambiente": AMBIENTE_POR_CODIGO[empregador.ambiente],
			"situacao": SITUACAO_MONTADO,
			"xml_enviado": montar_xml_lote(lote),
			"eventos": linhas,
		}
	)
	registro.insert()

	return {
		"lote": registro.name,
		"eventos": len(linhas),
		"retificacoes": sum(1 for _evento, _resumo, decisao in destinos if decisao.nr_recibo),
		"avisos": [],
	}


def _da_empresa(company: str) -> EmpregadorEsocial:
	frappe.has_permission("Lote eSocial", "create", throw=True)
	frappe.has_permission("Company", "read", company, throw=True)

	return empregador_da_empresa(company)


def _dos_holerites(holerites: list[str] | str) -> tuple[list, EmpregadorEsocial]:
	"""Lê os holerites, que têm de ser de uma empresa só: o empregador é um por lote."""
	nomes = frappe.parse_json(holerites) if isinstance(holerites, str) else holerites

	if not nomes:
		frappe.throw(_("Selecione ao menos um holerite."))

	documentos = carregar_holerites(nomes)
	empresas = {documento.company for documento in documentos}

	if len(empresas) > 1:
		frappe.throw(
			_("Um lote do eSocial é de uma empresa só; a seleção tem {0}: {1}.").format(
				len(empresas), ", ".join(sorted(empresas))
			)
		)

	return documentos, _da_empresa(empresas.pop())


@frappe.whitelist(methods=["POST"])
def montar_lote(holerites: list[str] | str) -> dict:
	"""S-1200 dos holerites selecionados: o que é devido."""
	frappe.has_permission("Lote eSocial", "create", throw=True)
	documentos, empregador = _dos_holerites(holerites)
	eventos = eventos_de_remuneracao(documentos, empregador)
	exigir_periodo_aberto(empregador, {evento.periodo for evento in eventos})

	return gravar_lote(empregador, eventos)


@frappe.whitelist(methods=["POST"])
def montar_pagamentos(holerites: list[str] | str, data_pagamento: str | None = None) -> dict:
	"""S-1210 dos holerites selecionados: o que foi pago, e quando."""
	frappe.has_permission("Lote eSocial", "create", throw=True)
	documentos, empregador = _dos_holerites(holerites)
	eventos = eventos_de_pagamento(
		documentos, empregador, getdate(data_pagamento) if data_pagamento else None
	)
	exigir_periodo_aberto(empregador, {evento.periodo for evento in eventos})

	return {**gravar_lote(empregador, eventos), "avisos": avisos_do_irrf(documentos)}


@frappe.whitelist(methods=["POST"])
def montar_tabelas(company: str) -> dict:
	"""S-1000 e, depois de ele ser aceito, S-1005, S-1010 e S-1020."""
	frappe.has_permission("Lote eSocial", "create", throw=True)
	empregador = _da_empresa(company)

	return gravar_lote(empregador, eventos_das_tabelas(empregador))


@frappe.whitelist(methods=["POST"])
def montar_admissao(employee: str) -> dict:
	"""S-2200 de um empregado."""
	frappe.has_permission("Lote eSocial", "create", throw=True)
	frappe.has_permission("Employee", "read", employee, throw=True)
	empregador = _da_empresa(frappe.db.get_value("Employee", employee, "company"))

	return gravar_lote(empregador, [evento_de_admissao(employee, empregador)])


@frappe.whitelist(methods=["POST"])
def montar_fechamento(company: str, periodo: str) -> dict:
	"""S-1299: fecha a folha do período."""
	frappe.has_permission("Lote eSocial", "create", throw=True)
	empregador = _da_empresa(company)

	return gravar_lote(empregador, [evento_de_fechamento(empregador, periodo)])


@frappe.whitelist(methods=["POST"])
def montar_reabertura(company: str, periodo: str) -> dict:
	"""S-1298: reabre um período fechado."""
	frappe.has_permission("Lote eSocial", "create", throw=True)
	empregador = _da_empresa(company)

	return gravar_lote(empregador, [evento_de_reabertura(empregador, periodo)])
