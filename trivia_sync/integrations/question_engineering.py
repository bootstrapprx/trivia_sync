"""Private authoring and publication of course-scoped Athena assessments."""

import hashlib
import json
from functools import partial
from html import escape

import frappe
from bs4 import BeautifulSoup

from trivia_sync.integrations import assessment_authoring as authoring
from trivia_sync.integrations import athena_research
from trivia_sync.integrations.ai_enricher import get_ai_adapter
from trivia_sync.integrations.background import dispatch_background_job
from trivia_sync.integrations.course_research import course_research_options
from trivia_sync.integrations.pedagogy import depth_guidance

DOCTYPE = "Trivia Assessment Draft"
ROLES = ("System Manager", "Trivia Editor", "Trivia Reviewer")
JOB_TIMEOUT = 1800
MAX_SOURCE_LENGTH = 100_000
BUSY = ("Planning", "Generating")


def _json(value):
	return frappe.parse_json(value) if isinstance(value, str) else value


def _object_digest(value):
	return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _saved_course(course_name, *, lock=False):
	frappe.only_for(ROLES)
	course = frappe.get_doc("LMS Course", course_name, for_update=lock)
	course.check_permission("write")
	return course


def _require_draft(course):
	if course.published:
		frappe.throw("Vincule avaliações da Athena apenas a cursos em rascunho.")


def _open_draft(name, *, lock=False):
	return frappe.get_doc(DOCTYPE, name, for_update=lock)


def _load(draft):
	return json.loads(draft.data_json)


def _save(draft, data):
	draft.data_json = json.dumps(data, ensure_ascii=False)
	draft.revision = int(draft.revision or 0) + 1
	draft.flags.athena_assessment = True
	draft.save(ignore_permissions=True)


def _check_revision(draft, revision):
	if str(revision) != str(draft.revision):
		frappe.throw("A avaliação mudou. Atualize a revisão antes de continuar.")


def _plain(value):
	document = BeautifulSoup(str(value or ""), "html.parser")
	for node in document(["script", "style", "template"]):
		node.decompose()
	return " ".join(document.get_text(" ", strip=True).split())


def _content_lesson_names(course, *, lock=False):
	chapters = [row.chapter for row in course.chapters if row.chapter]
	if not chapters:
		return set()
	names = frappe.db.get_values("Lesson Reference", {
		"parenttype": "Course Chapter", "parent": ["in", chapters],
	}, "lesson", pluck=True, for_update=lock)
	assessments = frappe.db.get_values(DOCTYPE, {"course": course.name, "lesson": ["is", "set"]},
		"lesson", pluck=True, for_update=lock)
	return set(names) - set(assessments)


def _capture_source(course, names, *, lock=False, check_access=False):
	level = course.get("trivia_course_depth")
	if level not in ("mais", "180", "360"):
		frappe.throw("Defina a profundidade Dioscuri no curso antes de gerar a avaliação.")
	method = course.get("trivia_course_methodology")
	if not set(names) <= _content_lesson_names(course, lock=lock):
		frappe.throw("Selecione aulas de conteúdo que façam parte da ementa do curso de origem.")
	sources = []
	for name in names:
		lesson = frappe.get_doc("Course Lesson", name, for_update=lock)
		if lesson.course != course.name or lesson.get("quiz_id"):
			frappe.throw("Selecione aulas de conteúdo pertencentes ao curso de origem.")
		if check_access:
			lesson.check_permission("read")
		plain = _plain(lesson.body or lesson.get("content"))
		if not plain:
			frappe.throw(f"A aula {name} precisa ter conteúdo textual salvo para servir de fonte.")
		sources.append({
			"name": name, "title": lesson.title, "chapter": lesson.chapter, "text": plain,
			"digest": _object_digest([lesson.body, lesson.get("content")]),
			"evidence_id": lesson.get("trivia_athena_evidence"),
		})
	if sum(len(source["text"]) for source in sources) > MAX_SOURCE_LENGTH:
		frappe.throw("O recorte é muito extenso. Selecione um conjunto menor de aulas.")
	return {
		"course": course.name, "title": course.title, "level": level, "lessons": sources,
		"methodology": method,
		"instructions": frappe.db.get_value("Trivia Methodology", method, "instructions", for_update=lock) if method else None,
	}


def _ensure_source(course, data, *, lock=False):
	source = _capture_source(course, [lesson["name"] for lesson in data["source"]["lessons"]], lock=lock)
	if _object_digest(source) != data["source_digest"]:
		frappe.throw("O material de origem mudou. Crie uma nova avaliação e confirme a revisão da fonte.")


def _can_retry(draft, data):
	if draft.status in ("Failed", "Blocked"):
		return True
	if draft.status == "Review":
		return any(item.get("decision") == "Returned" for item in data["items"])
	if draft.status in BUSY:
		elapsed = (frappe.utils.now_datetime() - frappe.utils.get_datetime(draft.modified)).total_seconds()
		return elapsed >= JOB_TIMEOUT
	return False


def _view(draft, data):
	return {
		"name": draft.name, "status": draft.status, "revision": draft.revision,
		"lessons": [{"name": lesson["name"], "title": lesson["title"]} for lesson in data["source"]["lessons"]],
		"quantity": data["quantity"], "purpose": data["purpose"], "legal": data["legal"],
		**{field: data["research"].get(field) for field in ("jurisdiction", "reference_date", "comparison_date")},
		"matrix": data.get("matrix", []), "items": data.get("items", []),
		"evidence": data.get("evidence", []), "limitations": data.get("limitations", []),
		"quiz": draft.quiz, "lesson": draft.lesson, "run": data.get("run"),
		"source_reviewed": data.get("source_reviewed", False),
		"can_review": draft.status == "Review",
		"can_retry": _can_retry(draft, data),
		"can_materialize": draft.status == "Review" and data.get("source_reviewed", False)
			and not authoring.missing_objectives(data["matrix"], data["items"]),
	}


def _fail(draft, data, status, message):
	draft.status = status
	data["limitations"] = [message]
	_save(draft, data)


def _dispatch(name, revision):
	try:
		dispatch_background_job(
			run_assessment_job, kwargs={"name": name, "revision": revision},
			timeout=JOB_TIMEOUT, job_name=f"athena_assessment_{name}_{revision}",
		)
	except Exception:
		frappe.db.rollback()
		draft = _open_draft(name, lock=True)
		if draft.revision == revision:
			_fail(draft, _load(draft), "Failed", "A fila não recebeu a avaliação. Tente novamente.")
			frappe.db.commit()


def _queue(draft, data, phase):
	draft.status = phase
	data.update(phase=phase, started=False, run=f"{draft.name}:{int(draft.revision or 0) + 1}", limitations=[])
	_save(draft, data)
	frappe.db.after_commit.add(partial(_dispatch, draft.name, draft.revision))
	return _view(draft, data)


@frappe.whitelist()
def get_assessment_workspace(course_name):
	course = _saved_course(course_name)
	names = _content_lesson_names(course)
	lessons = frappe.get_all("Course Lesson", filters={"course": course.name, "name": ["in", sorted(names)]},
		fields=["name", "title", "quiz_id"]) if names else []
	drafts = frappe.get_all(
		DOCTYPE, filters={"course": course.name}, fields=["name", "status", "modified"],
		order_by="modified desc", limit_page_length=30,
	)
	return {"lessons": [{"name": row.name, "title": row.title} for row in lessons if not row.quiz_id], "drafts": drafts}


@frappe.whitelist()
def get_assessment(name):
	draft = _open_draft(name)
	_saved_course(draft.course)
	return _view(draft, _load(draft))


@frappe.whitelist(methods=["POST"])
def create_assessment(
	course_name, lesson_names, purpose, quantity, legal=0, jurisdiction=None,
	reference_date=None, comparison_date=None, manual_sources=None,
):
	course = _saved_course(course_name)
	_require_draft(course)
	names = _json(lesson_names)
	try:
		quantity = _json(quantity)
		legal = _json(legal)
	except ValueError:
		frappe.throw("Informe quantidade e modalidade válidas.")
	if (
		not isinstance(names, list) or not 1 <= len(names) <= 12
		or any(not isinstance(name, str) or not name.strip() for name in names) or len(set(names)) != len(names)
		or purpose not in authoring.PURPOSES or type(quantity) is not int or not 1 <= quantity <= authoring.MAX_ITEMS
		or legal not in (0, 1)
	):
		frappe.throw("Selecione as aulas, a finalidade, a modalidade e uma quantidade de 1 a 15.")
	source = _capture_source(course, names, check_access=True)
	research = {}
	if legal or jurisdiction or reference_date or comparison_date or manual_sources:
		if not reference_date:
			frappe.throw("Informe a data de referência para a pesquisa oficial.")
		try:
			research = course_research_options(jurisdiction, reference_date, comparison_date, manual_sources)
		except (TypeError, ValueError) as exc:
			frappe.throw(str(exc))
	data = {
		"source": source, "source_digest": _object_digest(source), "quantity": quantity, "purpose": purpose,
		"legal": bool(research), "research": research, "requester": frappe.session.user,
	}
	draft = frappe.new_doc(DOCTYPE)
	draft.course = course.name
	draft.status = "Planning"
	# Save before using the generated name as the durable job identity.
	_save(draft, data)
	return _queue(draft, data, "Planning")


@frappe.whitelist(methods=["POST"])
def generate_assessment(name, revision, matrix):
	draft = _open_draft(name, lock=True)
	course = _saved_course(draft.course)
	_require_draft(course)
	_check_revision(draft, revision)
	if draft.status != "Matrix":
		frappe.throw("A avaliação não está aguardando confirmação da matriz.")
	data = _load(draft)
	_ensure_source(course, data)
	try:
		data["matrix"] = authoring.validate_matrix(
			_json(matrix), {lesson["name"] for lesson in data["source"]["lessons"]}, data["quantity"],
		)
	except (TypeError, ValueError) as exc:
		frappe.throw(str(exc))
	return _queue(draft, data, "Generating")


@frappe.whitelist(methods=["POST"])
def retry_assessment(name, revision):
	draft = _open_draft(name, lock=True)
	course = _saved_course(draft.course)
	_require_draft(course)
	_check_revision(draft, revision)
	data = _load(draft)
	if not _can_retry(draft, data):
		frappe.throw("A execução ainda está ativa ou não tem itens devolvidos para ajuste.")
	_ensure_source(course, data)
	if draft.status == "Review":
		data.setdefault("previous_reviews", []).append({"items": data["items"], "evidence": data["evidence"]})
	return _queue(draft, data, data["phase"])


def _plan(adapter, data):
	source = data["source"]
	messages = authoring.prompt(
		"Proponha uma matriz para a avaliação declarada. Use os IDs das aulas selecionadas e IDs de objetivos "
		"O1, O2 e assim por diante. Especifique capacidade observável, evidência e critério. Marque objetivos "
		"essenciais. Some quantity até o máximo solicitado. Use choice para decisão objetiva e production "
		"para justificativa, derivação ou produção. Use as cartas por ID: 1 Literalidade, 2 Conceito, 3 Caso, "
		"4 Interpretação, 5 Julgamento, 6 Atualização, 7 Cálculo/Lógica, 8 Produção e 10 Armadilha legítima. "
		"Use a carta 8 em toda produção. Não formule questões nem afirme a vigência de normas nesta etapa. "
		+ depth_guidance(source["level"]),
		{"source": source, "purpose": data["purpose"], "quantity": data["quantity"]},
	)
	result = authoring.validate_schema(
		authoring.MATRIX_SCHEMA, adapter._chat_json(messages, "athena_assessment_plan", authoring.MATRIX_SCHEMA, 6000),
	)
	authoring.validate_matrix(result["matrix"], {lesson["name"] for lesson in source["lessons"]}, data["quantity"])
	data.update(result)


def _research(settings, adapter, data, draft_name, objective, lesson):
	options = data["research"]
	if not options:
		raise athena_research.ResearchBlocked("Informe jurisdição e data de referência em uma avaliação com pesquisa jurídica.")
	context = json.dumps({"objective": objective, "lesson": lesson["text"][:12000]}, ensure_ascii=False)
	snapshot = athena_research.research(
		settings, adapter, context=context, owner=data["requester"], kind="question",
		subject=f"{draft_name}:{objective['id']}", **options,
	)
	return snapshot


def _generate(settings, adapter, data, draft_name):
	source = data["source"]
	items, evidence, limitations, seen = [], [], [], set()
	lessons = {lesson["name"]: lesson for lesson in source["lessons"]}
	for objective in data["matrix"]:
		lesson = lessons[objective["lesson"]]
		context = {"lesson": lesson, "purpose": data["purpose"], "depth": source["level"]}
		schema = authoring.item_schema(objective)
		previous_reviews = data.get("previous_reviews", [])
		feedback = [
			item["reason"] for item in previous_reviews[-1]["items"]
			if item.get("decision") == "Returned" and item["objective_id"] == objective["id"]
		] if previous_reviews else []
		messages = authoring.prompt(
			"Crie questões autorais inéditas para o objetivo. Use somente fatos decisivos sustentados pelas fontes. "
			"Prefira situações materialmente diferentes das já ensinadas. Não atribua a concurso ou órgão real a autoria. "
			"Em choice use uma resposta correta e key zero-based, com justificativa individual de cada alternativa. "
			"Em production, declare critérios observáveis em rubric. Separe solução do enunciado. "
			"Se faltarem dados, entregue menos itens e registre as lacunas. " + depth_guidance(source["level"]),
			{"context": context, "objective": objective, "methodology": source["instructions"], "review_feedback": feedback},
		)
		record = {"objective_id": objective["id"], "sources": [], "gaps": []}
		legal = authoring.needs_legal_research(data, objective, lesson, feedback)
		try:
			if legal:
				snapshot = _research(settings, adapter, data, draft_name, objective, lesson)
				record.update(
					id=snapshot["id"], digest=snapshot["digest"],
					sources=athena_research.citation_summary(snapshot), gaps=snapshot.get("gaps", []),
				)
				item_shape = schema["properties"]["items"]["items"]
				item_shape["properties"]["claim_refs"] = {
					"type": "array", "uniqueItems": True, "minItems": 1, "maxItems": 24,
					"items": {"type": "integer", "minimum": 0, "maximum": 23},
				}
				item_shape["required"].append("claim_refs")
				messages[0]["content"] += (
					" Em claim_refs liste as posições zero-based em legal_claims que fundamentam cada item. "
					"Quando houver duas datas, formule uma comparação e sustente ambas em cada item."
				)
				result = athena_research.grounded_json(
					adapter, messages, "athena_assessment_write_grounded", schema, 8500, snapshot,
					validator=partial(authoring.grounded_item_issue, snapshot=snapshot),
				)
				record["claims"] = result["legal_claims"]
				context = {"purpose": data["purpose"], "official_sources": record["sources"]}
			else:
				result = authoring.validate_schema(
					schema, adapter._chat_json(messages, "athena_assessment_write", schema, 8500),
				)
		except athena_research.ResearchBlocked as exc:
			record["gaps"] = record["gaps"] or [str(exc)]
			limitations.extend(f"{objective['id']}: {gap}" for gap in record["gaps"])
			evidence.append(record)
			continue
		if record["sources"]:
			evidence.append(record)
		limitations.extend(f"{objective['id']}: {note}" for note in result["limitations"])
		for candidate in result["items"]:
			key = authoring.normalize(candidate["stem"])
			issue = authoring.item_issue(candidate)
			if not legal and authoring.has_legal_content(candidate):
				issue = "O item introduz conteúdo jurídico. Gere uma avaliação com pesquisa oficial e recorte explícito."
			if key in seen:
				issue = "O enunciado repete um item deste lote."
			seen.add(key)
			state, reason = ("blocked", issue) if issue else authoring.verify_item(adapter, candidate, objective, context)
			items.append({
				**candidate, "id": f"I{len(items) + 1}", "objective_id": objective["id"],
				"format": objective["format"], "verification": state, "criticism": reason,
			})
		if len(result["items"]) < objective["quantity"]:
			limitations.append(f"{objective['id']}: o lote ficou abaixo da quantidade proposta.")
	data.update(items=items, evidence=evidence, limitations=limitations, source_reviewed=False)
	return "Review" if items else "Blocked"


def run_assessment_job(name, revision):
	draft = _open_draft(name, lock=True)
	data = _load(draft)
	if draft.revision != revision or draft.status not in BUSY or data.get("started"):
		return
	phase = draft.status
	data["started"] = True
	_save(draft, data)
	lease = draft.revision
	frappe.db.commit()
	try:
		settings = frappe.get_single("Trivia Sync Settings")
		if not settings.ai_enabled:
			raise athena_research.ResearchBlocked("Ative a Athena nas configurações para executar a avaliação.")
		adapter = get_ai_adapter(settings)
		if phase == "Planning":
			_plan(adapter, data)
			status = "Matrix"
		else:
			status = _generate(settings, adapter, data, name)
		metadata = getattr(adapter, "last_call_metadata", None) or {}
		data.setdefault("models", {})[phase] = metadata.get("model") or adapter.model
	except Exception as exc:
		frappe.db.rollback()
		draft = _open_draft(name, lock=True)
		if draft.revision == lease:
			if isinstance(exc, athena_research.ResearchBlocked):
				_fail(draft, _load(draft), "Blocked", str(exc))
			else:
				frappe.logger().warning("Athena assessment %s failed in %s (%s)", name, phase, type(exc).__name__)
				_fail(draft, _load(draft), "Failed", "A Athena não concluiu a etapa. Verifique o provedor e tente novamente.")
		return
	draft = _open_draft(name, lock=True)
	if draft.revision != lease:
		frappe.db.rollback()
		return
	draft.status = status
	_save(draft, data)


@frappe.whitelist(methods=["POST"])
def review_assessment(name, revision, decisions, source_reviewed):
	draft = _open_draft(name, lock=True)
	course = _saved_course(draft.course)
	_require_draft(course)
	_check_revision(draft, revision)
	if draft.status != "Review":
		frappe.throw("Esta avaliação não está em revisão.")
	data = _load(draft)
	_ensure_source(course, data)
	try:
		decisions = authoring.validate_schema(authoring.DECISION_SCHEMA, _json(decisions))
		source_reviewed = _json(source_reviewed)
	except (TypeError, ValueError) as exc:
		frappe.throw(str(exc))
	if source_reviewed not in (0, 1):
		frappe.throw("Indique se o material de origem foi conferido.")
	items = {item["id"]: item for item in data["items"]}
	seen = set()
	for decision in decisions:
		item_id = decision["item_id"]
		if item_id in seen or item_id not in items:
			frappe.throw("A decisão precisa indicar um item distinto deste rascunho.")
		item = items[item_id]
		if decision["decision"] == "Approved" and item["verification"] != "passed":
			frappe.throw(f"O item {item_id} teve sua verificação bloqueada e precisa de nova redação.")
		seen.add(item_id)
		item.update(
			decision=decision["decision"], reason=decision["reason"].strip(),
			reviewer=frappe.session.user, reviewed_at=str(frappe.utils.now_datetime()),
		)
	data["source_reviewed"] = bool(source_reviewed)
	data["source_review"] = {
		"reviewer": frappe.session.user, "date": str(frappe.utils.now_datetime()), "digest": data["source_digest"],
	} if source_reviewed else None
	_save(draft, data)
	return _view(draft, data)


def _as_paragraph(value):
	return "<p>" + escape(value).replace("\n", "<br>") + "</p>"


def _create_quiz(course, assessment_name):
	quiz = frappe.new_doc("LMS Quiz")
	quiz.title = f"Avaliação Athena · {course.title}"[:135]
	quiz.course = course.name
	quiz.trivia_assessment_course = course.name
	quiz.show_answers = 0
	quiz.max_attempts = 1
	quiz.passing_percentage = 70
	quiz.flags.trivia_create_assessment_scope = True
	quiz.insert(ignore_permissions=True, set_name=f"athena-{assessment_name}")
	return quiz


def _create_question(quiz, item, objective, evidence_id):
	question = frappe.new_doc("LMS Question")
	question.type = "Choices"
	question.marks = 1
	question.multiple = 0
	question.question = _as_paragraph(item["stem"])
	question.trivia_status = "Ready"
	question.trivia_answer_key_pending = 0
	question.trivia_source_type = "Athena"
	question.trivia_assessment_quiz = quiz.name
	question.trivia_ai_learning_objective = objective["objective"]
	question.trivia_athena_evidence = evidence_id
	for index, option in enumerate(item["options"]):
		question.set(f"option_{index + 1}", _as_paragraph(option))
		question.set(f"is_correct_{index + 1}", int(index == item["key"]))
	question.flags.trivia_create_assessment_scope = True
	question.insert(ignore_permissions=True)
	return question


def _attach_lesson(course, chapter_name, kit, quiz):
	if chapter_name not in {row.chapter for row in course.chapters}:
		frappe.throw("O capítulo da avaliação precisa fazer parte da ementa do curso.")
	chapter = frappe.get_doc("Course Chapter", chapter_name, for_update=True)
	if chapter.course != course.name:
		frappe.throw("O capítulo da avaliação precisa pertencer ao curso de origem.")
	practice = frappe.new_doc("Course Lesson")
	practice.course = course.name
	practice.chapter = chapter.name
	practice.title = "Avaliação Athena"
	practice.include_in_preview = 0
	practice.body = "<p>Envie a tentativa uma vez. Consulte o docente para a devolutiva.</p>" if quiz else ""
	if kit:
		practice.body += "<h3>Atividade escrita</h3>" + "".join(_as_paragraph(item["stem"]) for item in kit)
		practice.body += "<p>Entregue a produção ao docente para revisão.</p>"
	if quiz:
		practice.quiz_id = quiz.name
	practice.insert(ignore_permissions=True)
	chapter.reload()
	if not any(row.lesson == practice.name for row in chapter.lessons):
		chapter.append("lessons", {"lesson": practice.name})
		# The locked outline can be newer than Frappe's link-validation snapshot.
		chapter.flags.ignore_links = True
		chapter.save(ignore_permissions=True)
	return practice


def _practice_digest(lesson):
	return _object_digest({key: lesson.get(key) for key in (
		"title", "body", "content", "instructor_content", "include_in_preview", "quiz_id", "chapter", "course",
	)})


def _approved_evidence(draft, data, items):
	records = {record["objective_id"]: record for record in data["evidence"]}
	confirmed = {}
	for item in items:
		record = records.get(item["objective_id"])
		if not record:
			continue
		if not record.get("id") or record.get("gaps"):
			frappe.throw("A avaliação contém lacunas em um objetivo jurídico aprovado.")
		subject = f"{draft.name}:{record['objective_id']}"
		snapshot = athena_research.load_snapshot(
			record["id"], owner=data["requester"], kind="question", subject=subject,
		)
		if snapshot["digest"] != record["digest"]:
			frappe.throw("A evidência jurídica mudou e precisa ser reavaliada.")
		confirmed[item["id"]] = athena_research.record_review_evidence(
			snapshot, owner=data["requester"], kind="question", subject=f"{draft.name}:{item['id']}",
			claims=[record["claims"][index] for index in item["claim_refs"]],
		)["id"]
	return confirmed


def _check_legal_approval(data, items, approvals):
	objectives = {row["id"]: row for row in data["matrix"]}
	lessons = {lesson["name"]: lesson for lesson in data["source"]["lessons"]}
	for item in items:
		objective = objectives[item["objective_id"]]
		if authoring.needs_legal_research(data, objective, lessons[objective["lesson"]]) or authoring.has_legal_content(item):
			evidence_id = approvals.get(item["id"])
			if not evidence_id or not frappe.db.exists("Trivia Athena Evidence", evidence_id):
				frappe.throw(f"O item {item['id']} precisa de evidência jurídica aprovada. Gere uma nova avaliação com pesquisa oficial.")


def _supersede_previous(draft, data):
	lesson_names = {lesson["name"] for lesson in data["source"]["lessons"]}
	for name in _materialized_names(draft.course):
		previous = _open_draft(name, lock=True)
		history = _load(previous)
		if history["purpose"] != data["purpose"] or {lesson["name"] for lesson in history["source"]["lessons"]} != lesson_names:
			continue
		practice = frappe.get_doc("Course Lesson", previous.lesson, for_update=True)
		chapter = frappe.get_doc("Course Chapter", practice.chapter, for_update=True)
		for row in chapter.lessons[:]:
			if row.lesson == practice.name:
				chapter.remove(row)
				chapter.flags.ignore_links = True
				chapter.save(ignore_permissions=True)
				break
		previous.status = "Superseded"
		history["superseded_by"] = draft.name
		previous.flags.ignore_links = True
		_save(previous, history)


def _materialized_names(course):
	# Read the current rows after acquiring the course lock, even if the transaction already has a snapshot.
	return frappe.db.get_values(DOCTYPE, {"course": course, "status": "Materialized"},
		"name", pluck=True, for_update=True)


@frappe.whitelist(methods=["POST"])
def materialize_assessment(name, revision):
	course = _saved_course(_open_draft(name).course, lock=True)
	draft = _open_draft(name, lock=True)
	data = _load(draft)
	if draft.status in ("Materialized", "Superseded"):
		return _view(draft, data)
	_require_draft(course)
	_check_revision(draft, revision)
	if draft.status != "Review" or not data.get("source_reviewed"):
		frappe.throw("Confirme a revisão da fonte e dos itens antes de vincular a avaliação.")
	_ensure_source(course, data, lock=True)
	missing = authoring.missing_objectives(data["matrix"], data["items"])
	if missing:
		frappe.throw(f"Faltam itens aprovados para os objetivos essenciais: {', '.join(missing)}.")
	items = [item for item in data["items"] if item.get("decision") == "Approved"]
	if not items or any(item["verification"] != "passed" for item in items):
		frappe.throw("Selecione itens aprovados e verificados.")
	approvals = _approved_evidence(draft, data, items)
	_check_legal_approval(data, items, approvals)
	_supersede_previous(draft, data)
	objectives = {row["id"]: row for row in data["matrix"]}
	choices = [item for item in items if item["format"] == "choice"]
	production = [item for item in items if item["format"] == "production"]
	quiz = _create_quiz(course, draft.name) if choices else None
	questions = [
		_create_question(quiz, item, objectives[item["objective_id"]], approvals.get(item["id"]))
		for item in choices
	]
	practice = _attach_lesson(course, data["source"]["lessons"][-1]["chapter"], production, quiz)
	if quiz:
		quiz.reload()
		quiz.lesson = practice.name
		quiz.flags.trivia_fill_assessment_questions = True
		for question in questions:
			quiz.append("questions", {"question": question.name, "question_detail": question.question, "type": "Choices", "marks": 1})
		quiz.save(ignore_permissions=True)
	else:
		# The native outline update can change the course timestamp when the lesson is inserted.
		course.reload()
		if not course.get("trivia_revised_verification"):
			course.trivia_revised_verification = "Produção escrita revisada pelo docente na aula de avaliação. Objetivos: " + " ".join(
				objectives[item["objective_id"]]["objective"] for item in production
			)
			course.save(ignore_permissions=True)
	draft.quiz = quiz.name if quiz else None
	draft.lesson = practice.name
	draft.status = "Materialized"
	data["practice_digest"] = _practice_digest(practice.reload())
	data["approved_evidence"] = approvals
	data["materialized_by"] = frappe.session.user
	data["materialized_at"] = str(frappe.utils.now_datetime())
	_save(draft, data)
	return _view(draft, data)


def validate_assessment_publication(course, method=None):
	if (
		not course.published or not course.has_value_changed("published")
		or not frappe.db.exists("DocType", DOCTYPE)
	):
		return
	for name in _materialized_names(course.name):
		draft = _open_draft(name, lock=True)
		data = _load(draft)
		_ensure_source(course, data, lock=True)
		_check_legal_approval(data, [item for item in data["items"] if item.get("decision") == "Approved"],
			data.get("approved_evidence", {}))
		practice = frappe.get_doc("Course Lesson", draft.lesson, for_update=True)
		chapter = frappe.get_doc("Course Chapter", practice.chapter, for_update=True)
		if (
			practice.course != course.name or chapter.course != course.name
			or practice.chapter not in {row.chapter for row in course.chapters}
			or draft.lesson not in {row.lesson for row in chapter.lessons}
			or (draft.quiz and practice.quiz_id != draft.quiz)
			or data.get("practice_digest") != _practice_digest(practice)
		):
			frappe.throw("A avaliação revisada precisa estar vinculada à aula da oferta antes de publicar.")


def validate_assessment_lesson(lesson, method=None):
	if lesson.is_new() or not frappe.db.exists("DocType", DOCTYPE):
		return
	name = frappe.db.get_value(DOCTYPE, {"lesson": lesson.name}, "name")
	if name and _load(_open_draft(name)).get("practice_digest") != _practice_digest(lesson):
		frappe.throw("A aula de avaliação já foi revisada. Crie uma nova versão para alterar a atividade.")


def validate_assessment_submission(submission, method=None):
	if not submission.is_new() or not submission.quiz or not frappe.db.exists("DocType", DOCTYPE):
		return
	if not frappe.get_meta("LMS Quiz").has_field("trivia_assessment_course") or not frappe.get_cached_value(
		"LMS Quiz", submission.quiz, "trivia_assessment_course",
	):
		return
	status = frappe.db.get_value(DOCTYPE, {"quiz": submission.quiz}, "status", for_update=True)
	if status == "Superseded":
		frappe.throw("Esta versão da avaliação foi substituída. As tentativas anteriores continuam disponíveis.")
