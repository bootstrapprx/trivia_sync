import frappe


def _settings():
	if not frappe.db.exists("Trivia Sync Settings", "Trivia Sync Settings"):
		return None
	return frappe.get_single("Trivia Sync Settings")


def run_qapi_sync_if_enabled():
	settings = _settings()
	if (
		settings
		and settings.qapi_enabled
		and int(settings.qapi_max_requests_per_run or 0) > max(1, int(settings.qapi_min_credit_reserve or 1))
		and settings.qapi_sync_frequency in ("Hourly", "Every scheduler tick")
	):
		frappe.enqueue(
			"trivia_sync.integrations.sync.sync_qapi_full", queue="long", job_name="trivia_sync_qapi_full"
		)


def _enqueue_lms_sync():
	frappe.enqueue(
		"trivia_sync.integrations.frappe_lms.sync_existing_lms_to_trivia",
		queue="long",
		job_name="trivia_sync_lms_to_trivia",
	)


def run_lms_sync_daily():
	settings = _settings()
	if settings and settings.lms_sync_enabled and settings.lms_sync_frequency == "Daily":
		_enqueue_lms_sync()


def run_lms_sync_if_enabled():
	settings = _settings()
	if settings and settings.lms_sync_enabled and settings.lms_sync_frequency == "Every scheduler tick":
		_enqueue_lms_sync()
