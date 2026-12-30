"""Shows the restaurant records in the "Connections" panel of the ERPNext records they point at."""


def _group(data, label, items, fields=None):
	from frappe import _

	data = data or {}
	data.setdefault("transactions", [])
	if items:
		data["transactions"].append({"label": _(label), "items": items})
	if fields:
		data.setdefault("non_standard_fieldnames", {}).update(fields)
	return data


def customer(data=None):
	return _group(data, "Restaurant", ["Restaurant Order"])


def sales_invoice(data=None):
	return _group(data, "Restaurant", ["Restaurant Order"], {"Restaurant Order": "sales_invoice"})


def stock_entry(data=None):
	return _group(data, "Restaurant", ["Restaurant Order"], {"Restaurant Order": "stock_entry"})


def item(data=None):
	return _group(data, "Restaurant", ["Menu Item"], {"Menu Item": "item"})


def warehouse(data=None):
	return _group(data, "Restaurant", ["Restaurant Branch"], {"Restaurant Branch": "warehouse"})
