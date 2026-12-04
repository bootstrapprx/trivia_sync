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

	def test_publish_without_eligible_quiz_requires_revised_verification(self):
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

		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(get_value=Mock(return_value=None), exists=Mock(return_value=False)),
			get_all=Mock(return_value=[]),
			throw=_throw,
		)
		with patch.object(identity, "frappe", fake_frappe):
			with self.assertRaises(ValueError) as ctx:
				identity.validate_course_identity(FakeDoc(doc_data))
			self.assertIn("verificação revisada com critério de sucesso", str(ctx.exception))

			doc_data["trivia_revised_verification"] = "Critério: resolver 2 casos com justificativa"
			identity.validate_course_identity(FakeDoc(doc_data))
