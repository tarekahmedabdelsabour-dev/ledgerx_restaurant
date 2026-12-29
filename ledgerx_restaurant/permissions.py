"""Branch access: a user limited to some branches (User Permission on Restaurant Branch) sees only those.
Managers with no such limit see the whole group."""
import frappe

from ledgerx_restaurant.utils.roles import is_manager  # noqa: F401


def allowed_branches(user=None):
	"""None = every branch; otherwise the list of branch names the user is limited to."""
	user = user or frappe.session.user
	if user == "Administrator":
		return None
	rows = frappe.get_all("User Permission", filters={"user": user, "allow": "Restaurant Branch"}, pluck="for_value")
	return rows or None


def branch_ok(branch, user=None):
	allowed = allowed_branches(user)
	return allowed is None or branch in allowed


def order_query(user=None):
	user = user or frappe.session.user
	allowed = allowed_branches(user)
	if allowed is None:
		return ""
	return "`tabRestaurant Order`.branch in (%s)" % ", ".join(frappe.db.escape(b) for b in allowed)


def order_has_permission(doc, user=None, permission_type=None):
	return branch_ok(getattr(doc, "branch", None), user)
