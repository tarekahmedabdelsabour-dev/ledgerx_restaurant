"""Delivery and delivery-application rules (pure)."""
from ledgerx_restaurant.engine.pricing import money

STEPS = {"Pending": ("On The Way",), "On The Way": ("Delivered", "Failed")}


def can_move(current, target):
	return target in STEPS.get(current, ())


def commission(total, percent):
	"""What the delivery application keeps. Reported only; the owner's agreement decides the percentage."""
	if percent in (None, ""):
		return 0
	p = float(percent)
	if p < 0 or p > 100:
		raise ValueError("The commission must be between 0 and 100 percent")
	return money(float(total or 0) * p / 100)
