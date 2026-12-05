import importlib
import json
import sys
import traceback
import types
import unittest
from unittest.mock import Mock, patch


class FakeSettings:
	ai_base_url = "https://llm.example.test/v1"
	ai_api_key = "configured"
	ai_model = "test-model"
	ai_timeout = 20
	ai_enabled = 1
	ai_batch_size = 1

	def get_password(self, fieldname):
		return "secret"


class FakeResponse:
	def __init__(self, payload):
		self.payload = payload

	def raise_for_status(self):
		return None

	def json(self):
		return self.payload


class TestAIEnricher(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		frappe_stub = types.SimpleNamespace(
			get_single=lambda name: FakeSettings(),
			ValidationError=ValueError,
			db=types.SimpleNamespace(exists=lambda *a, **k: False, get_value=lambda *a, **k: None, commit=lambda: None),
		)
		sys.modules.setdefault("frappe", frappe_stub)
		if "requests" not in sys.modules:
			try:
				import requests  # noqa: F401
			except ImportError:
				sys.modules["requests"] = types.SimpleNamespace(post=None, RequestException=Exception)
		cls.module = importlib.import_module("trivia_sync.integrations.ai_enricher")

	def question(self):
		return {
			"qcode": "Q-1",
			"enunciado": "Explique o princípio.",
			"options": {"A": "Certo", "B": "Errado", "C": "Talvez", "D": "Nunca"},
			"correct_option": "A",
			"correct_options": ["A"],
			"materia": "Direito",
			"assunto": "Princípios",
			"banca": "Banca X",
			"ano": 2024,
		}

	def test_enrich_uses_strict_schema_and_returns_five_star_metadata(self):
		payload = {"choices": [{"message": {"content": json.dumps({"difficulty_stars": 5, "difficulty_label": "Muito difícil", "reason": "Exige múltiplas inferências e domínio específico.", "learning_objective": "Aplicar o princípio ao caso concreto.", "topics": ["Princípios"]})}}]}
		with patch.object(self.module.requests, "post", return_value=FakeResponse(payload)) as post:
			result = self.module.OpenAICompatibleAdapter(FakeSettings()).enrich(self.question())
			request = post.call_args.kwargs["json"]
			self.assertEqual(result["difficulty_stars"], 5)
			self.assertEqual(result["model"], "test-model")
			self.assertTrue(request["response_format"]["json_schema"]["strict"])

	def test_material_prompts_distinguish_cognitive_depth_without_length_targets(self):
		prompts = {
			level: self.module._build_material_messages("fontes: conceitos", level, "lesson")[0][0]["content"]
			for level in ("mais", "180", "360")
		}
		self.assertIn("reconhecimento", prompts["mais"].lower())
		self.assertIn("transferir", prompts["180"].lower())
		self.assertIn("limites", prompts["360"].lower())
		self.assertEqual(len(set(prompts.values())), 3)
		self.assertTrue(all("contagem de palavras" in prompt.lower() for prompt in prompts.values()))
		self.assertTrue(all("não invente" in prompt.lower() for prompt in prompts.values()))

	def test_distractor_prompt_allows_uncertainty_instead_of_fabricating_a_misconception(self):
		messages, _, _ = self.module._build_option_explanations_messages(self.question())
		prompt = messages[0]["content"].lower()
		self.assertIn("só atribua um erro conceitual", prompt)
		self.assertIn("não pode ser determinada com segurança", prompt)

	def test_ambiguous_item_does_not_return_keyed_option_feedback(self):
		adapter = self.module._BaseAIAdapter()
		model_result = {
			"evidence_status": "ambiguous",
			"evidence_limitations": "As alternativas A e B são compatíveis com o enunciado.",
			"option_explanations": {letter: "Justificativa definitiva." for letter in "ABCD"},
		}
		with patch.object(adapter, "_chat_json", return_value=model_result):
			result = adapter.draft_option_explanations(self.question())
		self.assertEqual(result["explanations"], {})
		self.assertIn("A e B", result["evidence_limitations"])

	def test_unsupported_deprecation_does_not_write_a_current_law_claim(self):
		adapter = self.module._BaseAIAdapter()
		model_result = {
			"difficulty_stars": 3,
			"evidence_status": "supported",
			"option_explanations": {letter: "Justificativa da opção." for letter in "ABCD"},
			"is_deprecated": True,
			"deprecation_evidence": "Regra X substituída pela regra Y.",
			"replacement_law": "Regra Y",
		}
		with patch.object(adapter, "_chat_json", return_value=model_result):
			result = adapter.enrich_full(self.question())
		self.assertFalse(result["is_deprecated"])
		self.assertEqual(result["option_explanations"], {})

	def test_supported_deprecation_keeps_metadata_documented_by_source(self):
		adapter = self.module._BaseAIAdapter()
		excerpt = "O procedimento X foi substituído pelo procedimento Y em 1º de janeiro."
		model_result = {
			"difficulty_stars": 3,
			"evidence_status": "supported",
			"option_explanations": {letter: "Justificativa da opção." for letter in "ABCD"},
			"is_deprecated": True,
			"deprecation_evidence": excerpt,
			"replacement_law": "Procedimento Y",
		}
		with patch.object(adapter, "_chat_json", return_value=model_result):
			result = adapter.enrich_full({**self.question(), "texto_apoio": f"Manual do exercício. {excerpt}"})
		self.assertTrue(result["is_deprecated"])
		self.assertEqual(result["replacement_law"], "Procedimento Y")

	def test_abstaining_from_draft_does_not_overwrite_existing_question_feedback(self):
		doc = types.SimpleNamespace(name="Q-1", trivia_status="Ready", explanation_1="Comentário editorial existente.")
		frappe = self.module.frappe
		adapter = self.module._BaseAIAdapter()
		with patch.object(frappe, "only_for", create=True), patch.object(
			frappe, "get_single", return_value=FakeSettings(), create=True
		), patch.object(frappe, "get_doc", return_value=doc, create=True), patch.object(
			self.module, "get_ai_adapter", return_value=adapter
		), patch.object(adapter, "_chat_json", return_value={
			"evidence_status": "insufficient", "evidence_limitations": "Falta o texto de apoio.",
		}):
			doc.option_1 = "Opção A."
			doc.option_2 = "Opção B."
			result = self.module.draft_question_option_explanations(doc.name)
		self.assertEqual(doc.explanation_1, "Comentário editorial existente.")
		self.assertEqual(result["option_explanations"], {})
		self.assertEqual(result["evidence_limitations"], "Falta o texto de apoio.")

	def test_knowledge_extraction_can_abstain_and_sees_item_evidence(self):
		adapter = self.module._BaseAIAdapter()
		question = {**self.question(), "learning_objective": "Distinguir condições de aplicação.", "texto_apoio": "Trecho incompleto."}
		with patch.object(adapter, "_chat_json", return_value={"concepts": [], "limitations": "Falta o fim do texto."}) as chat:
			result = adapter.extract_knowledge_concepts(question)
		self.assertEqual(result["concepts"], [])
		self.assertEqual(result["limitations"], "Falta o fim do texto.")
		payload = json.loads(chat.call_args.args[0][1]["content"])
		self.assertEqual(payload["objetivo_de_aprendizagem"], question["learning_objective"])
		self.assertEqual(payload["gabarito_registrado"], ["A"])

	def test_review_contract_distinguishes_outcomes_and_requires_evidence_reporting(self):
		messages, schema, _ = self.module._build_review_debate_messages(
			self.question(), reviewer_feedback="A evidência citada não sustenta a chave atual."
		)
		self.assertEqual(
			schema["properties"]["review_outcome"]["enum"],
			["accepted", "partially_accepted", "not_accepted", "needs_evidence"],
		)
		self.assertEqual(schema["properties"]["recommended_correct_options"]["minItems"], 0)
		self.assertIn("evidence_summary", schema["required"])
		self.assertIn("evidence_limitations", schema["required"])
		prompt = messages[0]["content"]
		self.assertIn("needs_evidence", prompt)
		self.assertIn("não invente um gabarito", prompt)

	def test_review_adapter_preserves_partial_and_inconclusive_outcomes(self):
		base = {
			"agrees_with_reviewer": False,
			"ai_reply": "A evidência apoia parte da crítica, mas não permite resolver a questão por completo.",
			"recommended_correct_options": ["B"],
			"evidence_summary": "O enunciado descreve a hipótese, mas não apresenta a regra de decisão aplicável.",
			"evidence_limitations": "Falta a fonte normativa vigente que permitiria validar a interpretação.",
			"difficulty_stars": 3,
			"difficulty_label": "Média",
			"reason": "A resposta depende da relação entre a regra e a hipótese descrita.",
			"option_explanations": {letter: f"A alternativa {letter} precisa ser confrontada com a regra fornecida." for letter in "ABCD"},
		}
		adapter = self.module.OpenAICompatibleAdapter(FakeSettings())
		for outcome in ("accepted", "partially_accepted", "not_accepted"):
			with self.subTest(outcome=outcome), patch.object(
				adapter, "_chat_json", return_value={**base, "review_outcome": outcome}
			):
				result = adapter.review_with_feedback(self.question(), "Examinar a alegação")
				self.assertEqual(result["review_outcome"], outcome)
				self.assertEqual(result["evidence_summary"], base["evidence_summary"])
				self.assertEqual(result["evidence_limitations"], base["evidence_limitations"])
				self.assertEqual(result["agrees_with_reviewer"], outcome == "accepted")

		inconclusive = {
			**base,
			"review_outcome": "needs_evidence",
			"recommended_correct_options": [],
			"evidence_limitations": "Falta a fonte oficial completa para confirmar a regra e sua vigência.",
		}
		with patch.object(adapter, "_chat_json", return_value=inconclusive):
			result = adapter.review_with_feedback(self.question(), "Examinar a alegação")
		self.assertEqual(result["review_outcome"], "needs_evidence")
		self.assertEqual(result["recommended_correct_options"], [])
		self.assertFalse(result["agrees_with_reviewer"])
		self.assertTrue(result["evidence_limitations"])

		# Older providers may only return the boolean verdict; keep that contract readable.
		legacy = {key: value for key, value in base.items() if key != "review_outcome"}
		with patch.object(adapter, "_chat_json", return_value={**legacy, "agrees_with_reviewer": True}):
			result = adapter.review_with_feedback(self.question(), "Examinar a alegação")
		self.assertEqual(result["review_outcome"], "accepted")

	def test_inconclusive_review_cannot_be_applied_without_a_human_selected_answer_key(self):
		frappe = self.module.frappe
		frappe.only_for = lambda roles: None
		frappe.throw = lambda msg, exc=None: (_ for _ in ()).throw(ValueError(msg))
		frappe.get_doc = lambda dt, name: types.SimpleNamespace(name=name)
		with self.assertRaisesRegex(ValueError, "at least one correct option"):
			self.module.apply_question_ai_review(
				"QTS-UNRESOLVED",
				correct_options=[],
				option_explanations={},
			)

	def test_enrich_rejects_invalid_star_range(self):
		payload = {"choices": [{"message": {"content": json.dumps({"difficulty_stars": 6, "difficulty_label": "Muito difícil", "reason": "Texto suficientemente longo para passar.", "learning_objective": "Objetivo válido.", "topics": []})}}]}
		with patch.object(self.module.requests, "post", return_value=FakeResponse(payload)), self.assertRaises(self.module.AIEnrichmentError):
			self.module.OpenAICompatibleAdapter(FakeSettings()).enrich(self.question())

	def test_flow_adapter_reuses_frappe_flow_model_and_handles_four_options(self):
		flow_model_mod = types.ModuleType("frappe.flow.lib.model")
		flow_model_mod.model_config = lambda name, check_permission=True: {
			"model": "gemini/gemini-3.1-flash-lite",
			"api_key": "flow-secret",
			"api_base": None,
			"model_params": {},
		}
		flow_model_mod.litellm_route = lambda model_id, api_base: (model_id, api_base)

		def fake_completion(**kwargs):
			return {
				"choices": [{
					"message": {
						"content": json.dumps({
							"evidence_status": "supported",
							"evidence_limitations": "",
							"option_explanations": {
								"A": "Correta.",
								"B": "Incorreta B sem gabarito.",
								"C": "Incorreta C sem gabarito.",
								"D": "Incorreta D sem gabarito.",
							},
						})
					}
				}]
			}

		litellm_mod = types.ModuleType("litellm")
		litellm_mod.completion = fake_completion
		settings = types.SimpleNamespace(ai_backend="Frappe Flow", ai_flow_model="Gemini Flash", ai_timeout=30)
		with patch.dict(sys.modules, {
			"frappe.flow": types.ModuleType("frappe.flow"),
			"frappe.flow.lib": types.ModuleType("frappe.flow.lib"),
			"frappe.flow.lib.model": flow_model_mod,
			"litellm": litellm_mod,
		}):
			adapter = self.module.get_ai_adapter(settings)
			draft = adapter.draft_option_explanations(self.question())
		self.assertEqual(len(draft["explanations"]), 4)
		self.assertEqual(draft["explanations"]["D"], "Incorreta D sem gabarito.")

	def test_frappe_rating_scale_conversion_maps_one_to_five_stars_accurately(self):
		self.assertEqual(self.module.stars_to_rating(1), 0.2)
		self.assertEqual(self.module.stars_to_rating(3), 0.6)
		self.assertEqual(self.module.stars_to_rating(5), 1.0)
		self.assertEqual(self.module.rating_to_stars(0.2), 1)
		self.assertEqual(self.module.rating_to_stars(1.0), 5)

	def test_flow_does_not_retry_quota_errors_without_schema(self):
		adapter = self.module.FlowAdapter.__new__(self.module.FlowAdapter)
		error = RuntimeError("Provider quota exceeded")
		error.status_code = 429
		with patch.object(adapter, "_completion", side_effect=error) as completion:
			with self.assertRaises(RuntimeError):
				adapter._chat_json([], "explanations", {}, 2500)

		self.assertEqual(completion.call_count, 1)

	def test_batch_preserves_progress_and_pauses_on_provider_quota(self):
		frappe = self.module.frappe
		error = RuntimeError("Provider quota exceeded")
		error.status_code = 429
		wrapped = self.module.AIEnrichmentError("Provider call failed")
		wrapped.__cause__ = error
		stored = {"checkpoint": None}
		run = types.SimpleNamespace(name="RUN-QUOTA", resumable=0, insert=lambda **kwargs: None)
		run.save = lambda **kwargs: stored.update(checkpoint=None)
		doc = types.SimpleNamespace(save=lambda **kwargs: None)
		with (
			patch.object(frappe, "get_single", return_value=FakeSettings(), create=True),
			patch.object(frappe, "get_doc", return_value=doc, create=True) as get_doc,
			patch.object(frappe, "new_doc", return_value=run, create=True),
			patch.object(frappe, "utils", types.SimpleNamespace(now_datetime=lambda: "now"), create=True),
			patch.object(frappe, "log_error", create=True),
			patch.object(frappe, "get_traceback", return_value="", create=True),
			patch.object(self.module, "get_ai_adapter") as get_adapter,
			patch.object(self.module, "_question_payload", return_value={"options": {"A": "Sim"}}),
			patch.object(self.module, "_apply_difficulty_fields"),
			patch.object(self.module, "_apply_presentation_fields"),
			patch.object(self.module, "_safe_apply_ai_topics"),
			patch.object(self.module, "save_run_checkpoint", side_effect=lambda name, value, **kwargs: stored.update(checkpoint=value)),
		):
			get_adapter.return_value.enrich.side_effect = [{}, wrapped, {}]
			result = self.module.enrich_questions_batch(["QTS-1", "QTS-2", "QTS-3"], mode="difficulty")

		self.assertEqual(result["processed"], 2)
		self.assertEqual(get_doc.call_count, 2)
		self.assertEqual(stored["checkpoint"], {"completed_names": ["QTS-1"]})
		self.assertEqual(run.status, "Partial")
		self.assertEqual(run.resumable, 1)
		self.assertIn("429", run.current_operation)

	def test_batch_enrichment_populates_lms_question_explanations_and_marks_ready(self):
		class FakeLMSDoc:
			def __init__(self, name):
				self.name = name
				self.trivia_qcode = name
				self.question = "<p>Assinale o antônimo.</p>"
				self.option_1 = "Agradável"
				self.option_2 = "Horrível"
				self.option_3 = "Repulsiva"
				self.option_4 = "Nojenta"
				self.is_correct_1 = 1
				for i in range(2, 11):
					setattr(self, f"is_correct_{i}", 0)
				for i in range(5, 11):
					setattr(self, f"option_{i}", "")
				for i in range(1, 11):
					setattr(self, f"explanation_{i}", "")
				self.trivia_status = "In Preparation"
				self.trivia_ai_enriched_at = None
				self.trivia_knowledge_pages = []
				self.saved = 0

			def set(self, field, value):
				setattr(self, field, value)

			def save(self, **kwargs):
				self.saved += 1

		class FakeRun:
			name = "RUN-BATCH-LMS"
			def insert(self, **kwargs): pass
			def save(self, **kwargs): pass

		docs = {"QTS-1": FakeLMSDoc("QTS-1"), "QTS-2": FakeLMSDoc("QTS-2")}
		docs["QTS-2"].explanation_1 = "Explicação editorial já registrada."
		frappe = self.module.frappe
		frappe.get_single = lambda name: FakeSettings()
		frappe.new_doc = lambda name: FakeRun()
		frappe.get_doc = lambda dt, name: docs[name]
		frappe.get_all = lambda *a, **k: []
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: "now")
		frappe.db = types.SimpleNamespace(commit=lambda: None, exists=lambda *a, **k: False, get_value=lambda *a, **k: None)
		frappe.log_error = lambda *args: None
		frappe.get_traceback = traceback.format_exc

		fake_adapter = types.SimpleNamespace(
			enrich_full=lambda q: {
				"difficulty_stars": 2,
				"difficulty_label": "Fácil",
				"reason": "Vocabulário direto.",
				"learning_objective": "Identificar antônimos.",
				"topics": ["Semântica"],
				"general_explanation": "Agradável é antônimo de asquerosa.",
				"suggested_materia": "Português",
				"suggested_assunto": "Semântica",
				"option_explanations": {"A": "Antônimo correto.", "B": "Sinônimo.", "C": "Sinônimo.", "D": "Sinônimo."},
				"enrichment_hash": "h123",
				"model": "test-model",
			},
			extract_knowledge_concepts=lambda q: {"concepts": [], "model": "test-model"},
		)
		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter), patch.object(
			self.module, "_safe_apply_ai_topics", return_value={}
		):
			res = self.module.enrich_questions_batch(
				question_names=["QTS-1", "QTS-2"],
				mode="full",
				include_knowledge=False,
			)
		self.assertEqual(res["processed"], 2)
		self.assertEqual(res["enriched"], 2)
		self.assertEqual(docs["QTS-1"].trivia_status, "Ready")
		self.assertEqual(docs["QTS-1"].explanation_4, "Sinônimo.")
		self.assertEqual(docs["QTS-1"].trivia_ai_difficulty_stars, 0.4)
		self.assertEqual(docs["QTS-2"].explanation_1, "Explicação editorial já registrada.")
		self.assertEqual(docs["QTS-2"].explanation_4, "Sinônimo.")

		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter), patch.object(
			frappe, "get_all", return_value=[]
		) as select:
			for mode in ("full", "explanations"):
				self.module.enrich_questions_batch(mode=mode, limit=1)
				self.assertEqual(select.call_args.kwargs["filters"]["trivia_answer_key_pending"], 0)

			self.module.enrich_questions_batch(mode="full", filters={"trivia_answer_key_pending": 1})
			self.assertEqual(select.call_args.kwargs["filters"]["trivia_answer_key_pending"], 1)

	def test_pending_answer_key_blocks_option_explanations_and_keeps_question_in_preparation(self):
		class FakePendingDoc:
			def __init__(self):
				self.name = "QTS-2026-00217"
				self.trivia_qcode = "EX-C1FD3A-Q59"
				self.question = "<p>Declarado nulo o contrato, caberá</p>"
				self.option_1 = "indenizar todo o valor"
				self.option_2 = "vedar indenização"
				self.is_correct_1 = 1
				self.is_correct_2 = 0
				for i in range(3, 11):
					setattr(self, f"option_{i}", "")
					setattr(self, f"is_correct_{i}", 0)
				for i in range(1, 11):
					setattr(self, f"explanation_{i}", "")
				self.trivia_status = "In Preparation"
				self.trivia_answer_key_pending = 1
				self.trivia_knowledge_pages = []

			def set(self, field, value):
				setattr(self, field, value)

			def save(self, **kwargs):
				pass

		doc = FakePendingDoc()
		frappe = self.module.frappe
		frappe.only_for = lambda roles: None
		frappe.throw = lambda msg, exc=None: (_ for _ in ()).throw(ValueError(msg))
		frappe.get_single = lambda name: FakeSettings()
		frappe.get_doc = lambda dt, name: doc
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: "now")

		# 1. Direct option explanation draft must be blocked while answer key is pending
		with self.assertRaises(ValueError):
			self.module.draft_question_option_explanations(doc.name)

		# 2. Full enrichment skips option explanations and keeps status In Preparation
		seen_payload = {}
		fake_adapter = types.SimpleNamespace(
			enrich=lambda q: (
				seen_payload.update(q),
				{
					"difficulty_stars": 3,
					"difficulty_label": "Média",
					"reason": "Cobra art. 59 parágrafo único da Lei 8.666/93.",
					"learning_objective": "Identificar efeitos da nulidade contratual.",
					"topics": ["Nulidade de Contratos"],
					"enrichment_hash": "h999",
					"model": "test-model",
				},
			)[1],
			extract_knowledge_concepts=lambda q: {"concepts": [], "model": "test-model"},
		)
		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter), patch.object(
			self.module, "_safe_apply_ai_topics", return_value={}
		):
			res = self.module.enrich_question_full(doc.name)

		self.assertTrue(res["explanations_skipped_pending_key"])
		self.assertEqual(seen_payload["correct_options"], [])
		self.assertEqual(doc.trivia_status, "In Preparation")
		self.assertEqual(doc.explanation_1, "")

	def test_replica_treplica_review_and_apply_fixes_wrong_answer_key_and_explanations(self):
		class FakeReviewDoc:
			def __init__(self):
				self.name = "QTS-2026-00217"
				self.trivia_qcode = "EX-C1FD3A-Q59"
				self.question = "<p>Declarado nulo o contrato, caberá</p>"
				self.option_1 = "indenizar todo o valor"
				self.option_2 = "indenizar pelos serviços executados"
				self.is_correct_1 = 1
				self.is_correct_2 = 0
				for i in range(3, 11):
					setattr(self, f"option_{i}", "")
					setattr(self, f"is_correct_{i}", 0)
				for i in range(1, 11):
					setattr(self, f"explanation_{i}", "")
				self.trivia_status = "In Preparation"
				self.trivia_answer_key_pending = 1
				self.trivia_general_explanation = "Art. 59, parágrafo único da Lei 8.666/93."

			def set(self, field, value):
				setattr(self, field, value)

			def save(self, **kwargs):
				pass

		doc = FakeReviewDoc()
		frappe = self.module.frappe
		frappe.only_for = lambda roles: None
		frappe.get_single = lambda name: FakeSettings()
		frappe.get_doc = lambda dt, name: doc
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: "now")

		fake_adapter = types.SimpleNamespace(
			review_with_feedback=lambda q, reviewer_feedback, proposed_correct=None, history=None: {
				"agrees_with_reviewer": True,
				"review_outcome": "accepted",
				"ai_reply": "Você tem razão: pelo art. 59, parágrafo único da Lei 8.666/93, a indenização limita-se ao que foi executado.",
				"recommended_correct_options": ["B"],
				"evidence_summary": "O comentário do professor cita o art. 59, parágrafo único, como fundamento.",
				"evidence_limitations": "A vigência precisa ser confirmada para questões sobre legislação atual.",
				"difficulty_stars": 3,
				"difficulty_label": "Média",
				"reason": "Exige conhecimento direto do art. 59, parágrafo único.",
				"option_explanations": {
					"A": "Incorreta: não se indeniza parcela ainda não executada.",
					"B": "Correta: o contratado de boa-fé recebe pelo que executou até a declaração de nulidade.",
				},
				"model": "test-model",
			}
		)
		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter):
			review = self.module.review_question_with_feedback(
				doc.name,
				feedback="A correta é a B conforme art. 59 parágrafo único da Lei 8.666/93.",
				proposed_correct="B",
			)
		self.assertTrue(review["agrees_with_reviewer"])
		self.assertEqual(review["review_outcome"], "accepted")
		self.assertEqual(review["recommended_correct_options"], ["B"])
		# Reviewing alone must NOT mutate the document
		self.assertEqual(doc.is_correct_1, 1)
		self.assertEqual(doc.trivia_answer_key_pending, 1)

		applied = self.module.apply_question_ai_review(
			doc.name,
			correct_options=review["recommended_correct_options"],
			option_explanations=review["option_explanations"],
			difficulty_stars=review["difficulty_stars"],
			difficulty_label=review["difficulty_label"],
			reason=review["reason"],
			model=review["model"],
		)
		self.assertEqual(applied["correct_options"], ["B"])
		self.assertEqual((doc.is_correct_1, doc.is_correct_2), (0, 1))
		self.assertEqual(doc.trivia_answer_key_pending, 0)
		self.assertEqual(doc.trivia_status, "Ready")
		self.assertIn("executou", doc.explanation_2)

	def test_teacher_comment_is_isolated_from_initial_ai_and_only_used_in_replica(self):
		class FakeIsolatedDoc:
			def __init__(self):
				self.name = "QTS-2026-00213"
				self.trivia_qcode = "EX-PREV-Q55"
				self.question = "<p>Hortênsia é servidora pública efetiva.</p>"
				self.option_1 = "Integralidade da remuneração"
				self.option_2 = "Teto do RGPS mais 70% do excedente"
				self.is_correct_1 = 0
				self.is_correct_2 = 1
				for i in range(3, 11):
					setattr(self, f"option_{i}", "")
					setattr(self, f"is_correct_{i}", 0)
				for i in range(1, 11):
					setattr(self, f"explanation_{i}", "")
				self.trivia_status = "In Preparation"
				self.trivia_answer_key_pending = 0
				self.trivia_knowledge_pages = []
				self.trivia_general_explanation = "<p>Anotação exclusiva do professor sobre o art. 2º da Lei 10.887/2004.</p>"
				self.trivia_ai_comment = ""

			def set(self, field, value):
				setattr(self, field, value)

			def save(self, **kwargs):
				pass

		doc = FakeIsolatedDoc()
		frappe = self.module.frappe
		frappe.only_for = lambda roles: None
		frappe.get_single = lambda name: FakeSettings()
		frappe.get_doc = lambda dt, name: doc
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: "now")

		# 1. Default payload never leaks Comentário do Professor
		default_payload = self.module._question_payload(doc)
		self.assertEqual(default_payload["explanation"], "")

		# 2. Replica payload includes Comentário do Professor only when requested
		replica_payload = self.module._question_payload(doc, include_teacher_comment=True)
		self.assertIn("Lei 10.887/2004", replica_payload["explanation"])

		# 3. Initial full enrichment writes to trivia_ai_comment and never touches trivia_general_explanation
		seen_initial_payload = {}
		fake_adapter = types.SimpleNamespace(
			enrich_full=lambda q: (
				seen_initial_payload.update(q),
				{
					"difficulty_stars": 3,
					"difficulty_label": "Média",
					"reason": "Cálculo de pensão por morte no RPPS.",
					"learning_objective": "Aplicar a regra do art. 2º da Lei 10.887/2004.",
					"topics": ["Pensão por morte"],
					"general_explanation": "Comentário gerado automaticamente pela IA.",
					"suggested_materia": "Direito Previdenciário",
					"suggested_assunto": "Pensão por morte",
					"option_explanations": {
						"A": "Incorreta: a EC 41/2003 eliminou a integralidade.",
						"B": "Correta: aplica-se o teto do RGPS mais 70% do excedente.",
					},
					"enrichment_hash": "h-iso",
					"model": "test-model",
				},
			)[1],
			extract_knowledge_concepts=lambda q: {"concepts": [], "model": "test-model"},
			review_with_feedback=lambda q, reviewer_feedback, proposed_correct=None, history=None: {
				"agrees_with_reviewer": True,
				"ai_reply": q.get("explanation", ""),
				"recommended_correct_options": ["B"],
				"difficulty_stars": 3,
				"difficulty_label": "Média",
				"reason": "Confirmado.",
				"option_explanations": {"A": "Errada.", "B": "Correta."},
				"model": "test-model",
			},
		)
		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter), patch.object(
			self.module, "_safe_apply_ai_topics", return_value={}
		):
			self.module.enrich_question_full(doc.name)

		self.assertEqual(seen_initial_payload["explanation"], "")
		self.assertEqual(doc.trivia_ai_comment, "Comentário gerado automaticamente pela IA.")
		self.assertIn("Anotação exclusiva do professor", doc.trivia_general_explanation)

		# 4. Réplica receives teacher comment when opted in, and omits it when opted out
		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter):
			res_with = self.module.review_question_with_feedback(doc.name, feedback="Revisar", include_general_comment=1)
			res_without = self.module.review_question_with_feedback(doc.name, feedback="Revisar", include_general_comment=0)
		self.assertIn("Anotação exclusiva do professor", res_with["ai_reply"])
		self.assertNotIn("Anotação exclusiva do professor", res_without["ai_reply"])

	def test_deep_dive_embed_only_on_correct_option_and_stripped_for_ai(self):
		from trivia_sync.integrations.lms_questions import (
			extract_lms_question_options,
			sync_lms_question_deep_dive_embeds,
		)

		class FakeDeepDiveDoc:
			def __init__(self):
				self.name = "QTS-2026-00213"
				self.option_1 = "Integralidade"
				self.option_2 = "Teto RGPS + 70% do excedente"
				self.is_correct_1 = 0
				self.is_correct_2 = 1
				self.explanation_1 = "Incorreta: sem integralidade."
				self.explanation_2 = "Correta conforme art. 2º da Lei 10.887/2004."
				for i in range(3, 11):
					setattr(self, f"option_{i}", "")
					setattr(self, f"is_correct_{i}", 0)
					setattr(self, f"explanation_{i}", "")
				self.trivia_answer_key_pending = 0
				self.trivia_general_explanation = "<p>6. Vamos testar seu entendimento? Calcule a pensão.</p>"

			def set(self, field, value):
				setattr(self, field, value)

		doc = FakeDeepDiveDoc()
		sync_lms_question_deep_dive_embeds(doc)
		# Idempotency check
		sync_lms_question_deep_dive_embeds(doc)

		self.assertNotIn("trivia-deep-dive", doc.explanation_1)
		self.assertIn("Aprofunde seu conhecimento", doc.explanation_2)
		self.assertIn("/aprofundar?q=QTS-2026-00213", doc.explanation_2)
		self.assertEqual(doc.explanation_2.count("trivia-deep-dive-body"), 1)

		# AI extraction strips the embedded teacher comment completely
		_, _, extracted_exps = extract_lms_question_options(doc)
		self.assertEqual(extracted_exps["B"], "Correta conforme art. 2º da Lei 10.887/2004.")

		# Pending answer key removes the embed
		doc.trivia_answer_key_pending = 1
		sync_lms_question_deep_dive_embeds(doc)
		self.assertNotIn("trivia-deep-dive", doc.explanation_2)

	def test_submit_student_reflection_requires_login_grades_with_athena_and_persists(self):
		class FakeQuestion:
			name = "QTS-2026-00213"
			trivia_qcode = "EX-PREV-Q55"
			question = "<p>Hortênsia é servidora pública.</p>"
			option_1 = "A"
			option_2 = "B"
			is_correct_1 = 0
			is_correct_2 = 1
			trivia_general_explanation = "<p>6. Vamos testar seu entendimento? R$ 12.000 com teto R$ 6.000.</p>"

		inserted_records = []

		class FakeReflection:
			def __init__(self):
				self.name = "REF-001"

			def insert(self, ignore_permissions=False):
				inserted_records.append(self)

		frappe = self.module.frappe
		frappe.PermissionError = PermissionError
		frappe.DoesNotExistError = KeyError
		frappe.throw = lambda msg, exc=None: (_ for _ in ()).throw((exc or ValueError)(msg))
		frappe.session = types.SimpleNamespace(user="Guest")
		frappe.db = types.SimpleNamespace(exists=lambda dt, name=None: True)
		frappe.get_doc = lambda dt, name: FakeQuestion()
		frappe.new_doc = lambda dt: FakeReflection()
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: "2026-11-26 15:25:00", sanitize_html=lambda s: s)

		# 1. Guest is blocked
		with self.assertRaises(PermissionError):
			self.module.submit_student_reflection("QTS-2026-00213", "R$ 10.200,00")

		# 2. Logged-in student gets Athena grading & saved record
		frappe.session = types.SimpleNamespace(user="aluno@example.com")
		fake_adapter = types.SimpleNamespace(
			grade_student_reflection=lambda q, teacher_comment, student_answer: {
				"verdict": "Correta",
				"feedback": "Excelente! 6.000 + 70% de 6.000 (4.200) = R$ 10.200,00.",
				"key_takeaway": "Na regra histórica da Lei 10.887/2004, soma-se o teto do RGPS a 70% do excedente.",
				"model": "test-model",
			}
		)
		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter):
			res = self.module.submit_student_reflection(
				"QTS-2026-00213",
				"R$ 6.000 + 70% de R$ 6.000 = R$ 10.200,00",
			)

		self.assertEqual(res["verdict"], "Correta")
		self.assertIn("10.200", res["athena_feedback"])
		self.assertEqual(len(inserted_records), 1)
		self.assertEqual(inserted_records[0].user, "aluno@example.com")
		self.assertEqual(inserted_records[0].question, "QTS-2026-00213")

	def test_extract_json_repairs_trailing_commas_and_preserves_string_commas(self):
		raw = """```json
		{
			"difficulty_stars": 3,
			"topics": ["Direito, Constitucional", "Atos",],
			"option_explanations": {
				"A": "Texto com vírgula antes de fecha chave: }, ok",
				"B": "Linha 1
Linha 2",
			},
		}
		```"""
		parsed = self.module._extract_json(raw)
		self.assertEqual(parsed["difficulty_stars"], 3)
		self.assertEqual(parsed["topics"], ["Direito, Constitucional", "Atos"])
		self.assertEqual(parsed["option_explanations"]["A"], "Texto com vírgula antes de fecha chave: }, ok")
		self.assertEqual(parsed["option_explanations"]["B"], "Linha 1\nLinha 2")

	def test_athena_detects_deprecated_legislation_and_builds_banner(self):
		from trivia_sync.integrations.lms_questions import strip_question_embeds

		class FakeDeprecatedDoc:
			def __init__(self):
				self.name = "QTS-8666"
				self.trivia_qcode = "EX-8666-Q1"
				self.question = "<p>Segundo a Lei nº 8.666/1993, a modalidade convite...</p>"
				self.option_1 = "Exige 3 convidados"
				self.option_2 = "Exige 5 convidados"
				self.is_correct_1 = 1
				self.is_correct_2 = 0
				for i in range(3, 11):
					setattr(self, f"option_{i}", "")
					setattr(self, f"is_correct_{i}", 0)
				for i in range(1, 11):
					setattr(self, f"explanation_{i}", "")
				self.trivia_status = "In Preparation"
				self.trivia_answer_key_pending = 0
				self.trivia_deprecated = 0
				self.trivia_deprecated_law = ""
				self.trivia_replacement_law = ""
				self.trivia_deprecation_note = ""
				self.trivia_knowledge_pages = []

			def set(self, field, value):
				setattr(self, field, value)

			def save(self, **kwargs):
				pass

		doc = FakeDeprecatedDoc()
		frappe = self.module.frappe
		frappe.only_for = lambda roles: None
		frappe.get_single = lambda name: FakeSettings()
		frappe.get_doc = lambda dt, name: doc
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: "now")

		fake_adapter = types.SimpleNamespace(
			enrich_full=lambda q: {
				"difficulty_stars": 2,
				"difficulty_label": "Fácil",
				"reason": "Cobra modalidade extinta da Lei 8.666/93.",
				"learning_objective": "Comparar modalidades da Lei 8.666/93 com a Lei 14.133/2021.",
				"topics": ["Licitações"],
				"general_explanation": "Como era: a Lei 8.666/93 previa o convite. Como é hoje: a Lei 14.133/2021 extinguiu o convite.",
				"suggested_materia": "Direito Administrativo",
				"suggested_assunto": "Licitações",
				"is_deprecated": True,
				"deprecated_law": "Lei nº 8.666/1993",
				"replacement_law": "Lei nº 14.133/2021",
				"deprecation_note": "A modalidade convite foi extinta pela Nova Lei de Licitações.",
				"option_explanations": {
					"A": "Correta à época da Lei 8.666/93; hoje o convite foi extinto pela Lei 14.133/2021.",
					"B": "Incorreta: mesmo na Lei 8.666/93, o mínimo não era 5.",
				},
				"enrichment_hash": "h-dep",
				"model": "test-model",
			},
			extract_knowledge_concepts=lambda q: {"concepts": [], "model": "test-model"},
		)
		with patch.object(self.module, "get_ai_adapter", return_value=fake_adapter), patch.object(
			self.module, "_safe_apply_ai_topics", return_value={}
		):
			self.module.enrich_question_full(doc.name)

		self.assertEqual(doc.trivia_deprecated, 1)
		self.assertEqual(doc.trivia_deprecated_law, "Lei nº 8.666/1993")
		self.assertEqual(doc.trivia_replacement_law, "Lei nº 14.133/2021")
		self.assertIn("trivia-deprecated-banner", doc.question)
		self.assertIn("Lei nº 14.133/2021", doc.question)
		self.assertEqual(
			strip_question_embeds(doc.question),
			"<p>Segundo a Lei nº 8.666/1993, a modalidade convite...</p>",
		)

	def test_codex_cli_oauth_adapter_runs_read_only_without_api_key_and_parses_schema(self):
		settings = types.SimpleNamespace(
			ai_backend="Codex CLI (OAuth)",
			ai_codex_model="gpt-5.4",
			ai_codex_binary="",
			ai_timeout=60,
		)
		captured = {}

		def fake_run(cmd, input=None, capture_output=False, text=False, timeout=None, env=None, cwd=None):
			captured["cmd"] = cmd
			captured["env"] = env
			out_idx = cmd.index("-o") + 1
			out_file = cmd[out_idx]
			with open(out_file, "w", encoding="utf-8") as fh:
				fh.write(json.dumps({
					"difficulty_stars": 4,
					"difficulty_label": "Difícil",
					"reason": "Exige domínio aprofundado do princípio constitucional.",
					"learning_objective": "Aplicar o princípio ao caso concreto.",
					"topics": ["Princípios"],
				}))
			return types.SimpleNamespace(returncode=0, stdout="", stderr="")

		with patch.object(self.module, "_resolve_codex_binary", return_value="/usr/local/bin/codex"), patch.dict(
			self.module.os.environ, {"OPENAI_API_KEY": "should-be-stripped"}, clear=False
		), patch.object(self.module.subprocess, "run", side_effect=fake_run):
			adapter = self.module.get_ai_adapter(settings)
			self.assertIsInstance(adapter, self.module.CodexCLIAdapter)
			result = adapter.enrich(self.question())

		self.assertEqual(result["difficulty_stars"], 4)
		self.assertEqual(result["model"], "gpt-5.4")
		self.assertIn("--ephemeral", captured["cmd"])
		self.assertIn("--sandbox", captured["cmd"])
		self.assertIn("read-only", captured["cmd"])
		self.assertIn("--output-schema", captured["cmd"])
		self.assertNotIn("OPENAI_API_KEY", captured["env"])

	def test_codex_login_status_and_healthcheck(self):
		settings = types.SimpleNamespace(
			ai_backend="Codex CLI (OAuth)",
			ai_codex_model="",
			ai_codex_binary="",
		)
		ok_proc = types.SimpleNamespace(returncode=0, stdout="Logged in using ChatGPT", stderr="")
		with patch.object(self.module, "_resolve_codex_binary", return_value="/usr/local/bin/codex"), patch.object(
			self.module.subprocess, "run", return_value=ok_proc
		):
			status = self.module.test_ai_connection(settings)
		self.assertTrue(status["ok"])
		self.assertTrue(status["authenticated"])
		self.assertEqual(status["backend"], "Codex CLI (OAuth)")

	def test_friendly_title_and_lossless_option_formatting_guardrail(self):
		from trivia_sync.integrations.lms_questions import (
			apply_formatted_options_to_lms_question,
			sync_lms_question_title,
		)

		class FakePresentationDoc:
			def __init__(self):
				self.name = "QTS-2026-00203"
				self.trivia_qcode = "EX-C1FD3A-Q45"
				self.question = "<p>O município de Pássaros da Mata repassou ao RPPS...</p>"
				self.trivia_title = ""
				self.option_1 = "D - Caixa e Equivalentes de Caixa R$ 189.550,00 C - Variação Patrimonial Aumentativa R$ 189.550,00"
				self.option_2 = "D - Controle da Execução R$ 189.550,00 C - Receita Realizada R$ 189.550,00"
				self.is_correct_1 = 1
				self.is_correct_2 = 0
				for i in range(3, 11):
					setattr(self, f"option_{i}", "")
					setattr(self, f"is_correct_{i}", 0)
				for i in range(1, 11):
					setattr(self, f"explanation_{i}", "")

			def set(self, field, value):
				setattr(self, field, value)

		doc = FakePresentationDoc()
		# Valid aesthetic-only formatting for A, invalid text change for B (changed amount)
		updated = apply_formatted_options_to_lms_question(
			doc,
			{
				"A": "<strong>D -</strong> Caixa e Equivalentes de Caixa R$ 189.550,00<br><strong>C -</strong> Variação Patrimonial Aumentativa R$ 189.550,00",
				"B": "<strong>D -</strong> Controle da Execução R$ 189.000,00<br><strong>C -</strong> Receita Realizada R$ 189.000,00",
			},
		)
		self.assertEqual(updated, 1)
		self.assertIn("<strong>D -</strong>", doc.option_1)
		# Option B must remain 100% untouched because a number was altered!
		self.assertEqual(doc.option_2, "D - Controle da Execução R$ 189.550,00 C - Receita Realizada R$ 189.550,00")

		# Friendly title generated by Athena is preserved by sync_lms_question_title
		self.module._apply_presentation_fields(
			doc,
			{"friendly_title": "PCASP · Registro contábil de contribuição patronal ao RPPS (FCC 2015)"},
		)
		sync_lms_question_title(doc)
		self.assertEqual(doc.trivia_title, "PCASP · Registro contábil de contribuição patronal ao RPPS (FCC 2015)")

	def test_athena_full_enrichment_covers_specific_only_verification(self):
		messages, schema, _letters = self.module._build_full_enrich_messages(
			{
				"qcode": "Q-ESP-1",
				"enunciado": "Nos termos do Regimento Interno do TCU, compete ao Plenário:",
				"options": {"A": "Julgar contas", "B": "Editar decretos"},
				"correct_option": "A",
				"orgao": "TCU",
				"specific_only": True,
			}
		)
		self.assertIn("is_specific_only", schema["properties"])
		self.assertIn("specific_orgao", schema["properties"])
		self.assertIn("specific_reason", schema["properties"])
		self.assertIn("is_specific_only", schema["required"])
		payload = json.loads(messages[1]["content"])
		self.assertEqual(payload["orgao"], "TCU")
		self.assertTrue(payload["especifica"])

		doc_new = types.SimpleNamespace(trivia_specific_only=0, trivia_orgao="")
		self.module._apply_specific_fields(
			doc_new,
			{"is_specific_only": True, "specific_orgao": "Tribunal de Contas da União"},
		)
		self.assertEqual(doc_new.trivia_specific_only, 1)
		self.assertEqual(doc_new.trivia_orgao, "Tribunal de Contas da União")

		doc_existing_org = types.SimpleNamespace(trivia_specific_only=0, trivia_orgao="TCU")
		self.module._apply_specific_fields(
			doc_existing_org,
			{"is_specific_only": True, "specific_orgao": "Outro Nome"},
		)
		self.assertEqual(doc_existing_org.trivia_specific_only, 1)
		self.assertEqual(doc_existing_org.trivia_orgao, "TCU")

	def test_grounded_review_applies_specific_scope_after_approval(self):
		from trivia_sync.integrations import athena_research

		frappe = self.module.frappe
		settings = types.SimpleNamespace(ai_enabled=1, ai_legal_research_enabled=1)
		snapshot = {"id": "snapshot", "digest": "digest", "status": "ready", "sources": []}
		decision = {"correct_options": ["A"], "legal_claims": []}
		for specific, question in (
			(True, "Segundo a Lei Municipal nº 870/90, qual é o prazo para a posse?"),
			(False, "Segundo o PCASP, como se classifica essa conta?"),
		):
			with self.subTest(specific=specific):
				doc = types.SimpleNamespace(
					name="Q-ESP",
					question=question,
					option_1="Opção A",
					option_2="Opção B",
					trivia_orgao="Prefeitura",
					trivia_cargo="Contador",
					trivia_specific_only=0,
					save=Mock(),
				)
				doc.set = lambda field, value: setattr(doc, field, value)
				draft = {
					"difficulty_stars": 3,
					"reason": "Justificativa da dificuldade.",
					"learning_objective": "Aplicar a regra.",
					"topics": [],
					"general_explanation": "Explicação verificada.",
					"option_explanations": {"A": "Correta.", "B": "Incorreta."},
					"legal_claims": [],
					"is_specific_only": specific,
					"specific_orgao": "Prefeitura" if specific else "",
					"specific_reason": "A resposta depende do prazo da Lei Municipal nº 870/90."
					if specific
					else "",
				}
				cache = Mock()
				entries = {}
				cache.set_value.side_effect = lambda key, value, **kwargs: entries.update({key: value})
				cache.get_value.side_effect = entries.get
				with (
					patch.multiple(
						frappe,
						create=True,
						get_single=Mock(return_value=settings),
						get_doc=Mock(return_value=doc),
						only_for=Mock(),
						cache=lambda: cache,
						session=types.SimpleNamespace(user="editor"),
						utils=types.SimpleNamespace(now_datetime=lambda: "now"),
					),
					patch.object(
						frappe.db,
						"after_commit",
						types.SimpleNamespace(add=lambda callback: callback()),
						create=True,
					),
					patch.object(self.module, "_grounded_question_decision", return_value=decision),
					patch.object(self.module, "_safe_apply_ai_topics"),
					patch.object(athena_research, "research", return_value=snapshot),
					patch.object(athena_research, "grounded_json", return_value=draft) as generate,
					patch.object(athena_research, "load_snapshot", return_value=snapshot),
					patch.object(athena_research, "record_review_evidence", return_value={"id": "evidence"}),
				):
					payload = self.module._question_payload(doc)
					proposal = self.module._grounded_question_proposal(
						doc,
						settings,
						types.SimpleNamespace(model="test-model"),
						payload,
						include_knowledge=False,
					)
					doc.save.assert_not_called()
					self.module.apply_question_ai_review(doc.name, proposal_id=proposal["proposal_id"])
				self.assertEqual(doc.trivia_specific_only, int(specific))
				self.assertEqual(doc.trivia_orgao, "Prefeitura")
				self.assertIs(proposal["is_specific_only"], specific)
				self.assertEqual(proposal["specific_reason"], draft["specific_reason"])
				self.assertEqual(json.loads(generate.call_args.args[1][1]["content"])["cargo"], "Contador")

	def test_transient_503_detection_and_retry(self):
		class ServiceUnavailableError(Exception):
			status_code = 503

		self.assertTrue(
			self.module._is_transient_provider_error(ServiceUnavailableError("high demand"))
		)
		self.assertFalse(
			self.module._is_transient_provider_error(ValueError("bad schema"))
		)

	def test_omniroute_adapter_discovers_models_and_runs_without_key(self):
		settings = types.SimpleNamespace(
			ai_backend="OmniRoute",
			ai_omniroute_base_url="http://127.0.0.1:20128/v1",
			ai_omniroute_api_key="",
			ai_omniroute_model="",
			ai_timeout=30,
		)

		def fake_get(url, headers=None, timeout=None):
			self.assertEqual(url, "http://127.0.0.1:20128/v1/models")
			self.assertNotIn("Authorization", headers or {})
			return types.SimpleNamespace(
				raise_for_status=lambda: None,
				json=lambda: {"data": [{"id": "omni/gemini-flash"}, {"id": "omni/gpt-5"}]},
			)

		def fake_post(url, headers=None, json=None, timeout=None):
			self.assertEqual(url, "http://127.0.0.1:20128/v1/chat/completions")
			self.assertEqual(json["model"], "omni/gemini-flash")
			return types.SimpleNamespace(
				status_code=200,
				raise_for_status=lambda: None,
				json=lambda: {"choices": [{"message": {"content": '{"ok": true}'}}]},
			)

		with patch.object(self.module.requests, "get", side_effect=fake_get, create=True), patch.object(
			self.module.requests, "post", side_effect=fake_post
		):
			adapter = self.module.get_ai_adapter(settings)
			self.assertIsInstance(adapter, self.module.OmniRouteAdapter)
			self.assertEqual(adapter.model, "omni/gemini-flash")
			result = adapter._chat_json(
				[{"role": "user", "content": "ping"}],
				"ai_healthcheck",
				{"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
				64,
			)
			self.assertTrue(result["ok"])

	def test_enqueue_question_full_analysis_uses_consecutive_jobs(self):
		enqueued = []

		def fake_enqueue(method, **kwargs):
			enqueued.append((method, kwargs))
			return types.SimpleNamespace(id=f"job-{len(enqueued)}")

		settings = types.SimpleNamespace(ai_enabled=1)
		doc = types.SimpleNamespace(
			name="Q-SEQ-1",
			question="<p>Enunciado</p>",
			option_1="A",
			option_2="B",
			is_correct_1=1,
			is_correct_2=0,
			trivia_answer_key_pending=0,
			save=lambda **kw: None,
		)
		doc.set = lambda k, v: setattr(doc, k, v)
		fake_adapter = types.SimpleNamespace(
			enrich_full=lambda p: {
				"difficulty_stars": 3,
				"difficulty_label": "Intermediária",
				"reason": "Ok",
				"learning_objective": "Objetivo",
				"topics": ["Tema"],
				"general_explanation": "Explicação",
				"suggested_materia": "Direito",
				"suggested_assunto": "Tema",
				"friendly_title": "Título amigável da questão",
				"formatted_options": {"A": "A", "B": "B"},
				"is_deprecated": False,
				"is_specific_only": False,
				"option_explanations": {"A": "Correta", "B": "Errada"},
				"evidence_limitations": "",
				"model": "test-model",
			}
		)
		with patch.object(self.module.frappe, "enqueue", side_effect=fake_enqueue, create=True), patch.object(
			self.module.frappe, "get_single", return_value=settings
		), patch.object(
			self.module.frappe, "get_doc", return_value=doc
		), patch.object(
			self.module, "get_ai_adapter", return_value=fake_adapter
		), patch.object(
			self.module, "_safe_apply_ai_topics", return_value={}
		):
			queued = self.module.enqueue_question_full_analysis("Q-SEQ-1")
			self.assertEqual(queued["status"], "queued")
			self.assertEqual(queued["mode"], "consecutive_jobs")
			self.assertEqual(enqueued[0][0], "trivia_sync.integrations.ai_enricher.enrich_question_core_stage")
			self.assertTrue(enqueued[0][1]["chain_knowledge"])

			self.module.enrich_question_core_stage("Q-SEQ-1", chain_knowledge=True)
			self.assertEqual(len(enqueued), 2)
			self.assertEqual(enqueued[1][0], "trivia_sync.integrations.ai_enricher.enrich_question_knowledge_stage")

	def test_codex_binary_resolves_app_node_modules_and_persistent_codex_home(self):
		from pathlib import Path
		import tempfile
		with tempfile.TemporaryDirectory() as tmp:
			app_root = Path(tmp) / "trivia_sync"
			bin_path = app_root / "node_modules" / ".bin" / "codex"
			bin_path.parent.mkdir(parents=True)
			bin_path.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
			bin_path.chmod(0o755)

			site_codex = Path(tmp) / "sites" / "test.local" / "private" / "codex"
			fake_home = Path(tmp) / "empty_home"
			fake_home.mkdir()

			clean_env = {k: v for k, v in self.module.os.environ.items() if k != "CODEX_HOME"}
			with patch.dict(self.module.os.environ, clean_env, clear=True), patch.object(
				self.module, "_trivia_app_root", return_value=app_root
			), patch.object(
				self.module.shutil, "which", return_value=None
			), patch.object(
				self.module.Path, "home", return_value=fake_home
			), patch.object(
				self.module.frappe, "get_site_path", return_value=str(site_codex), create=True
			):
				resolved = self.module._resolve_codex_binary()
				self.assertEqual(resolved, str(bin_path))
				env = self.module._codex_env(resolved)
				self.assertEqual(env.get("CODEX_HOME"), str(site_codex))
				self.assertTrue(site_codex.is_dir())


if __name__ == "__main__":
	unittest.main()
