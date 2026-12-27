// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * Inutilização de uma faixa na tela da série. Os limites são espelho de `fiscal/documento/inutilizacao.py`: o servidor
 * confere tudo de novo, inclusive se algum número da faixa já foi usado.
 */

const JUSTIFICATIVA_MINIMA_INUTILIZACAO = 15;
const JUSTIFICATIVA_MAXIMA_INUTILIZACAO = 255;
const MODELOS_QUE_SE_INUTILIZAM = ["55", "65"];

frappe.ui.form.on("Numeracao Fiscal", {
	refresh(frm) {
		const consumiu = !frm.is_new() && frm.doc.ultimo_numero > 0;

		if (consumiu && MODELOS_QUE_SE_INUTILIZAM.includes(frm.doc.modelo) && frm.has_perm("write")) {
			frm.add_custom_button(__("Inutilizar faixa"), () => pedir_faixa(frm));
		}
	},
});

function pedir_faixa(frm) {
	const numero = (fieldname, label) => ({
		fieldname,
		label,
		fieldtype: "Int",
		reqd: 1,
		description: __("De 1 a {0}, o último número consumido.", [frm.doc.ultimo_numero]),
	});

	const dialogo = new frappe.ui.Dialog({
		title: __("Inutilizar faixa da série {0}", [frappe.utils.escape_html(frm.doc.serie)]),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__(
					"Declara à SEFAZ que estes números nunca foram usados. O relatório Lacunas de Numeracao mostra os candidatos.",
				)}</p>`,
			},
			numero("numero_inicial", __("Número inicial")),
			numero("numero_final", __("Número final")),
			{
				fieldname: "justificativa",
				label: __("Justificativa"),
				fieldtype: "Small Text",
				reqd: 1,
				length: JUSTIFICATIVA_MAXIMA_INUTILIZACAO,
				description: __("De {0} a {1} caracteres, exigidos pela SEFAZ.", [
					JUSTIFICATIVA_MINIMA_INUTILIZACAO,
					JUSTIFICATIVA_MAXIMA_INUTILIZACAO,
				]),
			},
		],
		primary_action_label: __("Inutilizar"),
		primary_action(valores) {
			const justificativa = (valores.justificativa || "").trim();
			const recusa = motivo_da_recusa(frm, valores, justificativa);

			if (recusa) {
				frappe.msgprint(recusa);

				return;
			}

			frappe.confirm(
				__("Inutilizar os números {0} a {1} na SEFAZ? A operação não pode ser desfeita.", [
					valores.numero_inicial,
					valores.numero_final,
				]),
				() => enviar_inutilizacao(frm, { ...valores, justificativa }, dialogo),
			);
		},
	});

	dialogo.show();
}

function motivo_da_recusa(frm, valores, justificativa) {
	if (valores.numero_inicial < 1 || valores.numero_final < valores.numero_inicial) {
		return __("O número final não pode ser menor que o inicial, e os dois começam em 1.");
	}

	if (valores.numero_final > frm.doc.ultimo_numero) {
		return __("A faixa passa do último número consumido, {0}.", [frm.doc.ultimo_numero]);
	}

	if (
		justificativa.length < JUSTIFICATIVA_MINIMA_INUTILIZACAO ||
		justificativa.length > JUSTIFICATIVA_MAXIMA_INUTILIZACAO
	) {
		return __("A justificativa precisa ter de {0} a {1} caracteres.", [
			JUSTIFICATIVA_MINIMA_INUTILIZACAO,
			JUSTIFICATIVA_MAXIMA_INUTILIZACAO,
		]);
	}

	return "";
}

function enviar_inutilizacao(frm, valores, dialogo) {
	frappe.call({
		method: "erpnext_brasil.integracao.inutilizacao_fiscal.inutilizar_faixa",
		args: {
			numeracao: frm.docname,
			numero_inicial: valores.numero_inicial,
			numero_final: valores.numero_final,
			justificativa: valores.justificativa,
		},
		freeze: true,
		freeze_message: __("Enviando à SEFAZ…"),
		callback(resposta) {
			const feito = resposta.message;

			// Recusa e falta de resposta chegam como erro do servidor, com o registro citado na mensagem. O diálogo
			// continua aberto: a faixa se corrige ou se repete sem digitar tudo de novo.
			if (!feito) {
				return;
			}

			dialogo.hide();

			frappe.msgprint({
				title: __("Faixa inutilizada"),
				indicator: "green",
				message: [
					__("Números {0} a {1}.", [valores.numero_inicial, valores.numero_final]),
					__("Protocolo: {0}", [frappe.utils.escape_html(feito.protocolo)]),
					frappe.utils.get_form_link("Transmissao Fiscal", feito.registro, true),
				].join("<br>"),
			});
		},
	});
}
