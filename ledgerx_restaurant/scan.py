"""Scanner handler: the scanner app asks every installed module "is this code yours?". Read-only: a scan shows an order,
it never changes one. Only orders the user may read are shown."""
import frappe
from frappe import _

from ledgerx_restaurant.engine.scan_codes import parse


def handle(code):
	order = parse(code)
	if not order or not frappe.has_permission("Restaurant Order", "read", doc=order):
		return None
	head = frappe.db.get_value("Restaurant Order", order, ["branch", "channel", "status", "dining_table", "customer", "total"], as_dict=True)
	if not head:
		return None
	lines = [{"label": _("Order"), "value": order}, {"label": _("Branch"), "value": head.branch or ""}, {"label": _("Channel"), "value": _(head.channel or "")},
	         {"label": _("Status"), "value": _(head.status or "")}]
	if head.dining_table:
		lines.append({"label": _("Table"), "value": head.dining_table})
	if head.customer:
		lines.append({"label": _("Customer"), "value": head.customer})
	lines.append({"label": _("Total"), "value": str(head.total or 0)})
	return {"kind": "Restaurant", "title": order, "lines": lines, "open": {"doctype": "Restaurant Order", "name": order}}
