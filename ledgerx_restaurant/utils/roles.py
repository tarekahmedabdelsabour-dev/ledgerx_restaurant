import frappe

MANAGERS = ("Restaurant Admin", "Restaurant Manager", "System Manager")
FLOOR = MANAGERS + ("Restaurant Cashier", "Restaurant Waiter")
CASHIER = MANAGERS + ("Restaurant Cashier",)
KITCHEN = MANAGERS + ("Restaurant Kitchen",)
ALL = MANAGERS + ("Restaurant Cashier", "Restaurant Waiter", "Restaurant Kitchen")


def has_any(roles, user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & set(roles))


def is_manager(user=None):
	return has_any(MANAGERS, user)
