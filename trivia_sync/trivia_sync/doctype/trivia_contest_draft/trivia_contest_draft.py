import frappe
from frappe.model.document import Document


class TriviaContestDraft(Document):
	def validate(self):
		if not self.flags.athena_contest:
			frappe.throw("Use o fluxo editorial de certames da Athena para alterar este registro.")
