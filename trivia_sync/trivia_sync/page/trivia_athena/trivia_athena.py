import frappe
from frappe.utils import cint

from trivia_sync.integrations.athena_research import enabled as research_enabled


@frappe.whitelist(methods=["GET"])
def overview():
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	backend = (getattr(settings, "ai_backend", "") or "").strip()
	if not backend:
		backend = "Custom OpenAI-compatible" if getattr(settings, "ai_api_key", None) else "Frappe Flow"
	return {
		"enabled": bool(cint(getattr(settings, "ai_enabled", 0))),
		"backend": backend,
		"research_enabled": research_enabled(settings),
		"batch_size": cint(getattr(settings, "ai_batch_size", 0)) or 10,
		"runs": frappe.get_list(
			"Trivia Sync Run",
			filters={"source": ["in", ["Athena", "IA"]]},
			fields=["name", "operation", "status", "started_at"],
			order_by="creation desc",
			limit_page_length=8,
		),
	}
