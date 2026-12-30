"""What goes on the guest's receipt (pure). The totals and taxes are the Sales Invoice's own, so the paper always
matches the books; the dishes are the order's, because their names and modifiers read better than item codes."""
from ledgerx_restaurant.engine.pricing import money

DEFAULT_FOOTER = "شكراً لزيارتكم"


def build(order, invoice, brand="", branch_name="", company="", footer=""):
	lines = []
	for r in order.get("lines") or []:
		if r.get("kitchen_status") == "Void":
			continue
		lines.append({"name": r.get("menu_item"), "qty": r.get("qty"), "rate": r.get("rate"), "amount": r.get("amount"),
		              "mods": r.get("modifiers_text") or ""})
	subtotal = money(sum(float(l["amount"] or 0) for l in lines))
	discount = money(order.get("discount"))
	taxes = [{"label": t.get("description"), "amount": money(t.get("tax_amount"))}
	         for t in invoice.get("taxes") or [] if money(t.get("tax_amount"))]
	out = {
		"title": (brand or "").strip() or (branch_name or "").strip() or (company or "").strip(),
		"company": company or "",
		"order": order.get("name"),
		"invoice": invoice.get("name"),
		"when": " ".join(str(x) for x in (invoice.get("posting_date"), str(invoice.get("posting_time") or "")[:8]) if x),
		"channel": order.get("channel"),
		"table": order.get("dining_table"),
		"customer": order.get("customer"),
		"cashier": invoice.get("owner"),
		"lines": lines,
		"subtotal": subtotal,
		"discount": discount,
		"delivery_fee": money(order.get("delivery_fee")),
		"net": money(invoice.get("net_total")),
		"taxes": taxes,
		"rounding": money(invoice.get("rounding_adjustment")),
		"total": money(invoice.get("rounded_total") or invoice.get("grand_total")),
		"payments": [{"mode": p.get("mode_of_payment"), "amount": money(p.get("amount"))} for p in order.get("payments") or []],
		"tendered": money(order.get("tendered")),
		"change": money(order.get("change_amount")),
		"footer": (footer or "").strip() or DEFAULT_FOOTER,
	}
	if order.get("channel") == "Delivery":
		out["phone"], out["address"] = order.get("phone"), order.get("address")
	return out
