import frappe
from frappe import _
from frappe.model.document import Document


class RestaurantOrder(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status in ("Paid", "Cancelled"):
			frappe.throw(_("Order {0} is {1}").format(self.name, _(before.status)))
		if self.channel == "Dine-in" and not self.dining_table:
			frappe.throw(_("Choose a table"))
		from ledgerx_restaurant.service import recompute

		recompute(self)
