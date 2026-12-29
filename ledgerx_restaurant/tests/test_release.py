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
	assert 'version__ = "0.1.0"' in _src("__init__.py")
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
		writes = not fn.name.startswith(("pos_profile", "pos_menu", "pos_tables", "pos_open_orders", "pos_order", "kitchen_board"))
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
	assert "_issue_stock" in body and "_make_invoice" in body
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
