import frappe
from frappe.model.document import Document


class TriviaCourseTheme(Document):
	def on_update(self):
		if self.has_value_changed("title"):
			frappe.db.set_value("LMS Course", {"trivia_course_theme": self.name}, "trivia_course_theme_title", self.title)
