// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * Botão "Gerar arquivo da ECF" na ficha Respostas ECF.
 *
 * O CTA pertence ao objeto: a ficha é a empresa mais o ano-calendário, e é ela que o back-end lê. O botão só
 * existe com a ficha salva e confirmada; em rascunho a tela diz o que falta em vez de esconder a ação.
 *
 * O endereço é pedido, não deduzido: a `Company` pode ter vários vinculados e o ERPNext não tem "endereço
 * fiscal" único sem ambiguidade (mesma razão do botão da EFD).
 *
 * O resultado lista as etapas que ficam fora do sistema. O arquivo é de importação para o PVA da ECF, que
 * recupera a ECD e a ECF anterior e calcula o resto; anunciar só "gerado" convidaria a tentar transmitir.
 */

frappe.ui.form.on("Respostas ECF", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		if (!frm.doc.confirmado) {
			frm.dashboard.set_headline_alert(
				__("Ficha em rascunho: confirme as respostas para poder gerar o arquivo da ECF."),
				"orange",
			);
			return;
		}

		frm.add_custom_button(__("Gerar arquivo da ECF"), () => abrir_dialogo(frm));
	},
});

function abrir_dialogo(frm) {
	const dialogo = new frappe.ui.Dialog({
		title: __("Gerar arquivo da ECF"),
		fields: [
			{
				fieldname: "address",
				fieldtype: "Link",
				options: "Address",
				label: __("Endereço fiscal"),
				reqd: 1,
				description: __(
					"A empresa pode ter vários endereços; a ECF declara um. A escolha é sua porque o sistema não tem como decidir sem ambiguidade.",
				),
				get_query() {
					// O vínculo mora numa tabela filha: filtrado sem esta consulta, o Frappe responde 403 e a lista fica vazia.
					return {
						query: "frappe.contacts.doctype.address.address.address_query",
						filters: { link_doctype: "Company", link_name: frm.doc.company },
					};
				},
			},
		],
		primary_action_label: __("Gerar"),
		primary_action({ address }) {
			dialogo.hide();
			gerar(frm, address);
		},
	});

	dialogo.show();
}

function gerar(frm, address) {
	frappe.call({
		method: "erpnext_brasil.integracao.ecf_geracao.gerar_ecf",
		args: { company: frm.doc.company, address, ano_calendario: frm.doc.ano_calendario },
		// Sem `freeze` o usuário clica de novo e produz um segundo arquivo idêntico.
		freeze: true,
		freeze_message: __("Montando o arquivo da ECF…"),
		callback(resposta) {
			if (!resposta.message) {
				return;
			}

			const { registro, linhas, etapas_fora_do_sistema } = resposta.message;
			const etapas = etapas_fora_do_sistema.map((etapa) => `<li>${frappe.utils.escape_html(etapa)}</li>`).join("");

			// Laranja, não verde: o arquivo é de importação e ainda não é a ECF entregue.
			frappe.msgprint({
				title: __("Arquivo gerado"),
				indicator: "orange",
				message: `${__("{0} — {1} linhas.", [registro, linhas])}<br><br>${__("O que continua fora do sistema:")}<ul>${etapas}</ul>`,
			});

			frappe.set_route("Form", "Arquivo SPED", registro);
		},
	});
}
