"""Kitchen steps (pure)."""
FORWARD = {"New": "Preparing", "Preparing": "Ready", "Ready": "Served"}
BACK = {"Ready": "Preparing"}                  # recall a dish that was marked ready by mistake


def can_move(current, target):
	return FORWARD.get(current) == target or BACK.get(current) == target


def can_void(status, is_manager, manager_only):
	if status in ("Void", None):
		return False
	if status == "Draft":
		return True                            # nothing reached the kitchen yet
	return bool(is_manager) or not manager_only


def is_late(sent_on, now, minutes):
	if not sent_on or not minutes:
		return False
	return (now - sent_on).total_seconds() / 60 > float(minutes)
