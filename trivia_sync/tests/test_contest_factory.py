import json
import sys
import types
import unittest
from unittest.mock import patch

from trivia_sync.tests.test_contest_intelligence import _make_fake_frappe


class TestContestFactory(unittest.TestCase):
	def setUp(self):
		sys.modules.setdefault("frappe", _make_fake_frappe())
		from trivia_sync.integrations import contest_factory as cf
		from trivia_sync.integrations import contest_intelligence as ci

		self.cf = cf
		self.ci = ci
		self.fake = _make_fake_frappe()
		self.fake.store["Trivia Course Theme"] = {}
		self.fake.store["LMS Quiz"] = {}
		self.fake.store["LMS Course"] = {}
		self.fake.store["Trivia Sync Run"] = {}

		# Support append() on FakeDoc for LMS Quiz questions and LMS Question syllabus topics
		orig_init = self.fake.FakeDoc.__init__

		def _init_with_children(doc_self, doctype, data=None):
			orig_init(doc_self, doctype, data)
			doc_self.questions = getattr(doc_self, "questions", [])
			doc_self.trivia_syllabus_topics = getattr(doc_self, "trivia_syllabus_topics", [])

		def _append(doc_self, table_field, row_dict):
			lst = getattr(doc_self, table_field, None)
			if lst is None:
				lst = []
				setattr(doc_self, table_field, lst)
			lst.append(types.SimpleNamespace(**row_dict))

		self.fake.FakeDoc.__init__ = _init_with_children
		self.fake.FakeDoc.append = _append

		self._p1 = patch.object(self.ci, "frappe", self.fake)
		self._p2 = patch.object(self.cf, "frappe", self.fake)
		self._p1.start()
		self._p2.start()

		contest = self.fake.FakeDoc(
			"Trivia Contest",
			{"name": "CONC-FAC", "titulo": "Concurso Receita 2026", "orgao": "RFB", "banca": "FGV", "ano": 2026},
		).insert()
		self.position = self.fake.FakeDoc(
			"Trivia Contest Position",
			{"name": "POS-FAC", "concurso": contest.name, "titulo": "Auditor-Fiscal", "cargo": "CARGO-RFB"},
		).insert()

	def tearDown(self):
		self._p2.stop()
		self._p1.stop()

	def _apply_sample_matrix(self, extra_admin_topics=0, exam_format="Multiple Choice 5 (A-E)"):
		admin_topics = "; ".join(f"Tópico Administrativo {i}" for i in range(1, 4 + extra_admin_topics))
		notice = (
			"CONHECIMENTOS BÁSICOS\n"
			"Português: 1 Interpretação textual; 2 Argumentação.\n"
			"CONHECIMENTOS ESPECÍFICOS\n"
			f"Direito Tributário: {admin_topics}.\n"
		)
		draft = self.ci.plan_published_notice(self.position.name, notice_text=notice, use_ai=False)
		if exam_format != draft["data"]["exam_profile"]["exam_format"]:
			prof = dict(draft["data"]["exam_profile"], exam_format=exam_format)
			if exam_format == "True/False (Certo/Errado)":
				prof["enable_negative_marking"] = True
				prof["marks_to_cut"] = 1.0
			draft = self.ci.update_matrix_draft(draft["draft"], draft["revision"], exam_profile=prof)
		return self.ci.apply_contest_matrix(draft["draft"], draft["revision"])

	def test_course_tracks_partition_large_disciplines_within_12_lesson_limit_and_launch(self):
		# 3 + 12 = 15 topics in Direito Tributário -> must split into Parte 1 (12 lessons) and Parte 2 (3 lessons)
		self._apply_sample_matrix(extra_admin_topics=12)
		res = self.cf.plan_contest_course_tracks(self.position.name, default_level="180")
		tracks = res["course_tracks"]
		self.assertEqual(len(tracks), 3)  # Português (2), Tributário Parte 1 (12), Tributário Parte 2 (3)
		for trk in tracks:
			bp = trk["blueprint"]
			self.assertLessEqual(len(bp["chapters"]), 4)
			total_lessons = sum(len(ch["lessons"]) for ch in bp["chapters"])
			self.assertLessEqual(total_lessons, 12)
			for ch in bp["chapters"]:
				self.assertLessEqual(len(ch["lessons"]), 6)

		fake_cb = types.SimpleNamespace(
			start_course_generation=lambda **kw: {"run": "RUN-TRK-1", "status": "Queued"},
		)
		with patch.dict(sys.modules, {"trivia_sync.integrations.course_builder": fake_cb}):
			launched = self.cf.launch_contest_course_module(self.position.name, tracks[1]["track_id"], level="360")
		self.assertEqual(launched["track"]["sync_run"], "RUN-TRK-1")
		self.assertEqual(launched["track"]["level"], "360")

	def test_authorial_question_batch_verifies_reviews_materializes_and_enforces_scope_guardrails(self):
		self._apply_sample_matrix(exam_format="True/False (Certo/Errado)")

		class FakeQuestionAdapter:
			def _chat_json(self, messages, schema_name, schema, max_tokens):
				if schema_name == "athena_contest_question_batch":
					return {
						"items": [
							{
								"topic_id": "T1",
								"stem": "Em cenário hipotético de repartição fiscal, a coesão referencial mantém a retomada inequívoca do termo antecedente.",
								"options": ["Certo", "Errado"],
								"key": 0,
								"explanations": [
									"Correto: a coesão referencial opera pela retomada anafórica sem ambiguidade.",
									"Incorreto: não há quebra de referência no período descrito.",
								],
								"solution": "Análise completa da retomada referencial no período.",
							},
							{
								"topic_id": "T2",
								"stem": "Item com gabarito: A vazado no próprio enunciado.",
								"options": ["Certo", "Errado"],
								"key": 0,
								"explanations": ["Justificativa 1", "Justificativa 2"],
								"solution": "Solução.",
							},
						],
						"limitations": [],
					}
				# Independent solver verification for item 1
				return {"valid": True, "keys": [0], "reason": "Proposição unívoca e sustentada."}

		self.fake.get_single = lambda dt: types.SimpleNamespace(ai_enabled=1)
		fake_enricher = types.SimpleNamespace(get_ai_adapter=lambda s: FakeQuestionAdapter())
		with patch.dict(sys.modules, {"trivia_sync.integrations.ai_enricher": fake_enricher}):
			batch = self.cf.generate_contest_question_batch(
				self.position.name,
				topic_requests=[{"topic_id": "T1", "quantity": 1}, {"topic_id": "T2", "quantity": 1}],
				depth="180",
			)

		items = batch["data"]["items"]
		self.assertEqual(items[0]["verification"], "passed")
		self.assertEqual(items[1]["verification"], "blocked")  # Answer leak caught deterministically!

		# Cannot approve a blocked item
		with self.assertRaises(ValueError):
			self.cf.review_contest_question_batch(
				batch["draft"],
				batch["revision"],
				decisions=[
					{"id": "Q1", "decision": "Approved", "reason": ""},
					{"id": "Q2", "decision": "Approved", "reason": ""},
				],
				source_reviewed=True,
			)

		reviewed = self.cf.review_contest_question_batch(
			batch["draft"],
			batch["revision"],
			decisions=[
				{"id": "Q1", "decision": "Approved", "reason": "Adequado ao escopo."},
				{"id": "Q2", "decision": "Rejected", "reason": "Vazamento no enunciado."},
			],
			source_reviewed=True,
		)
		mat = self.cf.materialize_contest_question_batch(reviewed["draft"], reviewed["revision"])
		self.assertEqual(mat["status"], "Materialized")
		self.assertEqual(len(mat["data"]["materialized_questions"]), 1)

		q_name = mat["data"]["materialized_questions"][0]
		q_doc = self.fake.store["LMS Question"][q_name]
		self.assertEqual(q_doc.trivia_source_type, "Athena Contest")
		self.assertEqual(q_doc.trivia_banca, "")
		self.assertEqual(q_doc.trivia_ano, 0)
		self.assertEqual(q_doc.trivia_concurso_cargo, self.position.name)
		self.assertIn("Questão Inédita · Autoria Athena", q_doc.question)

		# Verify assessment_scope protects Athena Contest items against untrusted creation, fake banca, and mutation
		from trivia_sync.integrations import assessment_scope

		with patch.object(assessment_scope, "frappe", self.fake):
			untrusted = types.SimpleNamespace(
				get=lambda k, d=None: {"trivia_source_type": "Athena Contest", "trivia_concurso_cargo": self.position.name}.get(k, d),
				get_doc_before_save=lambda: None,
				flags={},
			)
			with self.assertRaises(PermissionError):
				assessment_scope.validate_question_scope(untrusted)

			fake_banca_doc = types.SimpleNamespace(
				get=lambda k, d=None: {
					"trivia_source_type": "Athena Contest",
					"trivia_concurso_cargo": self.position.name,
					"trivia_banca": "FGV",
				}.get(k, d),
				get_doc_before_save=lambda: None,
				flags={"trivia_create_contest_question": True},
			)
			with self.assertRaises(ValueError):
				assessment_scope.validate_question_scope(fake_banca_doc)

			prev_state = {"trivia_source_type": "Athena Contest", "question": "Original", "trivia_concurso_cargo": self.position.name}
			mutated_doc = types.SimpleNamespace(
				get=lambda k, d=None: {**prev_state, "question": "Adulterada"}.get(k, d),
				get_doc_before_save=lambda: prev_state,
				flags={},
			)
			with self.assertRaises(PermissionError):
				assessment_scope.validate_question_scope(mutated_doc)

	def test_hybrid_simulado_detects_gaps_fills_with_authorial_and_builds_weighted_quiz(self):
		self._apply_sample_matrix(exam_format="True/False (Certo/Errado)")

		# Add 1 official Ready question for Português (Block 1, weight 1), leaving Direito Tributário (Block 2, weight 2) in deficit
		self.fake.FakeDoc(
			"LMS Question",
			{
				"name": "Q-OFF-PT-1",
				"question": "<p>Questão oficial de Português.</p>",
				"type": "Choices",
				"marks": 1,
				"trivia_source_type": "QAPI",
				"trivia_source_license": "Public",
				"trivia_status": "Ready",
				"trivia_deprecated": 0,
				"trivia_answer_key_pending": 0,
				"trivia_materia": "Português",
				"trivia_assunto": "Interpretação textual",
				"option_1": "Certo",
				"option_2": "Errado",
			},
		).insert()

		preview = self.cf.preview_contest_simulado(
			self.position.name,
			title="Simulado 01 · Auditor",
			mode="hybrid",
			strict_format=True,
			scale_total=2,  # 1 Português + 1 Direito Tributário
		)
		self.assertEqual(preview["status"], "Blocked")
		self.assertEqual(preview["data"]["total_selected"], 1)
		self.assertEqual(preview["data"]["total_missing"], 1)

		# Attempting to build while missing > 0 must refuse without creating any partial LMS Quiz
		with self.assertRaises(ValueError):
			self.cf.build_contest_simulado(preview["draft"], preview["revision"])
		self.assertEqual(len(self.fake.store["LMS Quiz"]), 0)

		# Generate gap batch for the missing Direito Tributário item, review & materialize it!
		class GapAdapter:
			def _chat_json(self, messages, schema_name, schema, max_tokens):
				if schema_name == "athena_contest_question_batch":
					return {
						"items": [
							{
								"topic_id": "T3",
								"stem": "A obrigação tributária principal surge com a ocorrência do fato gerador.",
								"options": ["Certo", "Errado"],
								"key": 0,
								"explanations": ["Correto pelo CTN.", "Incorreto."],
								"solution": "Art. 113, § 1º, do CTN.",
							}
						],
						"limitations": [],
					}
				return {"valid": True, "keys": [0], "reason": "Unívoca."}

		self.fake.get_single = lambda dt: types.SimpleNamespace(ai_enabled=1)
		fake_enricher = types.SimpleNamespace(get_ai_adapter=lambda s: GapAdapter())
		with patch.dict(sys.modules, {"trivia_sync.integrations.ai_enricher": fake_enricher}):
			gap_batch = self.cf.create_gap_batch_for_simulado(preview["draft"], depth="180")

		rev = self.cf.review_contest_question_batch(
			gap_batch["draft"],
			gap_batch["revision"],
			decisions=[{"id": "Q1", "decision": "Approved", "reason": "OK"}],
			source_reviewed=True,
		)
		self.cf.materialize_contest_question_batch(rev["draft"], rev["revision"])

		# Reload latest revision of simulado draft and build!
		_, _, _ = self.ci.open_contest_draft(preview["draft"])
		latest_rev = self.fake.store["Trivia Contest Draft"][preview["draft"]].revision
		built = self.cf.build_contest_simulado(preview["draft"], latest_rev)
		self.assertEqual(built["status"], "Materialized")
		self.assertTrue(built["quiz"])

		quiz = self.fake.store["LMS Quiz"][built["quiz"]]
		self.assertEqual(len(quiz.questions), 2)
		# Block 1 (weight 1) = 1 mark + Block 2 (weight 2) = 2 marks -> total_marks = 3!
		self.assertEqual(quiz.total_marks, 3)
		self.assertEqual(quiz.enable_negative_marking, 1)
		self.assertEqual(quiz.marks_to_cut, 1.0)


if __name__ == "__main__":
	unittest.main()
