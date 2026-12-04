import hashlib
import json

import frappe

from trivia_sync.integrations.lms_questions import is_course_quiz_question_eligible

DEPTHS = ("mais", "180", "360")
TEMPLATES = {
	"mais": ("Athena · mais", "Ensine a reconhecer e explicar o conceito. Use um exemplo concreto e explicite o indício que o distingue de um conceito próximo."),
	"180": ("Athena · 180", "Ensine a selecionar os indícios relevantes, aplicar a regra e justificar a decisão. Use um caso resolvido e peça que o estudante transfira o raciocínio para outro caso."),
	"360": ("Athena · 360", "Ensine por que a regra funciona e onde a evidência deixa de sustentar a conclusão. Explore premissas, exceções ou interpretações concorrentes e explicite as incertezas."),
}


def course_slot(theme, level):
	if not theme or not level:
		return None
	return hashlib.sha256(json.dumps([theme, level], ensure_ascii=False).encode()).hexdigest()


def resolve_course_identity(level, methodology, theme, target_course=None):
	if target_course:
		course = frappe.get_doc("LMS Course", target_course)
		course.check_permission("write")
		saved = (course.get("trivia_course_depth"), course.get("trivia_course_methodology"), course.get("trivia_course_theme"))
		if any(saved):
			if any(requested and requested != value for requested, value in zip((level, methodology, theme), saved, strict=True) if value):
				frappe.throw("A profundidade, a metodologia e o tema devem respeitar o curso de destino.")
			level, methodology, theme = (value or requested for requested, value in zip((level, methodology, theme), saved, strict=True))
	if level is None:
		level = "180"
	if level not in DEPTHS:
		frappe.throw("Escolha uma profundidade válida.")
	if theme and not frappe.db.exists("Trivia Course Theme", theme):
		frappe.throw("Escolha um tema de curso existente.")
	if theme and not methodology:
		methodology = frappe.db.get_value("Trivia Methodology", {
			"course_depth": level, "activity_type": "Lesson", "active": 1, "default_slot": level,
		}, "name")
		if not methodology:
			frappe.throw("Configure a metodologia padrão desta profundidade ou escolha uma metodologia ativa.")
	instructions = ""
	if methodology:
		template = frappe.get_doc("Trivia Methodology", methodology)
		if not template.active or template.activity_type != "Lesson" or template.course_depth not in ("", None, level):
			frappe.throw("Escolha uma metodologia de Aula ativa e compatível com a profundidade.")
		instructions = template.instructions
	return {"level": level, "theme": theme, "methodology": methodology, "methodology_text": instructions}


def assign_course_identity(doc, identity):
	doc.trivia_course_theme = identity.get("theme")
	doc.trivia_course_depth = identity.get("level")
	doc.trivia_course_methodology = identity.get("methodology")


def validate_course_identity(doc, method=None):
	theme = doc.get("trivia_course_theme")
	depth = doc.get("trivia_course_depth")
	methodology = doc.get("trivia_course_methodology")
	if theme and depth not in DEPTHS:
		frappe.throw("Escolha a profundidade da versão deste tema.")
	if methodology:
		template = frappe.get_doc("Trivia Methodology", methodology)
		if template.activity_type != "Lesson" or (template.course_depth and template.course_depth != depth):
			frappe.throw("A metodologia precisa ser de Aula e compatível com a profundidade.")
	doc.trivia_course_theme_title = frappe.db.get_value("Trivia Course Theme", theme, "title") if theme else None
	doc.trivia_course_slot = course_slot(theme, depth)
	if doc.trivia_course_slot:
		existing = frappe.db.get_value("LMS Course", {"trivia_course_slot": doc.trivia_course_slot}, "name")
		if existing and existing != doc.name:
			frappe.throw(f"Já existe um curso com esta profundidade no tema: {existing}.")
	if (theme or depth or methodology) and int(doc.get("published") or 0) and doc.has_value_changed("published"):
		_require_quiz_or_revised_verification(doc)


def _require_quiz_or_revised_verification(doc) -> None:
	if str(doc.get("trivia_revised_verification") or "").strip():
		return
	lessons = frappe.get_all("Course Lesson", filters={"course": doc.name}, fields=["name", "quiz_id"])
	quiz_ids = {lesson.quiz_id for lesson in lessons if lesson.quiz_id}
	if lessons and frappe.db.exists("DocType", "LMS Lesson Assessment"):
		quiz_ids.update(frappe.get_all(
			"LMS Lesson Assessment",
			filters={"parent": ["in", [lesson.name for lesson in lessons]], "parenttype": "Course Lesson",
				"assessment_type": "LMS Quiz", "instructor_only": 0},
			pluck="assessment_name",
		))
	for quiz_id in quiz_ids:
		if not quiz_id or not frappe.db.exists("LMS Quiz", quiz_id):
			continue
		quiz = frappe.get_doc("LMS Quiz", quiz_id)
		origin = getattr(quiz, "trivia_assessment_course", None)
		if origin and origin != doc.name:
			continue
		has_scored_question = False
		for row in quiz.questions:
			if (row.marks or 0) <= 0:
				continue
			if not row.question or not frappe.db.exists("LMS Question", row.question):
				break
			question = frappe.get_doc("LMS Question", row.question)
			if int(question.trivia_deprecated or 0) or not is_course_quiz_question_eligible(
				question, quiz_name=quiz_id if origin else None,
			):
				break
			has_scored_question = True
		else:
			if has_scored_question:
				return
	frappe.throw(
		"Sem item de quiz adequado, registre uma verificação revisada com critério de sucesso antes de publicar a oferta."
	)


def _run_inputs(run):
	try:
		values = json.loads(run.parameters_json or "{}")
	except (TypeError, ValueError):
		return {}
	return values if isinstance(values, dict) else {}


def suggest_legacy_identity(course_name):
	frappe.only_for(("System Manager", "Trivia Editor"))
	course = frappe.get_doc("LMS Course", course_name)
	course.check_permission("write")
	runs = frappe.get_all("Trivia Sync Run", filters={
		"operation": "Create LMS Course", "source": "Athena", "status": "Completed",
	}, fields=["name", "current_operation", "parameters_json"], order_by="creation desc", limit_page_length=0)
	linked = [(row, _run_inputs(row)) for row in runs if row.current_operation == f"Curso pronto: {course.name}"]
	levels = {values["level"] for _, values in linked if values.get("level") in DEPTHS}
	templates = {values["methodology"] for _, values in linked if values.get("methodology")}
	seeds = {values["seed_question"] for _, values in linked if values.get("seed_question")}
	related = {
		row.current_operation.removeprefix("Curso pronto: ")
		for row in runs if row.current_operation and row.current_operation.startswith("Curso pronto: ")
		and row.current_operation != f"Curso pronto: {course.name}"
		and _run_inputs(row).get("seed_question") in seeds
	}
	themes = set(frappe.get_all("LMS Course", filters={"name": ["in", sorted(related)]},
		pluck="trivia_course_theme")) - {None, ""} if related else set()
	return {
		"theme": course.get("trivia_course_theme") or (next(iter(themes)) if len(themes) == 1 else None),
		"level": course.get("trivia_course_depth") or (next(iter(levels)) if len(levels) == 1 else None),
		"methodology": course.get("trivia_course_methodology") or (next(iter(templates)) if len(templates) == 1 else None),
		"runs": [row.name for row, _ in linked],
	}
