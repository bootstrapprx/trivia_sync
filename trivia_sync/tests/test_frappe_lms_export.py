import importlib
import sys
import types
import unittest
from unittest.mock import patch


class TestFrappeLmsQuestionExport(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		frappe = sys.modules.setdefault("frappe", types.SimpleNamespace())
		if not hasattr(frappe, "db"):
			frappe.db = types.SimpleNamespace(exists=lambda doctype, name=None: doctype == "DocType")
		if "requests" not in sys.modules:
			sys.modules["requests"] = types.SimpleNamespace(post=None)
		cls.module = importlib.import_module("trivia_sync.integrations.frappe_lms")

	def _row(self, **overrides):
		row = {
			"name": "QUESTION-1",
			"question": "<p>Selecione todas corretas.</p>",
			"trivia_status": "Ready",
			"trivia_deprecated": 0,
			"trivia_answer_key_pending": 0,
			"trivia_source_license": "CC BY 4.0",
			"option_1": "A",
			"is_correct_1": 1,
			"explanation_1": "Correta A",
			"option_2": "B",
			"is_correct_2": 0,
			"option_3": "C",
			"is_correct_3": 1,
			"explanation_3": "Correta C",
			"option_4": "D",
			"is_correct_4": 0,
			"option_5": "E",
			"is_correct_5": 0,
			"option_6": "F",
			"is_correct_6": 0,
			"option_7": "G",
			"is_correct_7": 0,
			"option_8": "H",
			"is_correct_8": 0,
			"option_9": "I",
			"is_correct_9": 0,
			"option_10": "J",
			"is_correct_10": 0,
		}
		row.update(overrides)
		return row

	def test_exports_all_ten_options_and_all_correct_indices_with_legacy_answer_index(self):
		frappe = self.module.frappe
		calls = []
		with patch.object(frappe, "get_list", side_effect=lambda *args, **kwargs: calls.append((args, kwargs)) or [self._row()], create=True):
			result = self.module._export_ready_questions({})

		self.assertEqual(len(result), 1)
		question = result[0]
		self.assertEqual(question["options"], list("ABCDEFGHIJ"))
		self.assertEqual(question["answerIndex"], 0)
		self.assertEqual(question["correctAnswerIndices"], [0, 2])
		self.assertEqual(question["explanation"], "Correta A")
		self.assertEqual(calls[0][0][0], "LMS Question")
		self.assertEqual(calls[0][1]["filters"]["trivia_status"], "Ready")
		self.assertIn("option_10", calls[0][1]["fields"])

	def test_excludes_missing_license_deprecated_pending_or_not_ready_rows(self):
		frappe = self.module.frappe
		rows = [
			self._row(name="NO-LICENSE", trivia_source_license=""),
			self._row(name="DEPRECATED", trivia_deprecated=1),
			self._row(name="PENDING", trivia_answer_key_pending=1),
			self._row(name="DRAFT", trivia_status="Draft"),
		]
		with patch.object(frappe, "get_list", return_value=rows, create=True):
			self.assertEqual(self.module._export_ready_questions({}), [])

	def test_returns_nothing_when_permission_aware_listing_is_unavailable(self):
		frappe = self.module.frappe
		if hasattr(frappe, "get_list"):
			delattr(frappe, "get_list")
		self.assertEqual(self.module._export_ready_questions({}), [])


if __name__ == "__main__":
	unittest.main()
