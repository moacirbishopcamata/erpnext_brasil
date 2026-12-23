// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/** Lista das NFC-e em contingência: quantas faltam autorizar e desde quando, no alto da tela. */

const COR_DA_PENDENCIA = {
	Pendente: "orange",
	Autorizada: "green",
	Rejeitada: "red",
	Denegada: "red",
};

frappe.listview_settings["Pendencia Nfce"] = {
	get_indicator(doc) {
		return [__(doc.situacao), COR_DA_PENDENCIA[doc.situacao] || "gray", `situacao,=,${doc.situacao}`];
	},

	onload(listview) {
		frappe.call({
			method: "erpnext_brasil.integracao.fila_nfce.resumo_de_pendencias",
			callback(resposta) {
				const resumo = resposta.message;

				if (!resumo || !resumo.pendentes) {
					return;
				}

				const desde = frappe.datetime.comment_when(resumo.mais_antiga);
				const texto = resumo.vencidas
					? __("{0} pendente(s), a mais antiga {1}; {2} fora do prazo de 24 horas", [
							resumo.pendentes,
							$(desde).text(),
							resumo.vencidas,
						])
					: __("{0} pendente(s), a mais antiga {1}", [resumo.pendentes, $(desde).text()]);

				listview.page.set_indicator(texto, resumo.vencidas ? "red" : "orange");
			},
		});
	},
};
