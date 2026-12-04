import importlib
import sys
import types
import unittest
from unittest.mock import patch


class TestCourseResearch(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		sys.modules.setdefault("frappe", types.SimpleNamespace())
		cls.module = importlib.import_module("trivia_sync.integrations.course_research")

	def test_historical_period_rejects_inverted_dates(self):
		with self.assertRaises(ValueError):
			self.module.course_research_options("federal", "2025-01-01", "2024-01-01")

	def test_edited_objective_changes_binding(self):
		plan = {"chapters": [{"lessons": [{"title": "Regime de controle", "objective": "Reconhecer."}]}]}
		first = self.module.plan_digest(plan)
		plan["chapters"][0]["lessons"][0]["objective"] = "Comparar competências."
		self.assertNotEqual(first, self.module.plan_digest(plan))

	def test_missing_article_blocks_only_when_an_essential_point_is_unresolved(self):
		blueprint = {
			"chapters": [{"lessons": [{
				"title": "Controle externo",
				"legal_points": [{"point": "Competência do TCU", "source_ids": ["official-2"]}],
			}]}],
		}
		snapshot = {"status": "ready", "sources": [{"id": "official-1"}], "gaps": []}
		self.assertIn("Controle externo", self.module.coverage_gap(blueprint, snapshot)[0])
		snapshot["sources"].append({"id": "official-2"})
		self.assertEqual(self.module.coverage_gap(blueprint, snapshot), [])

	def test_lesson_comparison_requires_evidence_of_both_dates(self):
		before, after = "2019-01-01", "2024-01-01"
		point = {"point": "Requisitos da pensão", "source_ids": ["F1"], "reference_dates": [before, after]}
		blueprint = {"chapters": [{"lessons": [{
			"title": "Comparação do regime", "legal_points": [point],
		}]}]}
		snapshot = {
			"status": "ready", "reference_dates": [before, after], "gaps": [],
			"sources": [{"id": "F1", "reference_date": before}, {"id": "F2", "reference_date": after}],
		}
		self.assertTrue(self.module.coverage_gap(blueprint, snapshot))
		point["source_ids"].append("F2")
		self.assertEqual(self.module.coverage_gap(blueprint, snapshot), [])

	def test_coverage_draft_can_mark_missing_essential_sources(self):
		from trivia_sync.integrations import athena_research

		plan = {"chapters": [{"lessons": [{"title": "Lei de licitações"}]}]}
		snapshot = {"status": "ready", "sources": [{"id": "F1"}]}
		with patch.object(athena_research, "grounded_json", return_value={"assignments": [{
			"lesson": "0.0", "legal_points": [{
				"point": "Hipóteses legais", "source_ids": [], "reference_dates": ["2023-01-01"],
			}],
		}], "legal_claims": []}) as ground:
			self.module.revalidate_blueprint(None, plan, snapshot)
		self.assertTrue(ground.call_args.kwargs["allow_no_claims"])
		self.assertIn("Hipóteses legais", self.module.coverage_gap(plan, snapshot)[0])

	def test_references_are_restricted_and_escaped(self):
		snapshot = {"sources": [
			{"id": "official-1", "url": "https://normas.leg.br/?x=1&y=2", "title": "<b>CF</b>", "locator": "Art. 71"},
			{"id": "evil", "url": "javascript:alert(1)", "title": "Inválido"},
			{"id": "unused", "url": "https://normas.leg.br/2", "title": "Outra fonte"},
		]}
		rendered = self.module.reference_html(snapshot, {"official-1", "evil"})
		self.assertIn("&lt;b&gt;CF&lt;/b&gt;", rendered)
		self.assertIn("x=1&amp;y=2", rendered)
		self.assertNotIn("javascript:", rendered)
		self.assertNotIn("Outra fonte", rendered)
