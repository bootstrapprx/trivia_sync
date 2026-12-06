import html
import json
import re
from typing import Any
from urllib.parse import urlsplit

import frappe
import requests

from trivia_sync.integrations.lms_questions import (
	OPTION_LETTERS,
	SHARED_QUESTION_FILTER,
	strip_question_embeds,
	strip_teacher_comment_embed,
)

PROFESSOR_FRAPPE_ROLES = frozenset({
	"Professor",
	"Course Creator",
	"Trivia Editor",
	"Trivia Reviewer",
	"Trivia Integrator",
	"Moderator",
	"Batch Evaluator",
})


def resolve_trivia_role(roles: list[str] | set[str] | tuple[str, ...] | None) -> str:
	role_set = {str(r).strip() for r in (roles or []) if r}
	if "System Manager" in role_set:
		return "admin"
	if role_set.intersection(PROFESSOR_FRAPPE_ROLES):
		return "professor"
	return "user"


def _doctype_available(doctype: str) -> bool:
	try:
		return bool(hasattr(frappe, "db") and frappe.db and frappe.db.exists("DocType", doctype))
	except Exception:
		return False


def _clean_plain_text(raw_html: str | None) -> str:
	if not raw_html:
		return ""
	cleaned = strip_teacher_comment_embed(strip_question_embeds(str(raw_html)))
	cleaned = re.sub(r"<\s*br\s*/?\s*>", "\n", cleaned, flags=re.IGNORECASE)
	cleaned = re.sub(r"</\s*(?:p|div|li)\s*>", "\n", cleaned, flags=re.IGNORECASE)
	plain = html.unescape(re.sub(r"<[^>]+>", " ", cleaned))
	lines = [re.sub(r"[ \t]+", " ", line).strip() for line in plain.splitlines()]
	return "\n".join(line for line in lines if line).strip()


def _normalize_layer(raw: str | None) -> str:
	val = str(raw or "").strip().lower()
	if "360" in val:
		return "360"
	if "180" in val:
		return "180"
	return "trivia"


def _normalize_difficulty(raw: str | None, stars: int | None = None) -> str:
	text = str(raw or "").strip().lower()
	if any(tok in text for tok in ("avan", "dif", "hard")):
		return "Avançada"
	if any(tok in text for tok in ("inter", "med")):
		return "Intermediária"
	if stars is not None:
		try:
			s_val = int(stars)
			if s_val >= 4:
				return "Avançada"
			if s_val == 3:
				return "Intermediária"
		except (TypeError, ValueError):
			pass
	return "Básica"


def _lesson_duration_minutes(lesson) -> int:
	for field in ("durationMinutes", "duration_minutes", "minutes"):
		try:
			value = int(getattr(lesson, field, 0) or 0)
		except (TypeError, ValueError):
			continue
		if value > 0:
			return value
	return 0


def _normalize_sync_endpoint(raw_url: str) -> str:
	trimmed = str(raw_url or "").strip().rstrip("/")
	if not trimmed:
		return ""
	parts = urlsplit(trimmed)
	if parts.path in ("", "/"):
		return f"{trimmed}/api/integrations/frappe-lms/sync"
	return trimmed


def settings():
	return frappe.get_single("Trivia Sync Settings")


def _published_filter(doc):
	return {"published": 1} if getattr(doc, "only_published", 0) else {}


def _export_ready_questions(subjects: dict[str, dict[str, str]], max_questions: int = 2000) -> list[dict[str, Any]]:
	if max_questions <= 0 or not _doctype_available("LMS Question"):
		return []
	fields = [
		"name",
		"question",
		"trivia_banca",
		"trivia_materia",
		"trivia_assunto",
		"trivia_editorial_difficulty",
		"trivia_ai_difficulty_label",
		"trivia_ai_difficulty_stars",
		"trivia_general_explanation",
		"trivia_source_license",
		"trivia_source_type",
		"trivia_status",
		"trivia_deprecated",
		"trivia_answer_key_pending",
		"trivia_orgao",
		"trivia_specific_only",
	]
	for idx in range(1, 11):
		fields.extend([f"option_{idx}", f"is_correct_{idx}", f"explanation_{idx}"])
	try:
		# export_trivia_catalog is role-gated in api.py. This controlled export
		# intentionally uses get_all because LMS DocPerms do not include the
		# custom Trivia Integrator role. Fields and filters limit the payload.
		rows = frappe.get_all(
			"LMS Question",
			filters={
				**SHARED_QUESTION_FILTER,
				"type": "Choices",
				"trivia_status": "Ready",
				"trivia_deprecated": 0,
				"trivia_answer_key_pending": 0,
			},
			fields=fields,
			order_by="modified desc",
			limit_page_length=max(1, min(int(max_questions), 5000)),
		) or []
	except Exception:
		if hasattr(frappe, "log_error") and hasattr(frappe, "get_traceback"):
			frappe.log_error(frappe.get_traceback(), "Trivia Sync · catalog question export")
		raise

	exported: list[dict[str, Any]] = []
	for row in rows:
		# Re-check readiness after querying: some Frappe versions or test doubles
		# may not apply all filters consistently. Rights metadata is mandatory.
		if (
			row.get("trivia_status") != "Ready"
			or row.get("trivia_source_type") in ("Athena", "Athena Contest")
			or int(row.get("trivia_deprecated") or 0) != 0
			or int(row.get("trivia_answer_key_pending") or 0) != 0
			or not str(row.get("trivia_source_license") or "").strip()
		):
			continue
		prompt = _clean_plain_text(row.get("question"))
		if not prompt:
			continue
		options: list[str] = []
		correct_answer_indices: list[int] = []
		correct_explanation = ""
		for idx in range(1, 11):
			opt_text = _clean_plain_text(row.get(f"option_{idx}"))
			if not opt_text:
				continue
			current_pos = len(options)
			options.append(opt_text)
			if int(row.get(f"is_correct_{idx}") or 0):
				correct_answer_indices.append(current_pos)
				if not correct_explanation:
					correct_explanation = _clean_plain_text(row.get(f"explanation_{idx}"))
		if len(options) < 2 or not correct_answer_indices:
			continue
		subject = str(row.get("trivia_materia") or "").strip() or "Conhecimentos gerais"
		subjects[subject] = {"name": subject}
		board = str(row.get("trivia_banca") or "").strip() or "Concurso público"
		topic = str(row.get("trivia_assunto") or "").strip() or "Conteúdo geral"
		explanation = (
			_clean_plain_text(row.get("trivia_general_explanation"))
			or correct_explanation
			or "Revise os fundamentos deste tópico."
		)
		difficulty = _normalize_difficulty(
			row.get("trivia_editorial_difficulty") or row.get("trivia_ai_difficulty_label"),
			row.get("trivia_ai_difficulty_stars"),
		)
		exported.append(
			{
				"board": board[:80],
				"subject": subject[:140],
				"topic": topic[:180],
				"difficulty": difficulty,
				"prompt": prompt,
				"options": options,
				# Keep legacy single-answer behavior; new consumers can handle every key.
				"answerIndex": correct_answer_indices[0],
				"correctAnswerIndices": correct_answer_indices,
				"explanation": explanation,
				"isSpecific": bool(int(row.get("trivia_specific_only") or 0)),
				"organization": str(row.get("trivia_orgao") or "").strip(),
				"license": str(row.get("trivia_source_license") or "").strip(),
				"source": "frappe-lms",
				"sourceId": str(row.get("name")),
			}
		)
	return exported


def _export_approved_materials(subjects: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
	if not _doctype_available("Trivia Study Guide Recipe"):
		return []
	try:
		recipes = frappe.get_all(
			"Trivia Study Guide Recipe",
			filters={"status": "Published"},
			fields=["name", "title", "trivia_subject", "course"],
			order_by="modified desc",
			limit_page_length=200,
		) or []
	except Exception:
		return []

	materials: list[dict[str, Any]] = []
	for item in recipes:
		try:
			recipe = frappe.get_doc("Trivia Study Guide Recipe", item.get("name"))
		except Exception:
			continue
		subject_name = "Conhecimentos gerais"
		raw_subj = getattr(recipe, "trivia_subject", None)
		if raw_subj:
			if _doctype_available("Trivia Subject"):
				subject_name = str(frappe.db.get_value("Trivia Subject", raw_subj, "title") or raw_subj).strip()
			else:
				subject_name = str(raw_subj).strip()
		subjects[subject_name] = {"name": subject_name}

		for level in ("mais", "180", "360"):
			candidates = [
				v
				for v in (getattr(recipe, "material_versions", None) or [])
				if getattr(v, "level", None) == level and getattr(v, "status", None) in ("Published", "Approved")
			]
			if not candidates:
				continue
			latest = max(candidates, key=lambda v: int(getattr(v, "version", 0) or 0))
			layer = _normalize_layer(level)
			summary = _clean_plain_text(getattr(latest, "summary", None) or getattr(latest, "content", None))[:900]
			pdf_url = getattr(latest, "pdf_file", None) or None
			if pdf_url and str(pdf_url).startswith("/private/"):
				pdf_url = None
			materials.append(
				{
					"title": f"{recipe.title} ({layer.upper()})"[:180],
					"subject": subject_name[:140],
					"layer": layer,
					"kind": "apostila",
					"description": summary or f"Apostila revisada da camada {layer.upper()}.",
					"url": pdf_url,
					"source": "frappe-lms",
					"sourceId": f"{recipe.name}:{level}:v{int(getattr(latest, 'version', 1) or 1)}",
				}
			)
	return materials


def build_lms_payload(
	max_courses: int | None = None,
	max_questions: int = 2000,
	include_materials: bool = True,
):
	doc = settings()
	tracks = []
	subjects: dict[str, dict[str, str]] = {}
	query_kwargs: dict[str, Any] = {
		"filters": _published_filter(doc),
		"fields": ["name", "title", "description", "short_introduction"],
		"order_by": "modified asc",
	}
	if max_courses is not None and int(max_courses) > 0:
		query_kwargs["limit_page_length"] = max(1, min(int(max_courses), 200))
	courses = frappe.get_all("LMS Course", **query_kwargs)
	for course in courses:
		course_doc = frappe.get_doc("LMS Course", course.name)
		theme = getattr(course_doc, "trivia_course_theme", None)
		if theme and not int(getattr(course_doc, "published", 0) or 0):
			continue
		modules = []
		chapters = sorted(course_doc.chapters or [], key=lambda row: row.idx or 0)
		for chapter_ref in chapters:
			chapter = frappe.get_doc("Course Chapter", chapter_ref.chapter)
			subject = chapter.title or "Conhecimentos gerais"
			subjects[subject] = {"name": subject}
			lessons = sorted(chapter.lessons or [], key=lambda row: row.idx or 0)
			for index, lesson_ref in enumerate(lessons, start=1):
				lesson = frappe.get_doc("Course Lesson", lesson_ref.lesson)
				modules.append(
					{
						"title": lesson.title,
						"subject": subject,
						"type": "questoes" if lesson.quiz_id else ("video" if lesson.youtube else "aula"),
						"durationMinutes": _lesson_duration_minutes(lesson),
						"orderIndex": index,
						"url": lesson.youtube or None,
						"content": getattr(lesson, "body", None) or getattr(lesson, "content", None) or None,
						"source": "frappe-lms",
						"sourceId": lesson.name,
					}
				)
		course_layer = "trivia" if theme else _normalize_layer(getattr(course_doc, "category", None) or course_doc.title)
		tracks.append(
			{
				"title": course_doc.title,
				"exam": "Frappe LMS",
				"layer": course_layer,
				"description": course_doc.short_introduction
				or course_doc.description
				or "Frappe LMS content.",
				"source": "frappe-lms",
				"sourceId": course_doc.name,
				"courseThemeId": theme or None,
				"courseThemeTitle": getattr(course_doc, "trivia_course_theme_title", None) or None,
				"courseDepth": getattr(course_doc, "trivia_course_depth", None) or None,
				"modules": modules,
			}
		)
	questions = _export_ready_questions(subjects, max_questions=max_questions)
	materials = _export_approved_materials(subjects) if include_materials else []
	payload: dict[str, Any] = {
		"subjects": list(subjects.values()),
		"tracks": tracks,
		"questions": questions,
	}
	if getattr(frappe.db, "has_column", lambda *_: False)("LMS Course", "trivia_course_theme"):
		payload["hiddenCourseSourceIds"] = frappe.get_all("LMS Course", filters={
			"published": 0,
			"trivia_course_theme": ["is", "set"],
		}, pluck="name")
	if materials:
		payload["materials"] = materials
	return payload


def sync_existing_lms_to_trivia(run_name: str | None = None):
	doc = settings()
	payload = build_lms_payload()
	has_existing = bool(run_name and hasattr(frappe, "db") and frappe.db.exists("Trivia Sync Run", run_name))
	run = frappe.get_doc("Trivia Sync Run", run_name) if has_existing else frappe.new_doc("Trivia Sync Run")
	run.source, run.operation, run.status, run.started_at = (
		"Frappe LMS",
		"Push LMS content",
		"Running",
		frappe.utils.now_datetime(),
	)
	if getattr(run, "flags", None) is not None:
		run.flags.ignore_validate = True
	if has_existing:
		run.save(ignore_permissions=True)
	else:
		run.insert(ignore_permissions=True)
	try:
		if doc.trivia_sync_mode == "Dry run":
			result = {
				"dry_run": True,
				"tracks": len(payload["tracks"]),
				"modules": sum(len(t.get("modules", [])) for t in payload["tracks"]),
				"questions": len(payload.get("questions", [])),
				"materials": len(payload.get("materials", [])),
			}
		else:
			target_url = _normalize_sync_endpoint(doc.trivia_api_url)
			if not target_url:
				run.status = "Error"
				if hasattr(run, "resumable"):
					run.resumable = 0
				run.current_operation = "Erro de configuração: defina a URL da API Trivia (https://trivia.kodoo.online)"
				raise frappe.ValidationError("Configure the Trivia360 API URL.")
			token = doc.get_password("trivia_api_token") if doc.trivia_api_token else ""
			response = requests.post(
				target_url,
				json=payload,
				headers={
					"Accept": "application/json",
					"Content-Type": "application/json",
					"X-Trivia-Sync-Token": token,
				},
				timeout=60,
			)
			response.raise_for_status()
			result = response.json()
		run.status = "Completed"
		if hasattr(run, "resumable"):
			run.resumable = 0
		run.records_created = len(payload["tracks"]) + len(payload.get("questions", []))
		run.records_updated = sum(len(track.get("modules", [])) for track in payload["tracks"]) + len(payload.get("materials", []))
		doc.last_lms_sync_at = frappe.utils.now_datetime()
		doc.save(ignore_permissions=True)
		return result
	except Exception:
		if getattr(run, "status", None) != "Error":
			run.status = "Failed"
			if hasattr(run, "resumable"):
				run.resumable = 1
			run.current_operation = "Falha de rede/API · pronto para retomar"
		run.error_log = frappe.get_traceback()
		frappe.log_error(frappe.get_traceback(), "Trivia Sync · LMS sync")
		raise
	finally:
		run.finished_at = frappe.utils.now_datetime()
		if getattr(run, "flags", None) is not None:
			run.flags.ignore_validate = True
		run.save(ignore_permissions=True)
		frappe.db.commit()
