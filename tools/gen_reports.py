"""Writes the standard script reports (json, js filters, py).  Run: python3 tools/gen_reports.py"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "ledgerx_restaurant", "restaurant", "report")
STAMP = "2026-12-28 12:00:00.000000"
ROLES = ["Restaurant Admin", "Restaurant Manager", "System Manager"]

DATE_FILTERS = [
	("from_date", "From Date", "Date", None, "frappe.datetime.add_days(frappe.datetime.get_today(), -29)"),
	("to_date", "To Date", "Date", None, "frappe.datetime.get_today()"),
]
BRANCH = ("branch", "Branch", "Link", "Restaurant Branch", None)
BRAND = ("brand", "Brand", "Data", None, None)
CHANNEL = ("channel", "Channel", "Select", "\\nDine-in\\nTakeaway\\nDelivery\\nAggregator", None)

HEAD = '''import frappe
from frappe import _

from ledgerx_restaurant.reports_common import branch_sql, date_range, need_report_access


'''

REPORTS = {
	"Sales by Branch": dict(ref="Restaurant Order", filters=DATE_FILTERS + [BRANCH, BRAND, CHANNEL], py=HEAD + '''def execute(filters=None):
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
'''),
	"Top Dishes": dict(ref="Restaurant Order", filters=DATE_FILTERS + [BRANCH, BRAND, CHANNEL], py=HEAD + '''def execute(filters=None):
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
'''),
	"Dish Margin": dict(ref="Menu Item", filters=[BRANCH], py=HEAD + '''def execute(filters=None):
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
'''),
	"Kitchen Times": dict(ref="Restaurant Order", filters=DATE_FILTERS + [BRANCH, BRAND], py=HEAD + '''def execute(filters=None):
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
'''),
	"Aggregator Commission": dict(ref="Restaurant Order", filters=DATE_FILTERS + [BRANCH, BRAND], py=HEAD + '''def execute(filters=None):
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
'''),
}


def scrub(n):
	return n.lower().replace(" ", "_")


for name, r in REPORTS.items():
	d = os.path.join(BASE, scrub(name))
	os.makedirs(d, exist_ok=True)
	open(os.path.join(BASE, "__init__.py"), "a").close()
	open(os.path.join(d, "__init__.py"), "a").close()
	open(os.path.join(d, scrub(name) + ".py"), "w", encoding="utf-8").write(r["py"])
	js_f = []
	for fn, label, ft, opt, dflt in r["filters"]:
		o = {"fieldname": fn, "label": label, "fieldtype": ft}
		if opt:
			o["options"] = opt
		js = json.dumps(o, ensure_ascii=False)
		js = js.replace("{", "{ __(", 0)
		js_f.append("\t\t{ fieldname: %s, label: __(%s), fieldtype: %s%s%s }" % (
			json.dumps(fn), json.dumps(label), json.dumps(ft), (", options: " + json.dumps(opt.replace("\\n", "\n"))) if opt else "",
			(", default: " + dflt) if dflt else ""))
	open(os.path.join(d, scrub(name) + ".js"), "w", encoding="utf-8").write(
		'frappe.query_reports[%s] = {\n\tfilters: [\n%s\n\t],\n};\n' % (json.dumps(name), ",\n".join(js_f)))
	with open(os.path.join(d, scrub(name) + ".json"), "w", encoding="utf-8") as fh:
		json.dump({"add_total_row": 1 if name in ("Sales by Branch", "Top Dishes", "Aggregator Commission") else 0, "creation": STAMP, "disabled": 0,
		           "docstatus": 0, "doctype": "Report", "idx": 0, "is_standard": "Yes", "modified": STAMP, "modified_by": "Administrator",
		           "module": "Restaurant", "name": name, "owner": "Administrator", "prepared_report": 0, "ref_doctype": r["ref"], "report_name": name,
		           "report_type": "Script Report", "roles": [{"role": x} for x in ROLES]}, fh, indent=1, ensure_ascii=False)
		fh.write("\n")
print("reports:", len(REPORTS))
