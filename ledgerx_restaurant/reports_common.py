"""Pieces shared by the script reports: the date range and the branch limits of the viewer."""
import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

from ledgerx_restaurant.permissions import allowed_branches


def need_report_access():
	frappe.has_permission("Restaurant Order", "report", throw=True)


def date_range(filters):
	end = getdate(filters.get("to_date") or today())
	start = getdate(filters.get("from_date") or add_days(end, -29))
	if start > end:
		frappe.throw(_("From Date cannot be after To Date"))
	return start, end


def branch_sql(filters, alias="o", brand_alias="b"):
	"""(sql, params): the chosen branch/brand/channel and never a branch the viewer is limited away from."""
	sql, params = "", {}
	if filters.get("branch"):
		sql += f" and {alias}.branch = %(branch)s"
		params["branch"] = filters["branch"]
	if filters.get("brand"):
		sql += f" and {brand_alias}.brand = %(brand)s"
		params["brand"] = filters["brand"]
	if filters.get("channel"):
		sql += f" and {alias}.channel = %(channel)s"
		params["channel"] = filters["channel"]
	allowed = allowed_branches()
	if allowed is not None:
		sql += f" and {alias}.branch in %(allowed)s"
		params["allowed"] = tuple(allowed) or ("",)
	return sql, params
