import frappe

from trivia_sync.integrations.lms_questions import OFFICIAL_QUESTION_FILTER, SHARED_QUESTION_FILTER


def build_lms_quiz_from_bank(
	quiz_name: str,
	count: int = 10,
	subject: str | None = None,
	topic: str | None = None,
	board: str | None = None,
	concurso_cargo: str | None = None,
	syllabus_topic: str | None = None,
	only_ready: bool = True,
	append_existing: bool = False,
	marks: int | None = None,
	include_deprecated: bool = False,
	include_specific: bool = False,
	orgao: str | None = None,
	include_authorial: bool = False,
) -> dict:
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	requested = max(1, min(int(count or 10), 200))
	quiz = frappe.get_doc("LMS Quiz", quiz_name)
	quiz.check_permission("write")

	base_filter = SHARED_QUESTION_FILTER if include_authorial else OFFICIAL_QUESTION_FILTER
	filters: dict = {"type": "Choices", **base_filter}
	if only_ready:
		filters["trivia_status"] = "Ready"
	if not include_deprecated:
		filters["trivia_deprecated"] = ["!=", 1]
	if orgao:
		filters["trivia_orgao"] = ["like", f"%{orgao}%"]
	elif not include_specific:
		filters["trivia_specific_only"] = ["!=", 1]
	if subject:
		if frappe.db.exists("Trivia Subject", subject):
			filters["trivia_subject_link"] = subject
		else:
			filters["trivia_materia"] = ["like", f"%{subject}%"]
	if topic:
		if frappe.db.exists("Trivia Topic", topic):
			filters["trivia_topic_link"] = topic
		else:
			filters["trivia_assunto"] = ["like", f"%{topic}%"]
	if board:
		filters["trivia_banca"] = ["like", f"%{board}%"]
	if concurso_cargo:
		filters["trivia_concurso_cargo"] = concurso_cargo

	if syllabus_topic:
		linked = frappe.get_all(
			"Trivia Question Syllabus Topic",
			filters={"conteudo_programatico": syllabus_topic, "parenttype": "LMS Question"},
			pluck="parent",
		) or []
		if not linked:
			frappe.throw("No LMS questions are linked to the selected syllabus topic.")
		filters["name"] = ["in", linked]

	candidates = frappe.get_all(
		"LMS Question",
		filters=filters,
		fields=["name", "marks", "trivia_qcode", "trivia_source_key", "trivia_deprecated"],
		order_by="modified desc",
		limit_page_length=requested * 3,
	) or []

	existing_names = {
		row.question for row in (quiz.get("questions") or []) if getattr(row, "question", None)
	}
	if append_existing:
		available = [row for row in candidates if row.get("name") not in existing_names]
	else:
		available = candidates

	if len(available) < requested:
		frappe.throw(
			f"Requested {requested} questions, but only {len(available)} matched the selected filters."
		)

	selected = available[:requested]
	if not append_existing:
		quiz.set("questions", [])

	default_marks = max(1, int(marks)) if marks not in (None, "", 0) else None
	for row in selected:
		q_marks = 0 if int(row.get("trivia_deprecated") or 0) else (default_marks or max(1, int(row.get("marks") or 1)))
		quiz.append("questions", {"question": row["name"], "marks": q_marks, "type": "Choices"})

	quiz.save(ignore_permissions=True)
	return {
		"quiz": quiz.name,
		"added": len(selected),
		"total_questions": len(quiz.get("questions") or []),
	}
