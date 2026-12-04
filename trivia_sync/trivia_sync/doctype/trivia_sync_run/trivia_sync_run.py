import frappe
from frappe.model.document import Document


class TriviaSyncRun(Document):
	def validate(self):
		if self.flags.ignore_permissions:
			return
		before = self.get_doc_before_save()
		if self.operation == "Create LMS Course" or (before and before.operation == "Create LMS Course"):
			frappe.throw(
				"Use o Construtor de Cursos para alterar esta execução da Athena.", frappe.PermissionError,
			)
