frappe.query_reports["Sales by Branch"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -29) },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "branch", label: __("Branch"), fieldtype: "Link", options: "Restaurant Branch" },
		{ fieldname: "brand", label: __("Brand"), fieldtype: "Data" },
		{ fieldname: "channel", label: __("Channel"), fieldtype: "Select", options: "\nDine-in\nTakeaway\nDelivery\nAggregator" }
	],
};
