import frappe
from frappe import _

from ledgerx_restaurant.reports_common import branch_sql, date_range, need_report_access


def execute(filters=None):
	filters = frappe._dict(filters or {})
	need_report_access()
	start, end = date_range(filters)
	extra, params = branch_sql(filters)
	rows = frappe.db.sql(
		"""select o.partner, count(*) as orders, sum(o.total) as sales, sum(o.commission_amount) as commission
		from `tabRestaurant Order` o inner join `tabRestaurant Branch` b on b.name = o.branch
		where o.status = 'Paid' and o.channel = 'Aggregator' and date(o.closed_on) between %(start)s and %(end)s""" + extra + """
		group by o.partner order by sum(o.total) desc""",
		{**params, "start": start, "end": end}, as_dict=True)
	for r in rows:
		r["net"] = round((r["sales"] or 0) - (r["commission"] or 0), 2)
	columns = [
		{"label": _("Delivery Partner"), "fieldname": "partner", "fieldtype": "Link", "options": "Delivery Partner", "width": 180},
		{"label": _("Orders"), "fieldname": "orders", "fieldtype": "Int", "width": 90},
		{"label": _("Sales"), "fieldname": "sales", "fieldtype": "Currency", "width": 130},
		{"label": _("Commission"), "fieldname": "commission", "fieldtype": "Currency", "width": 130},
		{"label": _("Net After Commission"), "fieldname": "net", "fieldtype": "Currency", "width": 160},
	]
	return columns, rows
