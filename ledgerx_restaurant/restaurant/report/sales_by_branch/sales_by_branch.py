import frappe
from frappe import _

from ledgerx_restaurant.reports_common import branch_sql, date_range, need_report_access


def execute(filters=None):
	filters = frappe._dict(filters or {})
	need_report_access()
	start, end = date_range(filters)
	extra, params = branch_sql(filters)
	rows = frappe.db.sql(
		"""select o.branch, b.brand, o.channel, count(*) as orders, sum(o.total) as sales, sum(o.discount) as discounts
		from `tabRestaurant Order` o inner join `tabRestaurant Branch` b on b.name = o.branch
		where o.status = 'Paid' and date(o.closed_on) between %(start)s and %(end)s""" + extra + """
		group by o.branch, b.brand, o.channel order by o.branch, o.channel""",
		{**params, "start": start, "end": end}, as_dict=True)
	for r in rows:
		r["average"] = round((r["sales"] or 0) / r["orders"], 2) if r["orders"] else 0
		r["channel"] = _(r["channel"])
	columns = [
		{"label": _("Branch"), "fieldname": "branch", "fieldtype": "Link", "options": "Restaurant Branch", "width": 160},
		{"label": _("Brand"), "fieldname": "brand", "fieldtype": "Data", "width": 130},
		{"label": _("Channel"), "fieldname": "channel", "fieldtype": "Data", "width": 120},
		{"label": _("Orders"), "fieldname": "orders", "fieldtype": "Int", "width": 90},
		{"label": _("Sales"), "fieldname": "sales", "fieldtype": "Currency", "width": 130},
		{"label": _("Discounts"), "fieldname": "discounts", "fieldtype": "Currency", "width": 120},
		{"label": _("Average Ticket"), "fieldname": "average", "fieldtype": "Currency", "width": 130},
	]
	return columns, rows
