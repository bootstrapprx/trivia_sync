from urllib.parse import quote

import frappe

from trivia_sync.integrations.student_analytics import get_student_reflection_analytics


def get_context(context):
	context.no_cache = 1
	context.title = "Meu aprendizado"
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = f"/login?redirect-to={quote('/meu_aprendizado', safe='')}"
		raise frappe.Redirect

	context.analytics = get_student_reflection_analytics()
	return context
