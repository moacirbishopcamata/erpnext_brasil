// Copyright (c) 2026, ERPNext Brasil contributors
// License: MIT. See license.txt

frappe.query_reports["Notas por Situacao"] = {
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
			fieldname: "from_date",
			label: __("De"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("Até"),
			fieldtype: "Date",
			default: frappe.datetime.month_end(),
			reqd: 1,
		},
		{
			fieldname: "ambiente",
			label: __("Ambiente"),
			fieldtype: "Select",
			options: ["", "Produção", "Homologação"],
		},
	],
};
