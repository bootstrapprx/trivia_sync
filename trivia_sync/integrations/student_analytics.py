"""Student-facing analytics built only from the logged-in learner's reflections."""

from collections import Counter
from typing import Any

import frappe


WINDOW_DAYS = 90
MAX_REFLECTIONS = 500
VERDICTS = ("Correta", "Parcialmente correta", "Incorreta", "Reflexão registrada")


def get_student_reflection_analytics() -> dict[str, Any]:
	"""Summarize recent reflection activity without claiming quiz mastery or competence."""
	user = getattr(getattr(frappe, "session", None), "user", None)
	if not user or user == "Guest":
		frappe.throw("Faça login para consultar seu histórico de aprendizagem.", frappe.PermissionError)

	empty = {
		"window_days": WINDOW_DAYS,
		"sample_size": 0,
		"limit_reached": False,
		"reflection_count": 0,
		"question_count": 0,
		"verdict_counts": {verdict: 0 for verdict in VERDICTS},
		"objectives": [],
		"recent": [],
	}
	if not frappe.db.exists("DocType", "Trivia Student Reflection"):
		return empty

	cutoff = frappe.utils.add_days(frappe.utils.now_datetime(), -WINDOW_DAYS)
	rows = frappe.get_all(
		"Trivia Student Reflection",
		filters={"user": user, "submitted_at": [">=", cutoff]},
		fields=["question", "verdict", "submitted_at"],
		order_by="submitted_at desc, creation desc",
		limit_page_length=MAX_REFLECTIONS + 1,
	) or []
	if not rows:
		return empty
	limit_reached = len(rows) > MAX_REFLECTIONS
	rows = rows[:MAX_REFLECTIONS]

	question_names = list(dict.fromkeys(row.get("question") for row in rows if row.get("question")))
	question_by_name = {}
	if question_names:
		question_rows = frappe.get_all(
			"LMS Question",
			filters={"name": ["in", question_names]},
			fields=["name", "trivia_title", "trivia_ai_learning_objective", "trivia_materia", "trivia_assunto"],
			limit_page_length=len(question_names),
		) or []
		question_by_name = {row["name"]: row for row in question_rows if row.get("name")}

	verdict_counts = Counter()
	groups: dict[str, dict[str, Any]] = {}
	recent = []
	for row in rows:
		verdict = row.get("verdict") if row.get("verdict") in VERDICTS else "Reflexão registrada"
		verdict_counts[verdict] += 1
		question_name = row.get("question") or ""
		question = question_by_name.get(question_name) or {}
		objective = str(question.get("trivia_ai_learning_objective") or "").strip()
		if not objective:
			subject = str(question.get("trivia_materia") or "").strip()
			topic = str(question.get("trivia_assunto") or "").strip()
			objective = " · ".join(part for part in (subject, topic) if part) or "Objetivo não cadastrado"
		objective = objective[:300]

		group = groups.setdefault(
			objective,
			{
				"objective": objective,
				"attempt_count": 0,
				"question_names": set(),
				"verdict_counts": {label: 0 for label in VERDICTS},
				"last_submitted_at": row.get("submitted_at"),
			},
		)
		group["attempt_count"] += 1
		group["verdict_counts"][verdict] += 1
		if question_name:
			group["question_names"].add(question_name)

		if len(recent) < 10:
			recent.append(
				{
					"question_name": question_name,
					"title": question.get("trivia_title") or question_name or "Questão sem título",
					"objective": objective,
					"verdict": verdict,
					"submitted_at": row.get("submitted_at"),
				}
			)

	objectives = []
	for group in groups.values():
		needs_follow_up = group["verdict_counts"]["Parcialmente correta"] + group["verdict_counts"]["Incorreta"]
		objectives.append(
			{
				"objective": group["objective"],
				"attempt_count": group["attempt_count"],
				"question_count": len(group["question_names"]),
				"follow_up_signals": needs_follow_up,
				"verdict_counts": group["verdict_counts"],
				"last_submitted_at": group["last_submitted_at"],
			}
		)
	objectives.sort(
		key=lambda item: (-item["follow_up_signals"], -item["attempt_count"], item["objective"].casefold())
	)

	return {
		"window_days": WINDOW_DAYS,
		"sample_size": len(rows),
		"limit_reached": limit_reached,
		"reflection_count": len(rows),
		"question_count": len(question_names),
		"verdict_counts": {verdict: verdict_counts[verdict] for verdict in VERDICTS},
		"objectives": objectives,
		"recent": recent,
	}
