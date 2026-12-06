import frappe

from trivia_sync.integrations.lms_questions import CONTEST_AUTHORIAL_SOURCE, SHARED_QUESTION_FILTER

QUESTION_SCOPE = "trivia_assessment_quiz"
QUIZ_SCOPE = "trivia_assessment_course"
CONTEST_QUESTION_IMMUTABLE_FIELDS = (
	"question",
	"type",
	"multiple",
	"trivia_source_type",
	"trivia_concurso_cargo",
	"trivia_banca",
	"trivia_ano",
	*(f"option_{idx}" for idx in range(1, 11)),
	*(f"is_correct_{idx}" for idx in range(1, 11)),
)
QUIZ_SCORING_FIELDS = (
	"passing_percentage",
	"show_answers",
	"max_attempts",
	"shuffle_questions",
	"limit_questions_to",
	"enable_negative_marking",
	"marks_to_cut",
	"duration",
	"enable_proctoring",
	"max_violations",
)
QUIZ_QUESTION_FIELDS = ("name", "question", "marks", "type", "question_detail", "idx")


def validate_question_scope(doc, method=None):
	previous = doc.get_doc_before_save()
	quiz = doc.get(QUESTION_SCOPE)
	source_type = doc.get("trivia_source_type")
	athena = source_type == "Athena"
	contest_authorial = source_type == CONTEST_AUTHORIAL_SOURCE
	if previous and previous.get(QUESTION_SCOPE):
		frappe.throw("Uma questão autoral aprovada é imutável.", frappe.PermissionError)
	if previous and previous.get("trivia_source_type") == CONTEST_AUTHORIAL_SOURCE:
		if any(doc.get(field) != previous.get(field) for field in CONTEST_QUESTION_IMMUTABLE_FIELDS):
			frappe.throw("Uma questão autoral de certame aprovada é imutável.", frappe.PermissionError)
		return
	if contest_authorial:
		if previous or not doc.flags.get("trivia_create_contest_question"):
			frappe.throw(
				"Somente a engenharia de certames da Athena pode criar uma questão autoral de certame.",
				frappe.PermissionError,
			)
		if quiz:
			frappe.throw("Questões autorais de certame não usam o bloqueio exclusivo de aula/curso.")
		cargo = doc.get("trivia_concurso_cargo")
		if not cargo or not frappe.db.exists("Trivia Contest Position", cargo):
			frappe.throw("A questão autoral de certame deve estar vinculada a um Cargo válido.")
		if str(doc.get("trivia_banca") or "").strip() or int(doc.get("trivia_ano") or 0):
			frappe.throw("Questões autorais não podem receber banca ou ano de prova oficial.")
		return
	if not quiz and not athena:
		return
	if previous or not doc.flags.get("trivia_create_assessment_scope"):
		frappe.throw(
			"Somente a aplicação da avaliação Athena pode vincular uma questão autoral.",
			frappe.PermissionError,
		)
	if not (quiz and athena and frappe.db.get_value("LMS Quiz", quiz, QUIZ_SCOPE)):
		frappe.throw("A questão autoral deve pertencer a uma avaliação Athena exclusiva.")


def _validate_quiz_questions(quiz, questions, *, exclusive=False):
	if not questions:
		return
	for row in frappe.get_all(
		"LMS Question",
		filters={"name": ["in", sorted(questions)]},
		fields=["name", QUESTION_SCOPE],
	):
		scope = row.get(QUESTION_SCOPE)
		if (scope or exclusive) and scope != quiz:
			frappe.throw("Uma questão autoral da Athena só pode ser usada no quiz de origem.")


def _frozen_quiz():
	frappe.throw(
		"As questões e as regras de pontuação da avaliação Athena aprovada são imutáveis.",
		frappe.PermissionError,
	)


def _question_row_values(row):
	return tuple(row.get(field) for field in QUIZ_QUESTION_FIELDS)


def validate_quiz_scope(doc, method=None):
	previous = doc.get_doc_before_save()
	course = doc.get(QUIZ_SCOPE) or None
	if previous:
		if (previous.get(QUIZ_SCOPE) or None) != course:
			frappe.throw("O curso de origem de uma avaliação Athena é imutável.", frappe.PermissionError)
	elif course and not doc.flags.get("trivia_create_assessment_scope"):
		frappe.throw(
			"Somente a aplicação da avaliação Athena pode definir o curso de origem.", frappe.PermissionError
		)
	if course and (
		(doc.get("course") and doc.course != course)
		or (doc.get("lesson") and frappe.db.get_value("Course Lesson", doc.lesson, "course") != course)
	):
		frappe.throw("Uma avaliação Athena só pode ser vinculada ao curso de origem.")
	rows = doc.get("questions") or []
	previous_rows = previous.get("questions") if previous else []
	if course and previous_rows:
		if [_question_row_values(row) for row in rows] != [
			_question_row_values(row) for row in previous_rows
		]:
			_frozen_quiz()
		if any(doc.get(field) != previous.get(field) for field in QUIZ_SCORING_FIELDS):
			_frozen_quiz()
	elif course and rows and not (previous and doc.flags.get("trivia_fill_assessment_questions")):
		_frozen_quiz()
	_validate_quiz_questions(doc.name, {row.question for row in rows if row.question}, exclusive=bool(course))
	_validate_moved_quiz_rows(doc.name, {row.name for row in rows if row.name})


def _validate_moved_quiz_rows(quiz, names):
	if not names:
		return
	parents = frappe.get_all(
		"LMS Quiz Question",
		filters={"name": ["in", sorted(names)], "parenttype": "LMS Quiz", "parent": ["!=", quiz]},
		pluck="parent",
	)
	if parents and frappe.db.exists("LMS Quiz", {"name": ["in", parents], QUIZ_SCOPE: ["is", "set"]}):
		_frozen_quiz()


def validate_quiz_question_row(doc, method=None):
	previous = doc.get_doc_before_save()
	if (
		previous
		and previous.parenttype == "LMS Quiz"
		and frappe.db.get_value("LMS Quiz", previous.parent, QUIZ_SCOPE)
	):
		_frozen_quiz()
	if doc.parenttype == "LMS Quiz" and frappe.db.get_value("LMS Quiz", doc.parent, QUIZ_SCOPE):
		_frozen_quiz()
	if doc.parenttype == "LMS Quiz" and doc.question:
		_validate_quiz_questions(doc.parent, {doc.question})


def validate_quiz_question_delete(doc, method=None):
	if doc.parenttype == "LMS Quiz" and frappe.db.get_value("LMS Quiz", doc.parent, QUIZ_SCOPE):
		_frozen_quiz()


def validate_scope_merge(doc, method, old, new, merge=False):
	if not merge:
		return
	if doc.doctype == "LMS Question":
		if frappe.get_meta("LMS Question").has_field(QUESTION_SCOPE) and frappe.db.exists(
			"LMS Question",
			{"name": ["in", [old, new]], QUESTION_SCOPE: ["is", "set"]},
		):
			frappe.throw("Uma questão autoral aprovada não pode ser mesclada.", frappe.PermissionError)
		if frappe.get_meta("LMS Question").has_field("trivia_source_type") and frappe.db.exists(
			"LMS Question",
			{"name": ["in", [old, new]], "trivia_source_type": CONTEST_AUTHORIAL_SOURCE},
		):
			frappe.throw("Uma questão autoral de certame não pode ser mesclada.", frappe.PermissionError)
	elif frappe.get_meta("LMS Quiz").has_field(QUIZ_SCOPE) and frappe.db.exists(
		"LMS Quiz",
		{QUIZ_SCOPE: ["in", [old, new]]},
	):
		frappe.throw(
			"Um curso com avaliações autorais aprovadas não pode ser mesclado.", frappe.PermissionError
		)


def _validate_quiz_placements(quizzes, course):
	if not quizzes:
		return
	for row in frappe.get_all(
		"LMS Quiz",
		filters={"name": ["in", sorted(quizzes)]},
		fields=["name", QUIZ_SCOPE],
	):
		if row.get(QUIZ_SCOPE) and row.get(QUIZ_SCOPE) != course:
			frappe.throw("Uma avaliação Athena só pode ser vinculada a aulas do curso de origem.")


def _quiz_names(rows, type_field="assessment_type", name_field="assessment_name"):
	return {
		row.get(name_field) for row in rows or [] if row.get(type_field) == "LMS Quiz" and row.get(name_field)
	}


def validate_lesson_scope(doc, method=None):
	quizzes = _quiz_names(doc.get("assessments"))
	if doc.get("quiz_id"):
		quizzes.add(doc.quiz_id)
	_validate_quiz_placements(quizzes, doc.course)
	if quizzes and doc.get("chapter"):
		chapter_course = frappe.db.get_value("Course Chapter", doc.chapter, "course")
		if chapter_course != doc.course:
			_validate_quiz_placements(quizzes, chapter_course)


def validate_batch_scope(doc, method=None):
	quizzes = _quiz_names(doc.get("assessment"))
	quizzes.update(_quiz_names(doc.get("timetable"), "reference_doctype", "reference_docname"))
	_validate_quiz_placements(quizzes, None)


def validate_quiz_placement_row(doc, method=None):
	if doc.parenttype == "Course Lesson":
		course = frappe.db.get_value("Course Lesson", doc.parent, "course")
		_validate_quiz_placements(_quiz_names([doc]), course)
	elif doc.parenttype == "LMS Batch":
		quizzes = _quiz_names([doc]) | _quiz_names([doc], "reference_doctype", "reference_docname")
		_validate_quiz_placements(quizzes, None)


def _validate_outline_lessons(lessons, course):
	if not lessons:
		return
	filters = {"name": ["in", sorted(lessons)], "course": ["!=", course]}
	foreign_lessons = frappe.get_all("Course Lesson", filters=filters, fields=["name", "quiz_id"])
	if not foreign_lessons:
		return
	quizzes = {lesson.quiz_id for lesson in foreign_lessons if lesson.quiz_id}
	quizzes.update(
		frappe.get_all(
			"LMS Lesson Assessment",
			filters={
				"parent": ["in", [lesson.name for lesson in foreign_lessons]],
				"parenttype": "Course Lesson",
				"assessment_type": "LMS Quiz",
			},
			pluck="assessment_name",
		)
	)
	_validate_quiz_placements(quizzes, course)


def _validate_outline_chapters(chapters, course):
	if not chapters:
		return
	foreign_chapters = frappe.get_all(
		"Course Chapter",
		filters={"name": ["in", sorted(chapters)], "course": ["!=", course]},
		pluck="name",
	)
	if foreign_chapters:
		lessons = frappe.get_all(
			"Lesson Reference",
			filters={"parent": ["in", foreign_chapters], "parenttype": "Course Chapter"},
			pluck="lesson",
		)
		_validate_outline_lessons({lesson for lesson in lessons if lesson}, course)


def validate_outline_scope(doc, method=None):
	if doc.doctype == "LMS Course":
		_validate_outline_chapters(
			{row.chapter for row in doc.get("chapters") or [] if row.chapter}, doc.name
		)
	elif doc.doctype == "Course Chapter":
		lessons = {row.lesson for row in doc.get("lessons") or [] if row.lesson}
		if doc.get_doc_before_save() and doc.has_value_changed("course"):
			# LMS resolves lesson access through chapter ownership even when an outline row is gone.
			lessons.update(frappe.get_all("Course Lesson", filters={"chapter": doc.name}, pluck="name"))
		_validate_outline_lessons(lessons, doc.course)
	elif doc.doctype == "Lesson Reference" and doc.parenttype == "Course Chapter" and doc.lesson:
		course = frappe.db.get_value("Course Chapter", doc.parent, "course")
		_validate_outline_lessons({doc.lesson}, course)
	elif doc.doctype == "Chapter Reference" and doc.parenttype == "LMS Course" and doc.chapter:
		_validate_outline_chapters({doc.chapter}, doc.parent)


def shared_question_query_condition(user=None, doctype=None):
	if frappe.get_meta("LMS Question").has_field(QUESTION_SCOPE):
		field = frappe.qb.DocType("LMS Question")[QUESTION_SCOPE]
		return field.isnull() | (field == "")


def scoped_question_has_permission(doc, ptype=None, user=None):
	if not (quiz := doc.get(QUESTION_SCOPE)):
		return True
	if ptype in ("share", "export", "email"):
		return False
	course = frappe.db.get_value("LMS Quiz", quiz, QUIZ_SCOPE)
	return bool(course and frappe.has_permission(
		"LMS Course", ptype="write", doc=course, user=user or frappe.session.user,
	))


@getattr(frappe, "whitelist", lambda: lambda function: function)()
def check_answer(quiz: str, question: str, question_type: str, answers: str):
	from lms.lms.doctype.lms_quiz import lms_quiz as native

	if frappe.get_meta("LMS Quiz").has_field(QUIZ_SCOPE) and frappe.db.get_value("LMS Quiz", quiz, QUIZ_SCOPE):
		frappe.throw("A avaliação Athena recebe a resposta apenas na entrega.", frappe.PermissionError)
	return native.check_answer(quiz, question, question_type, answers)


@getattr(frappe, "whitelist", lambda: lambda function: function)()
def get_question_bank(
	quiz: str | None = None,
	search: str | None = None,
	question_type: str | None = None,
	exclude: list | str | None = None,
	allowed_types: list | str | None = None,
):
	from lms.lms.doctype.lms_quiz import lms_quiz as native

	if not (native.has_moderator_role() or native.has_course_instructor_role()):
		frappe.throw(frappe._("You are not permitted to access the question bank."), frappe.PermissionError)
	if not frappe.get_meta("LMS Question").has_field(QUESTION_SCOPE):
		return native.get_question_bank(quiz, search, question_type, exclude, allowed_types)

	# shortcut: LMS's picker has no server-supplied base filter, delegate when it accepts one.
	filters = dict(SHARED_QUESTION_FILTER)
	offered = [value for value in native._name_list(allowed_types) if value in native.QUESTION_BANK_TYPES]
	if question_type in native.QUESTION_BANK_TYPES:
		if offered and question_type not in offered:
			return []
		filters["type"] = question_type
	elif offered:
		filters["type"] = ["in", offered]
	if excluded := native._name_list(exclude):
		filters["name"] = ["not in", excluded]
	or_filters = None
	if search and isinstance(search, str):
		like = f"%{search.strip()}%"
		or_filters = {"question": ["like", like], "name": ["like", like]}
	questions = frappe.get_all(
		"LMS Question",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "question", "type", "multiple", "marks"],
		order_by="modified desc",
		limit_page_length=100,
	)
	in_quiz = set()
	if questions and quiz and isinstance(quiz, str):
		in_quiz.update(
			frappe.get_all(
				"LMS Quiz Question",
				filters={"parent": quiz, "parenttype": "LMS Quiz"},
				pluck="question",
			)
		)
	for question in questions:
		question["already_in_quiz"] = question["name"] in in_quiz
		question["default_marks"] = native.cint(question["marks"]) if question.get("marks") is not None else 1
	return questions
