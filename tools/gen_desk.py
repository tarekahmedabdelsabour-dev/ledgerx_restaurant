"""Writes the workspace, sidebar, dock and icon files for the Restaurant tile (route /desk/restaurant).
Run from the repo root: python3 tools/gen_desk.py"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "ledgerx_restaurant")
STAMP = "2026-12-12 07:00:00.000000"
APP, MODULE, TITLE = "ledgerx_restaurant", "Restaurant", "Restaurant"

# (label, link_to, link_type, icon, report_ref_doctype)
ITEMS = [
	("Restaurant Order", "Restaurant Order", "DocType", "receipt", None),
	("Sales by Branch", "Sales by Branch", "Report", "bar-chart", "Restaurant Order"),
	("Top Dishes", "Top Dishes", "Report", "star", "Restaurant Order"),
	("Dish Margin", "Dish Margin", "Report", "percent", "Menu Item"),
	("Kitchen Times", "Kitchen Times", "Report", "clock", "Restaurant Order"),
	("Aggregator Commission", "Aggregator Commission", "Report", "motorbike", "Restaurant Order"),
	("Menu Item", "Menu Item", "DocType", "utensils", None),
	("Menu Category", "Menu Category", "DocType", "list", None),
	("Prep Recipe", "Prep Recipe", "DocType", "flask", None),
	("Restaurant Table", "Restaurant Table", "DocType", "layout-grid", None),
	("Kitchen Station", "Kitchen Station", "DocType", "flame", None),
	("Restaurant Branch", "Restaurant Branch", "DocType", "building", None),
	("Delivery Partner", "Delivery Partner", "DocType", "truck", None),
	("Restaurant Settings", "Restaurant Settings", "DocType", "settings", None),
]
# page shortcuts opened in the same tab (standalone screens)
URLS = [("Cashier Screen", "/restaurant-pos"), ("Kitchen Screen", "/kitchen-display")]


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dash  # noqa: E402

CARDS = [
	("Open Restaurant Orders", "Restaurant Order", [("status", "=", "Open")]),
	("Open Delivery Orders", "Restaurant Order", [("status", "=", "Open"), ("channel", "=", "Delivery")]),
	("Paid Orders Without Stock Issue", "Restaurant Order", [("status", "=", "Paid"), ("stock_issued", "=", 0), ("stock_note", "is", "set")]),
]
CHARTS = [
	{"name": "Restaurant Orders by Channel", "doctype": "Restaurant Order", "kind": "group", "by": "channel", "type": "Donut", "filters": [("status", "=", "Paid")]},
	{"name": "Restaurant Orders per Day", "doctype": "Restaurant Order", "kind": "Count", "date": "closed_on", "timespan": "Last Month", "interval": "Daily", "type": "Bar", "filters": [("status", "=", "Paid")]},
	{"name": "Restaurant Sales per Week", "doctype": "Restaurant Order", "kind": "Sum", "date": "closed_on", "value": "total", "timespan": "Last Quarter", "interval": "Weekly", "type": "Line", "col": 12, "filters": [("status", "=", "Paid")]},
]


def dump(path, data):
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w", encoding="utf-8") as fh:
		json.dump(data, fh, indent=1, ensure_ascii=False)
		fh.write("\n")


def shortcuts():
	out = []
	for label, link, kind, _icon, ref in ITEMS:
		s = {"label": label, "link_to": link, "type": kind}
		if kind == "DocType":
			s["doc_view"] = "List"
		else:
			s["report_ref_doctype"] = ref
		out.append(s)
	for label, url in URLS:
		out.append({"label": label, "type": "URL", "url": url})
	return out


content = [{"id": "rs_header", "type": "header", "data": {"text": '<span class="h4"><b>Restaurant</b></span>', "col": 12}}]
dash_blocks, nc_rows, ch_rows = dash.build(os.path.join(PKG, "restaurant"), MODULE, STAMP, "rs", CARDS, CHARTS)
content.extend(dash_blocks)
for i, label in enumerate([u[0] for u in URLS] + [x[0] for x in ITEMS]):
	content.append({"id": f"rs_sc_{i}", "type": "shortcut", "data": {"shortcut_name": label, "col": 3}})

dump(os.path.join(PKG, "restaurant", "workspace", "restaurant", "restaurant.json"), {
	"charts": ch_rows, "content": json.dumps(content), "creation": STAMP, "custom_blocks": [], "docstatus": 0, "doctype": "Workspace",
	"for_user": "", "hide_custom": 1, "icon": "utensils", "idx": 1, "is_hidden": 0, "label": TITLE, "title": TITLE, "type": "Workspace", "standard": 1, "links": [],
	"modified": STAMP, "modified_by": "Administrator", "module": MODULE, "name": TITLE, "number_cards": nc_rows,
	"owner": "Administrator", "parent_page": "", "public": 1, "quick_lists": [], "roles": [], "sequence_id": 33.0,
	"shortcuts": shortcuts(),
})

items = [{"child": 0, "collapsible": 1, "doctype": "Sidebar Item", "icon": "house", "idx": 1, "indent": 0, "keep_closed": 0,
          "label": "Home", "link_to": TITLE, "link_type": "Workspace", "parentfield": "items", "parenttype": "Sidebar",
          "show_arrow": 0, "type": "Link"}]
for n, (label, link, kind, icon, _ref) in enumerate(ITEMS, start=2):
	items.append({"child": 0, "collapsible": 1, "doctype": "Sidebar Item", "icon": icon, "idx": n, "indent": 0, "keep_closed": 0,
	              "label": label, "link_to": link, "link_type": kind, "parentfield": "items", "parenttype": "Sidebar",
	              "show_arrow": 0, "type": "Link"})
dump(os.path.join(PKG, "sidebar", "restaurant", "restaurant.json"), {
	"app": APP, "doctype": "Sidebar", "header_icon": "utensils", "items": items, "module": MODULE, "name": TITLE,
	"standard": 1, "title": TITLE,
})

dump(os.path.join(PKG, "dock", APP, APP + ".json"), {
	"app": APP, "creation": STAMP, "docstatus": 0, "doctype": "Dock", "idx": 0,
	"items": [{"added": 0, "hidden": 0, "icon": "utensils-soft", "link_to": TITLE, "link_type": "Sidebar", "title": TITLE}],
	"modified": STAMP, "modified_by": "Administrator", "name": APP, "owner": "Administrator", "standard": 1,
})

os.makedirs(os.path.join(PKG, "public", "icons"), exist_ok=True)
with open(os.path.join(PKG, "public", "icons", "module-icons.svg"), "w", encoding="utf-8") as fh:
	fh.write('''<?xml version="1.0" encoding="UTF-8"?>
<svg id="ledgerx-restaurant-symbols" aria-hidden="true" style="display: none;" class="icon" xmlns="http://www.w3.org/2000/svg">
	<style>.lx-l{fill:var(--duotone-light,#ddcfdb);stroke:none}.lx-d{fill:none;stroke:var(--duotone-dark,#654b63);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}</style>
	<symbol id="icon-utensils-soft" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="18" rx="5" class="lx-l"/><path d="M8 5v5a2 2 0 002 2v7M6 5v3M10 5v3M8 5v7M16 19V5c-2 1-3.500 3.500-3.500 6.500H16" class="lx-d"/></symbol>
</svg>
''')
