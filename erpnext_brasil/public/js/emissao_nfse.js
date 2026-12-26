// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * Botões da NFS-e na fatura de serviços: emitir, retomar o que ficou sem resposta, cancelar e ver o registro.
 *
 * Quem escolhe o botão é o servidor (`situacao_nfse`, campo `acao`), pela regra de
 * `fiscal/documento/situacao_nfse.py`. Aqui só se desenha: não há decisão sobre situação neste arquivo.
 *
 * `emissao_nfe.js` se cala na fatura de serviços, pelo mesmo motivo que na de transporte: "Emitir NF-e" ao lado de
 * "Emitir NFS-e" convidaria a emitir a nota errada.
 *
 * A tela é recarregada também quando a operação falha: a recusa e a falta de resposta mudam o registro e o botão.
 *
 * Os nomes têm sufixo `_nfse` porque os `.js` de um mesmo DocType compartilham o escopo global do navegador.
 */

const JUSTIFICATIVA_MINIMA_NFSE = 15;
const JUSTIFICATIVA_MAXIMA_NFSE = 255;

// Mesmo vocabulário de `Transmissao Nfse` e de `SITUACAO_NAO_EMITIDA`.
const COR_DA_SITUACAO_NFSE = {
	"Não emitida": "yellow",
	"Não Processada": "orange",
	Rejeitada: "orange",
	Pendente: "orange",
	Autorizada: "green",
	Cancelada: "red",
};

const BOTAO_DA_ACAO_NFSE = {
	emitir: { rotulo: () => __("Emitir NFS-e"), abrir: confirmar_e_emitir_nfse },
	retomar: { rotulo: () => __("Retomar NFS-e"), abrir: confirmar_e_emitir_nfse },
	cancelar: { rotulo: () => __("Cancelar NFS-e"), abrir: pedir_motivo_e_cancelar_nfse },
};

frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		// Rascunho não tem nota. A cancelada mostra: a nota dela continua valendo até ser cancelada na Sefin.
		if (frm.doc.docstatus === 0 || frm.doc.br_natureza_transporte) {
			return;
		}

		const name = frm.docname;

		frappe.call({
			method: "erpnext_brasil.integracao.situacao_nfse.situacao_nfse",
			args: { name },
			callback(resposta) {
				// A resposta pode chegar depois de o usuário passar a outra fatura.
				if (resposta.message && frm.docname === name) {
					montar_area_nfse(frm, resposta.message);
				}
			},
		});
	},
});

function montar_area_nfse(frm, situacao) {
	if (!situacao.registro && !situacao.acao && !situacao.impedimento) {
		return;
	}

	mostrar_situacao_nfse(frm, situacao);

	const botao = BOTAO_DA_ACAO_NFSE[situacao.acao];

	if (botao) {
		frm.add_custom_button(botao.rotulo(), () => botao.abrir(frm, situacao), __("Brasil"));
	}

	if (situacao.registro) {
		frm.add_custom_button(
			__("Ver a NFS-e"),
			() => frappe.set_route("Form", "Transmissao Nfse", situacao.registro),
			__("Brasil"),
		);
	}
}

// Na faixa do topo, e não em `dashboard.add_indicator`: no Frappe 16 os indicadores ficam na aba de conexões, fora da
// vista de quem abre a fatura. O formulário limpa a faixa a cada atualização.
function mostrar_situacao_nfse(frm, situacao) {
	const linhas = [];
	const sobrevive = frm.doc.docstatus === 2 && situacao.situacao === "Autorizada";

	if (situacao.registro) {
		linhas.push(__("NFS-e em {0}: {1}", [__(situacao.ambiente), __(situacao.situacao)]));
	}

	// `mensagem` é a resposta da Sefin. Na autorizada e na cancelada não há o que resolver.
	if (["Rejeitada", "Não Processada", "Pendente"].includes(situacao.situacao)) {
		linhas.push(situacao.mensagem);
	}

	if (sobrevive) {
		linhas.push(__("A fatura foi cancelada, mas a nota continua valendo até ser cancelada."));
	}

	if (situacao.cancelamento_pendente) {
		linhas.push(__("O pedido de cancelamento ficou sem resposta."));
	}

	if (situacao.impedimento) {
		linhas.push(__("NFS-e: {0}", [situacao.impedimento]));
	}

	if (linhas.length) {
		frm.dashboard.set_headline_alert(
			linhas.map((linha) => frappe.utils.escape_html(linha)).join("<br>"),
			sobrevive || situacao.cancelamento_pendente ? "orange" : COR_DA_SITUACAO_NFSE[situacao.situacao],
			true,
		);
	}
}

function confirmar_e_emitir_nfse(frm, situacao) {
	const pergunta =
		situacao.acao === "retomar"
			? __(
					"A Sefin não respondeu ao último envio. Consultar agora em <b>{0}</b>?<br><br>Se a nota não existir lá, a mesma nota é enviada de novo.",
					[__(situacao.ambiente)],
				)
			: __(
					"Emitir a NFS-e em <b>{0}</b>?<br><br>Depois de autorizada, ela só se desfaz por cancelamento, no prazo do município.",
					[__(situacao.ambiente)],
				);

	frappe.confirm(pergunta, () => emitir_nfse(frm));
}

function pedir_motivo_e_cancelar_nfse(frm, situacao) {
	// Sem resposta ao pedido anterior, o servidor o resolve primeiro, como estava; este só segue se aquele não valeu.
	const anterior = situacao.cancelamento_pendente || {};

	frappe.prompt(
		[
			{
				fieldname: "aviso",
				fieldtype: "HTML",
				hidden: situacao.cancelamento_pendente ? 0 : 1,
				options: __(
					"O pedido anterior ficou sem resposta. Ele é consultado antes e, se foi aceito, nada mais é enviado.",
				),
			},
			{
				label: __("Motivo"),
				fieldname: "motivo",
				fieldtype: "Select",
				reqd: 1,
				options: situacao.motivos.map(({ value, label }) => ({ value, label: __(label) })),
				default: anterior.motivo,
			},
			{
				label: __("Justificativa"),
				fieldname: "justificativa",
				fieldtype: "Small Text",
				reqd: 1,
				length: JUSTIFICATIVA_MAXIMA_NFSE,
				default: anterior.justificativa,
				description: __("De {0} a {1} caracteres, exigidos pela Sefin.", [
					JUSTIFICATIVA_MINIMA_NFSE,
					JUSTIFICATIVA_MAXIMA_NFSE,
				]),
			},
		],
		(valores) => {
			const justificativa = (valores.justificativa || "").trim();

			if (
				justificativa.length < JUSTIFICATIVA_MINIMA_NFSE ||
				justificativa.length > JUSTIFICATIVA_MAXIMA_NFSE
			) {
				frappe.msgprint(
					__("A justificativa precisa ter de {0} a {1} caracteres.", [
						JUSTIFICATIVA_MINIMA_NFSE,
						JUSTIFICATIVA_MAXIMA_NFSE,
					]),
				);

				return;
			}

			// Confirmação depois de escrever: cancelamento registrado não se desfaz.
			frappe.confirm(
				__("Cancelar a NFS-e em <b>{0}</b>? A operação não pode ser desfeita.", [
					__(situacao.ambiente),
				]),
				() => cancelar_nfse(frm, valores.motivo, justificativa),
			);
		},
		__("Cancelar NFS-e"),
		__("Continuar"),
	);
}

// `method:` por extenso: `test_costura_cliente` procura o literal e confere que ele existe e está exposto.

function emitir_nfse(frm) {
	frappe.call({
		method: "erpnext_brasil.integracao.emissao_nfse.emitir_nfse",
		args: { name: frm.docname },
		// Fala com a Sefin e demora.
		freeze: true,
		freeze_message: __("Emitindo a NFS-e…"),
		callback: (resposta) => anunciar_nfse(resposta, __("NFS-e autorizada.")),
		always: () => frm.reload_doc(),
	});
}

function cancelar_nfse(frm, motivo, justificativa) {
	frappe.call({
		method: "erpnext_brasil.integracao.cancelamento_nfse.cancelar_nfse",
		args: { name: frm.docname, motivo, justificativa },
		freeze: true,
		freeze_message: __("Cancelando a NFS-e…"),
		callback: (resposta) => anunciar_nfse(resposta, __("NFS-e cancelada.")),
		always: () => frm.reload_doc(),
	});
}

function anunciar_nfse(resposta, mensagem) {
	if (resposta.message) {
		frappe.show_alert({ message: mensagem, indicator: "green" }, 10);
	}
}
