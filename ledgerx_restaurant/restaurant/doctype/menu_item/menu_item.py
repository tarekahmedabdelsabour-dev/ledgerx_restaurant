import frappe
from frappe import _
from frappe.model.document import Document

from ledgerx_restaurant import costing


class MenuItem(Document):
	def validate(self):
		for m in self.modifiers:
			if m.kind == "Add" and m.ingredient and not (m.qty and m.qty > 0):
				frappe.throw(_("Row {0}: an Add with an ingredient needs a quantity").format(m.idx))
		try:
			self.dish_cost, _missing = costing.menu_item_cost([(r.ingredient, r.qty) for r in self.recipe]) if self.recipe else (0, [])
		except ValueError:
			self.dish_cost = 0
