import frappe
from frappe import _

from ledgerx_restaurant.reports_common import branch_sql, date_range, need_report_access


def execute(filters=None):
	filters = frappe._dict(filters or {})
	need_report_access()
	start, end = date_range(filters)
	extra, params = branch_sql(filters)
	rows = frappe.db.sql(
		"""select l.menu_item as dish, m.category, sum(l.qty) as qty, sum(l.amount) as sales
		from `tabRestaurant Order Line` l
		inner join `tabRestaurant Order` o on o.name = l.parent and l.parenttype = 'Restaurant Order'
		inner join `tabRestaurant Branch` b on b.name = o.branch
		left join `tabMenu Item` m on m.name = l.menu_item
		where o.status = 'Paid' and l.kitchen_status != 'Void' and date(o.closed_on) between %(start)s and %(end)s""" + extra + """
		group by l.menu_item, m.category order by sum(l.qty) desc limit 200""",
		{**params, "start": start, "end": end}, as_dict=True)
	columns = [
		{"label": _("Dish"), "fieldname": "dish", "fieldtype": "Link", "options": "Menu Item", "width": 200},
		{"label": _("Category"), "fieldname": "category", "fieldtype": "Link", "options": "Menu Category", "width": 150},
		{"label": _("Quantity Sold"), "fieldname": "qty", "fieldtype": "Float", "width": 130},
		{"label": _("Sales"), "fieldname": "sales", "fieldtype": "Currency", "width": 130},
	]
	return columns, rows
