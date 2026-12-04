import frappe

from trivia_sync.integrations.course_identity import TEMPLATES


def execute():
	for depth, (title, instructions) in TEMPLATES.items():
		if frappe.db.exists("Trivia Methodology", title) or frappe.db.exists("Trivia Methodology", {"default_slot": depth}):
			continue
		frappe.get_doc({
			"doctype": "Trivia Methodology", "title": title, "activity_type": "Lesson",
			"course_depth": depth, "instructions": instructions, "active": 1, "is_default": 1,
		}).insert(ignore_permissions=True)
