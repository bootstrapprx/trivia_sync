import unittest

from trivia_sync.integrations import assessment_authoring as authoring


def row(**changes):
	return {
		"id": "O1", "lesson": "LESSON-1", "objective": "Calcular a variação acumulada",
		"evidence": "Escolhe a base de cada taxa", "criterion": "Calcula o fator composto correto",
		"essential": True, "format": "choice", "quantity": 1, "cards": ["3", "7"], **changes,
	}


class TestAssessmentAuthoring(unittest.TestCase):
	def test_matrix_validates_scope_budget_and_card_class(self):
		self.assertEqual(authoring.validate_matrix([row()], {"LESSON-1"}, 1), [row()])
		for matrix in ([row(lesson="OTHER")], [row(quantity=2)], [row(cards=["9"])], [row(), row()]):
			with self.subTest(matrix=matrix), self.assertRaises(ValueError):
				authoring.validate_matrix(matrix, {"LESSON-1"}, 1)

	def test_coverage_requires_approved_evidence_for_each_essential_objective(self):
		matrix = [row(), row(id="O2", format="production", cards=["8"])]
		item = {"objective_id": "O1", "decision": "Approved", "verification": "passed"}
		self.assertEqual(authoring.missing_objectives(matrix, [item]), ["O2"])
		self.assertEqual(authoring.missing_objectives(matrix, [item, dict(item, objective_id="O2")]), [])
		self.assertEqual(authoring.missing_objectives(matrix, [dict(item, verification="blocked")]), ["O1", "O2"])

	def test_independent_solver_never_receives_proposed_key_or_solution(self):
		class Adapter:
			def _chat_json(self, messages, *args):
				self.request = messages[-1]["content"]
				return {"valid": True, "keys": [1], "reason": "A base muda na segunda operação."}

		adapter = Adapter()
		item = {"stem": "Qual é a variação?", "options": ["0%", "10%"], "key": 0, "solution": "MARCADOR PRIVADO"}
		result = authoring.verify_item(adapter, item, row(), {"text": "Taxas se compõem por fatores."})
		self.assertEqual(result[0], "blocked")
		self.assertNotIn("MARCADOR PRIVADO", adapter.request)
		self.assertNotIn('"key"', adapter.request)

	def test_each_comparison_item_must_use_sources_for_both_dates(self):
		dates = ["2020-01-01", "2025-01-01"]
		snapshot = {"reference_dates": dates, "sources": [
			{"id": "F1", "reference_date": dates[0]}, {"id": "F2", "reference_date": dates[1]},
		]}
		result = {"legal_claims": [{"source_id": "F1"}, {"source_id": "F2"}], "items": [{"claim_refs": [0]}]}
		self.assertIn("cada data", authoring.grounded_item_issue(result, snapshot))
		result["items"][0]["claim_refs"].append(1)
		self.assertIsNone(authoring.grounded_item_issue(result, snapshot))

	def test_legal_content_in_criterion_options_and_feedback_requires_research(self):
		data = {"legal": False, "source": {"instructions": ""}}
		lesson = {"title": "Taxas", "text": "Combine fatores percentuais."}
		self.assertFalse(authoring.needs_legal_research(data, row(), lesson))
		self.assertTrue(authoring.needs_legal_research(data, row(criterion="Aplicar a lei ao caso"), lesson))
		self.assertTrue(authoring.needs_legal_research(data, row(cards=["6"]), lesson))
		self.assertTrue(authoring.needs_legal_research(data, row(), lesson, ("Conferir o artigo 5",)))
		item = {"stem": "Quais regras se aplicam?", "solution": "Depende do contexto.", "options": ["A lei aplicável", "A e B"]}
		self.assertTrue(authoring.has_legal_content(item))
