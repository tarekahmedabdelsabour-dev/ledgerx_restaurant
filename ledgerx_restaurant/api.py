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
	try:
		return json.loads(v) if isinstance(v, str) else (v or [])
	except ValueError:                            # a broken body is a clean message, not a server error
		frappe.throw(_("Invalid data"))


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
	by_table = {}
	for o in frappe.get_all("Restaurant Order", filters={"branch": branch, "status": "Open", "channel": "Dine-in"},
	                        fields=["name", "dining_table", "total", "split_from"], order_by="creation"):
		by_table.setdefault(o.dining_table, []).append({"name": o.name, "total": flt(o.total), "split_from": o.split_from})
	for t in tables:
		orders = by_table.get(t["name"], [])
		t["orders"] = orders                       # a split bill leaves several open orders on one table
		t["order"] = orders[0]["name"] if orders else None
		t["total"] = sum(o["total"] for o in orders)
	return tables


@frappe.whitelist()
def pos_open_orders(branch):
	"""Open takeaway, delivery and delivery-application orders of the branch, plus paid deliveries not delivered yet."""
	_need(FLOOR)
	_need_branch(branch)
	fields = ["name", "channel", "status", "customer", "phone", "total", "partner", "external_ref", "delivery_status", "driver"]
	open_ = frappe.get_all("Restaurant Order", filters={"branch": branch, "status": "Open", "channel": ["!=", "Dine-in"]}, fields=fields, order_by="creation")
	on_road = frappe.get_all("Restaurant Order", filters={"branch": branch, "status": "Paid", "channel": "Delivery", "delivery_status": ["in", ["Pending", "On The Way"]]},
	                         fields=fields, order_by="creation")
	return open_ + on_road


@frappe.whitelist()
def pos_order(order):
	_need(FLOOR)
	doc = frappe.get_doc("Restaurant Order", order)
	_need_branch(doc.branch)
	out = doc.as_dict()
	out["lines"] = [{k: r.get(k) for k in ("name", "menu_item", "qty", "rate", "amount", "modifiers_text", "note", "kitchen_status", "station", "round_no", "void_reason")}
	                for r in doc.lines]
	res = {k: out.get(k) for k in ("name", "branch", "channel", "status", "customer", "guests", "subtotal", "discount", "delivery_fee", "total",
	                                "invoice_total", "tendered", "change_amount", "phone", "address", "driver", "delivery_status", "partner", "external_ref",
	                                "commission_amount", "sales_invoice", "stock_issued", "stock_note", "lines")}
	res["table"] = out.get("dining_table")       # the screens keep calling it "table"; the database field is dining_table
	return res


# --------------------------------------------------------------------------- floor writes
@frappe.whitelist(methods=["POST"])
def open_order(branch, channel="Dine-in", table=None, guests=None, customer=None, phone=None, address=None, partner=None, external_ref=None, delivery_fee=0):
	_need(FLOOR)
	if flt(delivery_fee):
		if not has_any(CASHIER):
			frappe.throw(_("Only a cashier or a manager can set the delivery fee"), frappe.PermissionError)
	return service.open_order(branch, channel, table, guests, customer, phone, address, partner, external_ref, delivery_fee)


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
	return service.close_order(order, _list(payments), customer)


@frappe.whitelist()
def receipt(order):
	"""Everything the printed receipt shows, for a paid order of a branch the user may use."""
	_need(CASHIER)
	_need_branch(frappe.db.get_value("Restaurant Order", order, "branch"))
	return service.receipt(order)


@frappe.whitelist(methods=["POST"])
def pay_quote(order):
	"""The real invoice total (taxes and rounding) for the pay dialog; nothing is saved."""
	_need(CASHIER)
	return service.pay_quote(order)


@frappe.whitelist(methods=["POST"])
def cancel_order(order, reason):
	_need(CASHIER)
	return service.cancel_order(order, reason)


# --------------------------------------------------------------------------- kitchen
@frappe.whitelist()
def kitchen_board(branch, station=None):
	"""Dishes waiting in the kitchen of one branch, oldest first, grouped by order. Age is counted on the server clock."""
	_need(KITCHEN + ("Restaurant Waiter",))
	_need_branch(branch)
	now = now_datetime()
	rows = frappe.db.sql(
		"""select l.name, l.parent, l.menu_item, l.qty, l.modifiers_text, l.note, l.kitchen_status, l.station, l.round_no, l.sent_on,
		          o.dining_table as `table`, o.channel, timestampdiff(minute, l.sent_on, %(now)s) as age
		   from `tabRestaurant Order Line` l join `tabRestaurant Order` o on o.name = l.parent
		   where l.parenttype = 'Restaurant Order' and o.branch = %(branch)s and o.status in ('Open', 'Paid')
		     and l.kitchen_status in ('New', 'Preparing', 'Ready') and (%(station)s = '' or l.station = %(station)s)
		   order by l.sent_on asc, l.idx asc limit 300""",
		{"now": now, "branch": branch, "station": station or ""}, as_dict=True)
	late = flt(frappe.db.get_single_value("Restaurant Settings", "kitchen_alert_minutes"))
	tickets = {}
	for r in rows:
		t = tickets.setdefault(r.parent, {"order": r.parent, "table": r.table, "channel": r.channel, "lines": [], "since": r.sent_on, "age": max(0, int(r.age or 0))})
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
	if doc.channel != "Delivery" or doc.status == "Cancelled":
		frappe.throw(_("Only a delivery order that is not cancelled has a driver"))
	if not frappe.db.exists("User", {"name": driver, "enabled": 1}):
		frappe.throw(_("Unknown driver"))
	# written on its own: the delivery goes on after the guest has paid and a paid order refuses a full save
	frappe.db.set_value("Restaurant Order", doc.name, "driver", driver, update_modified=False)
	return {"driver": driver}


@frappe.whitelist(methods=["POST"])
def set_delivery_status(order, to_status):
	_need(FLOOR)
	doc = frappe.get_doc("Restaurant Order", order, for_update=True)
	_need_branch(doc.branch)
	if doc.channel != "Delivery" or doc.status == "Cancelled":
		frappe.throw(_("This is not a delivery order"))
	if not delivery_rules.can_move(doc.delivery_status, to_status):
		frappe.throw(_("A delivery cannot go from {0} to {1}").format(_(doc.delivery_status or "Pending"), _(to_status)))
	frappe.db.set_value("Restaurant Order", doc.name, "delivery_status", to_status, update_modified=False)
	return {"delivery_status": to_status}
