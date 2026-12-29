"""Recipes (pure): ingredients per dish, nested prep recipes, add/remove changes, cost."""
MAX_DEPTH = 5


def _add(out, item, qty):
	out[item] = round(out.get(item, 0) + qty, 6)


def explode(needs, prep, _stack=()):
	"""needs: [(item, qty)]; prep: {output_item: {"yield": y, "lines": [(item, qty)]}}.
	An item that has a prep recipe is replaced by its own ingredients, recursively."""
	out = {}
	for item, qty in needs:
		if item in prep:
			if item in _stack:
				raise ValueError(f"The recipe of {item} uses itself")
			if len(_stack) >= MAX_DEPTH:
				raise ValueError("Prep recipes are nested too deeply")
			y = float(prep[item].get("yield") or 0)
			if y <= 0:
				raise ValueError(f"The yield of the recipe of {item} must be more than zero")
			inner = explode([(i, q * qty / y) for i, q in prep[item]["lines"]], prep, _stack + (item,))
			for i, q in inner.items():
				_add(out, i, q)
		else:
			_add(out, item, float(qty))
	return out


def line_needs(base, modifiers, qty):
	"""One dish line: its recipe, minus Remove changes, plus Add changes (those with a quantity), times qty."""
	need = {}
	for item, q in base:
		_add(need, item, float(q))
	for m in modifiers or ():
		ing, mq = m.get("ingredient"), float(m.get("qty") or 0)
		if not ing:
			continue
		if m.get("kind") == "Remove":
			if ing in need:
				need[ing] = 0 if mq <= 0 else round(max(need[ing] - mq, 0), 6)
		elif m.get("kind") == "Add" and mq > 0:
			_add(need, ing, mq)
	return {i: round(q * float(qty), 6) for i, q in need.items() if q * float(qty) > 0}


def order_needs(lines, prep):
	"""lines: [{recipe, modifiers, qty, kitchen_status}]. A voided dish uses nothing."""
	total = {}
	for ln in lines:
		if ln.get("kitchen_status") == "Void":
			continue
		for i, q in line_needs(ln.get("recipe") or [], ln.get("modifiers"), ln.get("qty") or 0).items():
			_add(total, i, q)
	return {i: q for i, q in explode(list(total.items()), prep).items() if q > 0}


def dish_cost(needs, rates):
	"""Returns (cost, items that have no valuation rate)."""
	cost, missing = 0.0, []
	for item, q in needs.items():
		if item not in rates:
			missing.append(item)
			continue
		cost += q * float(rates[item] or 0)
	return round(cost, 2), sorted(missing)
