"""Athena Contest Factory: modular course tracks, contest authorial questions, and multi-mode simulados."""

from __future__ import annotations

import html
import json
import math
import re
from typing import Any

import frappe

from trivia_sync.integrations.contest_intelligence import (
	CONTEST_ROLES,
	DRAFT_DOCTYPE,
	_create_draft,
	_digest,
	_fold,
	_load_position_and_contest,
	_slug,
	check_draft_revision,
	format_spec,
	normalize_exam_profile,
	open_contest_draft,
	save_contest_draft,
	serialize_draft,
)
from trivia_sync.integrations.lms_questions import (
	CONTEST_AUTHORIAL_SOURCE,
	OFFICIAL_QUESTION_FILTER,
	build_question_title,
)

SIMULADO_MODES = ("bank", "authorial", "hybrid")
MAX_BATCH_ITEMS = 15
COURSE_MAX_CHAPTERS = 4
COURSE_MAX_LESSONS_PER_CHAPTER = 6
COURSE_MAX_TOTAL_LESSONS = 12


def _load_applied_matrix(position: Any) -> dict[str, Any]:
	raw = getattr(position, "matrix_json", None)
	if not raw:
		frappe.throw("Aplique primeiro uma Matriz do Certame (Edital, Extrapolação ou Híbrida) neste cargo.")
	try:
		matrix = json.loads(raw) if isinstance(raw, str) else raw
	except ValueError:
		frappe.throw("A matriz salva no cargo está corrompida. Aplique novamente a matriz.")
	if not isinstance(matrix, dict) or not matrix.get("blocks"):
		frappe.throw("A matriz ativa do cargo não possui blocos nem disciplinas.")
	return matrix


def _load_tracks(position: Any) -> list[dict[str, Any]]:
	raw = getattr(position, "course_tracks_json", None)
	if not raw:
		return []
	try:
		parsed = json.loads(raw) if isinstance(raw, str) else raw
		return parsed if isinstance(parsed, list) else []
	except ValueError:
		return []


def _save_tracks(position: Any, tracks: list[dict[str, Any]]) -> None:
	position.course_tracks_json = json.dumps(tracks, ensure_ascii=False)
	position.save(ignore_permissions=True)


def _refresh_track_statuses(tracks: list[dict[str, Any]]) -> bool:
	changed = False
	if not hasattr(frappe, "db"):
		return False
	for track in tracks:
		run_name = track.get("sync_run")
		if not run_name or not frappe.db.exists("Trivia Sync Run", run_name):
			continue
		row = frappe.db.get_value(
			"Trivia Sync Run",
			run_name,
			["status", "current_operation"],
			as_dict=True,
		)
		if not row:
			continue
		if row.get("status") and row["status"] != track.get("status"):
			track["status"] = row["status"]
			changed = True
		op = str(row.get("current_operation") or "")
		if op.startswith("Curso pronto:") and not track.get("lms_course"):
			c_name = op.split("Curso pronto:", 1)[1].strip()
			if c_name and frappe.db.exists("LMS Course", c_name):
				track["lms_course"] = c_name
				changed = True
	return changed


def get_contest_position_cockpit(concurso_cargo: str) -> dict[str, Any]:
	position, contest = _load_position_and_contest(concurso_cargo)
	matrix = None
	if getattr(position, "matrix_json", None):
		try:
			matrix = json.loads(position.matrix_json)
		except ValueError:
			matrix = None

	tracks = _load_tracks(position)
	if _refresh_track_statuses(tracks):
		_save_tracks(position, tracks)

	drafts = []
	if hasattr(frappe, "get_all") and frappe.db.exists("DocType", DRAFT_DOCTYPE):
		drafts = frappe.get_all(
			DRAFT_DOCTYPE,
			filters={"concurso_cargo": position.name},
			fields=["name", "kind", "status", "revision", "quiz", "modified"],
			order_by="modified desc",
			limit_page_length=30,
		) or []

	syllabus_count = 0
	if hasattr(frappe, "db"):
		rows = frappe.get_all(
			"Trivia Syllabus Topic",
			filters={"concurso_cargo": position.name, "is_obsolete": 0, "is_group": 0},
			pluck="name",
			limit_page_length=1000,
		) or []
		syllabus_count = len(rows)

	authorial_count = len(
		frappe.get_all(
			"LMS Question",
			filters={
				"trivia_concurso_cargo": position.name,
				"trivia_source_type": CONTEST_AUTHORIAL_SOURCE,
				"trivia_status": "Ready",
			},
			pluck="name",
			limit_page_length=2000,
		)
		or []
	)

	return {
		"concurso_cargo": position.name,
		"position_title": getattr(position, "titulo", ""),
		"concurso": getattr(position, "concurso", None),
		"contest_title": getattr(contest, "titulo", "") if contest else "",
		"orgao": getattr(contest, "orgao", "") if contest else "",
		"banca": getattr(contest, "banca", "") if contest else "",
		"ano": getattr(contest, "ano", None) if contest else None,
		"planning_mode": getattr(position, "planning_mode", None) or "Published Notice",
		"syllabus_version": getattr(position, "syllabus_version", None) or "",
		"exam_profile": normalize_exam_profile(None, fallback_position=position),
		"lms_course": getattr(position, "lms_course", None),
		"syllabus_topic_count": syllabus_count,
		"authorial_ready_count": authorial_count,
		"matrix": matrix,
		"course_tracks": tracks,
		"drafts": drafts,
	}


# ---------------------------------------------------------------------------
# 1. Modular Course Track Planner & Orchestrator (<= 4 chapters, <= 12 lessons)
# ---------------------------------------------------------------------------


def _ensure_course_theme(theme_title: str) -> str | None:
	clean = str(theme_title or "").strip()[:135]
	if not clean or not hasattr(frappe, "db"):
		return None
	existing = frappe.db.get_value("Trivia Course Theme", {"title": clean}, "name")
	if existing:
		return existing
	doc = frappe.new_doc("Trivia Course Theme")
	doc.title = clean
	doc.insert(ignore_permissions=True)
	return doc.name


def _partition_topics_into_chapters(topics: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
	"""Splits 1..12 topics into 1..4 balanced chapters of at most 6 lessons each."""
	n = len(topics)
	if n <= 0:
		return []
	num_chapters = max(1, min(COURSE_MAX_CHAPTERS, math.ceil(n / COURSE_MAX_LESSONS_PER_CHAPTER)))
	if n >= 4 and num_chapters == 1:
		num_chapters = 2
	chapters: list[list[dict[str, Any]]] = []
	idx = 0
	for c_i in range(num_chapters):
		rem_items = n - idx
		rem_ch = num_chapters - c_i
		take = min(COURSE_MAX_LESSONS_PER_CHAPTER, math.ceil(rem_items / rem_ch))
		chapters.append(topics[idx : idx + take])
		idx += take
	return [c for c in chapters if c]


def _eligible_bank_questions_for_discipline(disc: dict[str, Any], limit: int = 8) -> list[str]:
	filters: dict[str, Any] = {
		**OFFICIAL_QUESTION_FILTER,
		"type": "Choices",
		"trivia_status": "Ready",
		"trivia_deprecated": 0,
		"trivia_answer_key_pending": 0,
	}
	if disc.get("subject_link"):
		filters["trivia_subject_link"] = disc["subject_link"]
	else:
		filters["trivia_materia"] = ["like", f"%{disc['title'][:60]}%"]

	rows = frappe.get_all(
		"LMS Question",
		filters=filters,
		fields=["name", "trivia_source_license"],
		order_by="modified desc",
		limit_page_length=limit * 2,
	) or []
	out = [r["name"] for r in rows if str(r.get("trivia_source_license") or "").strip()]
	return out[:limit]


def _action_verb_for_depth(level: str) -> str:
	if level == "mais":
		return "Reconhecer e distinguir os critérios essenciais de"
	if level == "360":
		return "Analisar os fundamentos, pressupostos e limites de"
	return "Aplicar e justificar as regras decisivas de"


def _build_modular_blueprint(
	*,
	contest_label: str,
	position_title: str,
	block_title: str,
	disc_title: str,
	part_suffix: str,
	topics_slice: list[dict[str, Any]],
	planning_mode: str,
	level: str,
	recommended_questions: list[str],
) -> dict[str, Any]:
	full_title = f"{disc_title}{part_suffix} · {position_title}"[:120]
	if len(full_title) < 8:
		full_title = f"Curso {full_title}"[:120]

	mode_note = (
		"Baseado no edital publicado confirmado pelo editor."
		if planning_mode == "Published Notice"
		else (
			"Baseado em edital publicado ponderado por incidência histórica."
			if planning_mode == "Hybrid"
			else "Planejamento pré-edital extrapolado pelo histórico; sujeito a ajuste quando o edital oficial for publicado."
		)
	)
	chapter_groups = _partition_topics_into_chapters(topics_slice)
	chapters = []
	verb = _action_verb_for_depth(level)
	for c_idx, ch_topics in enumerate(chapter_groups, start=1):
		ch_title = (
			f"Unidade {c_idx} · {disc_title}"[:120]
			if len(chapter_groups) > 1
			else f"Fundamentos e Aplicações · {disc_title}"[:120]
		)
		lessons = []
		for l_idx, top in enumerate(ch_topics, start=1):
			t_title = str(top["title"]).strip()
			lesson_title = f"Aula {c_idx}.{l_idx} · {t_title}"[:120]
			objective = f"{verb} {t_title} no contexto de {disc_title} ({c_idx}.{l_idx})"[:280]
			retrieval = f"Resolva uma situação prática envolvendo {t_title} e justifique o critério aplicado."[:380]
			lessons.append(
				{
					"title": lesson_title,
					"objective": objective,
					"retrieval": retrieval,
					"key_points": [t_title[:120], block_title[:120]],
				}
			)
		chapters.append(
			{
				"title": ch_title,
				"description": f"Progressão estruturada dos tópicos da unidade {c_idx} de {disc_title}."[:280],
				"lessons": lessons,
			}
		)

	return {
		"course_title": full_title,
		"short_introduction": f"Módulo de {disc_title} ({level}) estruturado para {position_title} ({contest_label})."[:260],
		"course_description": (
			f"<p>Curso modular de <strong>{html.escape(disc_title)}</strong> voltado ao cargo "
			f"<strong>{html.escape(position_title)}</strong> ({html.escape(contest_label)}).</p>"
		),
		"learning_outcome": (
			f"Demonstrar domínio operacional e tomada de decisão fundamentada nos tópicos de {disc_title}{part_suffix} exigidos para {position_title}."[:450]
		),
		"source_limitations": mode_note[:480],
		"chapters": chapters,
		"quiz_title": f"Fixação · {disc_title}{part_suffix}"[:120],
		"recommended_question_names": recommended_questions,
	}


def plan_contest_course_tracks(concurso_cargo: str, *, default_level: str = "180") -> dict[str, Any]:
	position, contest = _load_position_and_contest(concurso_cargo, lock=True)
	matrix = _load_applied_matrix(position)
	clean_level = default_level if default_level in ("mais", "180", "360") else "180"

	contest_label = (getattr(contest, "orgao", None) or getattr(contest, "titulo", None) or "Certame").strip()[:50]
	pos_title = (getattr(position, "titulo", None) or position.name).strip()[:60]
	existing_by_id = {t.get("track_id"): t for t in _load_tracks(position) if t.get("track_id")}

	tracks: list[dict[str, Any]] = []
	seq = 1
	for block in matrix.get("blocks") or []:
		for disc in block.get("disciplines") or []:
			active_topics = [t for t in (disc.get("topics") or []) if t.get("include", True)]
			if not active_topics:
				continue
			# Chunk by COURSE_MAX_TOTAL_LESSONS (12) so every course strictly respects COURSE_LIMITS
			chunks = [
				active_topics[i : i + COURSE_MAX_TOTAL_LESSONS]
				for i in range(0, len(active_topics), COURSE_MAX_TOTAL_LESSONS)
			]
			for p_idx, chunk in enumerate(chunks, start=1):
				part_suffix = f" (Parte {p_idx})" if len(chunks) > 1 else ""
				track_id = f"TRK-{seq:02d}-{_slug(disc['title'], 24)}" + (f"-p{p_idx}" if len(chunks) > 1 else "")
				theme_title = f"{contest_label} · {pos_title} · {disc['title']}{part_suffix}"[:135]
				theme_name = _ensure_course_theme(theme_title)
				rec_questions = _eligible_bank_questions_for_discipline(disc)

				prev = existing_by_id.get(track_id) or {}
				level = prev.get("level") if prev.get("level") in ("mais", "180", "360") else clean_level
				blueprint = _build_modular_blueprint(
					contest_label=contest_label,
					position_title=pos_title,
					block_title=block["title"],
					disc_title=disc["title"],
					part_suffix=part_suffix,
					topics_slice=chunk,
					planning_mode=matrix.get("planning_mode") or "Published Notice",
					level=level,
					recommended_questions=rec_questions,
				)
				tracks.append(
					{
						"track_id": track_id,
						"block_title": block["title"],
						"discipline": disc["title"],
						"part": p_idx,
						"total_parts": len(chunks),
						"lesson_count": len(chunk),
						"chapter_count": len(blueprint["chapters"]),
						"question_weight_count": int(disc.get("question_count") or len(chunk)),
						"theme": theme_name,
						"theme_title": theme_title,
						"level": level,
						"lms_course": prev.get("lms_course"),
						"sync_run": prev.get("sync_run"),
						"status": prev.get("status") or "Planned",
						"blueprint": blueprint,
					}
				)
				seq += 1

	if not tracks:
		frappe.throw("Não há disciplinas com tópicos ativos na matriz para planejar a trilha de cursos.")

	_save_tracks(position, tracks)
	return {"concurso_cargo": position.name, "course_tracks": tracks}


def launch_contest_course_module(
	concurso_cargo: str,
	track_id: str,
	*,
	level: str | None = None,
	methodology: str | None = None,
	include_quiz: bool = True,
	synchronous: bool = False,
) -> dict[str, Any]:
	from trivia_sync.integrations import course_builder

	position, _ = _load_position_and_contest(concurso_cargo, lock=True)
	tracks = _load_tracks(position)
	target = next((t for t in tracks if t.get("track_id") == track_id), None)
	if not target:
		frappe.throw(f"Módulo '{track_id}' não encontrado na trilha do cargo. Planeje a trilha novamente.")

	chosen_level = level if level in ("mais", "180", "360") else (target.get("level") or "180")
	blueprint = dict(target["blueprint"])
	has_questions = bool(blueprint.get("recommended_question_names"))
	eff_quiz = bool(include_quiz and has_questions)
	prompt_context = f"Módulo {target['discipline']} do cargo {getattr(position, 'titulo', position.name)}."

	if synchronous:
		owner = getattr(getattr(frappe, "session", None), "user", None) or "Administrator"
		res = course_builder.create_course_from_blueprint(
			blueprint=blueprint,
			target_course=target.get("lms_course") or None,
			prompt=prompt_context,
			level=chosen_level,
			methodology=methodology or None,
			use_teacher_materials=True,
			include_quiz=eff_quiz,
			owner_user=owner,
			force=True,
			theme=target.get("theme") or None,
		)
		target["level"] = chosen_level
		target["lms_course"] = res.get("course_name")
		target["status"] = "Completed"
		if not getattr(position, "lms_course", None) and res.get("course_name"):
			position.lms_course = res["course_name"]
		_save_tracks(position, tracks)
		return {"track": target, "result": res}

	res = course_builder.start_course_generation(
		blueprint=blueprint,
		target_course=target.get("lms_course") or None,
		prompt=prompt_context,
		level=chosen_level,
		methodology=methodology or None,
		use_teacher_materials=True,
		include_quiz=eff_quiz,
		force=True,
		theme=target.get("theme") or None,
	)
	target["level"] = chosen_level
	target["sync_run"] = res.get("run")
	target["status"] = res.get("status") or "Queued"
	_save_tracks(position, tracks)
	return {"track": target, "result": res}


# ---------------------------------------------------------------------------
# 2. Contest Authorial Question Engineering (2, 4, or 5 options + governance)
# ---------------------------------------------------------------------------


def _contest_item_schema(option_count: int, max_items: int) -> dict[str, Any]:
	return {
		"type": "object",
		"additionalProperties": False,
		"required": ["items", "limitations"],
		"properties": {
			"items": {
				"type": "array",
				"minItems": 0,
				"maxItems": max_items,
				"items": {
					"type": "object",
					"additionalProperties": False,
					"required": ["topic_id", "stem", "options", "key", "explanations", "solution"],
					"properties": {
						"topic_id": {"type": "string", "minLength": 1, "maxLength": 32},
						"stem": {"type": "string", "minLength": 15, "maxLength": 3500},
						"options": {
							"type": "array",
							"minItems": option_count,
							"maxItems": option_count,
							"items": {"type": "string", "minLength": 1, "maxLength": 650},
						},
						"key": {"type": "integer", "minimum": 0, "maximum": option_count - 1},
						"explanations": {
							"type": "array",
							"minItems": option_count,
							"maxItems": option_count,
							"items": {"type": "string", "minLength": 3, "maxLength": 1000},
						},
						"solution": {"type": "string", "minLength": 10, "maxLength": 2000},
					},
				},
			},
			"limitations": {
				"type": "array",
				"maxItems": 10,
				"items": {"type": "string", "minLength": 2, "maxLength": 400},
			},
		},
	}


def _contest_verify_schema(option_count: int) -> dict[str, Any]:
	return {
		"type": "object",
		"additionalProperties": False,
		"required": ["valid", "keys", "reason"],
		"properties": {
			"valid": {"type": "boolean"},
			"keys": {
				"type": "array",
				"minItems": 0,
				"maxItems": option_count,
				"uniqueItems": True,
				"items": {"type": "integer", "minimum": 0, "maximum": option_count - 1},
			},
			"reason": {"type": "string", "minLength": 3, "maxLength": 1000},
		},
	}


def _validate_generated_contest_item(item: dict[str, Any], spec: dict[str, Any]) -> str | None:
	stem = str(item.get("stem") or "").strip()
	if not stem:
		return "Enunciado vazio."
	if re.search(r"\b(?:gabarito\s*[:=]|alternativa correta\s+(?:é|e)\b)", stem, re.IGNORECASE):
		return "O enunciado vaza o gabarito."
	options = item.get("options") or []
	if len(options) != spec["option_count"]:
		return f"O item precisa ter exatamente {spec['option_count']} opções ({spec['exam_format']})."
	if any("<" in str(val) and re.search(r"<[/a-zA-Z!][^>]*>", str(val)) for val in [stem, *options]):
		return "Use texto simples sem tags HTML no enunciado e nas alternativas."
	if spec["option_count"] == 2:
		# Normalize Certo / Errado labels consistently
		item["options"] = ["Certo", "Errado"]
	else:
		folded_opts = {_fold(str(opt)) for opt in options}
		if len(folded_opts) != len(options):
			return "As alternativas precisam ser distintas entre si."
	key = item.get("key")
	if not isinstance(key, int) or not (0 <= key < spec["option_count"]):
		return "Índice de gabarito fora do intervalo das opções."
	explanations = item.get("explanations") or []
	if len(explanations) != spec["option_count"]:
		return "Informe justificativa individual para cada opção."
	return None


def _verify_contest_item_independently(
	adapter: Any,
	item: dict[str, Any],
	topic_meta: dict[str, Any],
	spec: dict[str, Any],
) -> tuple[str, str]:
	if reason := _validate_generated_contest_item(item, spec):
		return "blocked", reason
	schema = _contest_verify_schema(spec["option_count"])
	messages = [
		{
			"role": "system",
			"content": (
				"Você é o verificador independente da Athena. Resolva o item exclusivamente a partir do enunciado, "
				"das opções e do escopo informado, sem presumir chave prévia. Devolva em keys todos os índices "
				"zero-based defensáveis. Marque valid=false se houver ambiguidade, mais de uma resposta, dados "
				"insuficientes, norma sem recorte/fonte suficiente ou atalho superficial. Responda em JSON."
			),
		},
		{
			"role": "user",
			"content": json.dumps(
				{
					"format": spec["exam_format"],
					"discipline": topic_meta["discipline"],
					"topic": topic_meta["title"],
					"stem": item["stem"],
					"options": item["options"],
				},
				ensure_ascii=False,
			),
		},
	]
	res = adapter._chat_json(messages, "athena_contest_item_verify", schema, 1000)
	if isinstance(res, dict) and res.get("valid") and res.get("keys") == [item["key"]]:
		return "passed", str(res.get("reason") or "Chave única verificada.")[:1000]
	return "blocked", str((res or {}).get("reason") or "Falha na verificação independente de unicidade.")[:1000]


def _collect_matrix_topics_by_id(matrix: dict[str, Any]) -> dict[str, dict[str, Any]]:
	out: dict[str, dict[str, Any]] = {}
	for block in matrix.get("blocks") or []:
		for disc in block.get("disciplines") or []:
			for top in disc.get("topics") or []:
				if not top.get("include", True):
					continue
				t_id = str(top.get("id") or "")
				if t_id:
					out[t_id] = {
						**top,
						"discipline": disc["title"],
						"subject_link": disc.get("subject_link"),
						"block_title": block["title"],
					}
	return out


def generate_contest_question_batch(
	concurso_cargo: str,
	*,
	topic_requests: list[dict[str, Any]] | str | None = None,
	depth: str = "180",
	exam_format: str | None = None,
	purpose: str = "simulation",
) -> dict[str, Any]:
	from trivia_sync.integrations.ai_enricher import get_ai_adapter
	from trivia_sync.integrations.pedagogy import depth_guidance

	position, contest = _load_position_and_contest(concurso_cargo)
	matrix = _load_applied_matrix(position)
	topics_by_id = _collect_matrix_topics_by_id(matrix)
	if not topics_by_id:
		frappe.throw("A matriz do cargo não possui tópicos ativos.")

	clean_depth = depth if depth in ("mais", "180", "360") else "180"
	clean_purpose = purpose if purpose in ("diagnostic", "practice", "retrieval", "summative", "simulation") else "simulation"
	fmt = exam_format if exam_format in ("Multiple Choice 5 (A-E)", "Multiple Choice 4 (A-D)", "True/False (Certo/Errado)") else (
		matrix.get("exam_profile", {}).get("exam_format") or getattr(position, "exam_format", None)
	)
	spec = format_spec(fmt)

	parsed_reqs = json.loads(topic_requests) if isinstance(topic_requests, str) else topic_requests
	if not parsed_reqs:
		# Default: pick up to 5 topics prioritizing lowest bank+authorial coverage and highest incidence
		ranked = sorted(
			topics_by_id.values(),
			key=lambda t: (t.get("bank_ready_count", 0) + t.get("authorial_ready_count", 0), -float(t.get("incidence_pct") or 0)),
		)[:5]
		parsed_reqs = [{"topic_id": t["id"], "quantity": 1} for t in ranked]

	selected_targets: list[dict[str, Any]] = []
	total_requested = 0
	for req in parsed_reqs:
		t_id = str(req.get("topic_id") or "")
		qty = max(1, min(int(req.get("quantity") or 1), MAX_BATCH_ITEMS))
		if t_id not in topics_by_id:
			frappe.throw(f"Tópico '{t_id}' não encontrado na matriz ativa do cargo.")
		if total_requested + qty > MAX_BATCH_ITEMS:
			qty = max(0, MAX_BATCH_ITEMS - total_requested)
		if qty <= 0:
			break
		selected_targets.append({**topics_by_id[t_id], "requested_quantity": qty})
		total_requested += qty

	if not selected_targets:
		frappe.throw("Selecione ao menos um tópico válido para gerar questões inéditas.")

	settings = frappe.get_single("Trivia Sync Settings")
	if not getattr(settings, "ai_enabled", 0):
		frappe.throw("Ative a Athena em Trivia Sync Settings antes de gerar questões inéditas.")
	adapter = get_ai_adapter(settings)

	format_instruction = (
		"Formato Certo/Errado: cada item deve apresentar uma proposição objetiva cujo valor de verdade seja "
		"inequivocamente determinável, com options exatamente ['Certo', 'Errado'] (key=0 para Certo, key=1 para Errado)."
		if spec["option_count"] == 2
		else f"Formato Múltipla Escolha ({spec['exam_format']}): cada item deve ter exatamente {spec['option_count']} alternativas distintas e apenas uma correta."
	)

	schema = _contest_item_schema(spec["option_count"], total_requested)
	messages = [
		{
			"role": "system",
			"content": (
				"Você é o engenheiro de questões autorais de certame da Athena. "
				f"{depth_guidance(clean_depth)} "
				f"{format_instruction} "
				"Regras invariantes: (1) nunca atribua a questão a banca, órgão ou prova real no texto; "
				"se usar cenário profissional, trate-o como situação hipotética; (2) não revele o gabarito no enunciado; "
				"(3) fundamente cada justificativa no conteúdo da própria alternativa; (4) se faltar fonte normativa "
				"segura para afirmar vigência, abstenha-se e registre em limitations. Responda em JSON."
			),
		},
		{
			"role": "user",
			"content": json.dumps(
				{
					"cargo": getattr(position, "titulo", ""),
					"purpose": clean_purpose,
					"depth": clean_depth,
					"exam_format": spec["exam_format"],
					"targets": [
						{
							"topic_id": t["id"],
							"discipline": t["discipline"],
							"topic": t["title"],
							"source_text": t.get("source_text") or t["title"],
							"quantity": t["requested_quantity"],
						}
						for t in selected_targets
					],
				},
				ensure_ascii=False,
			),
		},
	]

	generated = adapter._chat_json(messages, "athena_contest_question_batch", schema, 4500)
	raw_items = (generated or {}).get("items") or []
	limitations = [str(x)[:400] for x in ((generated or {}).get("limitations") or [])]

	target_by_id = {t["id"]: t for t in selected_targets}
	items_out: list[dict[str, Any]] = []
	for idx, raw_item in enumerate(raw_items[:total_requested], start=1):
		t_id = str(raw_item.get("topic_id") or "")
		t_meta = target_by_id.get(t_id) or selected_targets[0]
		v_state, v_reason = _verify_contest_item_independently(adapter, raw_item, t_meta, spec)
		items_out.append(
			{
				"id": f"Q{idx}",
				"topic_id": t_meta["id"],
				"discipline": t_meta["discipline"],
				"topic_title": t_meta["title"],
				"subject_link": t_meta.get("subject_link"),
				"topic_link": t_meta.get("topic_link"),
				"syllabus_topic": t_meta.get("syllabus_topic"),
				"stem": str(raw_item.get("stem") or "").strip(),
				"options": list(raw_item.get("options") or []),
				"key": int(raw_item.get("key") or 0),
				"explanations": list(raw_item.get("explanations") or []),
				"solution": str(raw_item.get("solution") or "").strip(),
				"verification": v_state,
				"verification_reason": v_reason,
				"decision": "Pending",
				"review_reason": "",
			}
		)

	batch_data = {
		"planning_mode": matrix.get("planning_mode") or "Published Notice",
		"purpose": clean_purpose,
		"depth": clean_depth,
		"exam_format": spec["exam_format"],
		"option_count": spec["option_count"],
		"source_reviewed": False,
		"targets": [
			{"topic_id": t["id"], "discipline": t["discipline"], "title": t["title"], "quantity": t["requested_quantity"]}
			for t in selected_targets
		],
		"items": items_out,
		"limitations": limitations,
		"materialized_questions": [],
	}
	status = "Review" if items_out else "Blocked"
	draft = _create_draft(position.name, "Questions", status, batch_data)
	return serialize_draft(draft, batch_data)


def review_contest_question_batch(
	draft_name: str,
	revision: int | str,
	*,
	decisions: list[dict[str, Any]] | str,
	source_reviewed: bool = False,
) -> dict[str, Any]:
	draft, _, data = open_contest_draft(draft_name, expected_kind="Questions", lock=True)
	check_draft_revision(draft, revision)
	if draft.status in ("Materialized", "Superseded"):
		frappe.throw("Este lote já foi materializado no acervo do certame.")

	parsed = json.loads(decisions) if isinstance(decisions, str) else decisions
	if not isinstance(parsed, list):
		frappe.throw("Formato de decisões editoriais inválido.")

	by_id = {item["id"]: item for item in (data.get("items") or [])}
	for entry in parsed:
		item_id = str(entry.get("id") or entry.get("item_id") or "")
		decision = str(entry.get("decision") or "")
		reason = str(entry.get("reason") or "").strip()[:1000]
		if item_id not in by_id or decision not in ("Approved", "Returned", "Rejected"):
			frappe.throw(f"Decisão editorial inválida para o item '{item_id}'.")
		if decision in ("Returned", "Rejected") and not reason:
			frappe.throw(f"Informe o motivo editorial para devolver ou reprovar o item '{item_id}'.")
		if decision == "Approved" and by_id[item_id].get("verification") != "passed":
			frappe.throw(f"O item '{item_id}' não passou na verificação independente e não pode ser aprovado.")
		by_id[item_id]["decision"] = decision
		by_id[item_id]["review_reason"] = reason

	data["source_reviewed"] = bool(source_reviewed)
	return save_contest_draft(draft, data, status="Review")


def materialize_contest_question_batch(draft_name: str, revision: int | str) -> dict[str, Any]:
	draft, position, data = open_contest_draft(draft_name, expected_kind="Questions", lock=True)
	check_draft_revision(draft, revision)
	if draft.status == "Materialized":
		return serialize_draft(draft, data)
	if not data.get("source_reviewed"):
		frappe.throw("Confirme a revisão das fontes e do escopo antes de publicar as questões no acervo do certame.")

	approved = [
		item
		for item in (data.get("items") or [])
		if item.get("decision") == "Approved" and item.get("verification") == "passed"
	]
	if not approved:
		frappe.throw("Aprove ao menos um item verificado antes de materializar o lote.")

	mode_label = (
		"Edital publicado"
		if data.get("planning_mode") == "Published Notice"
		else ("Edital + Histórico" if data.get("planning_mode") == "Hybrid" else "Extrapolação pré-edital")
	)

	created_names: list[str] = []
	for item in approved:
		banner = (
			'<div class="trivia-authorial-banner">'
			f"<strong>Questão Inédita · Autoria Athena</strong> · Certame ({html.escape(mode_label)})"
			"</div>"
		)
		stem_html = f"{banner}<p>{html.escape(item['stem'])}</p>"

		q_doc = frappe.new_doc("LMS Question")
		q_doc.type = "Choices"
		q_doc.multiple = 0
		q_doc.marks = 1
		q_doc.question = stem_html
		q_doc.trivia_title = build_question_title(item["stem"], fallback=f"ATH-{draft.name[:6]}-{item['id']}")
		q_doc.trivia_qcode = f"ATH-{draft.name[:8]}-{item['id']}"
		q_doc.trivia_source_type = CONTEST_AUTHORIAL_SOURCE
		q_doc.trivia_source_key = f"athena:contest:{draft.name}:{item['id']}"
		q_doc.trivia_source_license = "Athena Authorial"
		q_doc.trivia_status = "Ready"
		q_doc.trivia_answer_key_pending = 0
		q_doc.trivia_deprecated = 0
		q_doc.trivia_concurso = getattr(position, "concurso", None)
		q_doc.trivia_concurso_cargo = position.name
		q_doc.trivia_cargo = getattr(position, "titulo", "")
		# Invariant #4: never assign official board or exam year to authorial items
		q_doc.trivia_banca = ""
		q_doc.trivia_ano = 0
		q_doc.trivia_materia = item.get("discipline") or ""
		q_doc.trivia_assunto = item.get("topic_title") or ""
		if item.get("subject_link"):
			q_doc.trivia_subject_link = item["subject_link"]
		if item.get("topic_link"):
			q_doc.trivia_topic_link = item["topic_link"]
		q_doc.trivia_general_explanation = f"<p>{html.escape(item.get('solution') or '')}</p>"

		for opt_idx, (opt_text, exp_text) in enumerate(zip(item["options"], item["explanations"], strict=True), start=1):
			setattr(q_doc, f"option_{opt_idx}", opt_text)
			setattr(q_doc, f"is_correct_{opt_idx}", 1 if (opt_idx - 1) == item["key"] else 0)
			setattr(q_doc, f"explanation_{opt_idx}", exp_text)

		if item.get("syllabus_topic") and hasattr(q_doc, "append"):
			q_doc.append("trivia_syllabus_topics", {"conteudo_programatico": item["syllabus_topic"]})

		q_doc.flags.trivia_create_contest_question = True
		q_doc.insert(ignore_permissions=True)
		created_names.append(q_doc.name)

	data["materialized_questions"] = created_names
	data["materialized_by"] = getattr(getattr(frappe, "session", None), "user", None) or "Administrator"
	return save_contest_draft(draft, data, status="Materialized")


# ---------------------------------------------------------------------------
# 3. Simulado Blueprint, Pool/Gap Calculation, and Atomic Assembly
# ---------------------------------------------------------------------------


def _count_question_options(row: dict[str, Any]) -> int:
	return sum(1 for idx in range(1, 11) if str(row.get(f"option_{idx}") or "").strip())


def _fetch_simulado_candidates(concurso_cargo: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
	fields = [
		"name",
		"question",
		"marks",
		"trivia_source_type",
		"trivia_source_license",
		"trivia_status",
		"trivia_deprecated",
		"trivia_answer_key_pending",
		"trivia_concurso_cargo",
		"trivia_materia",
		"trivia_assunto",
		"trivia_subject_link",
		"trivia_topic_link",
		*(f"option_{idx}" for idx in range(1, 11)),
	]
	rows = frappe.get_all(
		"LMS Question",
		filters={
			"type": "Choices",
			"trivia_status": "Ready",
			"trivia_deprecated": 0,
			"trivia_answer_key_pending": 0,
			"trivia_assessment_quiz": ["is", "not set"],
		},
		fields=fields,
		order_by="modified desc",
		limit_page_length=5000,
	) or []

	official: list[dict[str, Any]] = []
	authorial: list[dict[str, Any]] = []
	for row in rows:
		if (
			row.get("trivia_status") != "Ready"
			or int(row.get("trivia_deprecated") or 0) != 0
			or int(row.get("trivia_answer_key_pending") or 0) != 0
		):
			continue
		src = row.get("trivia_source_type") or "Manual"
		if src == "Athena":
			continue
		if src == CONTEST_AUTHORIAL_SOURCE:
			if row.get("trivia_concurso_cargo") == concurso_cargo:
				authorial.append(row)
		elif str(row.get("trivia_source_license") or "").strip():
			official.append(row)
	return official, authorial


def _matches_discipline(row: dict[str, Any], disc: dict[str, Any]) -> bool:
	if disc.get("subject_link") and row.get("trivia_subject_link") == disc["subject_link"]:
		return True
	d_fold = _fold(disc.get("title"))
	r_fold = _fold(row.get("trivia_materia") or row.get("trivia_subject_link"))
	return bool(d_fold and r_fold and (d_fold in r_fold or r_fold in d_fold))


def _assemble_plan_for_matrix(
	concurso_cargo: str,
	matrix: dict[str, Any],
	*,
	mode: str,
	strict_format: bool = True,
	scale_total: int | None = None,
) -> dict[str, Any]:
	if mode not in SIMULADO_MODES:
		frappe.throw("Escolha um modo válido de simulado: bank, authorial ou hybrid.")

	prof = normalize_exam_profile(matrix.get("exam_profile"))
	spec = format_spec(prof["exam_format"])
	official_pool, authorial_pool = _fetch_simulado_candidates(concurso_cargo)

	all_discs = [
		(block, disc)
		for block in (matrix.get("blocks") or [])
		for disc in (block.get("disciplines") or [])
		if any(t.get("include", True) for t in (disc.get("topics") or []))
	]
	if not all_discs:
		frappe.throw("Não há disciplinas com tópicos ativos na matriz do cargo.")

	raw_counts = [max(1, int(disc.get("question_count") or 1)) for _, disc in all_discs]
	if scale_total:
		from trivia_sync.integrations.contest_intelligence import _allocate_counts

		target_counts = _allocate_counts([float(c) for c in raw_counts], max(len(all_discs), min(int(scale_total), 200)))
	else:
		target_counts = raw_counts

	used_names: set[str] = set()
	sections: list[dict[str, Any]] = []
	deficits: list[dict[str, Any]] = []

	for (block, disc), needed in zip(all_discs, target_counts, strict=True):
		block_marks = max(1, round(float(block.get("weight") or 1.0)))
		selected_rows: list[dict[str, Any]] = []

		def _pick_from(pool: list[dict[str, Any]], origin_tag: str) -> None:
			for cand in pool:
				if len(selected_rows) >= needed:
					break
				if cand["name"] in used_names:
					continue
				if not _matches_discipline(cand, disc):
					continue
				if strict_format and _count_question_options(cand) != spec["option_count"]:
					continue
				used_names.add(cand["name"])
				selected_rows.append(
					{
						"question": cand["name"],
						"origin": origin_tag,
						"marks": block_marks,
					}
				)

		if mode == "bank":
			_pick_from(official_pool, "official")
		elif mode == "authorial":
			_pick_from(authorial_pool, "authorial")
		else:
			_pick_from(official_pool, "official")
			if len(selected_rows) < needed:
				_pick_from(authorial_pool, "authorial")

		missing = needed - len(selected_rows)
		active_topics = [t for t in (disc.get("topics") or []) if t.get("include", True)]
		if missing > 0:
			deficits.append(
				{
					"discipline": disc["title"],
					"missing": missing,
					"suggested_topic_ids": [t["id"] for t in active_topics[: max(1, min(missing, len(active_topics)))]],
				}
			)

		sections.append(
			{
				"block_title": block["title"],
				"discipline": disc["title"],
				"weight_marks": block_marks,
				"requested": needed,
				"selected_count": len(selected_rows),
				"official_count": sum(1 for r in selected_rows if r["origin"] == "official"),
				"authorial_count": sum(1 for r in selected_rows if r["origin"] == "authorial"),
				"missing": missing,
				"questions": selected_rows,
			}
		)

	total_requested = sum(s["requested"] for s in sections)
	total_selected = sum(s["selected_count"] for s in sections)
	total_missing = sum(s["missing"] for s in sections)

	return {
		"mode": mode,
		"strict_format": bool(strict_format),
		"exam_profile": prof,
		"total_requested": total_requested,
		"total_selected": total_selected,
		"total_missing": total_missing,
		"sections": sections,
		"deficits": deficits,
	}


def preview_contest_simulado(
	concurso_cargo: str,
	*,
	title: str = "",
	mode: str = "hybrid",
	strict_format: bool = True,
	scale_total: int | None = None,
) -> dict[str, Any]:
	position, contest = _load_position_and_contest(concurso_cargo)
	matrix = _load_applied_matrix(position)
	plan = _assemble_plan_for_matrix(
		position.name,
		matrix,
		mode=mode,
		strict_format=bool(strict_format),
		scale_total=scale_total,
	)
	quiz_title = (
		str(title or "").strip()[:120]
		or f"Simulado · {getattr(position, 'titulo', position.name)} ({getattr(contest, 'orgao', 'Certame')})"[:120]
	)
	data = {
		"quiz_title": quiz_title,
		"planning_mode": matrix.get("planning_mode") or "Published Notice",
		**plan,
	}
	status = "Blocked" if plan["total_missing"] > 0 else "Review"
	draft = _create_draft(position.name, "Simulado", status, data)
	return serialize_draft(draft, data)


def create_gap_batch_for_simulado(
	simulado_draft_name: str,
	*,
	depth: str = "180",
) -> dict[str, Any]:
	draft, position, data = open_contest_draft(simulado_draft_name, expected_kind="Simulado")
	if data.get("mode") == "bank":
		frappe.throw("O modo 'Banco Real' não aceita questões autorais. Mude o simulado para 'Híbrido' ou 'Inédito Athena'.")
	deficits = data.get("deficits") or []
	if not deficits:
		frappe.throw("Este simulado não possui déficit de questões.")

	topic_reqs: list[dict[str, Any]] = []
	budget = MAX_BATCH_ITEMS
	for gap in deficits:
		if budget <= 0:
			break
		t_ids = gap.get("suggested_topic_ids") or []
		if not t_ids:
			continue
		need = min(int(gap.get("missing") or 1), budget)
		per_topic = max(1, need // len(t_ids))
		rem = need
		for idx, t_id in enumerate(t_ids):
			if rem <= 0:
				break
			take = rem if idx == len(t_ids) - 1 else min(rem, per_topic)
			topic_reqs.append({"topic_id": t_id, "quantity": take})
			rem -= take
			budget -= take

	return generate_contest_question_batch(
		position.name,
		topic_requests=topic_reqs,
		depth=depth,
		exam_format=data.get("exam_profile", {}).get("exam_format"),
		purpose="simulation",
	)


def build_contest_simulado(simulado_draft_name: str, revision: int | str) -> dict[str, Any]:
	draft, position, data = open_contest_draft(simulado_draft_name, expected_kind="Simulado", lock=True)
	check_draft_revision(draft, revision)
	if draft.status == "Materialized" and getattr(draft, "quiz", None):
		return serialize_draft(draft, data)

	# Re-run pool calculation fresh if it was Blocked (e.g., after editor materialized gap questions!)
	matrix = _load_applied_matrix(position)
	fresh = _assemble_plan_for_matrix(
		position.name,
		matrix,
		mode=data.get("mode") or "hybrid",
		strict_format=bool(data.get("strict_format", True)),
		scale_total=data.get("total_requested"),
	)
	data.update(fresh)

	if fresh["total_missing"] > 0:
		save_contest_draft(draft, data, status="Blocked")
		frappe.throw(
			f"Faltam {fresh['total_missing']} questão(ões) elegíveis para fechar o simulado sem lacunas. "
			"Nenhum quiz parcial foi gravado; gere e aprove o lote complementar ou reduza a escala."
		)

	# Final revalidation of every selected question before writing LMS Quiz
	validated_rows: list[tuple[Any, int]] = []
	ineligible: list[str] = []
	for section in fresh["sections"]:
		for item in section["questions"]:
			q_name = item["question"]
			if not frappe.db.exists("LMS Question", q_name):
				ineligible.append(q_name)
				continue
			q_doc = frappe.get_doc("LMS Question", q_name)
			if (
				getattr(q_doc, "trivia_status", None) != "Ready"
				or int(getattr(q_doc, "trivia_answer_key_pending", 0) or 0) != 0
				or int(getattr(q_doc, "trivia_deprecated", 0) or 0) != 0
			):
				ineligible.append(q_name)
				continue
			validated_rows.append((q_doc, int(item["marks"])))

	if ineligible:
		save_contest_draft(draft, data, status="Blocked")
		frappe.throw(
			f"Questões perderam elegibilidade antes de gravar o simulado ({', '.join(ineligible)}). Recarregue a prévia."
		)

	prof = fresh["exam_profile"]
	quiz_title = str(data.get("quiz_title") or f"Simulado · {position.name}").strip()[:135]
	if frappe.db.exists("LMS Quiz", {"title": quiz_title}):
		quiz_title = f"{quiz_title[:115]} · {draft.name[:8]}"

	quiz = frappe.new_doc("LMS Quiz")
	quiz.title = quiz_title
	quiz.passing_percentage = int(prof["passing_percentage"])
	quiz.duration = int(prof["exam_duration_minutes"])
	quiz.show_answers = 1
	quiz.shuffle_questions = 0
	quiz.enable_negative_marking = 1 if prof["enable_negative_marking"] else 0
	quiz.marks_to_cut = float(prof["marks_to_cut"]) if prof["enable_negative_marking"] else 0.0

	total_marks = 0
	for q_doc, q_marks in validated_rows:
		total_marks += q_marks
		quiz.append(
			"questions",
			{
				"question": q_doc.name,
				"question_detail": getattr(q_doc, "question", ""),
				"type": getattr(q_doc, "type", None) or "Choices",
				"marks": q_marks,
			},
		)
	quiz.total_marks = total_marks
	quiz.insert(ignore_permissions=True)

	draft.quiz = quiz.name
	data["materialized_quiz"] = quiz.name
	data["total_marks"] = total_marks
	return save_contest_draft(draft, data, status="Materialized")
