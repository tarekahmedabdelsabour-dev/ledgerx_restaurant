from ledgerx_restaurant.engine.scan_codes import parse


def test_an_order_name_is_ours_whatever_its_case_and_spaces():
	assert parse("RO-2026-00012") == "RO-2026-00012"
	assert parse("  ro-2026-00012\n") == "RO-2026-00012"


def test_anything_else_is_not_ours():
	for code in ("LO-2026-00012", "RO-2026-12", "RO-26-00012", "RO-2026-00012-01", "RT-00001", "", None, 5, "6291041500213"):
		assert parse(code) is None, code
