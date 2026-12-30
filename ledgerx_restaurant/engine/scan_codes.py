"""Which scanned codes belong to the restaurant (pure: no frappe)."""
import re

_ORDER = re.compile(r"^RO-\d{4}-\d{5}$")


def parse(code):
	"""The order name when the code is one, else None."""
	text = code.strip().upper() if isinstance(code, str) else ""
	return text if _ORDER.match(text) else None
