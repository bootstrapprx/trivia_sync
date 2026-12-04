import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

sys.modules.setdefault("frappe", SimpleNamespace(whitelist=lambda: lambda fn: fn))

from trivia_sync.integrations import course_identity as identity


class CourseIdentityTests(unittest.TestCase):
	def test_new_course_inherits_the_default_template(self):
		settings = SimpleNamespace(
			db=SimpleNamespace(exists=Mock(return_value=True), get_value=Mock(return_value="Modelo 360")),
			get_doc=Mock(return_value=SimpleNamespace(active=1, activity_type="Lesson", course_depth="360", instructions="Compare.")),
		)
		from unittest.mock import patch

		with patch.object(identity, "frappe", settings):
			result = identity.resolve_course_identity("360", None, "Direito")
		self.assertEqual(result, {"theme": "Direito", "methodology": "Modelo 360", "level": "360",
			"methodology_text": "Compare."})

	def test_course_slot_is_stable_for_theme_and_depth(self):
		self.assertEqual(identity.course_slot("TEMA-A", "180"), identity.course_slot("TEMA-A", "180"))
		self.assertNotEqual(identity.course_slot("TEMA-A", "180"), identity.course_slot("TEMA-A", "360"))
		self.assertIsNone(identity.course_slot(None, "180"))

	def test_seeding_is_idempotent_and_preserves_edited_templates(self):
		from unittest.mock import patch

		from trivia_sync.patches.v0_6 import seed_course_methodologies as seed

		rows = {"Athena · mais": {"title": "Athena · mais", "instructions": "Editado"}}
		def create(data):
			return SimpleNamespace(insert=lambda **kw: rows.update({data["title"]: data}))

		with patch.object(seed, "frappe", SimpleNamespace(
			db=SimpleNamespace(exists=lambda dt, name: isinstance(name, str) and name in rows),
			get_doc=create,
		)):
			seed.execute()
			seed.execute()
		self.assertEqual(len(rows), 3)
		self.assertEqual(rows["Athena · mais"]["instructions"], "Editado")

	def test_historical_suggestion_requires_an_exact_course_reference(self):
		from unittest.mock import patch

		course = SimpleNamespace(name="controle", get=lambda field: None, check_permission=Mock())
		runs = [
			SimpleNamespace(name="RUN-A", current_operation="Curso pronto: controle",
				parameters_json='{"level":"180","methodology":"Método 180","seed_question":"Q-1"}'),
			SimpleNamespace(name="RUN-B", current_operation="Curso pronto: controle-avancado",
				parameters_json='{"level":"360","seed_question":"Q-1"}'),
		]
		frappe = SimpleNamespace(only_for=Mock(), get_doc=Mock(return_value=course),
			get_all=Mock(side_effect=[runs, ["TEMA-1"]]))
		with patch.object(identity, "frappe", frappe):
			preview = identity.suggest_legacy_identity("controle")
		self.assertEqual(preview, {"theme": "TEMA-1", "level": "180", "methodology": "Método 180", "runs": ["RUN-A"]})
		course.check_permission.assert_called_once_with("write")

	def test_publication_needs_a_scored_eligible_question_or_revised_verification(self):
		from unittest.mock import patch

		def _throw(msg):
			raise ValueError(msg)

		doc_data = {
			"name": "CURSO-1",
			"published": 1,
			"trivia_course_theme": "TEMA-1",
			"trivia_course_depth": "180",
			"trivia_course_methodology": "",
			"trivia_revised_verification": "",
		}

		class FakeDoc:
			def __init__(self, data):
				self._data = data
				self.name = data["name"]

			def get(self, key, default=None):
				return self._data.get(key, default)

			has_value_changed = Mock(return_value=True)

		question = SimpleNamespace(
			type="Choices", trivia_status="Ready", trivia_deprecated=0, option_1="A", option_2="B", is_correct_1=1,
		)
		row = SimpleNamespace(question="Q1", marks=0)
		documents = {"QUIZ": SimpleNamespace(questions=[row]), "Q1": question}
		lesson = SimpleNamespace(name="AULA", quiz_id="QUIZ")

		def get_all(doctype, **kwargs):
			if doctype == "Course Lesson":
				return [lesson]
			if doctype == "LMS Lesson Assessment":
				self.assertEqual(kwargs["filters"]["instructor_only"], 0)
				return ["QUIZ"]
			return []

		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(get_value=Mock(return_value=None), exists=lambda dt, name: name in documents),
			get_all=get_all,
			get_doc=lambda dt, name: documents[name],
			throw=_throw,
		)
		with patch.object(identity, "frappe", fake_frappe):
			with self.assertRaisesRegex(ValueError, "verificação revisada"):
				identity.validate_course_identity(FakeDoc(doc_data))  # Histórico sem pontuação.
			row.marks = 1
			question.trivia_answer_key_pending = 1
			with self.assertRaisesRegex(ValueError, "verificação revisada"):
				identity.validate_course_identity(FakeDoc(doc_data))
			question.trivia_answer_key_pending = 0
			identity.validate_course_identity(FakeDoc(doc_data))
			question.trivia_assessment_quiz = "QUIZ"
			documents["QUIZ"].trivia_assessment_course = "OUTRO-CURSO"
			with self.assertRaisesRegex(ValueError, "verificação revisada"):
				identity.validate_course_identity(FakeDoc(doc_data))
			documents["QUIZ"].trivia_assessment_course = "CURSO-1"
			identity.validate_course_identity(FakeDoc(doc_data))
			question.trivia_assessment_quiz = "OUTRO-QUIZ"
			with self.assertRaisesRegex(ValueError, "verificação revisada"):
				identity.validate_course_identity(FakeDoc(doc_data))
			question.trivia_assessment_quiz = None
			documents["QUIZ"].questions.append(SimpleNamespace(question="REMOVIDA", marks=1))
			with self.assertRaisesRegex(ValueError, "verificação revisada"):
				identity.validate_course_identity(FakeDoc(doc_data))
			documents["QUIZ"].questions.pop()
			lesson.quiz_id = None
			documents["LMS Lesson Assessment"] = None
			identity.validate_course_identity(FakeDoc(doc_data))

			row.marks = 0
			legacy = FakeDoc(doc_data)
			legacy.has_value_changed = Mock(return_value=False)
			identity.validate_course_identity(legacy)
			doc_data["trivia_revised_verification"] = "Critério: resolver 2 casos com justificativa"
			identity.validate_course_identity(FakeDoc(doc_data))

	def test_lesson_methodology_seeding_is_idempotent_and_non_default(self):
		from unittest.mock import patch

		from trivia_sync.patches.v0_6 import seed_lesson_methodologies as seed

		rows = {"Athena · mais · Contraste concreto": {"title": "Athena · mais · Contraste concreto", "instructions": "Editado"}}

		def create(data):
			return SimpleNamespace(insert=lambda **kw: rows.update({data["title"]: data}))

		with patch.object(seed, "frappe", SimpleNamespace(
			db=SimpleNamespace(exists=lambda dt, name: isinstance(name, str) and name in rows),
			get_doc=create,
		)):
			seed.execute()
			seed.execute()
		self.assertEqual(len(rows), len(seed.LESSON_TEMPLATES))
		self.assertEqual(rows["Athena · mais · Contraste concreto"]["instructions"], "Editado")
		inserted = [v for k, v in rows.items() if k != "Athena · mais · Contraste concreto"]
		self.assertTrue(all(r["activity_type"] == "Lesson" and r["is_default"] == 0 for r in inserted))
		self.assertEqual({r["course_depth"] for r in inserted}, {"mais", "180", "360"})
