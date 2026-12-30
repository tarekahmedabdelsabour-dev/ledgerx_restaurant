"""Pure rules: prices, change, recipes, kitchen steps, splitting, commission. No Frappe needed."""
import pytest

from ledgerx_restaurant.engine import delivery, kitchen, pricing, receipt, recipes, split


# --------------------------------------------------------------------------- pricing
def test_money_rounds_half_up():
	assert pricing.money(1.005) == 1.01
	assert pricing.money(2.675) == 2.68
	assert pricing.money(None) == 0


def test_line_rate_adds_only_the_add_modifiers():
	mods = [{"kind": "Add", "price": 5}, {"kind": "Remove", "price": 99}, {"kind": "Note", "price": 7}, {"kind": "Add", "price": None}]
	assert pricing.line_rate(40, mods) == 45


def test_line_amount_and_totals():
	lines = [{"qty": 2, "rate": 45}, {"qty": 1, "rate": 10.5, "kitchen_status": "Void"}, {"qty": 3, "rate": 4}]
	assert pricing.line_amount(2, 45) == 90
	t = pricing.order_totals(lines, discount=10, delivery_fee=15)
	assert t == {"subtotal": 102, "discount": 10, "delivery_fee": 15, "total": 107}  # the voided dish is not counted


def test_discount_cannot_exceed_the_order_and_totals_never_go_negative():
	t = pricing.order_totals([{"qty": 1, "rate": 20}], discount=500, delivery_fee=0)
	assert t["discount"] == 20 and t["total"] == 0
	with pytest.raises(ValueError):
		pricing.order_totals([{"qty": 1, "rate": 20}], discount=-1, delivery_fee=0)
	with pytest.raises(ValueError):
		pricing.order_totals([{"qty": -1, "rate": 20}], discount=0, delivery_fee=0)


def test_settle_exact_and_cash_change():
	r = pricing.settle(107, [{"mode": "Card", "amount": 50}, {"mode": "Cash", "amount": 70}], cash_modes={"Cash"})
	assert r["tendered"] == 120 and r["change"] == 13
	assert sum(p["amount"] for p in r["booked"]) == 107            # the invoice is paid exactly
	assert [p for p in r["booked"] if p["mode"] == "Cash"][0]["amount"] == 57


def test_settle_rejects_short_payment_and_non_cash_overpay():
	with pytest.raises(ValueError):
		pricing.settle(100, [{"mode": "Cash", "amount": 99.99}], cash_modes={"Cash"})
	with pytest.raises(ValueError):
		pricing.settle(100, [{"mode": "Card", "amount": 120}], cash_modes={"Cash"})
	with pytest.raises(ValueError):
		pricing.settle(100, [{"mode": "Cash", "amount": -5}, {"mode": "Cash", "amount": 105}], cash_modes={"Cash"})
	with pytest.raises(ValueError):
		pricing.settle(50, [], cash_modes={"Cash"})


def test_settle_zero_total_needs_no_payment():
	r = pricing.settle(0, [], cash_modes={"Cash"})
	assert r == {"tendered": 0, "change": 0, "booked": []}


# --------------------------------------------------------------------------- recipes
PREP = {"SAUCE": {"yield": 2, "lines": [("TOMATO", 1.0), ("OIL", 0.2)]}}


def test_explode_expands_a_prep_recipe_by_yield():
	out = recipes.explode([("SAUCE", 0.5), ("CHEESE", 0.1)], PREP)
	assert out == {"TOMATO": 0.25, "OIL": 0.05, "CHEESE": 0.1}


def test_explode_nested_and_cycles():
	prep = {"A": {"yield": 1, "lines": [("B", 2)]}, "B": {"yield": 1, "lines": [("RAW", 3)]}}
	assert recipes.explode([("A", 1)], prep) == {"RAW": 6}
	cyc = {"A": {"yield": 1, "lines": [("B", 1)]}, "B": {"yield": 1, "lines": [("A", 1)]}}
	with pytest.raises(ValueError):
		recipes.explode([("A", 1)], cyc)
	deep = {f"P{i}": {"yield": 1, "lines": [(f"P{i + 1}", 1)]} for i in range(10)}
	with pytest.raises(ValueError):
		recipes.explode([("P0", 1)], deep)


def test_explode_zero_yield_is_an_error():
	with pytest.raises(ValueError):
		recipes.explode([("A", 1)], {"A": {"yield": 0, "lines": [("RAW", 1)]}})


def test_line_needs_applies_add_and_remove_and_quantity():
	base = [("BUN", 1), ("ONION", 0.05), ("MEAT", 0.15)]
	mods = [{"kind": "Remove", "ingredient": "ONION", "qty": None}, {"kind": "Add", "ingredient": "CHEESE", "qty": 0.03},
	        {"kind": "Add", "ingredient": "BACON", "qty": 0}, {"kind": "Note", "ingredient": None, "qty": None}]
	assert recipes.line_needs(base, mods, qty=2) == {"BUN": 2, "MEAT": 0.3, "CHEESE": 0.06}


def test_remove_with_qty_takes_only_that_much_and_never_goes_negative():
	base = [("CHEESE", 0.05)]
	assert recipes.line_needs(base, [{"kind": "Remove", "ingredient": "CHEESE", "qty": 0.02}], qty=1) == {"CHEESE": 0.03}
	assert recipes.line_needs(base, [{"kind": "Remove", "ingredient": "CHEESE", "qty": 0.5}], qty=1) == {}


def test_order_needs_merges_dishes_and_skips_void_lines():
	lines = [
		{"recipe": [("BUN", 1), ("MEAT", 0.15)], "modifiers": [], "qty": 2, "kitchen_status": "Served"},
		{"recipe": [("BUN", 1)], "modifiers": [], "qty": 1, "kitchen_status": "New"},
		{"recipe": [("BUN", 1)], "modifiers": [], "qty": 5, "kitchen_status": "Void"},
	]
	assert recipes.order_needs(lines, {}) == {"BUN": 3, "MEAT": 0.3}


def test_dish_cost_and_missing_rates():
	cost, missing = recipes.dish_cost({"BUN": 2, "MEAT": 0.3, "X": 1}, {"BUN": 3.0, "MEAT": 100.0})
	assert cost == 36 and missing == ["X"]


# --------------------------------------------------------------------------- kitchen
def test_kitchen_steps_go_forward_one_at_a_time_and_can_be_recalled():
	assert kitchen.can_move("New", "Preparing")
	assert kitchen.can_move("Preparing", "Ready")
	assert kitchen.can_move("Ready", "Served")
	assert kitchen.can_move("Ready", "Preparing")          # recall
	assert not kitchen.can_move("New", "Served")
	assert not kitchen.can_move("Served", "New")
	assert not kitchen.can_move("Void", "New")
	assert not kitchen.can_move("Draft", "Preparing")      # not sent yet


def test_void_rules():
	assert kitchen.can_void("Draft", is_manager=False, manager_only=True)
	assert not kitchen.can_void("New", is_manager=False, manager_only=True)
	assert kitchen.can_void("New", is_manager=True, manager_only=True)
	assert kitchen.can_void("New", is_manager=False, manager_only=False)
	assert not kitchen.can_void("Void", is_manager=True, manager_only=False)


def test_late_ticket():
	from datetime import datetime, timedelta
	now = datetime(2026, 1, 1, 12, 0)
	assert kitchen.is_late(now - timedelta(minutes=21), now, 20)
	assert not kitchen.is_late(now - timedelta(minutes=19), now, 20)
	assert not kitchen.is_late(now - timedelta(hours=5), now, 0)       # 0 = never late
	assert not kitchen.is_late(None, now, 20)


# --------------------------------------------------------------------------- split
def test_split_moves_whole_and_partial_lines():
	lines = [{"name": "a", "qty": 2, "menu_item": "Burger"}, {"name": "b", "qty": 1, "menu_item": "Cola"}, {"name": "c", "qty": 1, "menu_item": "Fries"}]
	keep, moved = split.split_lines(lines, [("a", 1), ("c", 1)])
	assert [(x["menu_item"], x["qty"]) for x in moved] == [("Burger", 1), ("Fries", 1)]
	assert [(x["menu_item"], x["qty"]) for x in keep] == [("Burger", 1), ("Cola", 1)]


def test_split_rejects_bad_requests():
	lines = [{"name": "a", "qty": 2, "menu_item": "Burger"}, {"name": "v", "qty": 1, "menu_item": "Cola", "kitchen_status": "Void"}]
	for pick in ([], [("a", 0)], [("a", 3)], [("zzz", 1)], [("v", 1)], [("a", 1), ("a", 1)]):
		with pytest.raises(ValueError):
			split.split_lines(lines, pick)
	with pytest.raises(ValueError):                      # nothing would stay on the first bill
		split.split_lines([{"name": "a", "qty": 1, "menu_item": "X"}], [("a", 1)])


# --------------------------------------------------------------------------- delivery
def test_commission_is_rounded_and_never_negative():
	assert delivery.commission(250, 17.5) == 43.75
	assert delivery.commission(100, None) == 0
	assert delivery.commission(0, 20) == 0
	with pytest.raises(ValueError):
		delivery.commission(100, -1)
	with pytest.raises(ValueError):
		delivery.commission(100, 101)


def test_delivery_steps():
	assert delivery.can_move("Pending", "On The Way")
	assert delivery.can_move("On The Way", "Delivered")
	assert delivery.can_move("On The Way", "Failed")
	assert not delivery.can_move("Delivered", "Pending")
	assert not delivery.can_move("Pending", "Delivered")


# --------------------------------------------------------------------------- receipt
ORDER = {"name": "RO-1", "channel": "Dine-in", "dining_table": "T1", "customer": "Walk-in", "phone": "0100", "address": "Street 1",
         "delivery_fee": 0, "discount": 5, "tendered": 100, "change_amount": 21.5,
         "lines": [{"menu_item": "Burger", "qty": 2, "rate": 45, "amount": 90, "modifiers_text": "no onion", "kitchen_status": "Served"},
                   {"menu_item": "Cola", "qty": 1, "rate": 10, "amount": 10, "modifiers_text": "", "kitchen_status": "Void"},
                   {"menu_item": "Fries", "qty": 1, "rate": 15, "amount": 15, "modifiers_text": "", "kitchen_status": "Ready"}],
         "payments": [{"mode_of_payment": "Cash", "amount": 78.5}]}
INVOICE = {"name": "SI-1", "posting_date": "2026-12-30", "posting_time": "21:05:09", "owner": "cashier@x.com", "net_total": 100,
           "taxes": [{"description": "VAT 14%", "tax_amount": 14}, {"description": "Service", "tax_amount": 0}],
           "rounding_adjustment": -0.5, "grand_total": 78.99, "rounded_total": 78.5}


def test_receipt_skips_void_dishes_and_totals_come_from_the_invoice():
	r = receipt.build(ORDER, INVOICE, brand="Grill House", branch_name="Maadi", company="Co")
	assert [l["name"] for l in r["lines"]] == ["Burger", "Fries"]
	assert r["lines"][0] == {"name": "Burger", "qty": 2, "rate": 45, "amount": 90, "mods": "no onion"}
	assert r["subtotal"] == 105 and r["discount"] == 5 and r["net"] == 100
	assert r["taxes"] == [{"label": "VAT 14%", "amount": 14}]          # a zero tax row is noise on a till receipt
	assert r["rounding"] == -0.5 and r["total"] == 78.5                # rounded total wins over grand total
	assert r["payments"] == [{"mode": "Cash", "amount": 78.5}] and r["tendered"] == 100 and r["change"] == 21.5


def test_receipt_heading_falls_back_from_brand_to_branch_to_company():
	assert receipt.build(ORDER, INVOICE, brand="B", branch_name="M", company="C")["title"] == "B"
	assert receipt.build(ORDER, INVOICE, brand="", branch_name="M", company="C")["title"] == "M"
	assert receipt.build(ORDER, INVOICE, brand="", branch_name="", company="C")["title"] == "C"


def test_receipt_has_a_footer_default_and_uses_the_owners_text_when_given():
	assert receipt.build(ORDER, INVOICE)["footer"] == "شكراً لزيارتكم"
	assert receipt.build(ORDER, INVOICE, footer="  See you soon  ")["footer"] == "See you soon"


def test_receipt_shows_phone_and_address_only_for_delivery_and_fee_as_its_own_row():
	assert "phone" not in receipt.build(ORDER, INVOICE) and "address" not in receipt.build(ORDER, INVOICE)
	d = receipt.build(dict(ORDER, channel="Delivery", delivery_fee=15), INVOICE)
	assert d["phone"] == "0100" and d["address"] == "Street 1" and d["delivery_fee"] == 15


def test_receipt_without_rounding_and_with_empty_pieces_does_not_break():
	inv = dict(INVOICE, rounding_adjustment=0, rounded_total=0, grand_total=114)
	r = receipt.build(dict(ORDER, payments=[], lines=[], tendered=None, change_amount=None), inv)
	assert r["rounding"] == 0 and r["total"] == 114 and r["lines"] == [] and r["payments"] == [] and r["change"] == 0
