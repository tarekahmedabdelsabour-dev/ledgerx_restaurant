"""Whitelisted calls used by the cashier and kitchen screens. Writes are POST only and check the role first;
the branch limit is checked again inside service.py under the row lock."""
import json

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from ledgerx_restaurant import service
from ledgerx_restaurant.engine import delivery as delivery_rules
from ledgerx_restaurant.engine import kitchen as kitchen_rules
from ledgerx_restaurant.permissions import allowed_branches, branch_ok
from ledgerx_restaurant.utils.roles import ALL, CASHIER, FLOOR, KITCHEN, MANAGERS, has_any


def _need(roles):
	if not has_any(roles):
		frappe.throw(_("You do not have permission for this"), frappe.PermissionError)


def _need_branch(branch):
	if not branch_ok(branch):
		frappe.throw(_("You do not have permission for this branch"), frappe.PermissionError)


def _list(v):
	return json.loads(v) if isinstance(v, str) else (v or [])


# --------------------------------------------------------------------------- reading
@frappe.whitelist()
def pos_profile():
	"""What the screens need to start: the branches this user may work in, currency, brand, payment modes."""
	_need(ALL)
	allowed = allowed_branches()
	filters = {"enabled": 1}
	if allowed:
		filters["name"] = ["in", allowed]
	branches = frappe.get_all("Restaurant Branch", filters=filters, fields=["name", "brand", "company"], order_by="name")
	company = branches[0].company if branches else frappe.defaults.get_global_default("company")
	return {
		"user": frappe.session.user, "full_name": frappe.utils.get_fullname(frappe.session.user),
		"roles": [r for r in frappe.get_roles() if r.startswith("Restaurant ") or r == "System Manager"],
		"branches": branches, "brand": frappe.db.get_single_value("Restaurant Settings", "brand_name") or "",
		"currency": frappe.db.get_value("Company", company, "default_currency") if company else "",
		"modes": frappe.get_all("Mode of Payment", filters={"enabled": 1}, fields=["name", "type"], order_by="name"),
		"partners": frappe.get_all("Delivery Partner", filters={"enabled": 1}, fields=["name", "commission_percent"], order_by="name"),
		"late_minutes": frappe.db.get_single_value("Restaurant Settings", "kitchen_alert_minutes") or 0,
	}


@frappe.whitelist()
def pos_menu(branch):
	_need(FLOOR)
	_need_branch(branch)
	price_list = frappe.db.get_value("Restaurant Branch", branch, "price_list")
	cats = frappe.get_all("Menu Category", filters={"enabled": 1}, fields=["name", "category_name", "sort_order"], order_by="sort_order asc, category_name asc")
	dishes = frappe.get_all("Menu Item", filters={"enabled": 1}, fields=["name", "item_name", "category", "rate", "image"], order_by="item_name")
	mods = {}
	for m in frappe.get_all("Menu Modifier", filters={"parenttype": "Menu Item"}, fields=["parent", "label", "kind", "price"], order_by="idx"):
		mods.setdefault(m.parent, []).append({"label": m.label, "kind": m.kind, "price": flt(m.price)})
	for d in dishes:
		d["rate"] = service.menu_rate(d["name"], price_list)
		d["modifiers"] = mods.get(d["name"], [])
	return {"categories": cats, "dishes": dishes}


@frappe.whitelist()
def pos_tables(branch):
	_need(FLOOR)
	_need_branch(branch)
	tables = frappe.get_all("Restaurant Table", filters={"branch": branch, "enabled": 1}, fields=["name", "table_name", "section", "seats"], order_by="section, table_name")
	open_orders = {o.table: o for o in frappe.get_all("Restaurant Order", filters={"branch": branch, "status": "Open", "channel": "Dine-in"},
	                                                  fields=["name", "table", "total", "guests"])}
	for t in tables:
		o = open_orders.get(t["name"])
		t["order"], t["total"] = (o.name, flt(o.total)) if o else (None, 0)
	return tables


@frappe.whitelist()
def pos_open_orders(branch):
	"""Open takeaway, delivery and delivery-application orders of the branch."""
	_need(FLOOR)
	_need_branch(branch)
	return frappe.get_all("Restaurant Order", filters={"branch": branch, "status": "Open", "channel": ["!=", "Dine-in"]},
	                      fields=["name", "channel", "customer", "phone", "total", "partner", "external_ref", "delivery_status", "driver"], order_by="creation")


@frappe.whitelist()
def pos_order(order):
	_need(FLOOR)
	doc = frappe.get_doc("Restaurant Order", order)
	_need_branch(doc.branch)
	out = doc.as_dict()
	out["lines"] = [{k: r.get(k) for k in ("name", "menu_item", "qty", "rate", "amount", "modifiers_text", "note", "kitchen_status", "station", "round_no", "void_reason")}
	                for r in doc.lines]
	return {k: out.get(k) for k in ("name", "branch", "channel", "status", "table", "customer", "guests", "subtotal", "discount", "delivery_fee", "total",
	                                "tendered", "change_amount", "phone", "address", "driver", "delivery_status", "partner", "external_ref",
	                                "commission_amount", "sales_invoice", "stock_issued", "stock_note", "lines")}


# --------------------------------------------------------------------------- floor writes
@frappe.whitelist(methods=["POST"])
def open_order(branch, channel="Dine-in", table=None, guests=None, customer=None, phone=None, address=None, partner=None, external_ref=None):
	_need(FLOOR)
	return service.open_order(branch, channel, table, guests, customer, phone, address, partner, external_ref)


@frappe.whitelist(methods=["POST"])
def add_line(order, menu_item, qty=1, modifiers=None, note=None):
	_need(FLOOR)
	return service.add_line(order, menu_item, qty, _list(modifiers), note)


@frappe.whitelist(methods=["POST"])
def remove_line(order, line):
	_need(FLOOR)
	return service.remove_draft_line(order, line)


@frappe.whitelist(methods=["POST"])
def send_to_kitchen(order):
	_need(FLOOR)
	return service.send_to_kitchen(order)


@frappe.whitelist(methods=["POST"])
def void_line(order, line, reason=None):
	_need(FLOOR)
	return service.void_line(order, line, reason)


@frappe.whitelist(methods=["POST"])
def split_order(order, picks):
	_need(FLOOR)
	return service.split_order(order, [(n, q) for n, q in _list(picks)])


@frappe.whitelist(methods=["POST"])
def set_discount(order, discount):
	_need(CASHIER)
	return service.set_discount(order, discount)


@frappe.whitelist(methods=["POST"])
def close_order(order, payments, customer=None):
	_need(CASHIER)
	return service.close_order(order, payments, customer)


@frappe.whitelist(methods=["POST"])
def cancel_order(order, reason):
	_need(CASHIER)
	return service.cancel_order(order, reason)


# --------------------------------------------------------------------------- kitchen
@frappe.whitelist()
def kitchen_board(branch, station=None):
	"""Dishes waiting in the kitchen of one branch, oldest first, grouped by order."""
	_need(KITCHEN + ("Restaurant Waiter",))
	_need_branch(branch)
	flt_lines = {"parenttype": "Restaurant Order", "kitchen_status": ["in", ["New", "Preparing", "Ready"]]}
	if station:
		flt_lines["station"] = station
	rows = frappe.get_all("Restaurant Order Line", filters=flt_lines,
	                      fields=["name", "parent", "menu_item", "qty", "modifiers_text", "note", "kitchen_status", "station", "round_no", "sent_on"],
	                      order_by="sent_on asc, idx asc", limit_page_length=500)
	parents = {r.parent for r in rows}
	info = {o.name: o for o in frappe.get_all("Restaurant Order", filters={"name": ["in", list(parents)], "branch": branch, "status": ["in", ["Open", "Paid"]]} if parents else {"name": "-"},
	                                          fields=["name", "table", "channel", "customer"])}
	late = flt(frappe.db.get_single_value("Restaurant Settings", "kitchen_alert_minutes"))
	now = now_datetime()
	tickets = {}
	for r in rows:
		o = info.get(r.parent)
		if not o:
			continue
		t = tickets.setdefault(r.parent, {"order": r.parent, "table": o.table, "channel": o.channel, "lines": [], "since": r.sent_on})
		t["lines"].append({**{k: r[k] for k in ("name", "menu_item", "qty", "modifiers_text", "note", "kitchen_status", "station", "round_no")},
		                   "late": kitchen_rules.is_late(r.sent_on, now, late)})
	stations = frappe.get_all("Kitchen Station", filters={"enabled": 1}, pluck="name", order_by="name")
	return {"tickets": sorted(tickets.values(), key=lambda t: t["since"] or now), "stations": stations}


@frappe.whitelist(methods=["POST"])
def kitchen_move(order, line, to_status):
	"""The kitchen starts and finishes a dish; the floor marks it served."""
	if to_status == "Served":
		_need(FLOOR)
	else:
		_need(KITCHEN)
	return service.set_line_status(order, line, to_status)


# --------------------------------------------------------------------------- delivery
@frappe.whitelist(methods=["POST"])
def assign_driver(order, driver):
	_need(MANAGERS + ("Restaurant Cashier",))
	doc = frappe.get_doc("Restaurant Order", order, for_update=True)
	_need_branch(doc.branch)
	if doc.channel != "Delivery" or doc.status != "Open":
		frappe.throw(_("Only an open delivery order has a driver"))
	if not frappe.db.exists("User", {"name": driver, "enabled": 1}):
		frappe.throw(_("Unknown driver"))
	doc.driver = driver
	doc.save(ignore_permissions=True)
	return {"driver": driver}


@frappe.whitelist(methods=["POST"])
def set_delivery_status(order, to_status):
	_need(FLOOR)
	doc = frappe.get_doc("Restaurant Order", order, for_update=True)
	_need_branch(doc.branch)
	if doc.channel != "Delivery":
		frappe.throw(_("This is not a delivery order"))
	if not delivery_rules.can_move(doc.delivery_status, to_status):
		frappe.throw(_("A delivery cannot go from {0} to {1}").format(_(doc.delivery_status or "Pending"), _(to_status)))
	doc.delivery_status = to_status
	doc.save(ignore_permissions=True)
	return {"delivery_status": to_status}
