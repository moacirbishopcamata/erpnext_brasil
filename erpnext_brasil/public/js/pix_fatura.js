// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/** Pix "Copia e Cola" da fatura em aberto. Só consulta: gerar o código não registra pagamento. */

frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		const { docstatus, is_return, currency, party_account_currency, outstanding_amount } = frm.doc;
		const em_reais = currency === "BRL" && party_account_currency === "BRL";

		// O servidor confere tudo de novo: esconder o botão só poupa um clique que seria recusado.
		if (docstatus === 1 && !is_return && em_reais && flt(outstanding_amount) > 0) {
			frm.add_custom_button(__("Gerar Pix"), () => abrir_pix(frm), __("Brasil"));
		}
	},
});

function abrir_pix(frm) {
	frappe.call({
		method: "erpnext_brasil.integracao.pix.dados_do_pix",
		args: { fatura: frm.docname },
		callback({ message }) {
			if (message) {
				mostrar_pix(frm, message);
			}
		},
	});
}

/** A função do Frappe não diz nada quando o navegador nega a cópia, e a pessoa colaria outra coisa no banco. */
function copiar_codigo(codigo) {
	if (!navigator.clipboard || !window.isSecureContext) {
		frappe.utils.copy_to_clipboard(codigo);
		return;
	}

	navigator.clipboard.writeText(codigo).then(
		() => frappe.show_alert({ message: __("Código Pix copiado."), indicator: "green" }),
		() =>
			frappe.show_alert({
				message: __("O navegador não deixou copiar. Selecione o código e copie com Ctrl+C."),
				indicator: "orange",
			}),
	);
}

function mostrar_pix(frm, dados) {
	const mostrar_valor = (valor) => dialogo.set_value("valor", format_currency(valor, "BRL"));

	const dialogo = new frappe.ui.Dialog({
		title: __("Pix da fatura {0}", [frm.docname]),
		fields: [
			{ fieldname: "valor", fieldtype: "Data", label: __("Saldo a receber"), read_only: 1 },
			{
				fieldname: "cidade",
				fieldtype: "Data",
				label: __("Cidade da empresa"),
				reqd: 1,
				default: dados.cidade,
				description: dados.cidade
					? __("Sugerida pelo endereço da empresa. Confira antes de gerar.")
					: __("A empresa não tem endereço com cidade. Informe a cidade dela."),
				// O código já gerado leva a cidade anterior: some para não ser copiado por engano.
				onchange: () => dialogo.set_value("codigo", ""),
			},
			{
				fieldname: "codigo",
				fieldtype: "Small Text",
				label: __("Pix Copia e Cola"),
				read_only: 1,
				depends_on: "codigo",
			},
			{ fieldname: "copiar", fieldtype: "Button", label: __("Copiar código"), depends_on: "codigo" },
			{ fieldname: "aviso", fieldtype: "HTML" },
		],
		primary_action_label: __("Gerar código"),
		primary_action({ cidade }) {
			frappe.call({
				method: "erpnext_brasil.integracao.pix.gerar_pix",
				args: { fatura: frm.docname, cidade },
				callback({ message }) {
					if (message) {
						mostrar_valor(message.valor);
						dialogo.set_value("codigo", message.codigo);
					}
				},
			});
		},
	});

	dialogo.fields_dict.copiar.$input.on("click", () => copiar_codigo(dialogo.get_value("codigo")));
	dialogo.fields_dict.aviso.$wrapper.html(
		`<p class="text-muted">${__("O sistema não confirma o recebimento. Confira no banco e lance o pagamento na fatura.")}</p>`,
	);
	mostrar_valor(dados.valor);
	dialogo.show();
}
