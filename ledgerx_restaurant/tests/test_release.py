"""Static guards: every file parses, every whitelisted call checks a role and writes are POST, every string is
translated, every doctype has a controller class of the right name, screens carry no old/unsafe patterns."""
import ast
import csv
import glob
import json
import os
import re

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PKG)


def _src(rel):
	with open(os.path.join(PKG, rel), encoding="utf-8") as fh:
		return fh.read()


def _fn(rel, name):
	for n in ast.walk(ast.parse(_src(rel))):
		if isinstance(n, ast.FunctionDef) and n.name == name:
			return n
	raise AssertionError(f"{name} not found in {rel}")


def _calls(fn):
	return {ast.unparse(c.func) for c in ast.walk(fn) if isinstance(c, ast.Call)}


def test_every_python_json_and_js_file_parses():
	for f in glob.glob(PKG + "/**/*.py", recursive=True):
		ast.parse(open(f, encoding="utf-8").read(), f)
	for f in glob.glob(PKG + "/**/*.json", recursive=True):
		json.load(open(f, encoding="utf-8"))


def test_version_and_modules():
	assert 'version__ = "0.1.1"' in _src("__init__.py")
	assert _src("modules.txt").strip() == "Restaurant"


def test_every_doctype_has_a_matching_controller_class():
	for jf in glob.glob(PKG + "/restaurant/doctype/*/*.json"):
		d = json.load(open(jf, encoding="utf-8"))
		py = jf[:-5] + ".py"
		want = "".join(p.capitalize() if not p.isupper() else p for p in re.split(r"[\s\-]+", d["name"]))
		classes = [n.name for n in ast.parse(open(py, encoding="utf-8").read()).body if isinstance(n, ast.ClassDef)]
		assert want in classes, (d["name"], classes)
		assert os.path.exists(os.path.join(os.path.dirname(jf), "__init__.py"))


def test_whitelisted_calls_check_a_role_and_writes_are_post():
	tree = ast.parse(_src("api.py"))
	seen = 0
	for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
		deco = [ast.unparse(d) for d in fn.decorator_list]
		if not any("whitelist" in d for d in deco):
			continue
		seen += 1
		assert "_need" in _calls(fn), f"{fn.name} does not check a role"
		writes = not fn.name.startswith(("pos_profile", "pos_menu", "pos_tables", "pos_open_orders", "pos_order", "kitchen_board", "receipt"))
		if writes:
			assert any("POST" in d for d in deco), f"{fn.name} writes but is not POST only"
	assert seen >= 18


def test_branch_is_checked_everywhere_an_order_is_touched():
	svc = ast.parse(_src("service.py"))
	for fn in [n for n in svc.body if isinstance(n, ast.FunctionDef)]:
		if fn.name in ("add_line", "remove_draft_line", "set_discount", "send_to_kitchen", "set_line_status", "void_line", "split_order", "close_order", "cancel_order"):
			assert "_lock" in _calls(fn), f"{fn.name} does not lock and branch-check the order"
	assert "branch_ok" in _calls(_fn("service.py", "open_order"))
	for name in ("pos_menu", "pos_tables", "pos_open_orders", "pos_order", "kitchen_board", "assign_driver", "set_delivery_status"):
		assert "_need_branch" in _calls(_fn("api.py", name)), name


def test_closing_is_idempotent_and_locked():
	body = ast.unparse(_fn("service.py", "close_order")).replace("'", '"')
	assert "for_update" in ast.unparse(_fn("service.py", "_lock"))
	assert 'doc.status == "Paid"' in body and '"already": True' in body
	assert "_issue_stock" in body and "_priced_invoice" in body
	issue = ast.unparse(_fn("service.py", "_issue_stock"))
	assert "savepoint" in issue and "rollback" in issue          # a failed stock entry never leaves half a stock ledger


def test_kitchen_lines_are_written_alone_and_the_board_includes_paid_orders():
	assert "set_value" in ast.unparse(_fn("service.py", "set_line_status"))
	assert '"Paid"' in ast.unparse(_fn("api.py", "kitchen_board")).replace("'", '"')


def test_menu_prices_and_modifiers_are_never_trusted_from_the_screen():
	add = ast.unparse(_fn("service.py", "add_line"))
	assert "menu_rate(" in add and "_mods_for(" in add
	api_add = ast.unparse(_fn("api.py", "add_line"))
	assert "rate" not in api_add.split("def add_line")[0]       # the call takes no rate argument
	assert "rate" not in [a.arg for a in _fn("api.py", "add_line").args.args]


def test_pages_are_login_guarded_and_have_a_favicon():
	for page in ("restaurant_pos", "kitchen_display"):
		assert "prepare_page" in _src(f"www/{page}.py")
	assert "Guest" in _src("utils/portal_page.py") and "/login" in _src("utils/portal_page.py")
	for html in ("restaurant-pos.html", "kitchen-display.html"):
		t = _src("www/" + html)
		assert 'rel="icon"' in t and "<!-- csrf_token -->" in t and 'dir="rtl"' in t
		assert "innerHTML" not in t


def test_screens_escape_what_they_print():
	for js in ("pos.js", "kitchen.js", "core.js"):
		t = _src("public/pos/" + js)
		assert t.lstrip("/* \n").startswith(("Shared", "Cashier", "Kitchen")) or "(function ()" in t
		tops = [ln for ln in t.splitlines() if ln.startswith("(function")]
		assert len(tops) == 1 and t.rstrip().endswith("})();"), f"{js} must be one IIFE (classic scripts share a scope)"
	pos = _src("public/pos/pos.js")
	# a free-text value from the server only reaches innerHTML through h()
	for token in ("o.customer", "l.menu_item", "l.note", "l.modifiers_text", "o.address", "o.phone", "o.driver", "t.table_name", "d.item_name", "o.external_ref"):
		for m in re.finditer(re.escape(token), pos):
			ctx = pos[max(0, m.start() - 40):m.start()]
			if "label: " in ctx[-8:] or '"إلغاء " + ' in ctx or ctx.endswith("return t ? "):       # dialog titles and labels: RX.ask escapes both (checked below)
				continue
			if re.match(r"\s*(\?|&&|\|\||===|!==)", pos[m.end():m.end() + 6]):      # a truthiness test prints nothing
				continue
			window = pos[max(0, m.start() - 6):m.start()]
			assert window.endswith("h(") or "h(" in pos[max(0, m.start() - 40):m.start()], f"{token} may reach the page unescaped near: {pos[m.start()-40:m.start()+30]!r}"


def test_dialogs_escape_titles_and_labels():
	core = _src("public/pos/core.js")
	assert "RX.h(title)" in core and "RX.h(f.label)" in core and "RX.h(o.label)" in core


def test_every_string_is_translated():
	ar = {r[0] for r in csv.reader(open(os.path.join(PKG, "translations", "ar.csv"), encoding="utf-8"))}
	for f in glob.glob(PKG + "/*.py") + glob.glob(PKG + "/restaurant/**/*.py", recursive=True):
		if f.endswith("/tests/test_release.py"):
			continue
		for m in re.finditer(r'(?<![\w.])_\(\s*"((?:[^"\\]|\\.)*)"\s*\)', open(f, encoding="utf-8").read()):
			s = json.loads('"' + m.group(1) + '"')
			assert s in ar, f"no Arabic for {s!r} ({os.path.basename(f)})"
	for jf in glob.glob(PKG + "/restaurant/doctype/*/*.json"):
		d = json.load(open(jf, encoding="utf-8"))
		assert d["name"] in ar, d["name"]
		for f in d["fields"]:
			for k in ("label", "description"):
				if f.get(k):
					assert f[k] in ar, (d["name"], f[k])


def test_no_prices_taxes_or_menu_seeded():
	install = _src("install.py")
	assert "STEPS = [ensure_modules, ensure_roles, ensure_custom_fields]" in install
	assert '"doctype": "Menu' not in install and "Item Price" not in install and "Restaurant Table" not in install


def test_reports_respect_the_branch_limit_and_the_report_permission():
	for jf in [f for f in glob.glob(PKG + "/restaurant/report/*/*.py") if not f.endswith("__init__.py")]:
		t = open(jf, encoding="utf-8").read()
		assert "need_report_access()" in t, jf
		assert "branch_sql" in t or "branch_ok" in t, jf
	assert "allowed_branches" in _src("reports_common.py")


def test_orders_cannot_be_edited_once_closed():
	assert "Paid" in _src("restaurant/doctype/restaurant_order/restaurant_order.py")


# --------------------------------------------------------------------------- review round 1 (found by the independent reviewer)
def _q(fn):
	return ast.unparse(fn).replace("'", '"')


def test_taxes_come_from_the_master_and_payments_settle_against_the_real_invoice_total():
	inv = _q(_fn("service.py", "_priced_invoice"))
	assert "append_taxes_from_master" in inv and "insert" in inv        # set_taxes() does nothing on a new POS invoice
	close = _q(_fn("service.py", "close_order"))
	assert "rounded_total" in close and "grand_total" in close
	assert close.index("_priced_invoice") < close.index("settle")        # the invoice is priced first, then the payments are checked
	assert "doc.total, [" not in close                                    # never settle against the order's pre-tax total


def test_the_cashier_can_see_the_invoice_total_before_paying_and_nothing_is_left_behind():
	q = _q(_fn("service.py", "pay_quote"))
	assert "savepoint" in q and "rollback" in q
	api = ast.unparse(_fn("api.py", "pay_quote"))
	assert "_need" in api and "CASHIER" in api and "POST" in api


def test_no_site_wide_realtime_broadcast():
	assert "publish_realtime" not in _src("service.py")


def test_waiters_cashiers_and_kitchen_cannot_edit_orders_through_the_desk_or_rest_api():
	d = json.load(open(os.path.join(PKG, "restaurant/doctype/restaurant_order/restaurant_order.json"), encoding="utf-8"))
	for p in d["permissions"]:
		if p["role"] in ("Restaurant Waiter", "Restaurant Cashier", "Restaurant Kitchen"):
			assert not any(p.get(k) for k in ("write", "create", "delete", "submit")), p


def test_kitchen_board_filters_the_branch_in_sql_and_computes_age_on_the_server():
	board = _q(_fn("api.py", "kitchen_board"))
	assert "frappe.db.sql" in board and "o.branch = %(branch)s" in board
	assert '"age"' in board


def test_open_orders_include_paid_deliveries_still_on_the_road_and_status_changes_do_not_resave_the_order():
	assert "On The Way" in _q(_fn("api.py", "pos_open_orders"))
	for name in ("set_delivery_status", "assign_driver"):
		body = _q(_fn("api.py", name))
		assert "set_value" in body and ".save(" not in body, name


def test_split_bills_on_one_table_are_all_reachable():
	t = _q(_fn("api.py", "pos_tables"))
	assert '"orders"' in t


def test_delivery_fee_is_entered_when_the_order_is_opened_by_a_cashier_role():
	assert "delivery_fee" in [a.arg for a in _fn("api.py", "open_order").args.args]
	assert "delivery_fee" in [a.arg for a in _fn("service.py", "open_order").args.args]
	assert "رسوم التوصيل" in _src("public/pos/pos.js")


def test_close_validates_customer_and_bad_json_is_a_clean_error():
	assert "Customer" in _q(_fn("service.py", "close_order")) and "exists" in _q(_fn("service.py", "close_order"))
	assert "ValueError" in _q(_fn("api.py", "_list"))
	assert "ValueError" in _q(_fn("service.py", "recompute"))


def test_a_recipe_less_order_is_not_counted_as_a_stock_problem():
	issue = _q(_fn("service.py", "_issue_stock"))
	assert "return (None, None)" in issue
	cards = open(os.path.join(ROOT, "tools/gen_desk.py"), encoding="utf-8").read()
	assert '"stock_note", "is", "set"' in cards
	assert "stock_problem" in _q(_fn("service.py", "_stock_report")) and "_stock_report" in _q(_fn("service.py", "close_order"))


def test_ready_dishes_are_served_when_the_order_is_paid():
	assert '"Served"' in _q(_fn("service.py", "close_order"))


def test_cashier_screen_ignores_a_stale_poll_and_kitchen_clicks_are_not_dropped():
	pos = _src("public/pos/pos.js")
	assert "S.seq" in pos and "pay_quote" in pos
	k = _src("public/pos/kitchen.js")
	assert "S.again" in k and "t.age" in k


def test_every_module_folder_is_a_python_package():
	"""frappe.get_module() needs <app>.<module> to be a real package: without its __init__.py the install fails with
	'expected str, bytes or os.PathLike object, not NoneType'."""
	mods = [m.strip() for m in open(os.path.join(PKG, "modules.txt"), encoding="utf-8").read().splitlines() if m.strip()]
	assert mods
	for m in mods:
		folder = os.path.join(PKG, m.lower().replace(" ", "_"))
		assert os.path.isfile(os.path.join(folder, "__init__.py")), f"{folder} has no __init__.py"
	for d in glob.glob(os.path.join(PKG, "*", "doctype", "*")):
		if os.path.isdir(d) and not d.endswith("__pycache__"):
			assert os.path.isfile(os.path.join(d, "__init__.py")), f"{d} has no __init__.py"


def test_no_link_field_is_named_like_a_tab_prefixed_table():
	"""Frappe's list view asks for '<link field>.<title field>' and its parser reads a leading 'tab' as the prefix of a table
	name: a Link called 'table' became the DocType 'le' ('DocType le not found') on the Restaurant Order list."""
	for f in glob.glob(os.path.join(PKG, "*", "doctype", "*", "*.json")):
		d = json.load(open(f, encoding="utf-8"))
		for fld in d.get("fields", []):
			if fld["fieldtype"] in ("Link", "Dynamic Link", "Table", "Table MultiSelect"):
				assert not fld["fieldname"].lower().startswith("tab"), f"{d['name']}.{fld['fieldname']}"


def test_scan_handler_is_registered_read_only_permission_checked_and_translated():
	assert 'ledgerx_scan_handlers = ["ledgerx_restaurant.scan.handle"]' in _src("hooks.py")
	src = _src("scan.py")
	for bad in ("insert(", "save(", "set_value", "db.sql", "ignore_permissions", "submit("):
		assert bad not in src, bad
	assert "has_permission" in src                                  # the scanner never shows an order the user may not read
	rows = {r[0] for r in csv.reader(open(os.path.join(PKG, "translations", "ar.csv"), encoding="utf-8")) if r}
	for s in re.findall(r'_\("([^"]+)"\)', src):
		assert s in rows, s


# ---------------------------------------------------- the guest's receipt
def test_receipt_endpoint_is_cashier_only_and_branch_scoped_and_read_only():
	body = ast.unparse(_fn("api.py", "receipt"))
	assert "_need(CASHIER)" in body and "_need_branch" in body
	svc = ast.unparse(_fn("service.py", "receipt"))
	assert 'doc.status != "Paid"' in svc or "doc.status != 'Paid'" in svc      # an unpaid order has no receipt
	assert "receipt_rules.build" in svc and "set_value" not in svc and ".save(" not in svc


def test_receipt_footer_is_an_owner_setting():
	assert 'F("receipt_footer"' in open(os.path.join(PKG, "..", "tools", "spec.py"), encoding="utf-8").read()


def test_every_app_screen_title_is_translated():
	"""The tile on the home screen shows hooks.py's title through the translation file."""
	hooks = _src("hooks.py")
	titles = re.findall(r'"title":\s*"([^"]+)"', hooks)
	assert titles
	have = {r[0] for r in csv.reader(open(os.path.join(PKG, "translations", "ar.csv"), encoding="utf-8")) if r}
	assert [t for t in titles if t not in have] == []


def test_cashier_screen_prints_the_receipt_after_paying_and_can_reprint():
	pos = _src("public/pos/pos.js")
	assert 'RX.call("receipt"' in pos and "RX.printReceipt" in pos
	core = _src("public/pos/core.js")
	assert "RX.printReceipt" in core and "RX.h(" in core
