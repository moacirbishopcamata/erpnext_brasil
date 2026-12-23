// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

frappe.query_reports["Bloqueios SEFAZ"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Empresa"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "ambiente",
			label: __("Ambiente"),
			fieldtype: "Select",
			options: ["", "Produção", "Homologação"],
		},
		{
			fieldname: "somente_ativos",
			label: __("Somente ativos"),
			fieldtype: "Check",
		},
	],
};
