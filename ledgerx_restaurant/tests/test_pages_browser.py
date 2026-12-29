"""The two screens run in a real browser engine with the server answers stubbed: no script error, the cashier can
open a table and add a dish, the kitchen can move a dish. Skipped when jinja2, playwright or Chromium are missing."""
import json
import os

import pytest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
jinja2 = pytest.importorskip("jinja2")
sync_api = pytest.importorskip("playwright.sync_api")

PROFILE = {"user": "w@x.com", "full_name": "Waiter", "roles": ["Restaurant Manager"], "branches": [{"name": "B1", "brand": "Grill", "company": "Co"}],
           "brand": "", "currency": "EGP", "modes": [{"name": "Cash", "type": "Cash"}], "partners": [], "late_minutes": 20}
MENU = {"categories": [{"name": "C1", "category_name": "Grills", "sort_order": 1}],
        "dishes": [{"name": "Burger", "item_name": "Burger <b>", "category": "C1", "rate": 50, "modifiers": []}]}
TABLES = [{"name": "T1", "table_name": "T1", "section": "Hall", "seats": 4, "order": None, "total": 0}]
LINE = {"name": "L1", "menu_item": "Burger", "qty": 1, "rate": 50, "amount": 50, "modifiers_text": "", "note": None, "kitchen_status": "Draft",
        "station": None, "round_no": 0, "void_reason": None}
ORDER = {"name": "RO-1", "branch": "B1", "channel": "Dine-in", "status": "Open", "table": "T1", "customer": "Walk", "guests": None, "subtotal": 50,
         "discount": 0, "delivery_fee": 0, "total": 50, "tendered": 0, "change_amount": 0, "lines": [LINE]}
BOARD = {"stations": ["Grill"], "tickets": [{"order": "RO-1", "table": "T1", "channel": "Dine-in", "since": "2026-01-01 12:00:00",
         "lines": [{"name": "L1", "menu_item": "Burger", "qty": 1, "modifiers_text": "", "note": None, "kitchen_status": "New", "station": "Grill", "round_no": 1, "late": False}]}]}


def _html(name):
	with open(os.path.join(PKG, "www", name), encoding="utf-8") as fh:
		return jinja2.Template(fh.read()).render(portal_i18n={})


def _open(browser, name, answers, calls):
	page = browser.new_page()
	errors = []
	page.on("pageerror", lambda e: errors.append(str(e)))

	def route(r):
		url = r.request.url
		if "/api/method/ledgerx_restaurant.api." in url:
			method = url.split("ledgerx_restaurant.api.")[1].split("?")[0]
			calls.append((method, r.request.post_data))
			r.fulfill(status=200, content_type="application/json", body=json.dumps({"message": answers.get(method, {})}))
		elif "/assets/ledgerx_restaurant/pos/" in url:
			rel = url.split("/assets/ledgerx_restaurant/pos/")[1]
			ctype = "text/css" if rel.endswith(".css") else "application/javascript"
			r.fulfill(status=200, content_type=ctype, body=open(os.path.join(PKG, "public", "pos", rel), "rb").read())
		elif url.startswith("http://rx.test/page"):
			r.fulfill(status=200, content_type="text/html", body=_html(name))
		else:
			r.fulfill(status=204, body="")

	page.route("**/*", route)
	page.goto("http://rx.test/page")
	return page, errors


@pytest.fixture(scope="module")
def browser():
	with sync_api.sync_playwright() as p:
		try:
			b = p.chromium.launch()
		except Exception as e:  # Chromium not installed here
			pytest.skip(f"no Chromium: {e}")
		yield b
		b.close()


def test_cashier_screen_opens_a_table_adds_a_dish_and_escapes_names(browser):
	calls = []
	answers = {"pos_profile": PROFILE, "pos_menu": MENU, "pos_tables": TABLES, "pos_open_orders": [], "open_order": "RO-1", "add_line": "L1", "pos_order": ORDER}
	page, errors = _open(browser, "restaurant-pos.html", answers, calls)
	page.wait_for_selector(".rx-table")
	assert page.locator(".rx-dish").count() == 1
	assert page.locator(".rx-dish b").inner_text() == "Burger <b>"          # shown as text, never as markup
	page.click(".rx-table")
	page.click(".rx-dish")
	page.wait_for_selector(".rx-line")
	assert [c[0] for c in calls if c[0] in ("open_order", "add_line")] == ["open_order", "add_line"]
	add = json.loads([c for c in calls if c[0] == "add_line"][0][1])
	assert add["menu_item"] == "Burger" and "rate" not in add                # the screen never sends a price
	assert "rate" not in json.loads([c for c in calls if c[0] == "open_order"][0][1])
	assert page.locator(".rx-total").inner_text().startswith("الإجمالي")
	assert errors == [], errors


def test_cashier_screen_shows_why_when_there_is_no_branch(browser):
	calls = []
	page, errors = _open(browser, "restaurant-pos.html", {"pos_profile": dict(PROFILE, branches=[])}, calls)
	page.wait_for_selector("#flash:not([hidden])")
	assert "فرع" in page.locator("#flash").inner_text()
	assert errors == [], errors


def test_kitchen_screen_lists_tickets_and_moves_a_dish(browser):
	calls = []
	answers = {"pos_profile": PROFILE, "kitchen_board": BOARD, "kitchen_move": {"status": "Preparing"}}
	page, errors = _open(browser, "kitchen-display.html", answers, calls)
	page.wait_for_selector(".rx-kt")
	assert "Burger" in page.locator(".rx-kt").inner_text()
	page.click(".rx-kt button")
	page.wait_for_timeout(200)
	moved = [json.loads(c[1]) for c in calls if c[0] == "kitchen_move"]
	assert moved and moved[0]["to_status"] == "Preparing" and moved[0]["order"] == "RO-1" and moved[0]["line"] == "L1"
	assert errors == [], errors
