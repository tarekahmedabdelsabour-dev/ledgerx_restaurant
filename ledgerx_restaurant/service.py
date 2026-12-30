"""Order handling on the server. Every function checks the branch and runs under a row lock where two people
could touch the same order (two waiters, the kitchen and the cashier)."""
import json

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from ledgerx_restaurant.engine import receipt as receipt_rules
from ledgerx_restaurant.engine import delivery as delivery_rules
from ledgerx_restaurant.engine import kitchen as kitchen_rules
from ledgerx_restaurant.engine import pricing, recipes, split
from ledgerx_restaurant.permissions import branch_ok
from ledgerx_restaurant.utils.roles import is_manager


def _fail(msg):
	frappe.throw(msg, frappe.ValidationError)


def _lock(order):
	"""Load the order under a row lock; refuse one the user may not touch."""
	doc = frappe.get_doc("Restaurant Order", order, for_update=True)
	if not branch_ok(doc.branch):
		frappe.throw(_("You do not have permission for this branch"), frappe.PermissionError)
	return doc


def _open(doc):
	if doc.status != "Open":
		_fail(_("Order {0} is {1}").format(doc.name, _(doc.status)))


def menu_rate(menu_item, price_list):
	"""The branch price list wins when it has the dish's item; otherwise the menu price."""
	item, rate = frappe.db.get_value("Menu Item", menu_item, ["item", "rate"])
	if price_list and item:
		p = frappe.db.get_value("Item Price", {"price_list": price_list, "item_code": item, "selling": 1}, "price_list_rate")
		if p is not None:
			return flt(p)
	return flt(rate)


def _mods_for(menu_item, labels):
	"""The changes the waiter picked, looked up on the menu (never trusted from the screen)."""
	defs = {m.label: m for m in frappe.get_doc("Menu Item", menu_item).modifiers}
	out = []
	for lab in labels or ():
		m = defs.get(lab)
		if not m:
			_fail(_("{0} is not a change of this dish").format(lab))
		out.append({"label": m.label, "kind": m.kind, "price": flt(m.price), "ingredient": m.ingredient, "qty": flt(m.qty)})
	return out


def _modifier_text(mods):
	return ", ".join((f"+ {m['label']}" if m["kind"] == "Add" else f"- {m['label']}" if m["kind"] == "Remove" else m["label"]) for m in mods)


def recompute(doc):
	rows = [{"qty": r.qty, "rate": r.rate, "kitchen_status": r.kitchen_status} for r in doc.lines]
	for r in doc.lines:
		r.amount = pricing.line_amount(r.qty, r.rate)
	try:
		t = pricing.order_totals(rows, doc.discount, doc.delivery_fee)
	except ValueError as e:                       # a negative discount or fee typed on the desk: a clean message, not a crash
		_fail(_(str(e)))
	doc.subtotal, doc.discount, doc.delivery_fee, doc.total = t["subtotal"], t["discount"], t["delivery_fee"], t["total"]
	if doc.channel == "Aggregator" and doc.partner:
		doc.commission_amount = delivery_rules.commission(doc.total, frappe.db.get_value("Delivery Partner", doc.partner, "commission_percent"))
	else:
		doc.commission_amount = 0


# --------------------------------------------------------------------------- opening and adding
def open_order(branch, channel="Dine-in", table=None, guests=None, customer=None, phone=None, address=None, partner=None, external_ref=None, delivery_fee=0):
	if not branch_ok(branch):
		frappe.throw(_("You do not have permission for this branch"), frappe.PermissionError)
	b = frappe.db.get_value("Restaurant Branch", branch, ["enabled", "default_customer"], as_dict=True)
	if not b or not b.enabled:
		_fail(_("Branch {0} is not enabled").format(branch))
	if channel == "Dine-in":
		if not table:
			_fail(_("Choose a table"))
		t = frappe.db.get_value("Restaurant Table", table, ["branch", "enabled"], as_dict=True)
		if not t or t.branch != branch or not t.enabled:
			_fail(_("Table {0} does not belong to this branch").format(table))
		frappe.db.get_value("Restaurant Table", table, "name", for_update=True)       # two waiters opening one table wait here
		busy = frappe.db.get_value("Restaurant Order", {"dining_table": table, "status": "Open"}, "name")
		if busy:
			_fail(_("Table {0} already has the open order {1}").format(table, busy))
	if channel == "Delivery" and not (phone and address):
		_fail(_("A delivery order needs a phone and an address"))
	if channel == "Aggregator" and not partner:
		_fail(_("Choose the delivery application"))
	fee = flt(delivery_fee) if channel == "Delivery" else 0
	if fee < 0:
		_fail(_("A delivery fee cannot be negative"))
	doc = frappe.get_doc({"doctype": "Restaurant Order", "branch": branch, "channel": channel, "dining_table": table if channel == "Dine-in" else None,
	                      "guests": guests, "customer": customer or b.default_customer, "phone": phone, "address": address,
	                      "partner": partner, "external_ref": external_ref, "opened_by": frappe.session.user, "delivery_fee": fee,
	                      "delivery_status": "Pending" if channel == "Delivery" else None})
	doc.insert(ignore_permissions=True)
	return doc.name


def add_line(order, menu_item, qty=1, modifiers=None, note=None):
	doc = _lock(order)
	_open(doc)
	qty = flt(qty)
	if qty <= 0:
		_fail(_("The quantity must be more than zero"))
	mi = frappe.db.get_value("Menu Item", menu_item, ["enabled", "item", "station", "category"], as_dict=True)
	if not mi or not mi.enabled:
		_fail(_("{0} is not on the menu").format(menu_item))
	mods = _mods_for(menu_item, modifiers)
	station = mi.station or frappe.db.get_value("Menu Category", mi.category, "station")
	price_list = frappe.db.get_value("Restaurant Branch", doc.branch, "price_list")
	mods_json, note = json.dumps(mods), (note or None)
	same = next((r for r in doc.lines if r.kitchen_status == "Draft" and r.menu_item == menu_item
	             and (r.modifiers_data or "[]") == mods_json and (r.note or None) == note), None)
	if same:                                  # tapping the same dish again adds one more, not a new row
		same.qty = flt(same.qty) + qty
		recompute(doc)
		doc.save(ignore_permissions=True)
		return same.name
	row = doc.append("lines", {"menu_item": menu_item, "item": mi.item, "qty": qty, "rate": pricing.line_rate(menu_rate(menu_item, price_list), mods),
	                           "modifiers_text": _modifier_text(mods), "modifiers_data": mods_json, "note": note,
	                           "kitchen_status": "Draft", "station": station})
	recompute(doc)
	doc.save(ignore_permissions=True)
	return row.name


def remove_draft_line(order, line):
	doc = _lock(order)
	_open(doc)
	row = next((r for r in doc.lines if r.name == line), None)
	if not row:
		_fail(_("That dish is not on this order"))
	if row.kitchen_status != "Draft":
		_fail(_("A dish already sent to the kitchen is voided, not removed"))
	doc.remove(row)
	recompute(doc)
	doc.save(ignore_permissions=True)


def set_discount(order, discount):
	doc = _lock(order)
	_open(doc)
	doc.discount = flt(discount)
	recompute(doc)
	doc.save(ignore_permissions=True)
	return {"discount": doc.discount, "total": doc.total}


# --------------------------------------------------------------------------- kitchen
def send_to_kitchen(order):
	doc = _lock(order)
	_open(doc)
	drafts = [r for r in doc.lines if r.kitchen_status == "Draft"]
	if not drafts:
		_fail(_("There is nothing new to send"))
	round_no = max([r.round_no or 0 for r in doc.lines] + [0]) + 1
	now = now_datetime()
	for r in drafts:
		r.kitchen_status, r.round_no, r.sent_on = "New", round_no, now
	doc.save(ignore_permissions=True)
	return {"round": round_no, "sent": len(drafts)}


def set_line_status(order, line, to_status):
	doc = _lock(order)
	if doc.status == "Cancelled":
		_fail(_("Order {0} is cancelled").format(order))
	row = next((r for r in doc.lines if r.name == line), None)
	if not row:
		_fail(_("That dish is not on this order"))
	if not kitchen_rules.can_move(row.kitchen_status, to_status):
		_fail(_("A dish cannot go from {0} to {1}").format(_(row.kitchen_status), _(to_status)))
	values = {"kitchen_status": to_status}
	if to_status == "Ready":
		values["ready_on"] = now_datetime()
	# the kitchen keeps working after the guest has paid, so the line is written on its own (the closed order stays closed)
	frappe.db.set_value("Restaurant Order Line", row.name, values, update_modified=False)
	return {"status": to_status}


def void_line(order, line, reason=None):
	doc = _lock(order)
	_open(doc)
	row = next((r for r in doc.lines if r.name == line), None)
	if not row:
		_fail(_("That dish is not on this order"))
	manager_only = bool(frappe.db.get_single_value("Restaurant Settings", "void_needs_manager"))
	if not kitchen_rules.can_void(row.kitchen_status, is_manager(), manager_only):
		_fail(_("Only a manager can void a dish that was sent to the kitchen"))
	if row.kitchen_status != "Draft" and not (reason or "").strip():
		_fail(_("Write the reason for voiding a dish that was sent"))
	was = row.kitchen_status
	row.kitchen_status, row.void_reason = "Void", (reason or "").strip() or None
	recompute(doc)
	doc.save(ignore_permissions=True)
	if was != "Draft":
		doc.add_comment("Info", _("{0} voided by {1}: {2}").format(row.menu_item, frappe.session.user, row.void_reason))
	return {"total": doc.total}


# --------------------------------------------------------------------------- splitting
def split_order(order, picks):
	"""picks: [[line name, qty]]. The chosen dishes move to a new open order on the same table."""
	doc = _lock(order)
	_open(doc)
	if doc.channel != "Dine-in":
		_fail(_("Only a dine-in order can be split"))
	lines = [{"name": r.name, "qty": r.qty, "menu_item": r.menu_item, "kitchen_status": r.kitchen_status} for r in doc.lines]
	try:
		keep, moved = split.split_lines(lines, [(n, q) for n, q in picks])
	except ValueError as e:
		_fail(_(str(e)))
	new = frappe.get_doc({"doctype": "Restaurant Order", "branch": doc.branch, "channel": doc.channel, "dining_table": doc.dining_table, "customer": doc.customer,
	                      "guests": None, "opened_by": frappe.session.user, "split_from": doc.name})
	by = {r.name: r for r in doc.lines}
	picked = {m["name"]: m["qty"] for m in moved}
	for name, q in picked.items():
		src = by[name]
		new.append("lines", {"menu_item": src.menu_item, "item": src.item, "qty": q, "rate": src.rate, "modifiers_text": src.modifiers_text,
		                     "modifiers_data": src.modifiers_data, "note": src.note, "kitchen_status": src.kitchen_status, "station": src.station,
		                     "round_no": src.round_no, "sent_on": src.sent_on, "ready_on": src.ready_on})
	new.flags.ignore_permissions = True
	recompute(new)
	new.insert(ignore_permissions=True)
	for name, q in picked.items():
		src = by[name]
		if flt(src.qty) - flt(q) > 0:
			src.qty = flt(src.qty) - flt(q)
		else:
			doc.remove(src)
	recompute(doc)
	doc.save(ignore_permissions=True)
	return {"new_order": new.name}


# --------------------------------------------------------------------------- closing
def _cash_modes():
	return set(frappe.get_all("Mode of Payment", filters={"type": "Cash", "enabled": 1}, pluck="name"))


def _recipe_inputs(doc):
	"""Per live dish: its recipe lines and its changes, from the menu as it is now."""
	out, prep = [], {}
	for r in doc.lines:
		if r.kitchen_status == "Void":
			continue
		base = [(x.ingredient, flt(x.qty)) for x in frappe.get_all("Recipe Line", filters={"parent": r.menu_item, "parenttype": "Menu Item"},
		                                                          fields=["ingredient", "qty"], order_by="idx")]
		out.append({"recipe": base, "modifiers": json.loads(r.modifiers_data or "[]"), "qty": r.qty, "kitchen_status": r.kitchen_status})
	for p in frappe.get_all("Prep Recipe", fields=["name", "output_item", "yield_qty"]):
		lines = frappe.get_all("Recipe Line", filters={"parent": p.name, "parenttype": "Prep Recipe"}, fields=["ingredient", "qty"], order_by="idx")
		prep[p.output_item] = {"yield": flt(p.yield_qty), "lines": [(x.ingredient, flt(x.qty)) for x in lines]}
	return out, prep


def _issue_stock(doc, branch):
	"""One Material Issue for the whole order. A shortage never blocks the sale: it is flagged for the manager."""
	inputs, prep = _recipe_inputs(doc)
	try:
		needs = recipes.order_needs(inputs, prep)
	except ValueError as e:
		return None, str(e)
	if not needs:
		return None, None                       # a menu without recipes simply issues nothing: not a problem to flag
	items = [{"item_code": i, "qty": q, "s_warehouse": branch.warehouse, "cost_center": branch.cost_center or None}
	         for i, q in sorted(needs.items())]
	se = frappe.get_doc({"doctype": "Stock Entry", "stock_entry_type": "Material Issue", "company": branch.company, "remarks": doc.name,
	                     "items": items})
	frappe.db.savepoint("restaurant_stock")
	try:
		se.insert(ignore_permissions=True)
		se.submit()
	except Exception as e:                     # not enough stock, a missing unit, a closed period: the sale still stands
		frappe.db.rollback(save_point="restaurant_stock")   # nothing half-written stays behind
		frappe.log_error(title=f"Restaurant stock issue failed for {doc.name}")
		return None, str(e)[:500]
	return se.name, None


def _parse_payments(payments):
	try:
		rows = json.loads(payments) if isinstance(payments, str) else (payments or [])
		return [{"mode": p["mode_of_payment"], "amount": p["amount"], "reference": p.get("reference")} for p in rows]
	except (ValueError, KeyError, TypeError):
		_fail(_("Invalid data"))


def _stock_report(doc):
	return {"stock_issued": bool(doc.stock_issued), "stock_note": doc.stock_note, "stock_problem": bool(doc.stock_note and not doc.stock_issued)}


def close_order(order, payments, customer=None):
	"""Pay and close: a Sales Invoice, then one stock issue. Safe to press twice."""
	doc = _lock(order)
	if doc.status == "Paid":
		return dict({"invoice": doc.sales_invoice, "already": True}, **_stock_report(doc))
	_open(doc)
	live = [r for r in doc.lines if r.kitchen_status != "Void"]
	if not live:
		_fail(_("There is nothing to invoice"))
	if any(r.kitchen_status == "Draft" for r in live):
		_fail(_("Send the new dishes to the kitchen before paying"))
	if doc.channel == "Delivery" and not doc.phone:
		_fail(_("A delivery order needs a phone"))
	if customer:
		if not frappe.db.exists("Customer", {"name": customer, "disabled": 0}):
			_fail(_("Customer {0} does not exist or is disabled").format(customer))
		doc.customer = customer
	recompute(doc)
	rows = _parse_payments(payments)
	branch = frappe.get_doc("Restaurant Branch", doc.branch)
	# the invoice is priced first (taxes and rounding included); the payments are checked against ITS total, not the order's
	si = _priced_invoice(doc, branch, rows[0]["mode"] if rows else None)
	total = flt(si.rounded_total or si.grand_total)
	try:
		res = pricing.settle(total, rows, _cash_modes())
	except ValueError as e:
		_fail(_(str(e)))
	si.set("payments", [])
	for p in res["booked"]:
		si.append("payments", {"mode_of_payment": p["mode"], "amount": p["amount"]})
	si.save(ignore_permissions=True)
	si.submit()
	doc.payments = []
	for p in res["booked"]:
		doc.append("payments", {"mode_of_payment": p["mode"], "amount": p["amount"], "reference": p.get("reference")})
	doc.invoice_total, doc.tendered, doc.change_amount = total, res["tendered"], res["change"]
	doc.sales_invoice = si.name
	for r in doc.lines:
		if r.kitchen_status == "Ready":          # a dish that is ready when the guest pays has been served
			r.kitchen_status = "Served"
	doc.status, doc.closed_on, doc.closed_by = "Paid", now_datetime(), frappe.session.user
	se, note = _issue_stock(doc, branch)
	doc.stock_entry, doc.stock_issued, doc.stock_note = se, 1 if se else 0, note
	doc.save(ignore_permissions=True)
	return dict({"invoice": si.name, "change": doc.change_amount, "total": total}, **_stock_report(doc))


def receipt(order):
	"""The guest's receipt of a paid order (read only): totals and taxes from its Sales Invoice, dishes from the order."""
	doc = frappe.get_doc("Restaurant Order", order)
	if not branch_ok(doc.branch):
		frappe.throw(_("You do not have permission for this branch"), frappe.PermissionError)
	if doc.status != "Paid" or not doc.sales_invoice:
		_fail(_("Only a paid order has a receipt"))
	si = frappe.get_doc("Sales Invoice", doc.sales_invoice)
	branch = frappe.get_doc("Restaurant Branch", doc.branch)
	settings = frappe.get_single("Restaurant Settings")
	return receipt_rules.build(
		doc.as_dict(), si.as_dict(), brand=branch.brand or settings.brand_name, branch_name=branch.branch_name,
		company=branch.company, footer=settings.receipt_footer)


def pay_quote(order):
	"""What the guest will really pay: the invoice is built, read, and rolled back (nothing is left behind)."""
	doc = _lock(order)
	_open(doc)
	if not [r for r in doc.lines if r.kitchen_status != "Void"]:
		_fail(_("There is nothing to invoice"))
	recompute(doc)
	branch = frappe.get_doc("Restaurant Branch", doc.branch)
	frappe.db.savepoint("restaurant_quote")
	try:
		si = _priced_invoice(doc, branch, None)
		out = {"total": flt(si.rounded_total or si.grand_total), "taxes": flt(si.total_taxes_and_charges), "net": flt(si.net_total)}
	finally:
		frappe.db.rollback(save_point="restaurant_quote")
	return out


def _priced_invoice(doc, branch, mode=None):
	"""A Sales Invoice inserted (not submitted) with the branch's taxes. With a payment mode it is a POS invoice with a
	zero placeholder row, so the real payments can be set once its true total is known."""
	items = []
	for r in doc.lines:
		if r.kitchen_status == "Void":
			continue
		items.append({"item_code": r.item, "qty": r.qty, "rate": r.rate, "description": r.modifiers_text or r.menu_item,
		              "cost_center": branch.cost_center or None})
	if flt(doc.delivery_fee):
		item = frappe.db.get_single_value("Restaurant Settings", "delivery_item")
		if not item:
			_fail(_("Set the Delivery Fee Invoice Item in Restaurant Settings first"))
		items.append({"item_code": item, "qty": 1, "rate": flt(doc.delivery_fee), "description": _("Delivery fee"), "cost_center": branch.cost_center or None})
	inv = {"doctype": "Sales Invoice", "customer": doc.customer or branch.default_customer, "company": branch.company, "posting_date": frappe.utils.today(),
	       "set_posting_time": 0, "is_pos": 1 if mode else 0, "update_stock": 0, "discount_amount": flt(doc.discount), "items": items, "remarks": doc.name}
	if mode:
		inv["payments"] = [{"mode_of_payment": mode, "amount": 0}]
	if branch.taxes_template:
		inv["taxes_and_charges"] = branch.taxes_template
	if frappe.get_meta("Sales Invoice").has_field("restaurant_order"):
		inv["restaurant_order"] = doc.name
	si = frappe.get_doc(inv)
	si.set("taxes", [])
	if branch.taxes_template:
		si.append_taxes_from_master()            # set_taxes() does nothing on a new POS invoice; the template is added explicitly
	si.insert(ignore_permissions=True)
	return si


def cancel_order(order, reason):
	doc = _lock(order)
	_open(doc)
	reached = any(r.kitchen_status not in ("Draft", "Void") for r in doc.lines)
	if reached and not is_manager():
		_fail(_("Only a manager can cancel an order that reached the kitchen"))
	if (reached or any(r.kitchen_status != "Void" for r in doc.lines)) and not (reason or "").strip():
		_fail(_("Write the reason for cancelling"))
	doc.status = "Cancelled"
	doc.save(ignore_permissions=True)
	doc.add_comment("Info", _("Cancelled by {0}: {1}").format(frappe.session.user, reason))
	return {"status": "Cancelled"}
