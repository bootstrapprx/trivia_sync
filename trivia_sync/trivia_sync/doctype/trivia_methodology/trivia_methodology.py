import frappe
from frappe.model.document import Document

from trivia_sync.integrations.course_identity import DEPTHS


class TriviaMethodology(Document):
	def validate(self):
		if self.is_default and (not self.active or self.activity_type != "Lesson" or self.course_depth not in DEPTHS):
			frappe.throw("O template padrão precisa ser uma metodologia de Aula ativa com profundidade.")
		self.default_slot = self.course_depth if self.is_default else None
