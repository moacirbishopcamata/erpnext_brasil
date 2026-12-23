// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

/** Simulação do split payment a partir da nota de venda. Só consulta: nada é gravado. */

frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		// Devolução tem valores negativos, e a regra de estorno ainda não foi definida.
		if (frm.doc.__islocal || frm.doc.is_return) {
			return;
		}

		frm.add_custom_button(__("Simular split payment"), () => abrir_split(frm), __("Brasil"));
	},
});

function abrir_split(frm) {
	const no_simplificado = "eval:doc.procedimento=='simplificado'";
	const no_padrao = "eval:doc.procedimento=='padrao'";

	const dialogo = new frappe.ui.Dialog({
		title: __("Simular split payment"),
		fields: [
			{
				fieldname: "procedimento",
				fieldtype: "Select",
				label: __("Procedimento"),
				options: [
					{ value: "padrao", label: __("Padrão") },
					{ value: "simplificado", label: __("Simplificado") },
				],
				default: "padrao",
				onchange: () => dialogo.fields_dict.resultado.$wrapper.empty(),
			},
			{ fieldname: "ibs_extinto", fieldtype: "Currency", label: __("IBS já extinto"), depends_on: no_padrao },
			{ fieldname: "cbs_extinta", fieldtype: "Currency", label: __("CBS já extinta"), depends_on: no_padrao },
			{
				fieldname: "percentual_ibs",
				fieldtype: "Float",
				label: __("Percentual de IBS (%)"),
				depends_on: no_simplificado,
			},
			{
				fieldname: "percentual_cbs",
				fieldtype: "Float",
				label: __("Percentual de CBS (%)"),
				depends_on: no_simplificado,
			},
			{ fieldname: "resultado", fieldtype: "HTML" },
		],
		primary_action_label: __("Calcular"),
		primary_action(valores) {
			frappe.call({
				method: "erpnext_brasil.integracao.split_payment.simular_split",
				args: { nota: frm.docname, ...valores },
				callback(resposta) {
					if (resposta.message) {
						mostrar_split(frm, dialogo, resposta.message);
					}
				},
			});
		},
	});

	dialogo.show();
}

function mostrar_split(frm, dialogo, simulacao) {
	const moeda = (valor) => format_currency(valor, frm.doc.currency);
	const linha = (rotulo, p) =>
		`<tr><td>${rotulo}</td><td>${moeda(p.valor)}</td><td>${moeda(p.ibs)}</td>` +
		`<td>${moeda(p.cbs)}</td><td>${moeda(p.fornecedor)}</td></tr>`;
	const cabecalho = [__("Parcela"), __("Pago"), __("IBS"), __("CBS"), __("Fornecedor")];
	const rotulo = (p) => {
		if (!simulacao.tem_adiantamento) {
			return p.numero;
		}
		return p.numero === 1 ? __("Adiantamento") : p.numero - 1;
	};
	const total = {
		valor: simulacao.total_pago,
		ibs: simulacao.total_ibs,
		cbs: simulacao.total_cbs,
		fornecedor: simulacao.total_fornecedor,
	};
	const aviso = __("Simulação: nenhum valor é retido, pago ou lançado. Confira a regra oficial antes de decidir.");

	dialogo.fields_dict.resultado.$wrapper.html(
		`<div class="table-responsive"><table class="table table-bordered"><thead><tr>${cabecalho.map((c) => `<th>${c}</th>`).join("")}</tr></thead>` +
			`<tbody>${simulacao.parcelas.map((p) => linha(rotulo(p), p)).join("")}${linha(__("Total"), total)}</tbody></table></div>` +
			`<p class="text-muted">${aviso}</p>`,
	);
}
