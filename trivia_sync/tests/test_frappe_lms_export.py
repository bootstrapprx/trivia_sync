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

	def setUp(self):
		self._prev_db = getattr(self.module.frappe, "db", None)
		self.module.frappe.db = types.SimpleNamespace(exists=lambda doctype, name=None: doctype == "DocType")

	def tearDown(self):
		if self._prev_db is not None:
			self.module.frappe.db = self._prev_db
		elif hasattr(self.module.frappe, "db"):
			delattr(self.module.frappe, "db")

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
		with patch.object(
			frappe,
			"get_all",
			side_effect=lambda *args, **kwargs: calls.append((args, kwargs)) or [self._row()],
			create=True,
		):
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
		with patch.object(frappe, "get_all", return_value=rows, create=True):
			self.assertEqual(self.module._export_ready_questions({}), [])

	def test_exports_lesson_body_and_duration_into_course_module(self):
		frappe = self.module.frappe
		settings = types.SimpleNamespace(only_published=1)
		course = types.SimpleNamespace(
			name="COURSE-1",
			title="Curso teste",
			category="TRIVIA",
			short_introduction="Resumo do curso",
			description="Descrição do curso",
			chapters=[types.SimpleNamespace(idx=1, chapter="CHAPTER-1")],
		)
		chapter = types.SimpleNamespace(
			title="Direito",
			lessons=[types.SimpleNamespace(idx=1, lesson="LESSON-1")],
		)
		lesson = types.SimpleNamespace(
			name="LESSON-1",
			title="Aula com conteúdo",
			quiz_id=None,
			youtube=None,
			body="<p>Conteúdo oficial.</p>",
			content=None,
			durationMinutes=42,
		)

		def get_all(doctype, **kwargs):
			if doctype == "LMS Course":
				return [types.SimpleNamespace(name="COURSE-1")]
			if doctype == "LMS Question":
				return []
			return []

		def get_doc(doctype, name):
			return {"LMS Course": course, "Course Chapter": chapter, "Course Lesson": lesson}[doctype]

		with patch.object(frappe, "get_single", return_value=settings, create=True), \
			patch.object(frappe, "get_all", side_effect=get_all, create=True), \
			patch.object(frappe, "get_doc", side_effect=get_doc, create=True):
			payload = self.module.build_lms_payload(max_courses=10, max_questions=0, include_materials=False)

		module = payload["tracks"][0]["modules"][0]
		self.assertEqual(module["content"], "<p>Conteúdo oficial.</p>")
		self.assertEqual(module["durationMinutes"], 42)
		self.assertEqual(module["sourceId"], "LESSON-1")

	def test_exports_course_versions_by_stable_identity_and_excludes_themed_drafts(self):
		frappe = self.module.frappe
		courses = {
			f"CURSO-{level}": types.SimpleNamespace(
				name=f"CURSO-{level}", title="Direito Administrativo", description="", short_introduction="",
				chapters=[], category="360", published=int(level != "360"), trivia_course_theme="TEMA-1",
				trivia_course_theme_title="Direito Administrativo", trivia_course_depth=level,
				trivia_course_methodology="Nome editorial privado",
			)
			for level in ("mais", "180", "360")
		}
		with (
			patch.object(self.module, "settings", return_value=types.SimpleNamespace(only_published=0)),
			patch.object(self.module, "_export_ready_questions", return_value=[]),
			patch.object(frappe, "db", types.SimpleNamespace(has_column=lambda *_: True)),
			patch.object(frappe, "get_all", side_effect=lambda dt, **kw:
				["CURSO-360"] if kw.get("pluck") == "name" else list(courses.values()), create=True),
			patch.object(frappe, "get_doc", side_effect=lambda doctype, name: courses[name], create=True),
		):
			payload = self.module.build_lms_payload(include_materials=False)
		tracks = payload["tracks"]
		self.assertEqual(payload["hiddenCourseSourceIds"], ["CURSO-360"])
		self.assertEqual([(t["sourceId"], t["courseThemeId"], t["courseDepth"]) for t in tracks],
			[("CURSO-mais", "TEMA-1", "mais"), ("CURSO-180", "TEMA-1", "180")])
		self.assertEqual({track["layer"] for track in tracks}, {"trivia"})
		self.assertTrue(all("metodologia" not in str(track).lower() and "privado" not in str(track) for track in tracks))

	def test_raises_when_export_listing_is_unavailable(self):
		frappe = self.module.frappe
		if hasattr(frappe, "get_all"):
			delattr(frappe, "get_all")
		with self.assertRaises(AttributeError):
			self.module._export_ready_questions({})


if __name__ == "__main__":
	unittest.main()
