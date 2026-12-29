import frappe

MODULE = "Restaurant"
ROLES = ("Restaurant Admin", "Restaurant Manager", "Restaurant Cashier", "Restaurant Waiter", "Restaurant Kitchen")


def check_app_permission():
	if frappe.session.user == "Administrator":
		return True
	return bool(set(frappe.get_roles()) & (set(ROLES) | {"System Manager"}))


def ensure_modules():
	if not frappe.db.exists("Module Def", MODULE):
		frappe.get_doc({"doctype": "Module Def", "module_name": MODULE, "app_name": "ledgerx_restaurant"}).insert(ignore_permissions=True)


def ensure_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def custom_fields():
	"""The order shows on the invoice made from it (set by the app, never typed)."""
	return {"Sales Invoice": [
		{"fieldname": "restaurant_order", "label": "Restaurant Order", "fieldtype": "Link", "options": "Restaurant Order", "read_only": 1,
		 "no_copy": 1, "print_hide": 1, "insert_after": "remarks"},
	]}


def ensure_custom_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(custom_fields(), update=True)


def _run(fn):
	"""One failing step must never abort install/migrate: log it and continue."""
	try:
		fn()
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"ledgerx_restaurant install step failed: {getattr(fn, '__name__', fn)}")


# No prices, taxes or menu items are seeded: the owner types them.
STEPS = [ensure_modules, ensure_roles, ensure_custom_fields]


def after_install():
	for s in STEPS:
		_run(s)


def after_migrate():
	for s in STEPS:
		_run(s)
