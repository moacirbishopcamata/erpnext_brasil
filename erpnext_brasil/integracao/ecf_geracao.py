# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Gera o arquivo de importação da ECF de um ano-calendário e o registra no `Arquivo SPED`.

O que o arquivo é
-----------------
O PVA da ECF recupera a ECD e a ECF anterior e calcula o resto (`docs/ecf-fontes.md`). Este módulo gera só o
que a entrada exige: Bloco 0 (identificação, parâmetros, cadastro, signatários), `C` e `E` vazios e Bloco 9.
O retorno lista as etapas que ficam **fora** do sistema (`ETAPAS_FORA_DO_SISTEMA`): quem clica precisa saber o
que recebeu e o que falta, e não que "a ECF foi gerada".

De onde vem cada dado
---------------------
- Identificação e cadastro: `Company` e o `Address` escolhido por quem chama (`ecf_dados_empresa.py`).
- Parâmetros e signatários: a ficha `Respostas ECF` da empresa e do ano, que precisa estar **confirmada**.
- Optante do Simples: o regime tributário da empresa. Sem regime reconhecido a geração recusa em vez de supor.

Permissão antes de qualquer leitura (RT-02 da revisão total): o método é `@frappe.whitelist()` e `company` vem
do cliente. Nada é gravado com `ignore_permissions`.

Estado de verificação: camada Frappe, **não** exercitada contra bench real; ver `docs/ecf-estado.md`.
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from erpnext_brasil.contabil.arquivo_sped_registro import FINALIDADE_ORIGINAL, TIPO_ECF
from erpnext_brasil.contabil.ecf_aplicabilidade import EcfDispensada, exigir_aplicavel, optante_do_simples
from erpnext_brasil.contabil.ecf_arquivo import (
	codificar_arquivo_ecf,
	montar_arquivo_ecf,
	montar_bloco_0,
	serializar_arquivo_ecf,
	validar_estrutura,
)
from erpnext_brasil.contabil.ecf_campos import EcfInvalida
from erpnext_brasil.contabil.ecf_respostas import ETAPAS_FORA_DO_SISTEMA, periodo_do_ano, respostas_de
from erpnext_brasil.integracao.ecf_dados_empresa import (
	montar_dados_cadastrais_0030,
	montar_identificacao_0000,
)

__all__ = ["gerar_ecf"]


def _ficha_confirmada(company: str, ano_calendario: int):
	"""A ficha da empresa e do ano, já lida com permissão. Sem ficha ou sem confirmação, recusa."""
	nome = frappe.db.get_value("Respostas ECF", {"company": company, "ano_calendario": ano_calendario})

	if not nome:
		frappe.throw(
			_("Falta a ficha Respostas ECF de {0} para {1}: crie-a e responda os parâmetros.").format(
				company, ano_calendario
			),
			title=_("Falta responder"),
		)

	ficha = frappe.get_doc("Respostas ECF", nome)
	ficha.check_permission("read")

	if not ficha.confirmado:
		frappe.throw(
			_("A ficha {0} não foi confirmada: confira as respostas e marque a confirmação.").format(nome),
			title=_("Falta confirmar"),
		)

	return ficha


@frappe.whitelist(methods=["POST"])
# Lê o período inteiro dentro do pedido: repetida sem limite, ocuparia todos os processos do servidor.
@rate_limit(limit=10, seconds=60)
def gerar_ecf(company: str, address: str, ano_calendario: int) -> dict:
	"""Gera o arquivo do ano e cria o `Arquivo SPED` correspondente.

	Devolve `{"registro", "linhas", "etapas_fora_do_sistema"}`.
	"""
	# Antes de ler qualquer coisa: `company` vem do cliente.
	frappe.has_permission("Company", "read", company, throw=True)
	frappe.has_permission("Respostas ECF", "read", throw=True)
	frappe.has_permission("Arquivo SPED", "create", throw=True)

	ano_calendario = int(ano_calendario)
	ficha = _ficha_confirmada(company, ano_calendario)
	inicio, fim = periodo_do_ano(ano_calendario)

	try:
		respostas = respostas_de(ficha.as_dict())
		regime = frappe.db.get_value("Company", company, "br_regime_tributario")
		exigir_aplicavel(optante_do_simples(regime), respostas.orgao_publico, respostas.inativa_o_ano_todo)

		bloco_0 = montar_bloco_0(
			montar_identificacao_0000(company, inicio, fim, respostas.indicador_situacao_inicio_periodo, "0"),
			respostas.p10,
			respostas.p20,
			montar_dados_cadastrais_0030(company, address),
			respostas.p21,
			respostas.signatarios,
		)
		linhas = montar_arquivo_ecf(bloco_0)
		validar_estrutura(linhas)
		texto = serializar_arquivo_ecf(linhas)
		codificar_arquivo_ecf(texto)
	except EcfDispensada as e:
		frappe.throw(str(e), title=_("ECF dispensada"))
	except EcfInvalida as e:
		frappe.throw(
			str(e), title=_("Falta responder") if e.ausente else _("Dado inconsistente com o manual")
		)

	registro = frappe.get_doc(
		{
			"doctype": "Arquivo SPED",
			"company": company,
			"tipo": TIPO_ECF,
			"finalidade": FINALIDADE_ORIGINAL,
			"data_inicial": inicio,
			"data_final": fim,
			"situacao": "Gerado",
			"gerado_em": frappe.utils.now(),
		}
	)
	registro.registrar_conteudo(texto)
	registro.insert()
	registro.anexar_conteudo(texto)

	return {
		"registro": registro.name,
		"linhas": len(linhas),
		"etapas_fora_do_sistema": list(ETAPAS_FORA_DO_SISTEMA),
	}
