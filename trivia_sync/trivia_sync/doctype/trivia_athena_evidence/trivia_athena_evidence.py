import frappe
from frappe.model.document import Document


class TriviaAthenaEvidence(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw("Esta versão das evidências é imutável.")
