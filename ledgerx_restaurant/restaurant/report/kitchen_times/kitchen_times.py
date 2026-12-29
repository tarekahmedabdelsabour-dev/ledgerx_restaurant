import frappe
from frappe import _

from ledgerx_restaurant.reports_common import branch_sql, date_range, need_report_access


def execute(filters=None):
	filters = frappe._dict(filters or {})
	need_report_access()
	start, end = date_range(filters)
	extra, params = branch_sql(filters)
	rows = frappe.db.sql(
		"""select l.station, date(l.sent_on) as day, count(*) as dishes,
		round(avg(timestampdiff(second, l.sent_on, l.ready_on)) / 60, 1) as average,
		round(max(timestampdiff(second, l.sent_on, l.ready_on)) / 60, 1) as longest
		from `tabRestaurant Order Line` l
		inner join `tabRestaurant Order` o on o.name = l.parent and l.parenttype = 'Restaurant Order'
		inner join `tabRestaurant Branch` b on b.name = o.branch
		where l.ready_on is not null and l.sent_on is not null and l.kitchen_status != 'Void'
		and date(l.sent_on) between %(start)s and %(end)s""" + extra + """
		group by l.station, date(l.sent_on) order by day desc, l.station""",
		{**params, "start": start, "end": end}, as_dict=True)
	columns = [
		{"label": _("Kitchen Station"), "fieldname": "station", "fieldtype": "Link", "options": "Kitchen Station", "width": 160},
		{"label": _("Date"), "fieldname": "day", "fieldtype": "Date", "width": 110},
		{"label": _("Dishes"), "fieldname": "dishes", "fieldtype": "Int", "width": 90},
		{"label": _("Average Minutes"), "fieldname": "average", "fieldtype": "Float", "width": 130},
		{"label": _("Longest Minutes"), "fieldname": "longest", "fieldtype": "Float", "width": 130},
	]
	return columns, rows
