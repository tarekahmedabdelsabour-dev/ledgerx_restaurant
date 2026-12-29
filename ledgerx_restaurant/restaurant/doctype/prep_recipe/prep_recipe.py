import frappe
from frappe import _
from frappe.model.document import Document

from ledgerx_restaurant.engine import recipes


class PrepRecipe(Document):
	def validate(self):
		if (self.yield_qty or 0) <= 0:
			frappe.throw(_("The yield of the recipe of {0} must be more than zero").format(self.output_item))
		prep = {self.output_item: {"yield": self.yield_qty, "lines": [(r.ingredient, r.qty) for r in self.lines]}}
		try:
			recipes.explode([(self.output_item, 1)], prep)    # a recipe that uses its own output is refused here
		except ValueError as e:
			frappe.throw(_(str(e)))
