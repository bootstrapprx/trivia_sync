import json
import sqlite3
import sys
import unittest
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import Mock, patch


class Document(dict):
	__getattr__ = dict.get

	def get_doc_before_save(self):
		return self.get("previous")


class TestAssessmentScope(unittest.TestCase):
	def test_direct_read_of_scoped_question_requires_origin_course_write_access(self):
		db = SimpleNamespace(get_value=Mock(return_value="ORIGIN"))
		permission = Mock(side_effect=lambda dt, ptype, doc, user: user == "author@example.com")
		frappe = SimpleNamespace(db=db, has_permission=permission, session=SimpleNamespace(user="other@example.com"))
		with patch.object(self.scope, "frappe", frappe):
			self.assertTrue(self.scope.scoped_question_has_permission({}))
			item = {"trivia_assessment_quiz": "QZ1"}
			self.assertFalse(self.scope.scoped_question_has_permission(item))
			self.assertTrue(self.scope.scoped_question_has_permission(item, user="author@example.com"))
			permission.assert_called_with("LMS Course", ptype="write", doc="ORIGIN", user="author@example.com")
			self.assertFalse(self.scope.scoped_question_has_permission(item, ptype="share", user="author@example.com"))
			db.get_value.return_value = None
			self.assertFalse(self.scope.scoped_question_has_permission(item, user="author@example.com"))

	def setUp(self):
		self.scope_values = {
			"LMS Question": {"private": "owner-quiz"},
			"LMS Quiz": {"owner-quiz": "owner-course"},
		}
		from trivia_sync.integrations import assessment_scope

		self.scope = assessment_scope
		self.frappe = SimpleNamespace(
			get_all=self._get_all,
			get_meta=lambda doctype: SimpleNamespace(has_field=lambda field: True),
			db=SimpleNamespace(get_value=self._get_value),
			throw=lambda message, exc=ValueError: self._raise(exc, message),
			PermissionError=PermissionError,
		)
		self.enterContext(patch.object(self.scope, "frappe", self.frappe))

	@staticmethod
	def _raise(exc, message):
		raise exc(message)

	def _get_value(self, doctype, name, field):
		return self.scope_values.get(doctype, {}).get(name)

	def _get_all(self, doctype, filters, **kwargs):
		if kwargs.get("pluck"):
			return []
		return [
			Document(name=name, **{kwargs["fields"][1]: value})
			for name, value in self.scope_values.get(doctype, {}).items()
			if name in filters["name"][1]
		]

	def test_only_trusted_inserts_can_set_assessment_scope(self):
		question = Document(trivia_assessment_quiz="owner-quiz", trivia_source_type="Athena", flags={})
		with self.assertRaises(PermissionError):
			self.scope.validate_question_scope(question)
		question.flags["trivia_create_assessment_scope"] = True
		self.scope.validate_question_scope(question)
		question["previous"] = Document(question)
		question["trivia_assessment_quiz"] = "other-quiz"
		with self.assertRaises(PermissionError):
			self.scope.validate_question_scope(question)
		question["trivia_assessment_quiz"] = "owner-quiz"
		question["is_correct_1"] = 1
		with self.assertRaises(PermissionError):
			self.scope.validate_question_scope(question)

	def test_question_can_only_be_saved_in_its_quiz(self):
		row = Document(question="private", parent="other-quiz", parenttype="LMS Quiz")
		with self.assertRaises(ValueError):
			self.scope.validate_quiz_question_row(row)
		with self.assertRaises(ValueError):
			self.scope.validate_quiz_scope(Document(name="other-quiz", flags={}, questions=[row]))
		row["parent"] = "owner-quiz"
		with self.assertRaises(PermissionError):
			self.scope.validate_quiz_question_row(row)
		with self.assertRaises(PermissionError):
			self.scope.validate_quiz_question_delete(row)

	def test_first_scoped_quiz_fill_is_trusted_and_final(self):
		row = Document(name="row", question="private", marks=1, idx=1)
		previous = Document(trivia_assessment_course="owner-course", show_answers=0)
		quiz = Document(previous, name="owner-quiz", questions=[row], flags={}, previous=previous)
		with self.assertRaises(PermissionError):
			self.scope.validate_quiz_scope(quiz)
		quiz.flags["trivia_fill_assessment_questions"] = True
		self.scope.validate_quiz_scope(quiz)
		previous["questions"] = [Document(row)]
		quiz["title"] = "Renamed title"
		self.scope.validate_quiz_scope(quiz)
		quiz["show_answers"] = 1
		with self.assertRaises(PermissionError):
			self.scope.validate_quiz_scope(quiz)
		quiz["show_answers"] = 0
		row["marks"] = 2
		with self.assertRaises(PermissionError):
			self.scope.validate_quiz_scope(quiz)

	def test_cross_course_outline_move_rejects_a_scoped_quiz(self):
		row = Document(
			doctype="Lesson Reference", parenttype="Course Chapter", parent="chapter", lesson="lesson"
		)
		with (
			patch.object(self.frappe.db, "get_value", return_value="other-course"),
			patch.object(
				self.frappe,
				"get_all",
				side_effect=[
					[Document(name="lesson", quiz_id="owner-quiz")],
					[],
					[Document(name="owner-quiz", trivia_assessment_course="owner-course")],
				],
			),
			self.assertRaises(ValueError),
		):
			self.scope.validate_outline_scope(row)

	def test_scoped_quiz_can_only_be_placed_in_owner_course(self):
		lesson = Document(quiz_id="owner-quiz", course="owner-course")
		self.scope.validate_lesson_scope(lesson)
		for placement in (
			Document(quiz_id="owner-quiz", course="other-course"),
			Document(
				course="other-course",
				assessments=[Document(assessment_type="LMS Quiz", assessment_name="owner-quiz")],
			),
		):
			with self.assertRaises(ValueError):
				self.scope.validate_lesson_scope(placement)
		with self.assertRaises(ValueError):
			self.scope.validate_batch_scope(
				Document(assessment=[Document(assessment_type="LMS Quiz", assessment_name="owner-quiz")])
			)
		with self.assertRaises(ValueError):
			self.scope.validate_batch_scope(
				Document(timetable=[Document(reference_doctype="LMS Quiz", reference_docname="owner-quiz")])
			)

	def test_native_bank_filters_before_the_limit_and_keeps_zero_marks(self):
		native = SimpleNamespace(
			has_moderator_role=lambda: True,
			QUESTION_BANK_TYPES=("Choices", "User Input", "Open Ended"),
			_name_list=json.loads,
			cint=int,
		)
		with (
			patch.dict(sys.modules, {"lms.lms.doctype.lms_quiz": SimpleNamespace(lms_quiz=native)}),
			patch.object(
				self.frappe,
				"get_all",
				side_effect=[
					[Document(name="shared", marks=0), Document(name="legacy", marks=None)],
					["shared"],
				],
			) as get_all,
		):
			rows = self.scope.get_question_bank("quiz", "prompt", "Choices", '["staged"]', '["Choices"]')
		kwargs = get_all.call_args_list[0].kwargs
		self.assertEqual(
			kwargs["filters"],
			{
				"trivia_assessment_quiz": ["is", "not set"],
				"type": "Choices",
				"name": ["not in", ["staged"]],
			},
		)
		self.assertEqual(kwargs["limit_page_length"], 100)
		self.assertEqual(kwargs["or_filters"]["name"], ["like", "%prompt%"])
		self.assertEqual([(row.default_marks, row.already_in_quiz) for row in rows], [(0, True), (1, False)])

	def test_live_answer_check_is_disabled_only_for_scoped_quizzes(self):
		native = SimpleNamespace(check_answer=Mock(return_value=[1]))
		with patch.dict(sys.modules, {"lms.lms.doctype.lms_quiz": SimpleNamespace(lms_quiz=native)}):
			with self.assertRaises(PermissionError):
				self.scope.check_answer("owner-quiz", "private", "Choices", "[]")
			native.check_answer.assert_not_called()
			self.assertEqual(self.scope.check_answer("shared", "item", "Choices", "[]"), [1])
			native.check_answer.assert_called_once_with("shared", "item", "Choices", "[]")

	def test_generic_question_lists_keep_null_and_empty_legacy_scopes(self):
		from pypika import Table

		with patch.object(self.frappe, "qb", SimpleNamespace(DocType=Table), create=True):
			condition = self.scope.shared_question_query_condition().get_sql()
		with closing(sqlite3.connect(":memory:")) as db:
			rows = db.execute(
				"WITH questions(trivia_assessment_quiz) AS (VALUES (NULL), (''), ('owner-quiz')) "
				f"SELECT trivia_assessment_quiz FROM questions WHERE {condition}"
			).fetchall()
		self.assertEqual(rows, [(None,), ("",)])
