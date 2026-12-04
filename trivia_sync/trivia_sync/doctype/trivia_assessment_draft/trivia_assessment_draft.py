import frappe
from frappe.model.document import Document


class TriviaAssessmentDraft(Document):
	def validate(self):
		if not self.flags.athena_assessment:
			frappe.throw("Use o fluxo editorial de avaliações da Athena para alterar este registro.")
