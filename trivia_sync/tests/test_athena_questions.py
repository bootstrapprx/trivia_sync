import unittest

from trivia_sync.integrations.athena_questions import (
	assertion_ids,
	decision_error,
	draft_error,
	question_reference_date,
)


class TestAthenaQuestionEvidence(unittest.TestCase):
	def setUp(self):
		self.payload = {
			"enunciado": "<p>I. Regra A.</p><p>II. Regra B.</p><p>III. Regra C.</p>Está correto APENAS em",
			"options": {"A": "I e II.", "B": "II e III.", "C": "III, apenas."},
		}
		self.decision = {
			"assertions": [
				{"item": "I", "verdict": "true", "source_ids": ["S1"]},
				{"item": "II", "verdict": "true", "source_ids": ["S2"]},
				{"item": "III", "verdict": "false", "source_ids": ["S3"]},
			],
			"correct_options": ["A"],
		}

	def test_assertions_in_html_must_each_be_assessed_and_cited(self):
		self.assertEqual(assertion_ids(self.payload["enunciado"]), ["I", "II", "III"])
		self.assertIsNone(decision_error(self.payload, self.decision, {"S1", "S2", "S3"}))
		self.decision["assertions"][2]["source_ids"] = ["S99"]
		self.assertIsNotNone(decision_error(self.payload, self.decision, {"S1", "S2", "S3"}))

	def test_gabarito_must_agree_with_the_verified_assertion_combination(self):
		self.decision["correct_options"] = ["B"]
		self.assertIsNotNone(decision_error(self.payload, self.decision, {"S1", "S2", "S3"}))

	def test_negative_command_before_assertions_uses_the_false_items(self):
		self.payload["enunciado"] = (
			"<p>Assinale a alternativa com apenas as assertivas incorretas.</p>"
			"<p>I. Regra A.</p><p>II. Regra B.</p><p>III. Regra C.</p>"
		)
		self.decision["correct_options"] = ["C"]
		self.assertIsNone(decision_error(self.payload, self.decision, {"S1", "S2", "S3"}))

	def test_option_feedback_cannot_mention_assertion_not_in_the_option(self):
		draft = {
			"option_explanations": {
				"A": "Os itens I e II refletem a regra do art. 71, III.",
				"B": "A assertiva III contraria a regra.",
				"C": "A afirmativa III troca o órgão.",
			},
		}
		self.assertIsNone(draft_error(self.payload, draft))
		draft["option_explanations"]["A"] = "A opção contém os itens I, II e III."
		self.assertIsNotNone(draft_error(self.payload, draft))

	def test_date_uses_exam_cutoff_and_does_not_interpret_a_law_date_as_exam_date(self):
		self.assertEqual(
			question_reference_date({"ano": 2015, "enunciado": "Lei de 16/07/2014"}), (None, 2015)
		)
		self.assertEqual(
			question_reference_date(
				{"ano": 2015, "enunciado": "Considere a legislação vigente em 01/08/2015."}
			),
			("2015-08-01", None),
		)
		self.assertEqual(question_reference_date({"ano": 2015}, "2015-07-08"), ("2015-07-08", None))


class TestAthenaQuestionReviewWorkflow(unittest.TestCase):
	def setUp(self):
		import importlib
		import sys
		from types import SimpleNamespace
		from unittest.mock import Mock, patch

		sys.modules.setdefault("frappe", SimpleNamespace())
		try:
			import requests
		except ImportError:
			sys.modules.setdefault("requests", SimpleNamespace(post=None, RequestException=Exception))
		self.ai = importlib.import_module("trivia_sync.integrations.ai_enricher")
		self.research = importlib.import_module("trivia_sync.integrations.athena_research")
		self.settings = SimpleNamespace(ai_enabled=1, ai_legal_research_enabled=1)
		self.cache_data = {}
		self.cache = SimpleNamespace(
			get_value=self.cache_data.get,
			set_value=lambda key, value, **kwargs: self.cache_data.__setitem__(key, value),
			delete_value=lambda key: self.cache_data.pop(key, None),
		)
		self.adapter = SimpleNamespace(model="test-model")
		self.doc = SimpleNamespace(
			name="Q-001",
			modified="2026-12-01",
			question="<p>De acordo com o art. 71 da Constituição Federal…</p>",
			option_1="Regra A",
			option_2="Regra B",
			is_correct_1=1,
			is_correct_2=0,
			explanation_1="Explicação existente",
			trivia_general_explanation="Comentário do professor",
			save=Mock(),
		)
		self.doc.set = lambda name, value: setattr(self.doc, name, value)
		self.owner = SimpleNamespace(user="editor@example.test")
		self.snapshot = {
			"id": "SNAP",
			"digest": "h1",
			"status": "ready",
			"reference_dates": ["2026-12-01"],
			"sources": [{"id": "F1", "reference_date": "2026-12-01", "text": "Competência do órgão."}],
		}
		methods = {
			"only_for": lambda *args: None,
			"get_single": lambda *args: self.settings,
			"get_doc": lambda *args, **kwargs: self.doc,
			"cache": lambda: self.cache,
			"session": self.owner,
			"utils": SimpleNamespace(now_datetime=lambda: "2026-12-03"),
			"db": SimpleNamespace(after_commit=SimpleNamespace(add=lambda callback: callback())),
		}
		for name, value in methods.items():
			mock = patch.object(self.ai.frappe, name, new=value, create=True)
			mock.start()
			self.addCleanup(mock.stop)
		mock = patch.object(self.ai, "get_ai_adapter", return_value=self.adapter)
		mock.start()
		self.addCleanup(mock.stop)
		mock = patch.object(self.research, "load_snapshot", return_value=self.snapshot)
		mock.start()
		self.addCleanup(mock.stop)
		mock = patch.object(
			self.research, "record_review_evidence", return_value={"id": "APPROVED"}, create=True
		)
		self.record_review_evidence = mock.start()
		self.addCleanup(mock.stop)

		def throw(message):
			raise ValueError(message)

		mock = patch.object(self.ai.frappe, "throw", new=throw, create=True)
		mock.start()
		self.addCleanup(mock.stop)

	def test_unavailable_sources_preserve_existing_key_and_explanations(self):
		from unittest.mock import patch

		with patch.object(
			self.research,
			"research",
			return_value={
				"status": "blocked",
				"sources": [],
				"gaps": ["A edição histórica precisa ser confirmada."],
			},
		):
			result = self.ai.enrich_question_full(self.doc.name)
		self.assertEqual(result["review_outcome"], "needs_evidence")
		self.assertFalse(result.get("proposal_id"))
		self.assertEqual(self.doc.is_correct_1, 1)
		self.assertEqual(self.doc.explanation_1, "Explicação existente")
		self.doc.save.assert_not_called()

	def _proposal(self):
		from unittest.mock import patch

		claims = [{"claim": "Competência do órgão", "source_id": "F1", "quote": "Competência do órgão."}]
		decision = {
			"alternatives": [
				{"item": "A", "verdict": "false", "source_ids": ["F1"]},
				{"item": "B", "verdict": "true", "source_ids": ["F1"]},
			],
			"correct_options": ["B"],
			"legal_claims": claims,
		}
		draft = {
			"review_outcome": "accepted",
			"recommended_correct_options": ["B"],
			"option_explanations": {"A": "Fundamentação indevida.", "B": "Competência do órgão."},
			"difficulty_stars": 2,
			"reason": "Exige aplicar a regra ao caso.",
			"legal_claims": claims,
		}

		def complete(adapter, messages, name, schema, max_tokens, snapshot, *, validator):
			is_decision = name == "athena_question_decision"
			reply = decision if is_decision else draft
			adapter.last_call_metadata = {"model": "judgment-model" if is_decision else "reply-model"}
			self.assertIsNone(validator(reply))
			return reply

		with (
			patch.object(self.research, "research", return_value=self.snapshot),
			patch.object(self.research, "grounded_json", side_effect=complete),
		):
			return self.ai.review_question_with_feedback(
				self.doc.name, "A competência está no art. 71 da CF."
			)

	def test_applies_only_the_stored_result_and_preserves_teacher_comment(self):
		proposal = self._proposal()
		self.doc.save.assert_not_called()
		self.assertEqual(proposal["decision_model"], "judgment-model")
		self.assertEqual(proposal["model"], "reply-model")
		result = self.ai.apply_question_ai_review(
			self.doc.name,
			correct_options=["A"],
			option_explanations={"A": "Argumento adulterado"},
			proposal_id=proposal["proposal_id"],
		)
		self.assertEqual(result["correct_options"], ["B"])
		self.assertEqual(self.doc.explanation_1, "Fundamentação indevida.")
		self.assertEqual(self.doc.trivia_general_explanation, "Comentário do professor")
		self.assertEqual(self.doc.trivia_athena_evidence, "APPROVED")
		self.assertEqual(self.record_review_evidence.call_args.kwargs["claims"], proposal["legal_claims"])
		self.assertEqual(self.doc.trivia_ai_model, "reply-model")
		self.doc.save.assert_called_once()

	def test_changed_question_rejects_stale_proposal(self):
		proposal = self._proposal()
		self.doc.explanation_1 = "Edição feita após a proposta"
		with self.assertRaisesRegex(ValueError, "mudou depois da pesquisa"):
			self.ai.apply_question_ai_review(self.doc.name, proposal_id=proposal["proposal_id"])
		self.doc.save.assert_not_called()

	def test_legal_review_requires_a_proposal_id(self):
		with self.assertRaisesRegex(ValueError, "proposta jurídica verificada"):
			self.ai.apply_question_ai_review(self.doc.name, ["B"], {"B": "Conteúdo do cliente"})
		self.doc.save.assert_not_called()

	def test_other_editor_cannot_apply_private_proposal(self):
		proposal = self._proposal()
		self.owner.user = "other@example.test"
		with self.assertRaisesRegex(ValueError, "pertence a outra revisão"):
			self.ai.apply_question_ai_review(self.doc.name, proposal_id=proposal["proposal_id"])
		self.doc.save.assert_not_called()

	def test_legal_debate_can_queue_provider_work_for_the_requesting_editor(self):
		from unittest.mock import patch

		with (
			patch.object(self.ai.frappe, "enqueue", create=True) as enqueue,
			patch.object(self.research, "research") as research,
		):
			queued = self.ai.review_question_with_feedback(
				self.doc.name, "Questão sobre o art. 71", run_async=True
			)
		self.assertEqual(queued["status"], "queued")
		self.assertEqual(enqueue.call_args.kwargs["question_name"], self.doc.name)
		research.assert_not_called()
		request_id = queued["review_request_id"]
		self.assertEqual(self.ai.get_question_analysis_status(self.doc.name, request_id)["status"], "queued")
		self.owner.user = "other@example.test"
		self.assertEqual(self.ai.get_question_analysis_status(self.doc.name, request_id)["status"], "expired")
		self.doc.save.assert_not_called()

	def test_disabling_pilot_after_enqueue_never_overwrites_legal_question(self):
		from unittest.mock import patch

		with patch.object(self.ai.frappe, "enqueue", create=True) as enqueue:
			self.ai.enqueue_question_full_analysis(self.doc.name)
			kwargs = enqueue.call_args.kwargs
		self.assertTrue(kwargs["grounded_required"])
		self.settings.ai_legal_research_enabled = 0
		with (
			patch.object(self.ai.frappe, "log_error", create=True),
			patch.object(self.ai.frappe, "get_traceback", return_value="traceback", create=True),
			self.assertRaisesRegex(self.ai.AIEnrichmentError, "pesquisa jurídica da Athena está desativada"),
		):
			self.ai.enrich_question_core_stage(
				kwargs["question_name"],
				kwargs["chain_knowledge"],
				kwargs["grounded_required"],
			)
		self.doc.save.assert_not_called()

	def test_disabling_pilot_rejects_a_cached_proposal_even_with_arbitrary_fields(self):
		proposal = self._proposal()
		self.settings.ai_legal_research_enabled = 0
		with self.assertRaisesRegex(ValueError, "pesquisa jurídica está desativada"):
			self.ai.apply_question_ai_review(
				self.doc.name,
				correct_options=["A"],
				option_explanations={"A": "Resposta"},
				proposal_id=proposal["proposal_id"],
			)
		self.doc.save.assert_not_called()

	def test_legal_debate_publishes_job_result_only_after_commit(self):
		from unittest.mock import patch

		request_id = "f" * 32
		callbacks = []
		proposal = {"proposal_id": "approved-after-commit"}
		with (
			patch.object(self.ai, "_grounded_question_proposal", return_value=proposal),
			patch.object(self.ai.frappe.db.after_commit, "add", side_effect=callbacks.append),
		):
			self.ai.run_grounded_question_debate(self.doc.name, request_id, True, feedback="Réplica")
		self.assertEqual(
			self.ai.get_question_analysis_status(self.doc.name, request_id), {"status": "running"}
		)
		self.assertEqual(len(callbacks), 1)
		callbacks[0]()
		self.assertEqual(
			self.ai.get_question_analysis_status(self.doc.name, request_id),
			{"status": "done", "proposal": proposal},
		)

	def test_disabled_pilot_rejects_pending_debate_before_research(self):
		from unittest.mock import patch

		request_id = "e" * 32
		self.settings.ai_legal_research_enabled = 0
		with patch.object(self.ai, "get_ai_adapter") as adapter:
			self.ai.run_grounded_question_debate(self.doc.name, request_id, True, feedback="Réplica")
		adapter.assert_not_called()
		self.assertEqual(self.ai.get_question_analysis_status(self.doc.name, request_id)["status"], "error")

	def test_knowledge_failure_keeps_the_proposal_available_for_retry(self):
		from unittest.mock import patch

		proposal = self._proposal()
		proposal_key = self.ai._question_proposal_key(self.owner.user, self.doc.name, proposal["proposal_id"])
		self.cache_data[proposal_key]["concepts"] = [{"title": "Conceito"}]
		with patch(
			"trivia_sync.integrations.knowledge.link_knowledge_concepts",
			side_effect=ValueError("write failed"),
		):
			with self.assertRaisesRegex(ValueError, "write failed"):
				self.ai.apply_question_ai_review(self.doc.name, proposal_id=proposal["proposal_id"])
		self.record_review_evidence.assert_not_called()
		self.doc.save.assert_not_called()
		self.assertIn(proposal_key, self.cache_data)
