// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/**
 * A situação fiscal na faixa do topo do formulário, igual para NF-e, NFC-e, NFS-e, CT-e e MDF-e.
 *
 * Não usa `frm.dashboard.add_indicator`: no Frappe 16 os indicadores da `Sales Invoice` e da `Purchase Invoice` ficam na
 * aba de conexões, e quem abria a fatura não via que a nota tinha sido recusada.
 *
 * Sem documento emitido não há faixa: o botão "Emitir" já diz isso.
 *
 * O Frappe junta os `.js` de um formulário num script só. O `hooks.py` põe este arquivo em todo formulário que o usa.
 */

// Mesmo vocabulário de `fiscal/documento/situacao_fiscal.py`. A faixa só conhece seis cores, e não há cinza.
const COR_DA_SITUACAO_FISCAL = {
	Rejeitado: "orange",
	Pendente: "orange",
	Autorizado: "green",
	Denegado: "red",
	Cancelado: "red",
};

// Uma linha por texto. O formulário limpa a faixa a cada atualização.
function mostrar_faixa_fiscal(frm, linhas, cor) {
	if (linhas.length) {
		frm.dashboard.set_headline_alert(
			linhas.map((linha) => frappe.utils.escape_html(linha)).join("<br>"),
			cor,
			true,
		);
	}
}

// `avisos`: o que só a tela sabe, como `[texto, cor]`. A cor do último vence a da situação.
function mostrar_situacao_fiscal(frm, sigla, situacao, avisos = []) {
	const linhas = [];
	const motivos = situacao.motivos || [];
	const todos = [...avisos];

	if (situacao.situacao !== "Não emitido") {
		linhas.push(__("{0}: {1}", [sigla, __(situacao.situacao)]));
	}

	if (motivos.length) {
		linhas.push(__("O motivo está no registro {0}.", [motivos[motivos.length - 1]]));
	}

	if (situacao.cartas_de_correcao > 0) {
		linhas.push(__("Cartas de correção: {0}", [situacao.cartas_de_correcao]));
	}

	if (frm.doc.docstatus === 2 && situacao.vale) {
		todos.push([
			__("Cancelado só neste sistema. Na SEFAZ, o documento continua valendo até ser cancelado lá."),
			"orange",
		]);
	}

	mostrar_faixa_fiscal(
		frm,
		[...linhas, ...todos.map(([texto]) => texto)],
		todos.length ? todos[todos.length - 1][1] : COR_DA_SITUACAO_FISCAL[situacao.situacao],
	);
}
