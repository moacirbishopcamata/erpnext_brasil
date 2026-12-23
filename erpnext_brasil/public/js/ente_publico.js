// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/** Destaca o ente público no topo da tela e diz o que muda. A classificação vem do servidor. */

(() => {
	const TELAS = [
		"Customer",
		"Supplier",
		"Company",
		"Sales Order",
		"Delivery Note",
		"Sales Invoice",
		"POS Invoice",
		"Purchase Order",
		"Purchase Receipt",
		"Purchase Invoice",
	];

	function pendencias(frm) {
		const doc = frm.doc;

		if (doc.docstatus !== 0) {
			return [];
		}

		const lista = [];

		if (["Sales Invoice", "Delivery Note"].includes(frm.doctype)) {
			if (!doc.br_nota_empenho) {
				lista.push(__("informe a nota de empenho"));
			}

			if (!doc.br_operacao_governo) {
				lista.push(__("escolha a operação com ente público (obrigatória na NF-e com a cobrança de 2027)"));
			}
		}

		if (frm.doctype === "Sales Invoice" && !doc.br_natureza_retencao) {
			lista.push(__("escolha a natureza do fornecimento para calcular a retenção"));
		}

		return lista;
	}

	function pendencias_da_compra(frm) {
		const doc = frm.doc;

		if (doc.docstatus !== 0) {
			return [];
		}

		return [
			!doc.br_nota_empenho && __("informe a nota de empenho"),
			!doc.br_natureza_retencao && __("escolha a natureza do fornecimento para calcular a retenção"),
		].filter(Boolean);
	}

	function faixa(titulo, itens) {
		const texto = itens.length ? `${__("Falta")}: ${itens.join("; ")}.` : "";

		return $(`<div class="form-message blue brasil-ente-publico"></div>`)
			.append($("<strong></strong>").text(titulo))
			.append(texto ? $("<div></div>").text(texto) : "");
	}

	function destacar(frm) {
		frm.page.wrapper.find(".brasil-ente-publico").remove();

		const faixas = [];

		if (frm.doc.br_ente_publico) {
			faixas.push(faixa(frm.doc.br_ente_publico, pendencias(frm)));
		}

		if (frm.doc.br_empresa_ente_publico) {
			faixas.push(faixa(__("Sua empresa é ente público"), pendencias_da_compra(frm)));
		}

		if (faixas.length) {
			$(frm.layout.wrapper).prepend(faixas);
			frm.page.wrapper
				.find(".title-area")
				.first()
				.append($(`<span class="indicator-pill blue brasil-ente-publico"></span>`).text(__("Ente público")));
		}
	}

	TELAS.forEach((doctype) => {
		frappe.ui.form.on(doctype, {
			refresh: destacar,
			br_ente_publico: destacar,
			br_nota_empenho: destacar,
			br_operacao_governo: destacar,
			br_natureza_retencao: destacar,
		});
	});
})();
