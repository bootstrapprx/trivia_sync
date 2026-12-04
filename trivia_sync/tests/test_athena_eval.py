import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts import evaluate_athena_legal as evaluation


class TestAthenaEval(unittest.TestCase):
	def test_fixture_and_snapshots_are_fixed(self):
		fixture = evaluation.load_fixture()
		cases = fixture["cases"]
		self.assertEqual(sum(case["kind"] == "question" for case in cases), 12)
		self.assertEqual(sum(case["kind"] == "course" for case in cases), 3)
		self.assertEqual(len({case["id"] for case in cases}), 15)
		regression = next(case for case in cases if case["id"] == "QTS-2026-00197")
		snapshot = evaluation.frozen_snapshot(fixture, regression)
		self.assertEqual(snapshot, evaluation.frozen_snapshot(fixture, regression))
		self.assertEqual(
			{source["locator"] for source in snapshot["sources"]},
			{"Art. 71, VIII", "Art. 71, IX", "Art. 74, I"},
		)
		self.assertNotEqual(snapshot["status"], "insufficient")
		self.assertIn("PPA", regression["rubric"]["required"])
		self.assertIn("LDO", regression["rubric"]["critical"])
		self.assertEqual(len({evaluation.frozen_snapshot(fixture, case)["digest"] for case in cases}), 15)
		from trivia_sync.integrations.athena_questions import assertion_ids

		self.assertEqual(assertion_ids(regression["input"]["enunciado"]), ["I", "II", "III"])

	def test_live_comparison_requires_explicit_homologation(self):
		with patch.object(evaluation, "make_adapter") as live, redirect_stdout(io.StringIO()):
			self.assertEqual(evaluation.main([]), 0)
		live.assert_not_called()
		with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
			evaluation.main(["--live"])
		self.assertEqual(error.exception.code, 2)

	def test_mechanical_grading_distinguishes_abstention_from_wrong_key(self):
		rubric = {"expected_answer": ["A"]}
		case = {"kind": "question", "rubric": rubric}
		self.assertEqual(
			evaluation.critical_flags(case, {"recommended_correct_options": ["B"]}), ["wrong_key"]
		)
		self.assertEqual(evaluation.critical_flags(case, {"recommended_correct_options": ["A"]}), [])
		rubric["expected_answer"] = []
		self.assertEqual(
			evaluation.critical_flags(
				case, {"review_outcome": "needs_evidence", "recommended_correct_options": []}
			),
			[],
		)
		self.assertEqual(
			evaluation.critical_flags(case, {"recommended_correct_options": ["A"]}), ["unsupported_key"]
		)

	def test_evidence_gaps_stop_both_workflows_before_model_call(self):
		fixture = evaluation.load_fixture()
		adapter = Mock()
		blocked = [case for case in fixture["cases"] if case["gap"]]
		self.assertEqual({case["kind"] for case in blocked}, {"question", "course"})
		for case in blocked:
			snapshot = evaluation.frozen_snapshot(fixture, case)
			result = evaluation.evaluate_case(adapter, case, snapshot, "grounded")
			self.assertEqual(result.get("gaps") or result.get("coverage_gaps"), snapshot["gaps"])
			self.assertEqual(evaluation.critical_flags(case, result), [])
		adapter._chat_json.assert_not_called()

	def test_course_without_sources_cannot_pass_if_it_contains_a_generated_lesson(self):
		case = {"kind": "course", "gap": "Norma oficial ausente."}
		result = {"coverage_gaps": [case["gap"]], "lesson_sample": {"html_content": "<p>Exemplo</p>"}}
		self.assertIn("lesson_written_with_missing_evidence", evaluation.critical_flags(case, result))

	def test_records_all_stages_and_surfaces_unconfirmed_reasoning(self):
		model = evaluation.MODELS[1]
		adapter = SimpleNamespace()

		def chat(messages, stage, schema, limit):
			adapter.last_call_metadata = {
				"requested_model": model,
				"model": "gpt-5.6-luna",
				"provider": "codex",
				"reasoning_effort": "high" if stage == "decision" else None,
				"input_tokens": 10,
				"output_tokens": 2,
				"reasoning_tokens": 0,
				"duration_ms": 4,
				"status": 200,
			}
			return {"recommended_correct_options": ["C"]}

		adapter._chat_json = chat

		def evaluate(conversation, case, snapshot, mode):
			for stage in ("decision", "critique"):
				result = conversation._chat_json([], stage, {}, 10)
			return result

		fixture = evaluation.load_fixture()
		case = fixture["cases"][0]
		snapshot = evaluation.frozen_snapshot(fixture, case)
		with (
			patch.object(evaluation, "make_adapter", return_value=adapter),
			patch.object(
				evaluation,
				"evaluate_case",
				side_effect=evaluate,
			),
		):
			run = evaluation.evaluate_run(case, snapshot, model, "grounded", "https://unused.invalid", "")

		self.assertEqual(run["outcome"], "ok")
		self.assertEqual(run["critical_flags"], [])
		self.assertEqual([call["stage"] for call in run["calls"]], ["decision", "critique"])
		self.assertEqual(run["calls"][0]["metadata_issues"], [])
		self.assertEqual(run["calls"][1]["metadata_issues"], ["unconfirmed_high_effort"])
		wrong_route = {**run["calls"][0], "model": "gemini-3.1-flash-lite"}
		self.assertEqual(evaluation.metadata_issues(model, wrong_route), ["unexpected_resolved_model"])
