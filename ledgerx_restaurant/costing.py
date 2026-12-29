"""Dish cost from the recipe and the ingredients' valuation rate (Frappe side; the arithmetic is in engine/recipes.py)."""
import frappe
from frappe.utils import flt

from ledgerx_restaurant.engine import recipes


def prep_recipes():
	prep = {}
	for p in frappe.get_all("Prep Recipe", fields=["name", "output_item", "yield_qty"]):
		lines = frappe.get_all("Recipe Line", filters={"parent": p.name, "parenttype": "Prep Recipe"}, fields=["ingredient", "qty"], order_by="idx")
		prep[p.output_item] = {"yield": flt(p.yield_qty), "lines": [(x.ingredient, flt(x.qty)) for x in lines]}
	return prep


def item_rates(items, warehouse=None):
	"""Valuation rate per item: the branch warehouse's stock rate when there is stock, else the item's own rate."""
	rates = {}
	for i in items:
		r = None
		if warehouse:
			r = frappe.db.get_value("Bin", {"item_code": i, "warehouse": warehouse}, "valuation_rate")
		if not r:
			r = frappe.db.get_value("Item", i, "valuation_rate") or frappe.db.get_value("Item", i, "last_purchase_rate")
		if r:
			rates[i] = flt(r)
	return rates


def menu_item_cost(recipe_rows, prep=None, warehouse=None):
	"""recipe_rows: [(ingredient, qty)]. Returns (cost, items without a rate)."""
	prep = prep if prep is not None else prep_recipes()
	needs = recipes.explode(list(recipe_rows), prep)
	return recipes.dish_cost(needs, item_rates(needs.keys(), warehouse))
