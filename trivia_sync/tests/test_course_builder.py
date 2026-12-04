import importlib
import json
import sys
import types
import unittest
from unittest.mock import patch


class FakeSettings:
	ai_enabled = 1
	ai_backend = "Frappe Flow"


class FakeCache:
	def __init__(self):
		self.data = {}

	def get_value(self, key):
		return self.data.get(key)

	def set_value(self, key, val, expires_in_sec=None):
		self.data[key] = val

	def delete_value(self, key):
		self.data.pop(key, None)


class TestAthenaCourseBuilder(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		frappe = sys.modules.setdefault("frappe", types.SimpleNamespace())
		frappe.ValidationError = ValueError
		frappe.throw = lambda msg, exc=None: (_ for _ in ()).throw((exc or ValueError)(msg))
		frappe.only_for = lambda roles: None
		frappe.session = types.SimpleNamespace(user="professor@example.com")
		frappe.local = types.SimpleNamespace(site=None)
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: "2026-11-27 16:45:00", sanitize_html=lambda s: s)
		frappe.log_error = lambda *a, **k: None
		frappe.generate_hash = lambda length=6: "abc123"
		if "requests" not in sys.modules:
			sys.modules["requests"] = types.SimpleNamespace(post=None, RequestException=Exception)
		cls.module = importlib.import_module("trivia_sync.integrations.course_builder")

	def _seed_question(self):
		doc = types.SimpleNamespace(
			name="QTS-2026-00213",
			trivia_qcode="EX-PREV-Q55",
			trivia_title="RPPS · Cálculo da pensão por morte na Lei 10.887/2004",
			question="<p>Hortênsia é servidora pública efetiva.</p>",
			option_1="Integralidade",
			option_2="Teto do RGPS + 70% do excedente",
			is_correct_1=0,
			is_correct_2=1,
			explanation_1="",
			explanation_2="",
			trivia_materia="Direito Previdenciário",
			trivia_assunto="Pensão por morte",
			trivia_banca="FCC",
			trivia_ano=2024,
			trivia_subject_link="SUB-PREV",
			trivia_topic_link="TOP-PENSAO",
			trivia_answer_key_pending=0,
			trivia_status="Ready",
			trivia_deprecated=0,
			trivia_deprecated_law="",
			trivia_replacement_law="",
			trivia_deprecation_note="",
			trivia_general_explanation="<p>Anotação didática do professor sobre o art. 2º.</p>",
			trivia_knowledge_pages=[],
			marks=2,
			type="Choices",
		)
		for i in range(3, 11):
			setattr(doc, f"option_{i}", "")
			setattr(doc, f"is_correct_{i}", 0)
			setattr(doc, f"explanation_{i}", "")
		return doc

	def test_depth_changes_objective_not_course_size_limits(self):
		limits = self.module.COURSE_LIMITS
		self.assertEqual(limits["chapters"], (1, 4))
		self.assertEqual(limits["lessons_per_chapter"], (1, 6))
		self.assertEqual(limits["total_lessons"], (1, 12))
		prompts = {
			level: self.module._build_course_blueprint_messages({}, level)[0][0]["content"]
			for level in ("mais", "180", "360")
		}
		self.assertIn("reconhecimento e compreensão", prompts["mais"].lower())
		self.assertIn("aplicação e raciocínio", prompts["180"].lower())
		self.assertIn("fundamentos, limites", prompts["360"].lower())
		self.assertTrue(all("não o nível escolhido" in prompt.lower() for prompt in prompts.values()))

	def test_lesson_validator_accepts_concise_teaching_and_rejects_answer_leaks(self):
		concise = {"html_content": "<p>Divida o total pelo número de parcelas iguais.</p>", "summary": "Divisão em partes iguais."}
		self.assertIsNone(self.module._validate_lesson(concise))
		leaking = {"html_content": "<p>O gabarito é a alternativa A.</p>", "summary": "Explicação."}
		self.assertIn("gabarito", self.module._validate_lesson(leaking))
		leaking["html_content"] = "<p>A alternativa H é a correta.</p>"
		self.assertIn("alternativa H", self.module._validate_lesson(leaking))

	def test_course_context_filters_linked_knowledge_to_published_pages(self):
		frappe = self.module.frappe
		captured = []
		seed = types.SimpleNamespace(trivia_knowledge_pages=[types.SimpleNamespace(knowledge_page="KP-1")])

		def fake_get_all(doctype, filters=None, **kwargs):
			captured.append((doctype, filters))
			return []

		with patch.object(frappe, "get_all", side_effect=fake_get_all, create=True):
			self.module._gather_knowledge_context(seed_doc=seed)

		self.assertEqual(captured[0][0], "Trivia Knowledge Page")
		self.assertEqual(captured[0][1]["status"], "Published")

	def test_course_plan_keeps_answer_discussion_out_of_public_copy(self):
		plan = {
			"learning_outcome": "Aplicar percentuais sucessivos.",
			"course_description": "Aprenda a conferir o gabarito da questão-base.",
			"chapters": [{"lessons": [{
				"title": "Base de cálculo", "objective": "Identificar a segunda base.", "key_points": ["A alternativa A é a correta."],
			}]}],
		}
		self.assertIn("gabarito", self.module._validate_generated_blueprint(plan))
		plan["course_description"] = "Aprenda a identificar a base de cada percentual."
		self.assertIsNone(self.module._validate_generated_blueprint(plan))

	def test_seed_evidence_survives_from_planner_to_writer(self):
		seed = self._seed_question()
		seed.trivia_texto_apoio = "SUP-1"
		seed.trivia_ai_learning_objective = "Aplicar a regra ao caso concreto."
		with patch.object(self.module.frappe, "db", types.SimpleNamespace(get_value=lambda *args: "A regra do caso consta neste trecho."), create=True):
			context = self.module._pedagogical_context(seed, "", False)
		item = context["questao_referencia"]
		self.assertEqual(item["texto_apoio"], "A regra do caso consta neste trecho.")
		self.assertEqual(item["objetivo_de_aprendizagem"], seed.trivia_ai_learning_objective)
		self.assertEqual(item["alternativas"]["A"], "Integralidade")
		self.assertNotIn("comentario_do_professor", context)

	def test_plan_retries_duplicate_objectives_and_keeps_empty_quiz_selection(self):
		seed = self._seed_question()
		frappe = self.module.frappe
		duplicate = {"title": "Aula repetida", "objective": "Aplicar a regra.", "key_points": []}
		base = {
			"course_title": "Curso de teste", "learning_outcome": "Aplicar a regra.", "source_limitations": "",
			"recommended_question_names": [],
		}
		bad_plan = {**base, "chapters": [{"title": "Capítulo", "lessons": [duplicate, dict(duplicate)]}]}
		good_plan = {**base, "chapters": [{"title": "Capítulo", "lessons": [{**duplicate, "retrieval": "Resolver um caso novo."}]}]}
		adapter = types.SimpleNamespace(model="test", _chat_json=lambda *args: next(responses))
		responses = iter([bad_plan, good_plan])
		with patch.object(frappe, "db", types.SimpleNamespace(exists=lambda *args: True), create=True), patch.object(
			frappe, "get_doc", return_value=seed, create=True
		), patch.object(frappe, "get_single", return_value=FakeSettings(), create=True), patch.object(
			self.module, "_find_related_bank_questions", return_value=[{"name": seed.name, "qcode": "Q-1", "title": "Item", "enunciado": "Enunciado", "materia": "", "assunto": "", "learning_objective": ""}]
		), patch.object(self.module, "get_ai_adapter", return_value=adapter):
			result = self.module.plan_course_blueprint(seed_question=seed.name, use_teacher_materials=False)
		self.assertEqual(result["blueprint"]["recommended_question_names"], [])
		self.assertEqual(len(result["blueprint"]["chapters"][0]["lessons"]), 1)

	def test_plan_course_blueprint_respects_teacher_materials_toggle_and_filters_question_ids(self):
		seed = self._seed_question()
		frappe = self.module.frappe
		frappe.get_single = lambda name: FakeSettings()
		frappe.db = types.SimpleNamespace(exists=lambda dt, name=None: name == seed.name)
		frappe.get_doc = lambda dt, name: seed
		frappe.get_all = lambda dt, filters=None, **kw: [
			{
				"name": "QTS-2026-00214",
				"trivia_qcode": "EX-PREV-Q56",
				"trivia_title": "RPPS · Aposentadoria voluntária",
				"question": "<p>Outra questão pronta.</p>",
				"trivia_materia": "Direito Previdenciário",
				"trivia_assunto": "Pensão por morte",
				"trivia_ai_learning_objective": "Aplicar o cálculo do benefício em caso de servidor ativo.",
				"trivia_banca": "FCC",
				"trivia_ano": 2024,
				"trivia_deprecated": 0,
			}
		] if dt == "LMS Question" else []

		seen_prompts = []
		seen_instructions = []

		class FakeAdapter:
			model = "athena-test"

			def _chat_json(self, messages, schema_name, schema, max_tokens):
				seen_prompts.append(messages[-1]["content"])
				seen_instructions.append(messages[0]["content"])
				return {
					"course_title": "Pensão por Morte no RPPS (Lei 10.887/2004)",
					"short_introduction": "Domine o cálculo da pensão por morte de servidores ativos e inativos.",
					"course_description": "<p>Curso completo sobre o art. 2º da Lei 10.887/2004.</p>",
					"learning_outcome": "Calcular a pensão conforme o regime do caso.",
					"source_limitations": "",
					"chapters": [
						{
							"title": "Fundamentos e Regra de Cálculo",
							"description": "Base constitucional e legal",
							"lessons": [
								{
									"title": "Servidor ativo vs. aposentado",
									"objective": "Distinguir os incisos I e II do art. 2º",
									"key_points": ["Teto do RGPS", "Parcela de 70%"],
									"retrieval": "",
								}
							],
						}
					],
					"quiz_title": "Simulado · Pensão por Morte",
					"recommended_question_names": ["QTS-2026-00213", "HALLUCINATED-ID", "QTS-2026-00214"],
				}

		with patch.object(self.module, "get_ai_adapter", return_value=FakeAdapter()):
			res_with = self.module.plan_course_blueprint(seed_question=seed.name, use_teacher_materials=True)
			res_without = self.module.plan_course_blueprint(seed_question=seed.name, use_teacher_materials=False)

		self.assertIn("Anotação didática do professor", seen_prompts[0])
		self.assertNotIn("Anotação didática do professor", seen_prompts[1])
		self.assertIn("Aplicar o cálculo do benefício em caso de servidor ativo", seen_prompts[0])
		self.assertIn("objetivos de aprendizagem das questões", seen_instructions[0])
		self.assertIn("evite itens redundantes", seen_instructions[0])
		self.assertEqual(
			res_with["blueprint"]["recommended_question_names"],
			["QTS-2026-00213", "QTS-2026-00214"],
		)

	def test_themed_course_uses_the_same_methodology_snapshot_in_both_stages(self):
		frappe = self.module.frappe
		snapshots = {}
		cache = types.SimpleNamespace(
			set_value=lambda key, value, **kw: snapshots.__setitem__(key, value),
			get_value=snapshots.get,
		)
		identity = {"theme": "THEME", "level": "180", "methodology": "METHOD", "methodology_text": "instruções originais"}
		blueprint = {"course_title": "Controle Externo", "chapters": [
			{"title": "Conceitos", "lessons": [{"title": "Introdução"}]},
		]}
		with patch.object(frappe, "cache", return_value=cache, create=True), patch.object(
			frappe, "get_single", return_value=types.SimpleNamespace(ai_enabled=1),
		), patch.object(self.module, "resolve_course_identity", return_value=identity, create=True), patch.object(
			self.module, "_draft_course_blueprint", return_value={"blueprint": blueprint}
		) as draft:
			plan = self.module.plan_course_blueprint(prompt="Controle externo", theme="THEME")
			params = self.module._prepare_params(
				blueprint, None, None, "Controle externo", "180", "METHOD", True, True, frappe.session.user,
				theme="THEME", plan_token=plan["plan_token"],
			)
		self.assertEqual(draft.call_args.kwargs["methodology_text"], "instruções originais")
		self.assertEqual(params["methodology_text"], "instruções originais")
		self.assertEqual(params["theme"], "THEME")

	def test_themed_course_duplicate_guard_checks_slot_instead_of_display_title(self):
		frappe = self.module.frappe
		params = {
			"theme": "THEME", "level": "360", "blueprint": {"course_title": "Mesmo título"},
			"target_course": None, "fingerprint": "abc",
		}
		db = types.SimpleNamespace(get_value=lambda *a: None, exists=lambda *a: self.fail("unexpected title check"))
		with patch.object(frappe, "db", db), patch.object(
			frappe, "cache", return_value=types.SimpleNamespace(get_value=lambda key: None), create=True,
		):
			self.module._guard_duplicates(params, force=False)
			db.get_value = lambda *a: "EXISTING-360"
			with self.assertRaisesRegex(Exception, "EXISTING-360"):
				self.module._guard_duplicates(params, force=True)

	def test_course_pilot_queues_legal_blueprint_for_durable_research(self):
		frappe = self.module.frappe
		settings = types.SimpleNamespace(ai_enabled=1, ai_legal_research_enabled=1)
		with patch.object(frappe, "get_single", return_value=settings, create=True), patch.object(
			self.module, "_new_run", return_value="RUN-PLAN"
		) as new_run, patch.object(
			self.module, "dispatch_background_job", return_value={"executor": "rq"},
		) as dispatch:
			result = self.module.plan_course_blueprint(
				prompt="Compare a Lei nº 8.112 em 2001 e 2024.", jurisdiction="federal",
				reference_date="2001-01-01", comparison_date="2024-01-01",
			)
		self.assertEqual(result["run"], "RUN-PLAN")
		params = new_run.call_args.kwargs["parameters"]
		self.assertEqual(params["course_phase"], "plan")
		self.assertEqual(params["research_options"]["comparison_date"], "2024-01-01")
		self.assertEqual(dispatch.call_args.kwargs["queue"], "long")

	def test_course_plan_keeps_raw_manual_source_out_of_run_parameters(self):
		frappe = self.module.frappe
		settings = types.SimpleNamespace(ai_enabled=1, ai_legal_research_enabled=1)
		manual = [{"url": "https://normas.leg.br/", "text": "Trecho privado", "file": "FILE-ID"}]
		with patch.object(frappe, "get_single", return_value=settings, create=True), patch.object(
			self.module.athena_research, "_save_snapshot", return_value={"id": "PRIVATE-INPUTS"},
		) as save_private, patch.object(
			self.module, "_new_run", return_value="PLAN-2",
		) as create_run, patch.object(self.module, "_dispatch_course_plan"):
			self.module.plan_course_blueprint(prompt="Direito constitucional", manual_sources=manual)
		params = create_run.call_args.kwargs["parameters"]
		self.assertNotIn("Trecho privado", json.dumps(params))
		self.assertNotIn("FILE-ID", json.dumps(params))
		self.assertEqual(params["manual_sources_id"], "PRIVATE-INPUTS")
		self.assertEqual(save_private.call_args.args[-1]["manual_sources"], manual)

	def test_course_rolls_back_materialization_before_recording_post_write_failure(self):
		frappe = self.module.frappe
		check = []
		def materialize(*args, **kwargs):
			check.append("materialized")
			return {"course_name": "COURSE-NEW", "records": 3}
		db = types.SimpleNamespace(
			set_value=lambda *args, **kwargs: None, commit=lambda: None, rollback=lambda: check.append("rolled back"),
		)
		params = {
			"blueprint": {"chapters": [{"lessons": [{"title": "Aula 1"}]}]},
			"prompt": "Matemática", "level": "180",
		}
		with patch.multiple(
			frappe, db=db, cache=FakeCache, get_single=lambda name: FakeSettings(), create=True,
		), patch.multiple(
			self.module, _load_methodology=lambda name: "", _progress=lambda *args: None,
			_pedagogical_context=lambda *args: {}, load_run_checkpoint=lambda *args: {},
			save_run_checkpoint=lambda *args, **kwargs: None,
			record_run_outcome_on_failure=lambda *args, **kwargs: check.append("recorded failure"),
			_materialize_course=materialize,
		), patch.object(
			self.module, "get_ai_adapter", return_value=types.SimpleNamespace(model="test"),
		), patch.object(
			self.module, "_chat_json_retry", return_value={"html_content": "<p>Conteúdo</p>", "summary": "Resumo"},
		), patch.object(
			self.module, "clear_run_checkpoint_on_complete", side_effect=RuntimeError("status update failed"),
		), self.assertRaisesRegex(RuntimeError, "status update failed"):
			self.module._execute_course_build("RUN-ROLLBACK", params)
		self.assertEqual(check, ["materialized", "rolled back", "recorded failure"])

	def test_course_materialization_keeps_edited_blueprint_when_evidence_is_missing(self):
		frappe = self.module.frappe
		lesson = {"title": "Competências legais", "objective": "Comparar âmbitos"}
		blueprint = {"chapters": [{"title": "Direito Administrativo", "lessons": [lesson]}]}
		params = {"blueprint": blueprint, "level": "180", "prompt": "Lei 8.112", "research_run": "RUN-PLAN"}
		snapshot = {"id": "EVIDENCE-1", "status": "ready"}
		settings = types.SimpleNamespace(ai_enabled=1, ai_legal_research_enabled=1)
		meta = types.SimpleNamespace(has_field=lambda field: True)
		db = types.SimpleNamespace(set_value=lambda *args, **kwargs: None, commit=lambda: None)
		with patch.multiple(
			frappe, db=db, cache=FakeCache, get_single=lambda name: settings, get_meta=lambda name: meta, create=True,
		), patch.multiple(
			self.module, _load_methodology=lambda name: "", _progress=lambda *args: None,
			_pedagogical_context=lambda *args: {}, _course_evidence=lambda *args: snapshot,
		), patch.object(self.module, "get_ai_adapter", return_value=object()), patch.object(
			self.module, "_verify_course_plan", return_value=["Competências legais. Falta fonte aplicável."]
		) as verify, patch.object(self.module, "_materialize_course") as materialize:
			result = self.module._execute_course_build("RUN-MATERIALIZE", params)
		self.assertEqual(result["status"], "Blocked")
		self.assertEqual(params["blueprint"], blueprint)
		self.assertEqual(params["gaps"], result["gaps"])
		verify.assert_called_once()
		materialize.assert_not_called()

	def test_course_checkpoint_keeps_review_id_and_stores_exact_quote_privately(self):
		frappe = self.module.frappe
		blueprint = {"chapters": [{"title": "Direito", "lessons": [{"title": "Competências"}]}]}
		params = {"blueprint": blueprint, "level": "180", "prompt": "Lei", "owner_user": "professor@example.com"}
		snapshot = {"id": "EVIDENCE-1", "digest": "research-digest", "status": "ready", "sources": []}
		claims = [{"source_id": "F1", "claim": "Competência", "quote": "Trecho exato de origem"}]
		writer = {"html_content": "<p>Conteúdo didático.</p>", "summary": "Resumo.", "legal_claims": claims}
		settings = types.SimpleNamespace(ai_enabled=1, ai_legal_research_enabled=1)
		meta = types.SimpleNamespace(has_field=lambda field: True)
		db = types.SimpleNamespace(set_value=lambda *args, **kwargs: None, commit=lambda: None)
		with patch.multiple(
			frappe, db=db, cache=FakeCache, get_single=lambda name: settings, get_meta=lambda name: meta, create=True,
		), patch.multiple(
			self.module, _load_methodology=lambda name: "", _progress=lambda *args: None,
			_pedagogical_context=lambda *args: {}, _course_evidence=lambda *args: snapshot,
			_verify_course_plan=lambda *args: [], load_run_checkpoint=lambda *args: {},
			clear_run_checkpoint_on_complete=lambda *args, **kwargs: None,
		), patch.object(
			self.module, "get_ai_adapter", return_value=types.SimpleNamespace(model="writer"),
		), patch.object(
			self.module.athena_research, "grounded_json", return_value=writer,
		), patch.object(
			self.module.athena_research, "record_review_evidence", return_value={"id": "REVIEW-1", "digest": "review-digest"},
		) as private, patch.object(self.module, "save_run_checkpoint") as checkpoint, patch.object(
			self.module, "_materialize_course", return_value={"course_name": "COURSE-NEW", "records": 3},
		) as materialize:
			self.module._execute_course_build("RUN-PRIVATE", params)
		self.assertEqual(private.call_args.kwargs["claims"], claims)
		persisted = checkpoint.call_args.args[1]
		self.assertNotIn("Trecho exato de origem", json.dumps(persisted))
		self.assertEqual(persisted["lessons"]["0.0"]["review_evidence_id"], "REVIEW-1")
		self.assertEqual(materialize.call_args.args[2]["0.0"]["review_evidence_id"], "REVIEW-1")

	def test_grounded_lesson_must_cite_each_period_and_cannot_emit_its_own_links(self):
		lesson = {"legal_points": [{
			"point": "Períodos do regime", "source_ids": ["F1", "F2"], "reference_dates": ["2001-01-01", "2024-01-01"],
		}]}
		snapshot = {"sources": [
			{"id": "F1", "reference_date": "2001-01-01"}, {"id": "F2", "reference_date": "2024-01-01"},
		]}
		draft = {"html_content": "<p>Compare os requisitos.</p>", "summary": "Comparação.", "legal_claims": [
			{"source_id": "F1"},
		]}
		self.assertIn("Períodos do regime", self.module._validate_grounded_lesson(draft, lesson, snapshot))
		draft["legal_claims"].append({"source_id": "F2"})
		self.assertIsNone(self.module._validate_grounded_lesson(draft, lesson, snapshot))
		draft["html_content"] += '<a href="https://example.org">Nova fonte</a>'
		self.assertIn("links de referência", self.module._validate_grounded_lesson(draft, lesson, snapshot))

	def test_create_course_from_blueprint_builds_draft_course_chapters_lessons_and_quiz(self):
		seed = self._seed_question()
		deprecated_q = self._seed_question()
		deprecated_q.name = "QTS-OLD-8666"
		deprecated_q.trivia_deprecated = 1
		deprecated_q.marks = 3

		pending_q = self._seed_question()
		pending_q.name = "QTS-PENDING"
		pending_q.trivia_answer_key_pending = 1
		questions_db = {doc.name: doc for doc in (seed, deprecated_q, pending_q)}
		created_docs: dict[str, list] = {}
		reloaded_doctypes: list[str] = []
		seq = {"n": 0}
		cache = FakeCache()

		class FakeDoc:
			def __init__(self, doctype):
				seq["n"] += 1
				self.doctype = doctype
				self.name = f"{doctype.upper().replace(' ', '-')}-{seq['n']}"
				self.flags = types.SimpleNamespace(ignore_validate=False)
				self.chapters = []
				self.lessons = []
				self.questions = []
				self.instructors = []
				self.include_in_preview = 0
				self.quiz_id = None
				self.image = None
				self.total_marks = 0

			def reload(self):
				reloaded_doctypes.append(self.doctype)
				return self

			def append(self, table, row):
				getattr(self, table).append(types.SimpleNamespace(**row))

			def insert(self, ignore_permissions=False):
				created_docs.setdefault(self.doctype, []).append(self)
				return self

			def save(self, ignore_permissions=False):
				return self

		frappe = self.module.frappe
		frappe.get_single = lambda name: FakeSettings()
		frappe.new_doc = lambda dt: FakeDoc(dt)
		frappe.cache = lambda: cache
		frappe.db = types.SimpleNamespace(
			exists=lambda dt, name=None: (name in questions_db) if dt == "LMS Question" else False,
			commit=lambda: None,
			savepoint=lambda sp: None,
			rollback=lambda **kw: None,
			set_value=lambda *a, **k: None,
			get_value=lambda *a, **k: None,
		)
		frappe.get_doc = lambda dt, name, **kwargs: questions_db[name]
		frappe.get_all = lambda *a, **k: []

		long_lesson_html = (
			"<h2>Regra do Art. 2º da Lei nº 10.887/2004</h2>"
			"<p>"
			+ (
				"No regime próprio de previdência social, o cálculo histórico da pensão por morte "
				"observa o limite máximo dos benefícios do RGPS acrescido de setenta por cento da parcela "
				"que superar esse teto previdenciário, distinguindo servidores aposentados e em atividade. "
			)
			* 3
			+ "</p>"
		)

		class FakeWriterAdapter:
			model = "athena-writer"

			def _chat_json(self, messages, schema_name, schema, max_tokens):
				return {
					"html_content": long_lesson_html,
					"summary": "Resumo didático completo da aula sobre o art. 2º.",
				}

		blueprint = {
			"course_title": "Curso Pensão por Morte RPPS",
			"short_introduction": "Introdução direta ao curso.",
			"course_description": "<p>Descrição completa.</p>",
			"chapters": [
				{
					"title": "Capítulo 1 · Regra Geral",
					"description": "Conceitos e cálculos",
					"lessons": [
						{"title": "Aula 1 · Teto do RGPS", "objective": "Calcular excedente", "key_points": ["Teto", "70%"]},
						{"title": "Aula 2 · Casos Práticos", "objective": "Resolver questões", "key_points": ["Ativo", "Inativo"]},
					],
				}
			],
			"quiz_title": "Quiz · Pensão por Morte",
			"recommended_question_names": [seed.name, pending_q.name],
		}

		with self.assertRaises(ValueError) as ctx:
			self.module.create_course_from_blueprint(
				blueprint=blueprint,
				seed_question=seed.name,
				level="180",
				include_quiz=True,
				owner_user="professor@example.com",
			)
		self.assertIn(pending_q.name, str(ctx.exception))

		blueprint["recommended_question_names"] = [seed.name, deprecated_q.name]

		identity = {"level": "180", "theme": "TEMA-1", "methodology": None, "methodology_text": ""}
		with patch.object(self.module, "get_ai_adapter", return_value=FakeWriterAdapter()), patch.object(
			self.module, "resolve_course_identity", return_value=identity,
		):
			res = self.module.create_course_from_blueprint(
				blueprint=blueprint,
				seed_question=seed.name,
				level="180",
				theme="TEMA-1",
				include_quiz=True,
				owner_user="professor@example.com",
			)

		self.assertTrue(res["course_created"])
		self.assertEqual(res["chapters_created"], 1)
		self.assertEqual(res["lessons_created"], 3)
		self.assertEqual(res["quiz_questions"], 2)

		course = created_docs["LMS Course"][0]
		self.assertEqual(course.published, 0)
		self.assertEqual(course.instructors[0].instructor, "professor@example.com")
		self.assertEqual(course.image, self.module.DEFAULT_COVER_IMAGE)

		quiz = created_docs["LMS Quiz"][0]
		self.assertEqual([(q.question, q.marks) for q in quiz.questions], [(seed.name, 2), (deprecated_q.name, 0)])
		self.assertEqual(quiz.total_marks, 2)
		self.assertEqual((quiz.show_answers, quiz.max_attempts), (0, 1))

		practice_lesson = created_docs["Course Lesson"][-1]
		self.assertEqual(practice_lesson.quiz_id, quiz.name)
		self.assertIn("LMS Course", reloaded_doctypes)
		self.assertIn("Course Chapter", reloaded_doctypes)

	def test_course_resume_survives_redis_cache_clear_via_mariadb_checkpoint(self):
		seed = self._seed_question()
		cache = FakeCache()
		run_store: dict[str, dict] = {}
		llm_calls = []

		class FakeRunDoc:
			def __init__(self):
				self.name = "RUN-DURABLE-1"
				self.flags = types.SimpleNamespace(ignore_validate=False)
				self.owner = "professor@example.com"

			def insert(self, ignore_permissions=False):
				run_store[self.name] = {
					"name": self.name,
					"owner": self.owner,
					"source": getattr(self, "source", ""),
					"operation": getattr(self, "operation", ""),
					"status": getattr(self, "status", "Queued"),
					"parameters_json": getattr(self, "parameters_json", ""),
					"checkpoint_json": getattr(self, "checkpoint_json", None),
					"checkpoint_summary": getattr(self, "checkpoint_summary", ""),
					"resumable": getattr(self, "resumable", 0),
				}
				return self

		class FakeCourseEntity:
			def __init__(self, doctype):
				self.doctype = doctype
				self.name = f"{doctype}-1"
				self.chapters = []
				self.lessons = []
				self.questions = []
				self.instructors = []
				self.include_in_preview = 0
				self.quiz_id = None
				self.image = None
				self.total_marks = 0

			def reload(self):
				return self

			def append(self, table, row):
				getattr(self, table).append(types.SimpleNamespace(**row))

			def insert(self, ignore_permissions=False):
				return self

			def save(self, ignore_permissions=False):
				return self

		locks = []

		def fake_get_value(dt, name, field, as_dict=False, for_update=False):
			if for_update:
				locks.append(name)
			if dt == "Trivia Sync Run":
				row = run_store.get(name)
				if not row:
					return None
				if isinstance(field, list):
					out = {f: row.get(f) for f in field}
					return types.SimpleNamespace(**out) if as_dict else out
				return row.get(field)
			return None

		def fake_set_value(dt, name, field_or_dict, val=None, **kw):
			if dt == "Trivia Sync Run" and name in run_store:
				if isinstance(field_or_dict, dict):
					run_store[name].update(field_or_dict)
				else:
					run_store[name][field_or_dict] = val

		frappe = self.module.frappe
		frappe.get_single = lambda name: FakeSettings()
		frappe.cache = lambda: cache
		frappe.get_roles = lambda *a: ["System Manager"]
		frappe.new_doc = lambda dt: FakeRunDoc() if dt == "Trivia Sync Run" else FakeCourseEntity(dt)
		frappe.db = types.SimpleNamespace(
			has_column=lambda dt, col: True,
			exists=lambda dt, name=None: (name == seed.name) if dt == "LMS Question" else (name in run_store if dt == "Trivia Sync Run" else False),
			commit=lambda: None,
			savepoint=lambda sp: None,
			rollback=lambda **kw: None,
			get_value=fake_get_value,
			set_value=fake_set_value,
		)
		frappe.get_doc = lambda dt, name: seed
		frappe.get_all = lambda *a, **k: []

		long_html = "<h2>Aula Completa</h2><p>" + ("Conteúdo jurídico aprofundado sem mencionar resposta direta. " * 10) + "</p>"

		class FlakyMaterializeAdapter:
			model = "athena-durable"

			def _chat_json(self, messages, schema_name, schema, max_tokens):
				llm_calls.append(1)
				return {"html_content": long_html, "summary": "Resumo salvo."}

		blueprint = {
			"course_title": "Curso Durável no Banco",
			"short_introduction": "Introdução curta do curso.",
			"course_description": "<p>Descrição longa do curso.</p>",
			"chapters": [
				{
					"title": "Capítulo Único",
					"description": "Base legal",
					"lessons": [
						{"title": "Aula 1", "objective": "Objetivo 1", "key_points": ["A", "B"]},
						{"title": "Aula 2", "objective": "Objetivo 2", "key_points": ["C", "D"]},
					],
				}
			],
			"quiz_title": "Quiz Final",
			"recommended_question_names": [],
		}

		# Attempt 1: Both lessons generate & checkpoint into MariaDB, then _materialize_course fails transiently!
		with patch.object(self.module, "get_ai_adapter", return_value=FlakyMaterializeAdapter()), patch.object(
			self.module, "_materialize_course", side_effect=RuntimeError("Transient DB lock")
		), self.assertRaises(RuntimeError):
			self.module.create_course_from_blueprint(blueprint=blueprint, seed_question=seed.name, include_quiz=False)

		self.assertEqual(len(llm_calls), 2)
		self.assertEqual(run_store["RUN-DURABLE-1"]["status"], "Failed")
		self.assertEqual(run_store["RUN-DURABLE-1"]["resumable"], 1)
		original_checkpoint = run_store["RUN-DURABLE-1"]["checkpoint_json"]

		# Simulate `bench clear-cache` wiping Redis completely!
		cache.data.clear()

		# Attempt 2: Resume from MariaDB checkpoint -> ZERO new LLM calls needed, completes and clears heavy checkpoint!
		dispatched_runs = []
		with patch.object(self.module, "get_ai_adapter", return_value=FlakyMaterializeAdapter()), patch.object(
			self.module,
			"dispatch_background_job",
			side_effect=lambda target, kwargs=None, **rest: (self.module._run_course_job(**kwargs), dispatched_runs.append(1), {"queued": True})[2],
		):
			self.module.resume_course_generation("RUN-DURABLE-1")

		self.assertEqual(len(dispatched_runs), 1)
		self.assertEqual(locks, ["RUN-DURABLE-1"])
		# Still 2 total LLM calls — both lessons were reused from MariaDB checkpoint_json!
		self.assertEqual(len(llm_calls), 2)
		self.assertEqual(run_store["RUN-DURABLE-1"]["status"], "Completed")
		self.assertIsNone(run_store["RUN-DURABLE-1"]["checkpoint_json"])
		self.assertEqual(run_store["RUN-DURABLE-1"]["resumable"], 0)

		run_store["RUN-DURABLE-1"]["checkpoint_json"] = original_checkpoint
		params = self.module.load_run_parameters("RUN-DURABLE-1")
		params["blueprint"]["chapters"][0]["lessons"][0]["objective"] = "Justificar uma decisão em um novo caso."
		with patch.object(self.module, "get_ai_adapter", return_value=FlakyMaterializeAdapter()):
			self.module._execute_course_build("RUN-DURABLE-1", params)
		self.assertEqual(len(llm_calls), 4, "An edited objective invalidates lessons using the old syllabus.")

	def test_rejects_over_limit_blueprints_preserving_draft(self):
		seed = self._seed_question()
		frappe = self.module.frappe
		frappe.db = types.SimpleNamespace(
			exists=lambda dt, name=None: dt == "LMS Question" and name == seed.name,
			get_value=lambda *a, **k: None,
		)

		def _bp(chapters):
			return {
				"course_title": "Curso Limites",
				"short_introduction": "Introdução.",
				"course_description": "<p>Descrição.</p>",
				"chapters": chapters,
				"quiz_title": "Quiz",
				"recommended_question_names": [],
			}

		too_many_chapters = _bp([
			{"title": f"Cap {i}", "description": "Desc", "lessons": [{"title": f"Aula {i}", "objective": f"Obj {i}"}]}
			for i in range(1, 6)
		])
		with self.assertRaises(ValueError) as ctx:
			self.module._prepare_params(too_many_chapters, None, seed.name, "", "180", None, False, False, "prof@example.com")
		self.assertIn("rascunho foi preservado", str(ctx.exception))

		too_many_per_chapter = _bp([
			{
				"title": "Cap 1",
				"description": "Desc",
				"lessons": [{"title": f"Aula {i}", "objective": f"Obj {i}"} for i in range(1, 8)],
			}
		])
		with self.assertRaises(ValueError) as ctx:
			self.module._prepare_params(too_many_per_chapter, None, seed.name, "", "180", None, False, False, "prof@example.com")
		self.assertIn("rascunho foi preservado", str(ctx.exception))

		too_many_total = _bp([
			{
				"title": f"Cap {c}",
				"description": "Desc",
				"lessons": [{"title": f"Aula {c}.{i}", "objective": f"Obj {c}.{i}"} for i in range(1, 6)],
			}
			for c in range(1, 4)
		])
		with self.assertRaises(ValueError) as ctx:
			self.module._prepare_params(too_many_total, None, seed.name, "", "180", None, False, False, "prof@example.com")
		self.assertIn("12 aulas", str(ctx.exception))

	def test_revalidates_quiz_items_before_writing_quiz(self):
		seed = self._seed_question()
		q_item = types.SimpleNamespace(
			name="QTS-FLIP",
			question="Pergunta",
			type="Choices",
			option_1="A",
			option_2="B",
			is_correct_1=1,
			trivia_status="Ready",
			trivia_deprecated=0,
			trivia_answer_key_pending=0,
			marks=1,
		)
		created_quizzes = []
		rollbacks = []
		question_reads = []
		frappe = self.module.frappe
		frappe.db = types.SimpleNamespace(
			exists=lambda dt, name=None: dt == "LMS Question" and name in {seed.name, q_item.name},
			savepoint=lambda name: None,
			rollback=lambda **kw: rollbacks.append(kw.get("save_point")),
			set_value=lambda *a, **k: None,
			get_value=lambda *a, **k: None,
			commit=lambda: None,
		)
		def get_doc(dt, name, *, for_update=False):
			if name == q_item.name:
				question_reads.append(for_update)
			return {seed.name: seed, q_item.name: q_item}[name]

		frappe.get_doc = get_doc
		frappe.get_all = lambda *a, **k: []

		def new_doc(dt):
			doc = types.SimpleNamespace(
				doctype=dt,
				name=f"{dt}-1",
				flags=types.SimpleNamespace(),
				append=lambda *a, **k: None,
				reload=lambda: None,
				save=lambda **k: None,
				insert=lambda **k: created_quizzes.append(dt) if dt == "LMS Quiz" else None,
			)
			return doc

		frappe.new_doc = new_doc

		class FlipWriter:
			model = "athena-writer"

			def _chat_json(self, messages, schema_name, schema, max_tokens):
				q_item.trivia_answer_key_pending = 1
				return {
					"html_content": "<h2>Aula</h2><p>" + ("Conteúdo didático completo sobre o tema. " * 6) + "</p>",
					"summary": "Resumo da aula.",
				}

		blueprint = {
			"course_title": "Curso Revalidação Quiz",
			"short_introduction": "Introdução.",
			"course_description": "<p>Descrição.</p>",
			"chapters": [
				{
					"title": "Cap 1",
					"description": "Desc",
					"lessons": [{"title": "Aula 1", "objective": "Objetivo 1", "key_points": ["Ponto"]}],
				}
			],
			"quiz_title": "Quiz",
			"recommended_question_names": [q_item.name],
		}
		with patch.object(self.module, "get_ai_adapter", return_value=FlipWriter()):
			with self.assertRaises(self.module.UnrecoverableJobError) as ctx:
				self.module.create_course_from_blueprint(
					blueprint=blueprint,
					seed_question=seed.name,
					level="180",
					include_quiz=True,
					owner_user="prof@example.com",
				)
		self.assertIn(q_item.name, str(ctx.exception))
		self.assertEqual(question_reads, [False, True])
		self.assertEqual(created_quizzes, [])
		self.assertTrue(rollbacks)

	def test_quiz_and_lesson_inputs_are_validated_before_generation(self):
		blueprint = {"chapters": [{"lessons": ["Aula"]}]}
		args = (None, None, "", "180", None, False, True, "prof@example.com")
		with self.assertRaisesRegex(ValueError, "estrutura de aula"):
			self.module._prepare_params(blueprint, *args)
		blueprint["chapters"][0]["lessons"] = [{"title": "Aula"}]
		blueprint["recommended_question_names"] = "Q1"
		with self.assertRaisesRegex(ValueError, "lista de identificadores"):
			self.module._prepare_params(blueprint, *args)


if __name__ == "__main__":
	unittest.main()
