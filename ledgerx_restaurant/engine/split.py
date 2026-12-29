"""Splitting one order into two bills (pure)."""


def split_lines(lines, picks):
	"""lines: dicts with name, qty, menu_item (and kitchen_status); picks: [(line name, qty to move)].
	Returns (lines that stay, lines that move). A partly moved line is cut in two."""
	if not picks:
		raise ValueError("Choose at least one dish to move")
	by_name = {ln["name"]: ln for ln in lines}
	seen = set()
	want = {}
	for name, q in picks:
		if name in seen:
			raise ValueError("A dish is chosen twice")
		seen.add(name)
		ln = by_name.get(name)
		if ln is None:
			raise ValueError("A chosen dish is not on this order")
		if ln.get("kitchen_status") == "Void":
			raise ValueError("A voided dish cannot be moved")
		q = float(q or 0)
		if q <= 0 or q > float(ln["qty"]):
			raise ValueError("The quantity to move must be more than zero and not more than the dish quantity")
		want[name] = q
	keep, moved = [], []
	for ln in lines:
		q = want.get(ln["name"])
		if q is None:
			keep.append(dict(ln))
			continue
		m = dict(ln)
		m["qty"] = q
		moved.append(m)
		rest = float(ln["qty"]) - q
		if rest > 0:
			k = dict(ln)
			k["qty"] = rest
			keep.append(k)
	if not [k for k in keep if k.get("kitchen_status") != "Void"]:
		raise ValueError("At least one dish must stay on the first bill")
	return keep, moved
