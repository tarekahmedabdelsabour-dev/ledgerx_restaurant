"""Prices, totals and change (pure). Every rate comes from the owner's menu; nothing is assumed."""
from decimal import ROUND_HALF_UP, Decimal


def money(x):
	if x is None or x == "":
		return 0
	v = Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
	return float(v) if v != v.to_integral_value() else int(v)


def line_rate(base_rate, modifiers):
	"""Menu price plus the price of every Add modifier. Remove and Note never change the price."""
	extra = sum(float(m.get("price") or 0) for m in modifiers or () if m.get("kind") == "Add")
	return money(float(base_rate or 0) + extra)


def line_amount(qty, rate):
	return money(float(qty or 0) * float(rate or 0))


def order_totals(lines, discount=0, delivery_fee=0):
	discount, delivery_fee = float(discount or 0), float(delivery_fee or 0)
	if discount < 0 or delivery_fee < 0:
		raise ValueError("A discount or a delivery fee cannot be negative")
	subtotal = 0.0
	for ln in lines:
		if ln.get("kitchen_status") == "Void":
			continue
		if float(ln.get("qty") or 0) < 0 or float(ln.get("rate") or 0) < 0:
			raise ValueError("A dish quantity or price cannot be negative")
		subtotal += line_amount(ln.get("qty"), ln.get("rate"))
	subtotal = money(subtotal)
	discount = min(discount, subtotal)
	return {"subtotal": subtotal, "discount": money(discount), "delivery_fee": money(delivery_fee),
	        "total": money(subtotal - discount + delivery_fee)}


def settle(total, payments, cash_modes):
	"""Check that the payments cover the total. Only cash may be handed over above it; the change
	comes off the cash rows so the invoice is paid exactly. Returns tendered, change and the rows to book."""
	total = money(total)
	rows = []
	for p in payments or ():
		amt = money(p.get("amount"))
		if amt <= 0:
			raise ValueError("A payment must be more than zero")
		rows.append({"mode": p["mode"], "amount": amt, "reference": p.get("reference")})
	tendered = money(sum(r["amount"] for r in rows))
	if tendered < total:
		raise ValueError("The payments do not cover the total")
	change = money(tendered - total)
	cash_total = money(sum(r["amount"] for r in rows if r["mode"] in cash_modes))
	if change > cash_total:
		raise ValueError("Only cash can be handed over above the total")
	left = change
	booked = []
	for r in reversed(rows):                       # take the change from the last cash rows first
		r = dict(r)
		if left > 0 and r["mode"] in cash_modes:
			cut = min(left, r["amount"])
			r["amount"] = money(r["amount"] - cut)
			left = money(left - cut)
		if r["amount"] > 0:
			booked.append(r)
	booked.reverse()
	return {"tendered": tendered, "change": change, "booked": booked}
