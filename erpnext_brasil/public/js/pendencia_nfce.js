// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * Ações da NFC-e em contingência. A situação decide o que se oferece:
 *
 * - pendente: transmitir agora, sem esperar o agendador;
 * - rejeitada: gerar a nota de novo, depois de corrigir o cadastro;
 * - primeira nota autorizada: cancelar por substituição;
 * - primeira nota que não consta: inutilizar o número.
 *
 * As duas últimas chamam o mesmo método: é o servidor que lê a situação e escolhe o verbo.
 */

const JUSTIFICATIVA_MINIMA_NFCE = 15;

const ACAO_DA_PRIMEIRA_NOTA = {
	"Cancelar na SEFAZ": {
		rotulo: __("Cancelar a primeira nota"),
		confirmacao: __("Cancelar a primeira nota na SEFAZ? A operação não pode ser desfeita."),
	},
	"Inutilizar o número": {
		rotulo: __("Inutilizar o número da primeira nota"),
		confirmacao: __("Inutilizar o número na SEFAZ? A operação não pode ser desfeita."),
	},
};

frappe.ui.form.on("Pendencia Nfce", {
	refresh(frm) {
		if (frm.doc.situacao === "Pendente") {
			frm.add_custom_button(__("Transmitir agora"), () => transmitir_agora(frm));
		}

		const rejeitada = frm.doc.situacao === "Rejeitada";

		if (frm.doc.exige_tratamento) {
			frm.dashboard.set_headline_alert(
				rejeitada
					? __("O cupom já foi entregue e a nota não vale. Corrija o cadastro que a SEFAZ recusou e gere a nota de novo.")
					: __("O cupom já foi entregue e a nota não vale. Leve o motivo da recusa ao contador."),
				"red",
			);
		}

		if (rejeitada) {
			frm.add_custom_button(__("Gerar a nota de novo"), () => gerar_de_novo(frm));
		}

		const acao = ACAO_DA_PRIMEIRA_NOTA[frm.doc.primeira_nota];

		// Só uma nota autorizada pode substituir a primeira.
		if (acao && (frm.doc.primeira_nota !== "Cancelar na SEFAZ" || frm.doc.situacao === "Autorizada")) {
			frm.add_custom_button(acao.rotulo, () => resolver_primeira_nota(frm, acao));
		}
	},
});

function gerar_de_novo(frm) {
	frappe.call({
		method: "erpnext_brasil.integracao.regeracao_nfce.gerar_de_novo",
		args: { name: frm.docname },
		freeze: true,
		freeze_message: __("Gerando a nota…"),
		callback(resposta) {
			if (!resposta.message) {
				return;
			}

			frappe.show_alert(
				{
					message: __("Nota gerada com o mesmo número. Será transmitida pela fila ou por Transmitir agora."),
					indicator: "orange",
				},
				10,
			);
			frm.reload_doc();
		},
	});
}

function transmitir_agora(frm) {
	frappe.call({
		method: "erpnext_brasil.integracao.fila_nfce.transmitir_agora",
		args: { name: frm.docname },
		freeze: true,
		freeze_message: __("Transmitindo a NFC-e…"),
		callback(resposta) {
			const pendencia = resposta.message;

			if (!pendencia) {
				return;
			}

			const detalhe = [pendencia.codigo_status, pendencia.mensagem].filter(Boolean).join(" - ");

			frappe.show_alert(
				{
					message: `${__(pendencia.situacao)}. ${frappe.utils.escape_html(detalhe)}`,
					indicator: { Autorizada: "green", Pendente: "orange" }[pendencia.situacao] || "red",
				},
				10,
			);
			frm.reload_doc();
		},
	});
}

function resolver_primeira_nota(frm, acao) {
	frappe.prompt(
		{
			label: __("Justificativa"),
			fieldname: "justificativa",
			fieldtype: "Small Text",
			reqd: 1,
			length: 255,
			description: __("De {0} a 255 caracteres, exigidos pela SEFAZ.", [JUSTIFICATIVA_MINIMA_NFCE]),
		},
		(valores) => {
			const justificativa = (valores.justificativa || "").trim();

			if (justificativa.length < JUSTIFICATIVA_MINIMA_NFCE) {
				frappe.msgprint(
					__("A justificativa precisa de ao menos {0} caracteres.", [JUSTIFICATIVA_MINIMA_NFCE]),
				);

				return;
			}

			frappe.confirm(acao.confirmacao, () => enviar_resolucao(frm, justificativa));
		},
		acao.rotulo,
		__("Enviar"),
	);
}

function enviar_resolucao(frm, justificativa) {
	frappe.call({
		method: "erpnext_brasil.integracao.primeira_nota_nfce.resolver_primeira_nota",
		args: { name: frm.docname, justificativa },
		freeze: true,
		freeze_message: __("Enviando à SEFAZ…"),
		callback(resposta) {
			if (!resposta.message) {
				return;
			}

			frappe.show_alert({ message: __("Primeira nota resolvida."), indicator: "green" }, 10);
			frm.reload_doc();
		},
	});
}
