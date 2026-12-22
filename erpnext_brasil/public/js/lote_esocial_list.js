// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * Monta um Lote eSocial a partir dos holerites selecionados, na lista de Salary Slip.
 *
 * O último elo. A cadeia do eSocial estava inteira — montagem do S-1200, assinatura, lote,
 * transporte, transmissão — e **nenhuma tela a acionava**. Do ponto de vista de quem usa o
 * sistema, o app não declarava folha.
 *
 * Por que na lista de Salary Slip, e não na de Lote eSocial
 * ---------------------------------------------------------
 * O lote **nasce** daqui: é a seleção de holerites que o define. A lista de `Lote eSocial`
 * mostra o que já existe, e ali o que faz sentido é transmitir, não montar.
 *
 * Montar não transmite
 * --------------------
 * O lote nasce "Montado", de propósito: em eSocial, o que foi transmitido **não se
 * desfaz** — retificar exige outro evento, com o número do recibo do primeiro. Separar as
 * duas ações dá ao usuário o momento de conferir, e é a mesma razão de a importação de XML
 * não criar o documento sozinha.
 */

frappe.listview_settings["Salary Slip"] = frappe.listview_settings["Salary Slip"] || {};

const configuracao_anterior = frappe.listview_settings["Salary Slip"].onload;

frappe.listview_settings["Salary Slip"].onload = function (listview) {
	if (configuracao_anterior) {
		// O `hrms` configura coisas aqui: substituir sem chamar apagaria o que ele pôs, e
		// o sintoma seria um recurso alheio sumindo sem explicação.
		configuracao_anterior(listview);
	}

	listview.page.add_actions_menu_item(__("eSocial: remuneração (S-1200)"), () => montar(listview));
	listview.page.add_actions_menu_item(__("eSocial: pagamento (S-1210)"), () => pagar(listview));
};

function montar(listview) {
	const selecionados = listview.get_checked_items(true);

	if (!selecionados.length) {
		frappe.msgprint(__("Selecione ao menos um holerite."));

		return;
	}

	frappe.confirm(
		__(
			"Montar o S-1200 de <b>{0}</b> holerite(s)?<br><br>O lote fica montado para conferência. <b>Nada é transmitido agora</b>.",
			[selecionados.length],
		),
		() => chamar(selecionados),
	);
}

function pagar(listview) {
	const holerites = listview.get_checked_items(true);

	if (!holerites.length) {
		frappe.msgprint(__("Selecione ao menos um holerite."));

		return;
	}

	frappe.prompt(
		{
			fieldname: "data_pagamento",
			fieldtype: "Date",
			label: __("Data do pagamento"),
			description: __(
				"Fica gravada nos holerites que ainda não a têm. Em branco, vale a de cada holerite.",
			),
		},
		({ data_pagamento }) =>
			frappe.call({
				method: "erpnext_brasil.integracao.montagem_lote_esocial.montar_pagamentos",
				args: { holerites, data_pagamento: data_pagamento || null },
				freeze: true,
				freeze_message: __("Montando e assinando os eventos…"),
				callback: anunciar_lote,
			}),
		__("Pagamento da folha (S-1210)"),
		__("Montar lote"),
	);
}

function chamar(holerites) {
	frappe.call({
		method: "erpnext_brasil.integracao.montagem_lote_esocial.montar_lote",
		args: { holerites },
		// Assinar custa: por isso o `freeze`. Não há rede aqui.
		freeze: true,
		freeze_message: __("Montando e assinando os eventos…"),
		callback: anunciar_lote,
	});
}

function anunciar_lote({ message }) {
	if (!message) {
		return;
	}

	const { lote, eventos, retificacoes, avisos } = message;
	const partes = [
		__("Lote {0} montado com {1} evento(s), dos quais {2} retificam evento já aceito.", [
			`<a href="/app/lote-esocial/${encodeURIComponent(lote)}">${frappe.utils.escape_html(lote)}</a>`,
			eventos,
			retificacoes,
		]),
		...avisos.map((aviso) => frappe.utils.escape_html(aviso)),
		__("Confira e transmita pelo próprio lote."),
	];

	frappe.msgprint({
		title: __("Lote montado"),
		message: partes.join("<br><br>"),
		indicator: avisos.length ? "orange" : "green",
	});
}
