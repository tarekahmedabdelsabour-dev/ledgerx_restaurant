"""Restaurant records show up in the 'Connections' panel of the ERPNext records they belong to. No Frappe needed:
`frappe._` is stubbed, the override functions only build dictionaries."""
import ast
import os
import sys
import types

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _overrides():
	sys.modules.setdefault("frappe", types.SimpleNamespace(_=lambda s: s))
	sys.modules["frappe"]._ = lambda s: s
	import importlib
	return importlib.import_module("ledgerx_restaurant.overrides")


def _hooks():
	tree = ast.parse(open(os.path.join(PKG, "hooks.py"), encoding="utf-8").read())
	for n in tree.body:
		if isinstance(n, ast.Assign) and n.targets[0].id == "override_doctype_dashboards":
			return ast.literal_eval(n.value)
	return {}


def test_every_hooked_override_exists():
	o = _overrides()
	hooks = _hooks()
	assert set(hooks) == {"Customer", "Sales Invoice", "Stock Entry", "Item", "Warehouse"}
	for path in hooks.values():
		assert callable(getattr(o, path.rsplit(".", 1)[1])), path


def test_customer_and_invoice_show_the_orders():
	o = _overrides()
	c = o.customer({})
	assert {"label": "Restaurant", "items": ["Restaurant Order"]} in c["transactions"]
	si = o.sales_invoice({"fieldname": "customer"})
	assert si["non_standard_fieldnames"]["Restaurant Order"] == "sales_invoice"
	assert si["fieldname"] == "customer"                                          # the standard side is untouched


def test_stock_entry_item_and_warehouse_show_what_points_at_them():
	o = _overrides()
	assert o.stock_entry({})["non_standard_fieldnames"]["Restaurant Order"] == "stock_entry"
	assert o.item({})["non_standard_fieldnames"]["Menu Item"] == "item"
	assert o.warehouse({})["non_standard_fieldnames"]["Restaurant Branch"] == "warehouse"


def test_an_override_keeps_what_erpnext_already_put_there():
	o = _overrides()
	data = {"fieldname": "customer", "non_standard_fieldnames": {"Delivery Note": "customer"}, "transactions": [{"label": "Sales", "items": ["Sales Order"]}]}
	out = o.customer(data)
	assert out["non_standard_fieldnames"] == {"Delivery Note": "customer"}
	assert out["transactions"][0] == {"label": "Sales", "items": ["Sales Order"]}
