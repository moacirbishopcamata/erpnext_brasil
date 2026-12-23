// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

frappe.query_reports["Lacunas de Numeracao"] = {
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
			fieldname: "primeiro_numero",
			label: __("A partir do número"),
			fieldtype: "Int",
			default: 1,
		},
	],
};
