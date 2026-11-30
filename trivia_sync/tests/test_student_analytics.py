import importlib
import sys
import types
import unittest
from datetime import datetime, timedelta


class TestStudentAnalytics(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		class Redirect(Exception):
			pass

		stub = types.SimpleNamespace(
			session=types.SimpleNamespace(user="student@example.com"),
			local=types.SimpleNamespace(flags=types.SimpleNamespace()),
			Redirect=Redirect,
			db=types.SimpleNamespace(exists=lambda *args, **kwargs: False),
			utils=types.SimpleNamespace(
				now_datetime=lambda: datetime(2026, 11, 30, 12, 0),
				add_days=lambda value, days: value + timedelta(days=days),
			),
			PermissionError=PermissionError,
			throw=lambda message, exc=None: (_ for _ in ()).throw((exc or ValueError)(message)),
		)
		sys.modules.setdefault("frappe", stub)
		cls.module = importlib.import_module("trivia_sync.integrations.student_analytics")
		cls.page = importlib.import_module("trivia_sync.templates.pages.meu_aprendizado")

	def setUp(self):
		self.frappe = self.module.frappe
		self.frappe.session = types.SimpleNamespace(user="student@example.com")
		self.frappe.db = types.SimpleNamespace(exists=lambda doctype, name=None: doctype == "DocType")

	def test_guest_is_rejected_before_any_student_data_query(self):
		self.frappe.session = types.SimpleNamespace(user="Guest")
		self.frappe.get_all = lambda *args, **kwargs: self.fail("Guest must not reach student records")
		with self.assertRaises(PermissionError):
			self.module.get_student_reflection_analytics()

	def test_analytics_page_redirects_guest_and_loads_logged_in_student_context(self):
		self.frappe.session = types.SimpleNamespace(user="Guest")
		with self.assertRaises(self.frappe.Redirect):
			self.page.get_context(types.SimpleNamespace())
		self.assertEqual(self.frappe.local.flags.redirect_location, "/login?redirect-to=%2Fmeu_aprendizado")

		self.frappe.session = types.SimpleNamespace(user="student@example.com")
		analytics = {"reflection_count": 2, "window_days": 90}
		self.page.get_student_reflection_analytics = lambda: analytics
		context = types.SimpleNamespace()
		self.assertIs(self.page.get_context(context), context)
		self.assertTrue(context.no_cache)
		self.assertEqual(context.title, "Meu aprendizado")
		self.assertIs(context.analytics, analytics)

	def test_reflections_are_scoped_to_session_user_and_omit_free_text(self):
		calls = []
		now = datetime(2026, 11, 30, 12, 0)
		rows = [
			{"question": "Q-1", "verdict": "Parcialmente correta", "submitted_at": now},
			{"question": "Q-2", "verdict": "Incorreta", "submitted_at": now - timedelta(days=1)},
			{"question": "Q-1", "verdict": "Correta", "submitted_at": now - timedelta(days=2)},
		]
		questions = [
			{
				"name": "Q-1",
				"trivia_title": "Aplicação da regra",
				"trivia_ai_learning_objective": "Aplicar a regra ao caso concreto.",
				"trivia_materia": "Direito",
				"trivia_assunto": "Regra geral",
			},
			{
				"name": "Q-2",
				"trivia_title": "Limites da regra",
				"trivia_ai_learning_objective": "Aplicar a regra ao caso concreto.",
				"trivia_materia": "Direito",
				"trivia_assunto": "Regra geral",
			},
		]

		def fake_get_all(doctype, filters=None, fields=None, **kwargs):
			calls.append((doctype, filters, fields, kwargs))
			return rows if doctype == "Trivia Student Reflection" else questions

		self.frappe.get_all = fake_get_all
		result = self.module.get_student_reflection_analytics()

		self.assertEqual(calls[0][1]["user"], "student@example.com")
		self.assertEqual(calls[0][1]["submitted_at"][0], ">=")
		self.assertEqual(calls[0][2], ["question", "verdict", "submitted_at"])
		self.assertNotIn("student_answer", calls[0][2])
		self.assertEqual(result["reflection_count"], 3)
		self.assertEqual(result["question_count"], 2)
		self.assertEqual(result["verdict_counts"]["Correta"], 1)
		self.assertEqual(result["verdict_counts"]["Parcialmente correta"], 1)
		self.assertEqual(result["verdict_counts"]["Incorreta"], 1)
		self.assertEqual(len(result["objectives"]), 1)
		self.assertEqual(result["objectives"][0]["attempt_count"], 3)
		self.assertEqual(result["objectives"][0]["question_count"], 2)
		self.assertEqual(result["objectives"][0]["follow_up_signals"], 2)
		self.assertNotIn("student_answer", result["recent"][0])

	def test_missing_objective_uses_question_taxonomy_and_unknown_verdict_is_neutral(self):
		calls = []

		def fake_get_all(doctype, **kwargs):
			calls.append(doctype)
			if doctype == "Trivia Student Reflection":
				return [{"question": "Q-3", "verdict": "Unrecognized verdict", "submitted_at": "recent"}]
			return [{"name": "Q-3", "trivia_title": "Questão três", "trivia_materia": "Língua Portuguesa", "trivia_assunto": "Concordância"}]

		self.frappe.get_all = fake_get_all
		result = self.module.get_student_reflection_analytics()

		self.assertIn("Língua Portuguesa · Concordância", [row["objective"] for row in result["objectives"]])
		self.assertEqual(result["verdict_counts"]["Reflexão registrada"], 1)
		self.assertEqual(result["objectives"][0]["follow_up_signals"], 0)

	def test_absent_reflection_doctype_returns_empty_analytics(self):
		self.frappe.db = types.SimpleNamespace(exists=lambda doctype, name=None: False)
		self.frappe.get_all = lambda *args, **kwargs: self.fail("No query when the reflection DocType is absent")
		result = self.module.get_student_reflection_analytics()
		self.assertEqual(result["reflection_count"], 0)
		self.assertEqual(result["objectives"], [])
		self.assertEqual(result["window_days"], 90)

	def test_more_than_sample_limit_is_truncated_and_reported(self):
		calls = []
		rows = [
			{"question": "Q-1", "verdict": "Correta", "submitted_at": str(index)}
			for index in range(self.module.MAX_REFLECTIONS + 1)
		]

		def fake_get_all(doctype, **kwargs):
			calls.append((doctype, kwargs))
			if doctype == "Trivia Student Reflection":
				return rows
			return [{"name": "Q-1", "trivia_title": "Questão 1", "trivia_ai_learning_objective": "Reconhecer a regra."}]

		self.frappe.get_all = fake_get_all
		result = self.module.get_student_reflection_analytics()

		self.assertEqual(calls[0][1]["limit_page_length"], self.module.MAX_REFLECTIONS + 1)
		self.assertEqual(result["reflection_count"], self.module.MAX_REFLECTIONS)
		self.assertEqual(result["sample_size"], self.module.MAX_REFLECTIONS)
		self.assertTrue(result["limit_reached"])


if __name__ == "__main__":
	unittest.main()
