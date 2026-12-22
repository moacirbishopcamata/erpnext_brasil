// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * Monta o S-2200 (admissão no eSocial) a partir do Employee.
 *
 * Se faltar cadastro, o servidor recusa e lista tudo o que falta de uma vez.
 */

frappe.ui.form.on("Employee", {
	refresh(frm) {
		if (frm.is_new() || !frappe.model.can_create("Lote eSocial")) {
			return;
		}

		frm.add_custom_button(
			__("Montar admissão (S-2200)"),
			() =>
				frappe.call({
					method: "erpnext_brasil.integracao.montagem_lote_esocial.montar_admissao",
					args: { employee: frm.docname },
					freeze: true,
					freeze_message: __("Montando a admissão…"),
					callback({ message }) {
						if (message) {
							frappe.set_route("Form", "Lote eSocial", message.lote);
						}
					},
				}),
			__("eSocial"),
		);
	},
});
