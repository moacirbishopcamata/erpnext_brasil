// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * eSocial na Company: enviar as tabelas, fechar e reabrir a folha do mês.
 *
 * Nenhum botão transmite. Cada um monta um Lote eSocial, que se confere e se transmite na
 * própria tela do lote.
 */

frappe.ui.form.on("Company", {
	refresh(frm) {
		if (frm.is_new() || !frappe.model.can_create("Lote eSocial")) {
			return;
		}

		const grupo = __("eSocial");

		frm.add_custom_button(__("Montar tabelas"), () => tabelas(frm), grupo);
		frm.add_custom_button(__("Fechar folha do mês"), () => fechar(frm), grupo);
		frm.add_custom_button(__("Reabrir folha do mês"), () => reabrir(frm), grupo);
	},
});

function tabelas(frm) {
	frappe.call({
		method: "erpnext_brasil.integracao.montagem_lote_esocial.montar_tabelas",
		args: { company: frm.docname },
		freeze: true,
		freeze_message: __("Montando as tabelas do eSocial…"),
		callback: abrir_lote,
	});
}

function fechar(frm) {
	pedir_periodo(__("Fechar folha do mês"), (periodo) =>
		frappe.call({
			method: "erpnext_brasil.integracao.montagem_lote_esocial.montar_fechamento",
			args: { company: frm.docname, periodo },
			freeze: true,
			callback: abrir_lote,
		}),
	);
}

function reabrir(frm) {
	pedir_periodo(__("Reabrir folha do mês"), (periodo) =>
		frappe.call({
			method: "erpnext_brasil.integracao.montagem_lote_esocial.montar_reabertura",
			args: { company: frm.docname, periodo },
			freeze: true,
			callback: abrir_lote,
		}),
	);
}

function pedir_periodo(titulo, acao) {
	// O mês passado é o que se fecha no dia a dia: a folha de um mês fecha no seguinte.
	const mes_passado = frappe.datetime.add_months(frappe.datetime.get_today(), -1).slice(0, 7);

	frappe.prompt(
		{
			fieldname: "periodo",
			fieldtype: "Data",
			label: __("Período (AAAA-MM)"),
			default: mes_passado,
			reqd: 1,
		},
		({ periodo }) => acao(periodo),
		titulo,
		__("Montar lote"),
	);
}

function abrir_lote({ message }) {
	if (message) {
		frappe.show_alert({
			message: __("Lote montado com {0} evento(s). Confira e transmita.", [message.eventos]),
			indicator: "green",
		});
		frappe.set_route("Form", "Lote eSocial", message.lote);
	}
}
