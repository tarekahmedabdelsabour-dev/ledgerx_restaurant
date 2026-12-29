import frappe
from frappe import _

from ledgerx_restaurant.reports_common import branch_sql, date_range, need_report_access


def execute(filters=None):
	from frappe.utils import flt

	from ledgerx_restaurant import costing, service
	from ledgerx_restaurant.permissions import branch_ok

	filters = frappe._dict(filters or {})
	need_report_access()
	branch = filters.get("branch")
	if branch and not branch_ok(branch):
		frappe.throw(_("You do not have permission for this branch"), frappe.PermissionError)
	warehouse = price_list = None
	if branch:
		warehouse, price_list = frappe.db.get_value("Restaurant Branch", branch, ["warehouse", "price_list"])
	prep = costing.prep_recipes()
	rows = []
	for m in frappe.get_all("Menu Item", filters={"enabled": 1}, fields=["name", "category", "rate"], order_by="name"):
		recipe = [(x.ingredient, flt(x.qty)) for x in frappe.get_all("Recipe Line", filters={"parent": m.name, "parenttype": "Menu Item"}, fields=["ingredient", "qty"], order_by="idx")]
		try:
			cost, missing = costing.menu_item_cost(recipe, prep, warehouse) if recipe else (0, [])
		except ValueError:
			cost, missing = 0, ["?"]
		price = service.menu_rate(m.name, price_list)
		known = bool(recipe) and not missing
		rows.append({"dish": m.name, "category": m.category, "price": price, "cost": cost if known else None,
		             "margin": round(price - cost, 2) if known else None,
		             "margin_percent": round((price - cost) * 100 / price, 1) if known and price else None,
		             "unknown": ", ".join(missing) if missing else ("" if recipe else _("No recipe"))})
	columns = [
		{"label": _("Dish"), "fieldname": "dish", "fieldtype": "Link", "options": "Menu Item", "width": 200},
		{"label": _("Category"), "fieldname": "category", "fieldtype": "Link", "options": "Menu Category", "width": 140},
		{"label": _("Menu Price"), "fieldname": "price", "fieldtype": "Currency", "width": 120},
		{"label": _("Dish Cost"), "fieldname": "cost", "fieldtype": "Currency", "width": 120},
		{"label": _("Margin"), "fieldname": "margin", "fieldtype": "Currency", "width": 120},
		{"label": _("Margin %"), "fieldname": "margin_percent", "fieldtype": "Percent", "width": 110},
		{"label": _("Dish Cost Unknown"), "fieldname": "unknown", "fieldtype": "Data", "width": 220},
	]
	return columns, rows
