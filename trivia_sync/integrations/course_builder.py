import hashlib
import json
import re
import time
import traceback
import unicodedata
from contextlib import suppress
from typing import Any
from uuid import uuid4

import frappe

from trivia_sync.integrations import athena_research
from trivia_sync.integrations.ai_enricher import AIEnrichmentError, _question_payload, get_ai_adapter
from trivia_sync.integrations.background import (
	UnrecoverableJobError,
	clear_run_checkpoint_on_complete,
	create_sync_run,
	dispatch_background_job,
	load_run_checkpoint,
	load_run_parameters,
	record_run_outcome_on_failure,
	save_run_checkpoint,
)
from trivia_sync.integrations.course_identity import (
	assign_course_identity,
	course_slot,
	resolve_course_identity,
)
from trivia_sync.integrations.course_research import (
	course_lessons,
	course_research_options,
	coverage_gap,
	plan_digest,
	reference_html,
	revalidate_blueprint,
)
from trivia_sync.integrations.lms_questions import (
	SHARED_QUESTION_FILTER,
	is_course_quiz_question_eligible,
	strip_question_embeds,
)
from trivia_sync.integrations.pedagogy import (
	EDITORIAL_GUIDANCE,
	HISTORICAL_GUIDANCE,
	ITEM_EVIDENCE,
	depth_guidance,
)

whitelist = getattr(frappe, "whitelist", lambda: (lambda function: function))


COURSE_ROLES = ("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator")
VALID_LEVELS = {"mais", "180", "360"}
DEFAULT_COVER_IMAGE = "/assets/trivia_sync/images/athena_course_cover.svg"
SAVEPOINT = "athena_course_build"
MANUAL_SOURCES_SCOPE = "course-manual-sources"
LOCK_TTL = 2 * 60 * 60
RESUME_TTL = 24 * 60 * 60

# Structural ceilings protect the generator from runaway output. They are identical
# across depths; the learner objective, not lesson count, determines course scope.
COURSE_LIMITS = {"chapters": (1, 4), "lessons_per_chapter": (1, 6), "total_lessons": (1, 12)}
LEVEL_GUIDANCE = {level: depth_guidance(level) for level in ("mais", "180", "360")}

_STOPWORDS = {
	"como",
	"para",
	"sobre",
	"qual",
	"quais",
	"quando",
	"onde",
	"porque",
	"pela",
	"pelo",
	"pelos",
	"pelas",
	"uma",
	"uns",
	"umas",
	"dos",
	"das",
	"nos",
	"nas",
	"com",
	"sem",
	"entre",
	"este",
	"esta",
	"esse",
	"essa",
	"isso",
	"aquilo",
	"seria",
	"foram",
	"seja",
	"crie",
	"criar",
	"curso",
	"aula",
	"aulas",
	"baseado",
	"questao",
}

# Checagem determinística de vazamento de gabarito (item 12). Heurística: ajuste ao seu corpus.
_LEAK_PATTERNS = [
	re.compile(r"\bgabarito\b", re.I),
	re.compile(
		r"\b(alternativa|letra|item|op[cç][aã]o)\s*\(?[a-j]\)?\s*(é|e|seria)\s+(a\s+)?(correta|certa|verdadeira)",
		re.I,
	),
	re.compile(r"\b(resposta|alternativa)\s+correta\s+(é|e)\b", re.I),
	re.compile(r"\bcorreta\s*[:\-–]\s*\(?[a-j]\)?\b", re.I),
]


class _ContentRejected(Exception):
	"""Resposta do LLM válida no schema, mas reprovada por regra de conteúdo."""


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------


def _require_course_role() -> None:
	frappe.only_for(COURSE_ROLES)


def _normalize(text: str) -> str:
	decomposed = unicodedata.normalize("NFKD", str(text or ""))
	return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _sanitize_html(raw_html: str) -> str:
	"""Falha fechado: se o sanitizador não rodar, o conteúdo é descartado."""
	text = str(raw_html or "").strip()
	if not text:
		return ""
	try:
		from frappe.utils.html_utils import sanitize_html

		return sanitize_html(text, always_sanitize=True)
	except ImportError:
		if hasattr(frappe, "utils") and hasattr(frappe.utils, "sanitize_html"):
			return frappe.utils.sanitize_html(text)
		frappe.log_error(traceback.format_exc(), "Trivia Sync · sanitize_html indisponível")
		raise AIEnrichmentError("Falha ao sanitizar o HTML gerado; conteúdo descartado por segurança.")
	except Exception:
		frappe.log_error(traceback.format_exc(), "Trivia Sync · sanitize_html falhou")
		raise AIEnrichmentError("Falha ao sanitizar o HTML gerado; conteúdo descartado por segurança.")


def _plain_snippet(raw_html: str, max_len: int = 240) -> str:
	plain = re.sub(r"<[^>]+>", " ", str(raw_html or ""))
	plain = re.sub(r"\s+", " ", plain).strip()
	if len(plain) > max_len:
		return plain[: max_len - 1].rstrip() + "…"
	return plain


def _find_answer_leak(plain: str) -> str | None:
	for pattern in _LEAK_PATTERNS:
		if match := pattern.search(plain):
			return match.group(0)
	return None


def _extract_keywords(text: str, max_terms: int = 6) -> list[str]:
	"""Keywords sem acento (a collation utf8mb4_unicode_ci do MariaDB é accent-insensitive no LIKE)."""
	words = re.findall(r"[a-z0-9]{4,}", _normalize(text))
	seen: list[str] = []
	for w in words:
		if w not in _STOPWORDS and w not in seen:
			seen.append(w)
		if len(seen) >= max_terms:
			break
	return seen


def _load_methodology(methodology: str | None) -> str:
	if methodology and frappe.db.exists("Trivia Methodology", methodology):
		m_doc = frappe.get_doc("Trivia Methodology", methodology)
		if getattr(m_doc, "active", 1):
			return str(getattr(m_doc, "instructions", "") or "").strip()
	return ""


def _blueprint_structure_error(blueprint: dict[str, Any]) -> str | None:
	lim = COURSE_LIMITS
	chapters = blueprint.get("chapters")
	if not isinstance(chapters, list) or not chapters:
		return "A ementa precisa ter ao menos um capítulo com aulas."
	if len(chapters) > lim["chapters"][1]:
		return (
			f"A ementa tem {len(chapters)} capítulos; o limite é {lim['chapters'][1]}. "
			"Reduza ou divida a ementa antes de gerar; o rascunho foi preservado."
		)
	total_lessons = 0
	for idx, ch in enumerate(chapters, start=1):
		items = ch.get("lessons") if isinstance(ch, dict) else None
		if not isinstance(items, list) or not items:
			return f"O capítulo {idx} precisa ter ao menos uma aula; o rascunho foi preservado."
		if len(items) > lim["lessons_per_chapter"][1]:
			ch_title = str(ch.get("title") or f"Capítulo {idx}").strip()
			return (
				f"O capítulo '{ch_title}' tem {len(items)} aulas; o limite por capítulo é {lim['lessons_per_chapter'][1]}. "
				"Ajuste a ementa antes de gerar; o rascunho foi preservado."
			)
		if any(not isinstance(item, dict) for item in items):
			return f"Revise a estrutura de aula no capítulo {idx} antes de gerar."
		total_lessons += len(items)
	if total_lessons > lim["total_lessons"][1]:
		return (
			f"A ementa tem {total_lessons} aulas no total; o limite é {lim['total_lessons'][1]} aulas geradas "
			"(o quiz acrescenta a aula prática à parte). Reduza a ementa antes de gerar; o rascunho foi preservado."
		)
	return None


def _validate_quiz_selection(question_names: list[str] | None, *, lock=False) -> tuple[dict[str, Any], list[str]]:
	selected: dict[str, Any] = {}
	ineligible: list[str] = []
	if question_names is None:
		question_names = []
	if not isinstance(question_names, list) or any(not isinstance(name, str) for name in question_names):
		frappe.throw("Selecione as questões do quiz em uma lista de identificadores.")
	for name in dict.fromkeys(name.strip() for name in question_names if name.strip()):
		if not frappe.db.exists("LMS Question", name):
			ineligible.append(name)
			continue
		try:
			question = frappe.get_doc("LMS Question", name, for_update=True) if lock else frappe.get_doc("LMS Question", name)
		except frappe.DoesNotExistError:
			ineligible.append(name)
			continue
		if is_course_quiz_question_eligible(question):
			selected[name] = question
		else:
			ineligible.append(name)
	return selected, ineligible


# ---------------------------------------------------------------------------
# LLM: retry/backoff + validação pós-geração
# ---------------------------------------------------------------------------


def _chat_json_retry(adapter, messages, name, schema, max_tokens, attempts: int = 3, validator=None):
	last_err: Exception | None = None
	current = list(messages)
	for attempt in range(1, attempts + 1):
		backoff = True
		try:
			data = adapter._chat_json(current, name, schema, max_tokens)
			if validator:
				problem = validator(data)
				if problem:
					raise _ContentRejected(problem)
			return data
		except _ContentRejected as exc:
			last_err = exc
			backoff = False
			current = list(messages) + [
				{
					"role": "user",
					"content": f"Sua resposta anterior foi rejeitada: {exc}. Reescreva corrigindo exatamente isso.",
				}
			]
		except Exception as exc:
			last_err = exc
			frappe.log_error(traceback.format_exc(), f"Trivia Sync · {name} tentativa {attempt}")
		if backoff and attempt < attempts:
			time.sleep(min(2**attempt, 20))
	raise AIEnrichmentError(f"{name}: falhou após {attempts} tentativas ({last_err}).")


def _validate_lesson(data: dict[str, Any]) -> str | None:
	html = data.get("html_content")
	if not isinstance(html, str):
		return "retorne o conteúdo da aula como HTML"
	plain = _plain_snippet(html, 10**6)
	if not plain:
		return "o conteúdo da aula está vazio"
	summary = data.get("summary")
	if not isinstance(summary, str) or not summary.strip():
		return "a aula precisa de um resumo para orientar as próximas aulas"
	if leak := _find_answer_leak(plain):
		return f"a aula não pode mencionar gabarito ou alternativa correta (trecho: '{leak}')"
	return None


# ---------------------------------------------------------------------------
# Busca de contexto (ranqueada, poucas queries, erros logados)
# ---------------------------------------------------------------------------


def _query_bank(base_filters, or_filters, fields, limit, label) -> list[dict[str, Any]]:
	if not or_filters:
		return []
	try:
		return (
			frappe.get_all(
				"LMS Question",
				filters=base_filters,
				or_filters=or_filters,
				fields=fields,
				order_by="modified desc",
				limit_page_length=limit,
			)
			or []
		)
	except Exception:
		frappe.log_error(traceback.format_exc(), f"Trivia Sync · busca de questões ({label})")
		return []


def _find_related_bank_questions(
	seed_doc=None,
	prompt: str = "",
	subject: str | None = None,
	topic: str | None = None,
	limit: int = 20,
) -> list[dict[str, Any]]:
	"""Ready, não depreciadas, ranqueadas: tópico > assunto > matéria/subject > keywords."""
	fields = [
		"name",
		"trivia_qcode",
		"trivia_title",
		"question",
		"trivia_materia",
		"trivia_assunto",
		"trivia_banca",
		"trivia_ano",
		"trivia_deprecated",
		"trivia_answer_key_pending",
		"trivia_ai_learning_objective",
		"trivia_topic_link",
		"trivia_subject_link",
	]
	eff_topic = topic or (getattr(seed_doc, "trivia_topic_link", None) if seed_doc else None)
	eff_subject = subject or (getattr(seed_doc, "trivia_subject_link", None) if seed_doc else None)
	seed_assunto = getattr(seed_doc, "trivia_assunto", None) if seed_doc else None
	seed_materia = getattr(seed_doc, "trivia_materia", None) if seed_doc else None
	keywords = _extract_keywords(prompt)

	base_filters: dict[str, Any] = {
		**SHARED_QUESTION_FILTER,
		"type": "Choices",
		"trivia_status": "Ready",
		"trivia_deprecated": ["!=", 1],
		"trivia_answer_key_pending": ["!=", 1],
	}

	structural: list[list[Any]] = []
	if eff_topic:
		structural.append(["trivia_topic_link", "=", eff_topic])
	if seed_assunto:
		structural.append(["trivia_assunto", "=", seed_assunto])
	if eff_subject:
		structural.append(["trivia_subject_link", "=", eff_subject])
	if seed_materia:
		structural.append(["trivia_materia", "=", seed_materia])

	by_keyword: list[list[Any]] = []
	for kw in keywords[:4]:
		for field in ("trivia_title", "trivia_assunto", "question"):
			by_keyword.append([field, "like", f"%{kw}%"])

	pool: dict[str, dict[str, Any]] = {}
	for label, ors in (("estrutural", structural), ("keywords", by_keyword)):
		for row in _query_bank(base_filters, ors, fields, 100, label):
			pool.setdefault(row["name"], row)

	def _score(row: dict[str, Any]) -> int:
		score = 0
		if eff_topic and row.get("trivia_topic_link") == eff_topic:
			score += 100
		if seed_assunto and row.get("trivia_assunto") == seed_assunto:
			score += 60
		if eff_subject and row.get("trivia_subject_link") == eff_subject:
			score += 40
		if seed_materia and row.get("trivia_materia") == seed_materia:
			score += 20
		hay = _normalize(
			" ".join(str(row.get(k) or "") for k in ("trivia_title", "trivia_assunto", "question"))
		)
		return score + 5 * sum(1 for kw in keywords if kw in hay)

	ranked = sorted(pool.values(), key=_score, reverse=True)

	results: list[dict[str, Any]] = []
	seen: set[str] = set()

	def _add(row: dict[str, Any]) -> None:
		name = row.get("name")
		if not name or name in seen:
			return
		seen.add(name)
		clean_q = strip_question_embeds(row.get("question") or "")
		results.append(
			{
				"name": name,
				"qcode": row.get("trivia_qcode") or name,
				"title": row.get("trivia_title") or _plain_snippet(clean_q, 110) or name,
				"enunciado": _plain_snippet(clean_q, 280),
				"materia": row.get("trivia_materia") or "",
				"assunto": row.get("trivia_assunto") or "",
				"banca": row.get("trivia_banca") or "",
				"ano": row.get("trivia_ano") or "",
				"learning_objective": _plain_snippet(row.get("trivia_ai_learning_objective") or "", 300),
				"deprecated": bool(int(row.get("trivia_deprecated") or 0)),
			}
		)

	if (
		seed_doc is not None
		and not getattr(seed_doc, "trivia_assessment_quiz", None)
		and getattr(seed_doc, "trivia_status", None) == "Ready"
		and getattr(seed_doc, "type", None) == "Choices"
		and not int(getattr(seed_doc, "trivia_answer_key_pending", 0) or 0)
		and not int(getattr(seed_doc, "trivia_deprecated", 0) or 0)
	):
		_add(
			{
				"name": seed_doc.name,
				"trivia_qcode": getattr(seed_doc, "trivia_qcode", None),
				"trivia_title": getattr(seed_doc, "trivia_title", None),
				"question": getattr(seed_doc, "question", None),
				"trivia_materia": seed_materia,
				"trivia_assunto": seed_assunto,
				"trivia_banca": getattr(seed_doc, "trivia_banca", None),
				"trivia_ano": getattr(seed_doc, "trivia_ano", None),
				"trivia_deprecated": getattr(seed_doc, "trivia_deprecated", 0),
				"trivia_ai_learning_objective": getattr(seed_doc, "trivia_ai_learning_objective", ""),
			}
		)
	for row in ranked:
		if len(results) >= limit:
			break
		_add(row)
	return results[:limit]


def _gather_knowledge_context(seed_doc=None, keywords: list[str] | None = None) -> list[dict[str, str]]:
	pages: list[dict[str, str]] = []
	seen: set[str] = set()
	page_fields = ["name", "title", "summary", "explanation", "exam_traps"]

	def _append_page(p: dict[str, Any]) -> None:
		name = p.get("name")
		if not name or name in seen:
			return
		seen.add(name)
		pages.append(
			{
				"title": str(p.get("title") or ""),
				"summary": str(p.get("summary") or ""),
				"explanation": _plain_snippet(p.get("explanation") or "", 600),
				"exam_traps": _plain_snippet(p.get("exam_traps") or "", 400),
			}
		)

	if seed_doc is not None:
		linked = [
			getattr(r, "knowledge_page", None) if not isinstance(r, dict) else r.get("knowledge_page")
			for r in (getattr(seed_doc, "trivia_knowledge_pages", None) or [])
		]
		linked = [n for n in linked if n]
		if linked:
			try:
				for r in (
					frappe.get_all(
						"Trivia Knowledge Page",
						filters={"name": ["in", linked], "status": "Published"},
						fields=page_fields,
						order_by="name asc",
					)
					or []
				):
					_append_page(r)
			except Exception:
				frappe.log_error(traceback.format_exc(), "Trivia Sync · páginas de conhecimento vinculadas")

	kws = (keywords or [])[:3]
	if kws and len(pages) < 6:
		try:
			for r in (
				frappe.get_all(
					"Trivia Knowledge Page",
					filters={"status": "Published"},
					or_filters=[["title", "like", f"%{kw}%"] for kw in kws],
					fields=page_fields,
					order_by="name asc",
					limit_page_length=6,
				)
				or []
			):
				_append_page(r)
		except Exception:
			frappe.log_error(traceback.format_exc(), "Trivia Sync · páginas de conhecimento por keyword")

	return pages[:6]


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------


def _build_course_blueprint_messages(context_payload: dict[str, Any], level: str):
	lim = COURSE_LIMITS
	schema = {
		"type": "object",
		"additionalProperties": False,
		"required": [
			"course_title",
			"short_introduction",
			"course_description",
			"learning_outcome",
			"source_limitations",
			"chapters",
			"quiz_title",
			"recommended_question_names",
		],
		"properties": {
			"course_title": {"type": "string", "minLength": 8, "maxLength": 120},
			"short_introduction": {"type": "string", "minLength": 15, "maxLength": 280},
			"course_description": {"type": "string", "minLength": 30, "maxLength": 1500},
			"learning_outcome": {"type": "string", "maxLength": 300},
			"source_limitations": {"type": "string", "maxLength": 500},
			"chapters": {
				"type": "array",
				"minItems": lim["chapters"][0],
				"maxItems": lim["chapters"][1],
				"items": {
					"type": "object",
					"additionalProperties": False,
					"required": ["title", "description", "lessons"],
					"properties": {
						"title": {"type": "string", "minLength": 5, "maxLength": 120},
						"description": {"type": "string", "minLength": 10, "maxLength": 300},
						"lessons": {
							"type": "array",
							"minItems": lim["lessons_per_chapter"][0],
							"maxItems": lim["lessons_per_chapter"][1],
							"items": {
								"type": "object",
								"additionalProperties": False,
								"required": ["title", "objective", "key_points", "retrieval"],
								"properties": {
									"title": {"type": "string", "minLength": 5, "maxLength": 120},
									"objective": {"type": "string", "maxLength": 300},
									"retrieval": {"type": "string", "maxLength": 400},
									"key_points": {
										"type": "array",
										"maxItems": 6,
										"items": {"type": "string"},
									},
								},
							},
						},
					},
				},
			},
			"quiz_title": {"type": "string", "minLength": 5, "maxLength": 120},
			"recommended_question_names": {"type": "array", "maxItems": 15, "items": {"type": "string"}},
		},
	}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena, arquiteta pedagógica especialista em concursos públicos brasileiros na plataforma Trivia Concursos. "
				"Reconstrua uma progressão de aprendizagem coerente a partir da questão-semente e/ou da pergunta norteadora do professor; "
				"selecione somente os conceitos e etapas que o objetivo realmente exige e evite aulas redundantes ou criadas para preencher uma quantidade. "
				f"Objetivo cognitivo escolhido: {LEVEL_GUIDANCE[level]} {ITEM_EVIDENCE} {HISTORICAL_GUIDANCE} {EDITORIAL_GUIDANCE} "
				"A quantidade de capítulos e aulas deve acompanhar o escopo real da aprendizagem, não o nível escolhido; os limites estruturais são apenas tetos técnicos. "
				"Em learning_outcome, formule o que o estudante será capaz de fazer ao final. Infira um ponto de partida a partir dos pré-requisitos que a competência exige, "
				"sem presumir o que este estudante já sabe. Cada objective deve avançar um passo distinto e verificável em direção ao resultado. "
				"Ordene por dependência quando pertinente e agrupe etapas que funcionem melhor juntas. Em source_limitations, registre a lacuna que muda o que pode ser ensinado, ou texto vazio. "
				"Em retrieval, planeje uma verificação breve e original com ação e critério de êxito quando ajudar o objetivo. Use texto vazio nas demais aulas. "
				"Se nenhuma questão de banco se alinhar, inclua ao menos uma verificação independente que permita ao aluno demonstrar o resultado esperado. "
				"Planeje a prática para avaliar os objetivos ensinados: compare cada objetivo das aulas aos objetivos de aprendizagem das questões disponíveis e selecione questões que cubram competências distintas do curso, não apenas o mesmo assunto. "
				"Use enunciado e metadados temáticos como evidência complementar quando o objetivo da questão estiver ausente; não presuma alinhamento por título parecido. "
				"Em recommended_question_names, selecione APENAS valores exatos do campo 'name' presentes em questoes_disponiveis_no_banco com alinhamento claro a um ou mais objetivos (ou lista vazia se nenhuma se aplicar); evite itens redundantes quando houver cobertura complementar. "
				"Títulos, introdução e descrições são públicos. Apresente as competências sem mencionar o gabarito nem revelar respostas aos itens de origem. "
				"Não inclua a aula de Quiz dentro da lista de lessons teóricas (o sistema adicionará automaticamente a aula prática com o LMS Quiz ao final). "
				"Responda exclusivamente em português brasileiro no JSON Schema solicitado."
			),
		},
		{"role": "user", "content": json.dumps(context_payload, ensure_ascii=False)},
	]
	return messages, schema


def _validate_generated_blueprint(blueprint: dict[str, Any]) -> str | None:
	if problem := _blueprint_structure_error(blueprint):
		return problem
	chapters = blueprint["chapters"]
	lessons = [lesson for chapter in chapters for lesson in chapter["lessons"]]
	outcome = blueprint.get("learning_outcome")
	if not isinstance(outcome, str) or not outcome.strip():
		return "informe um resultado de aprendizagem verificável para o curso"
	objectives = set()
	for lesson in lessons:
		text = lesson.get("objective") if isinstance(lesson, dict) else None
		objective = _normalize(text).strip(" .!?") if isinstance(text, str) else ""
		if not objective or objective in objectives:
			return "cada aula precisa de um objetivo pedagógico próprio e distinto"
		objectives.add(objective)
	public_copy = [
		*(blueprint.get(key) for key in ("course_title", "short_introduction", "course_description", "quiz_title")),
		*(chapter.get(key) for chapter in chapters for key in ("title", "description")),
		*(lesson.get("title") for lesson in lessons),
	]
	for field in public_copy:
		if field and (leak := _find_answer_leak(_plain_snippet(field, 1500))):
			return f"títulos e descrições públicas não podem mencionar gabarito ou alternativa correta (trecho: '{leak}')"
	return None


def _build_lesson_writer_messages(
	course_title: str,
	chapter_title: str,
	lesson_spec: dict[str, Any],
	level: str,
	methodology_text: str,
	pedagogical_context: dict[str, Any],
	syllabus: list[dict[str, Any]],
	previous_lessons: list[dict[str, str]],
	learning_outcome: str = "",
	source_limitations: str = "",
):
	schema = {
		"type": "object",
		"additionalProperties": False,
		"required": ["html_content", "summary"],
		"properties": {
			"html_content": {"type": "string", "minLength": 1},
			"summary": {"type": "string", "minLength": 1, "maxLength": 350},
		},
	}
	payload = {
		"curso": course_title,
		"capitulo": chapter_title,
		"aula": lesson_spec,
		"nivel": level,
		"resultado_de_aprendizagem": learning_outcome,
		"limites_das_fontes": source_limitations,
		"metodologia": methodology_text,
		"contexto_pedagogico": pedagogical_context,
		"ementa_completa": syllabus,
		"aulas_anteriores": previous_lessons,
	}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena, professora especialista em concursos públicos brasileiros redigindo uma aula para a plataforma Trivia Concursos. "
				f"{depth_guidance(level)} {ITEM_EVIDENCE} {HISTORICAL_GUIDANCE} {EDITORIAL_GUIDANCE} "
				"Escreva html_content em HTML limpo e bem estruturado (<h2>, <h3>, <p>, <ul>, <li>, <strong>, <blockquote>, <table> quando útil para quadros comparativos ou lançamentos). "
				"Use o objetivo da aula para avançar em direção ao resultado do curso. Ensine os pontos pertinentes com exemplo, comparação, demonstração ou cálculo conforme a necessidade. "
				"Se o plano e as fontes atuais divergirem, explicite o limite e trabalhe somente com a parte sustentada. "
				"Quando retrieval estiver preenchido, proponha o desafio planejado e permita que o aluno tente antes de oferecer um critério de autocorreção. Use um caso distinto dos itens do banco. "
				"Em summary, registre o que foi ensinado concretamente para orientar a continuidade. "
				"Use 'ementa_completa' para saber onde esta aula se encaixa e 'aulas_anteriores' para NÃO repetir o que já foi explicado: "
				"retome em uma frase, faça a transição e avance. Não antecipe conteúdo de aulas posteriores. "
				"REGRA CRÍTICA: NUNCA entregue nem cite o gabarito literal das questões do banco, nem use a palavra 'gabarito' "
				"(o aluno resolverá essas questões no Quiz final do curso). "
				"Responda exclusivamente em português brasileiro no JSON Schema solicitado."
			),
		},
		{"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
	]
	return messages, schema


# ---------------------------------------------------------------------------
# Estágio 1: planejamento da ementa
# ---------------------------------------------------------------------------


def _requires_course_research(settings, *, seed=None, prompt="", subject=None, topic=None, blueprint=None):
	if not athena_research.enabled(settings):
		return False
	return athena_research.is_legal(
		prompt, subject, topic,
		*(getattr(seed, field, "") for field in (
			"trivia_title", "trivia_materia", "trivia_assunto", "trivia_deprecated_law", "question",
		)),
		json.dumps(blueprint, ensure_ascii=False) if blueprint else "",
	)


def _course_target(name, *, lock=False):
	if not name:
		return
	if lock:
		course = frappe.get_doc("LMS Course", name, for_update=True)
	else:
		course = frappe.get_doc("LMS Course", name)
	course.check_permission("write")
	if int(course.published or 0):
		frappe.throw("A pesquisa jurídica da Athena só pode ser aplicada a cursos em rascunho.")


def _course_plan_key(owner, token):
	return f"trivia_sync:course-plan:{owner}:{token}"


def _planned_course(result, params):
	if params.get("course_identity") is None:
		return result
	token = uuid4().hex
	frappe.cache().set_value(_course_plan_key(frappe.session.user, token), {
		key: params.get(key) for key in (
			"course_identity", "target_course", "seed_question", "prompt", "use_teacher_materials",
		)
	}, expires_in_sec=RESUME_TTL)
	return {
		**result, "plan_token": token, "theme": params.get("theme"), "methodology": params.get("methodology"),
		"level": params["level"],
	}


def plan_course_blueprint(
	seed_question=None, prompt="", level=None, methodology=None, use_teacher_materials=True,
	subject=None, topic=None, target_course=None, include_quiz=True, jurisdiction=None,
	reference_date=None, comparison_date=None, manual_sources=None, edited_blueprint=None, theme=None,
):
	"""Planeja diretamente ou enfileira a pesquisa jurídica antes de validar a ementa."""
	_require_course_role()
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Ative a Athena em Trivia Sync Settings antes de planejar um curso.")
	if not (theme or target_course) and level not in VALID_LEVELS:
		level = "180"
	prompt = str(prompt or "").strip()
	seed = frappe.get_doc("LMS Question", seed_question) if seed_question else None
	if not seed and not str(prompt or "").strip() and not edited_blueprint:
		frappe.throw("Informe uma questão-base ou escreva uma pergunta/tema norteador para a Athena.")
	identity = resolve_course_identity(level, methodology, theme, target_course) if theme or target_course else None
	if identity is not None:
		level, methodology, theme = (identity[key] for key in ("level", "methodology", "theme"))
	options = dict(
		seed_question=seed_question, prompt=prompt, level=level, methodology=methodology,
		use_teacher_materials=use_teacher_materials, subject=subject, topic=topic,
	)
	if identity is not None:
		options["methodology_text"] = identity["methodology_text"]
	plan_params = {**options, "theme": theme, "course_identity": identity, "target_course": target_course}
	edited = _parse_edited_blueprint(edited_blueprint) if edited_blueprint else None
	if not athena_research.enabled(settings):
		return _planned_course(_draft_course_blueprint(**options), plan_params)
	target_title = frappe.db.get_value("LMS Course", target_course, "title") if target_course else ""
	if not (
		jurisdiction not in (None, "", "auto") or reference_date or comparison_date or manual_sources
		or _requires_course_research(settings, seed=seed, prompt=prompt, subject=subject, topic=topic, blueprint=edited)
		or athena_research.is_legal(target_title)
	):
		draft = _draft_course_blueprint(**options)
		if not _requires_course_research(settings, blueprint=draft["blueprint"]):
			return _planned_course(draft, plan_params)
		edited = draft["blueprint"]

	_course_target(target_course)
	try:
		research_options = course_research_options(jurisdiction, reference_date, comparison_date, manual_sources)
	except ValueError as exc:
		frappe.throw(str(exc))
	manual_sources = research_options.pop("manual_sources")
	params = {
		**plan_params, "course_phase": "plan", "include_quiz": include_quiz,
		"owner_user": frappe.session.user, "research_options": research_options, "blueprint": edited,
	}
	if manual_sources:
		private_inputs = athena_research._save_snapshot(
			params["owner_user"], "course", MANUAL_SOURCES_SCOPE, {"manual_sources": manual_sources},
		)
		params["manual_sources_id"] = private_inputs["id"]
	run_name = _new_run(current_operation="Na fila para pesquisa jurídica da ementa...", parameters=params)
	return _dispatch_course_plan(run_name, params)


def _dispatch_course_plan(run_name, params):
	dispatched = dispatch_background_job(
		f"{__name__}._run_course_plan", kwargs={"run_name": run_name, "params": params}, queue="long",
		timeout=3600, job_name=f"athena_course_plan_{run_name}", run_name=run_name,
	)
	return {"run": run_name, "status": "Queued", **dispatched}


def _read_course_research_options(params):
	options = dict(params["research_options"])
	if params.get("manual_sources_id"):
		inputs = athena_research.load_snapshot(
			params["manual_sources_id"], owner=params.get("evidence_owner") or params["owner_user"],
			kind="course", subject=MANUAL_SOURCES_SCOPE,
		)
		options["manual_sources"] = inputs["manual_sources"]
	return options


def _persist_course_params(run_name, params):
	frappe.db.set_value(
		"Trivia Sync Run", run_name, "parameters_json",
		json.dumps(params, ensure_ascii=False, default=str), update_modified=False,
	)


def _model_metadata(adapter):
	metadata = getattr(adapter, "last_call_metadata", {}) or {}
	return {key: metadata[key] for key in (
		"requested_model", "model", "provider", "requested_effort", "reasoning_effort",
	) if metadata.get(key) is not None}


def _course_evidence_blocked(run_name, params):
	_persist_course_params(run_name, params)
	frappe.db.set_value(
		"Trivia Sync Run", run_name,
		{"status": "Blocked", "resumable": 0, "finished_at": frappe.utils.now_datetime(),
		 "current_operation": "Ementa salva com lacunas de evidência", "error_log": "\n".join(params["gaps"])},
		update_modified=False,
	)
	frappe.db.commit()
	return {"run": run_name, "status": "Blocked", "gaps": params["gaps"]}


def _run_course_plan(run_name, params):
	"""Mantém a ementa editável mesmo quando faltam fontes oficiais."""
	frappe.db.set_value(
		"Trivia Sync Run", run_name, {"status": "Running", "started_at": frappe.utils.now_datetime()},
		update_modified=False,
	)
	try:
		_progress(run_name, 5, "Estruturando a ementa para pesquisa jurídica")
		settings = frappe.get_single("Trivia Sync Settings")
		if not athena_research.enabled(settings) or not settings.ai_enabled:
			raise UnrecoverableJobError("Ative a pesquisa jurídica da Athena para validar a ementa.")
		adapter = get_ai_adapter(settings)
		blueprint = params.get("blueprint")
		if not blueprint:
			draft = _draft_course_blueprint(
				**{key: params[key] for key in (
					"seed_question", "prompt", "level", "methodology", "use_teacher_materials", "subject", "topic",
				)},
				methodology_text=params.get("methodology_text"),
				provisional=True,
			)
			blueprint = params["blueprint"] = draft["blueprint"]
			params["bank_candidates"] = draft["bank_candidates"]
			_persist_course_params(run_name, params)

		_progress(run_name, 25, "Pesquisando fontes oficiais aplicáveis à ementa")
		seed = frappe.get_doc("LMS Question", params["seed_question"]) if params.get("seed_question") else None
		context = _pedagogical_context(seed, params["prompt"], False)
		item = context.get("questao_referencia") or {}
		snapshot = athena_research.research(
			settings, adapter,
			context={"orientacao": params["prompt"], "ementa": blueprint,
				"questao": {key: item.get(key) for key in ("enunciado", "materia", "assunto", "ano")}},
			owner=params["owner_user"], kind="course", subject=run_name,
			**_read_course_research_options(params),
		)
		params["evidence_id"] = snapshot["id"]
		_persist_course_params(run_name, params)
		_progress(run_name, 70, "Verificando a cobertura de cada aula")
		params["gaps"] = _verify_course_plan(adapter, blueprint, snapshot)
		params["plan_digest"] = plan_digest(blueprint)
		params["model"] = adapter.model
		params["research_model_metadata"] = _model_metadata(adapter)
		if params["gaps"]:
			_course_evidence_blocked(run_name, params)
			return
		_persist_course_params(run_name, params)
		frappe.db.set_value(
			"Trivia Sync Run", run_name,
			{"status": "Completed", "finished_at": frappe.utils.now_datetime(), "error_log": None,
			 "current_operation": "Ementa validada para edição"},
			update_modified=False,
		)
		frappe.db.commit()
	except Exception as exc:
		record_run_outcome_on_failure(
			run_name, exc, traceback.format_exc(), has_valid_params=True,
			checkpoint_summary="Ementa salva" if params.get("blueprint") else "Pesquisa jurídica pendente",
		)


def _verify_course_plan(adapter, blueprint, snapshot):
	if snapshot["status"] == "ready":
		try:
			revalidate_blueprint(adapter, blueprint, snapshot)
		except athena_research.ResearchBlocked as exc:
			return [str(exc)]
	return coverage_gap(blueprint, snapshot)


def _draft_course_blueprint(
	seed_question: str | None = None,
	prompt: str = "",
	level: str = "180",
	methodology: str | None = None,
	use_teacher_materials: bool = True,
	subject: str | None = None,
	topic: str | None = None,
	provisional: bool = False,
	methodology_text: str | None = None,
) -> dict[str, Any]:
	"""Stage 1: Build an editable Athena course blueprint + matched Ready bank questions."""
	_require_course_role()
	clean_level = level if level in VALID_LEVELS else "180"
	clean_prompt = str(prompt or "").strip()

	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Ative a Athena em Trivia Sync Settings antes de planejar um curso.")

	seed_doc = None
	if seed_question:
		if not frappe.db.exists("LMS Question", seed_question):
			frappe.throw(f"Questão {seed_question} não encontrada.")
		seed_doc = frappe.get_doc("LMS Question", seed_question)

	if not seed_doc and not clean_prompt:
		frappe.throw("Informe uma questão-base ou escreva uma pergunta/tema norteador para a Athena.")

	if methodology_text is None:
		methodology_text = _load_methodology(methodology)

	context = _pedagogical_context(seed_doc, clean_prompt, use_teacher_materials)
	bank_candidates = _find_related_bank_questions(
		seed_doc=seed_doc, prompt=clean_prompt, subject=subject, topic=topic, limit=20
	)
	context_payload = {
		"pergunta_ou_instrucao_do_professor": clean_prompt,
		"questao_semente": context.get("questao_referencia"),
		"comentario_do_professor": context.get("comentario_do_professor"),
		"metodologia": methodology_text,
		"paginas_de_conhecimento": context.get("paginas_de_conhecimento", []),
		"questoes_disponiveis_no_banco": [
			{
				"name": q["name"],
				"qcode": q["qcode"],
				"title": q["title"],
				"enunciado": q["enunciado"],
				"materia": q["materia"],
				"assunto": q["assunto"],
				"objetivo_de_aprendizagem": q["learning_objective"],
			}
			for q in bank_candidates
		],
	}

	adapter = get_ai_adapter(settings)
	messages, schema = _build_course_blueprint_messages(context_payload, clean_level)
	if provisional:
		messages[0]["content"] += (
			" Esta é uma ementa provisória, anterior à pesquisa oficial. Formule títulos e objetivos de investigação "
			"sem antecipar conclusões jurídicas, atribuir vigência ou afirmar o teor de normas."
		)
	valid_names = {q["name"] for q in bank_candidates}

	def validate_plan(plan):
		problem = _validate_generated_blueprint(plan)
		if problem:
			return problem
		selected = plan.get("recommended_question_names") or []
		if not isinstance(selected, list) or any(not isinstance(q, str) for q in selected):
			return "informe os IDs do banco como uma lista de textos"
		if not valid_names.intersection(selected) and not any(
			str(lesson.get("retrieval") or "").strip()
			for chapter in plan["chapters"] for lesson in chapter["lessons"]
		):
			return "planeje uma verificação de aprendizagem independente quando não houver item elegível do banco"
		return None

	blueprint = _chat_json_retry(adapter, messages, "athena_course_blueprint", schema, 3500, validator=validate_plan)
	rec_names = [n for n in (blueprint.get("recommended_question_names") or []) if n in valid_names]
	blueprint["recommended_question_names"] = list(dict.fromkeys(rec_names))
	return {
		"blueprint": blueprint,
		"bank_candidates": bank_candidates,
		"level": clean_level,
		"model": adapter.model,
	}


# ---------------------------------------------------------------------------
# Estágio 2: geração (fila `long`) + materialização atômica
# ---------------------------------------------------------------------------


def _apply_safe_course_defaults(course, owner_user: str) -> None:
	"""Populate Frappe LMS v16 mandatory fields safely on a new draft LMS Course."""
	course.published = 0
	if hasattr(course, "upcoming"):
		course.upcoming = 0
	if hasattr(course, "paid_course"):
		course.paid_course = 0

	try:
		meta = frappe.get_meta("LMS Course") if hasattr(frappe, "get_meta") else None
	except Exception:
		meta = None

	if meta:
		if meta.get_field("instructors") and not getattr(course, "instructors", None):
			course.append("instructors", {"instructor": owner_user})
		img_field = meta.get_field("image")
		if img_field and getattr(img_field, "reqd", 0) and not getattr(course, "image", None):
			course.image = DEFAULT_COVER_IMAGE
	else:
		if hasattr(course, "instructors") and not getattr(course, "instructors", None):
			course.append("instructors", {"instructor": owner_user})
	if not getattr(course, "image", None):
		course.image = DEFAULT_COVER_IMAGE


def _unique_quiz_title(base_title: str) -> str:
	clean = re.sub(r"\s+", " ", str(base_title or "Quiz de Fixação")).strip()[:125]
	if not frappe.db.exists("LMS Quiz", {"title": clean}):
		return clean
	for idx in range(2, 50):
		candidate = f"{clean[:118]} · {idx}"
		if not frappe.db.exists("LMS Quiz", {"title": candidate}):
			return candidate
	return f"{clean[:110]} · {frappe.generate_hash(length=6)}"


def _fingerprint(blueprint: dict[str, Any], target_course, seed_question, level: str, theme=None) -> str:
	raw = json.dumps(
		{
			"target": target_course,
			"seed": seed_question,
			"level": level,
			**({"theme": theme} if theme else {}),
			"title": blueprint.get("course_title"),
			"chapters": [
				[c.get("title"), [l.get("title") for l in (c.get("lessons") or [])]]
				for c in (blueprint.get("chapters") or [])
			],
		},
		sort_keys=True,
		ensure_ascii=False,
	)
	return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _lock_key(fp: str) -> str:
	return f"trivia_sync:course_lock:{fp}"


def _payload_key(run_name: str) -> str:
	return f"trivia_sync:course_payload:{run_name}"


def _lessons_key(run_name: str) -> str:
	return f"trivia_sync:course_lessons:{run_name}"


def _progress(run_name: str, percent: float, text: str) -> None:
	values = {"current_operation": text[:140]}
	if hasattr(frappe.db, "has_column") and frappe.db.has_column("Trivia Sync Run", "heartbeat_at"):
		values["heartbeat_at"] = frappe.utils.now_datetime()
	frappe.db.set_value("Trivia Sync Run", run_name, values, update_modified=False)
	frappe.db.commit()
	if hasattr(frappe, "publish_progress"):
		try:
			frappe.publish_progress(
				percent,
				title="Athena · Gerando curso",
				description=text,
			)
		except Exception:
			pass


def _pedagogical_context(seed_doc, prompt: str, use_teacher_materials: bool) -> dict[str, Any]:
	ctx: dict[str, Any] = {"orientacao_do_professor": str(prompt or "").strip()}
	if seed_doc is not None:
		if getattr(seed_doc, "trivia_assessment_quiz", None):
			frappe.throw("Uma questão autoral da Athena não pode ser usada como questão-base de outro curso.")
		evidence = _question_payload(seed_doc)
		ctx["questao_referencia"] = {
			"enunciado": evidence["enunciado"],
			"texto_apoio": evidence.get("texto_apoio") or "",
			"alternativas": evidence["options"],
			"gabarito_registrado": evidence["correct_options"],
			"gabarito_pendente": evidence["answer_key_pending"],
			"objetivo_de_aprendizagem": evidence["learning_objective"],
			"rascunho_anterior_da_ia": _plain_snippet(evidence["explanation"], 1200),
			"materia": evidence["materia"],
			"assunto": evidence["assunto"],
			"banca": evidence["banca"],
			"ano": evidence["ano"],
			"depreciada": evidence["deprecated"],
			"norma_revogada": evidence["deprecated_law"],
			"substituida_por": evidence["replacement_law"],
			"resumo_mudanca": evidence["deprecation_note"],
		}
		if use_teacher_materials and getattr(seed_doc, "trivia_general_explanation", None):
			ctx["comentario_do_professor"] = _plain_snippet(seed_doc.trivia_general_explanation, 2500)
	if use_teacher_materials:
		item = ctx.get("questao_referencia") or {}
		keywords = _extract_keywords(
			f"{prompt} {getattr(seed_doc, 'trivia_title', '') or ''} {item.get('assunto') or ''} {item.get('materia') or ''}"
		)
		ctx["paginas_de_conhecimento"] = _gather_knowledge_context(seed_doc=seed_doc, keywords=keywords)

	return ctx


def _materialize_course(p: dict[str, Any], course_title: str, generated: dict[str, Any]) -> dict[str, Any]:
	"""Fase 2: grava tudo numa única transação. Qualquer erro faz rollback total."""
	blueprint = p["blueprint"]
	owner_user = p["owner_user"]
	target_course = p.get("target_course")
	chapters_created: list[str] = []
	lessons_created: list[str] = []
	quiz_name: str | None = None

	frappe.db.savepoint(SAVEPOINT)
	try:
		if target_course:
			if p.get("evidence_id"):
				_course_target(target_course, lock=True)
			identity = p.get("course_identity")
			course = (
				frappe.get_doc("LMS Course", target_course, for_update=True)
				if identity else frappe.get_doc("LMS Course", target_course)
			)
			if identity:
				course.check_permission("write")
				fields = {
					"theme": "trivia_course_theme", "level": "trivia_course_depth",
					"methodology": "trivia_course_methodology",
				}
				if any(course.get(field) and course.get(field) != identity[key] for key, field in fields.items()):
					raise UnrecoverableJobError("Os vínculos do curso de destino mudaram. Planeje a ementa novamente.")
			course_created = False
		else:
			course = frappe.new_doc("LMS Course")
			course.title = course_title
			course.short_introduction = str(
				blueprint.get("short_introduction") or "Curso estruturado pela Athena."
			).strip()[:280]
			course.description = _sanitize_html(
				blueprint.get("course_description") or f"<p>{course.short_introduction}</p>"
			)
			_apply_safe_course_defaults(course, owner_user)
			if p.get("course_identity"):
				assign_course_identity(course, p["course_identity"])
			course.insert(ignore_permissions=True)
			course_created = True

		last_chapter_doc = None
		for ci, ch_spec in enumerate(blueprint["chapters"]):
			ch_title = str(ch_spec.get("title") or "Capítulo").strip()[:135]
			chapter_doc = frappe.new_doc("Course Chapter")
			chapter_doc.title = ch_title
			chapter_doc.course = course.name
			if hasattr(chapter_doc, "chapter_description") and ch_spec.get("description"):
				chapter_doc.chapter_description = str(ch_spec["description"]).strip()[:300]
			chapter_doc.insert(ignore_permissions=True)
			chapters_created.append(chapter_doc.name)

			# Reload course before saving so Frappe LMS hooks on Course Chapter.insert don't cause TimestampMismatchError
			if hasattr(course, "reload"):
				course.reload()
			existing_chapters = {getattr(r, "chapter", None) for r in (getattr(course, "chapters", None) or [])}
			if chapter_doc.name not in existing_chapters:
				course.append("chapters", {"chapter": chapter_doc.name})
				course.save(ignore_permissions=True)

			chapter_new_lessons: list[str] = []
			for li, les_spec in enumerate(ch_spec.get("lessons") or []):
				gen = generated[f"{ci}.{li}"]
				lesson_doc = frappe.new_doc("Course Lesson")
				lesson_doc.title = str(les_spec.get("title") or "Aula").strip()[:135]
				lesson_doc.chapter = chapter_doc.name
				lesson_doc.course = course.name
				if hasattr(lesson_doc, "include_in_preview"):
					lesson_doc.include_in_preview = 0
				lesson_doc.body = _sanitize_html(gen["html_content"])
				if p.get("evidence_id"):
					lesson_doc.body += gen.get("references_html") or ""
					lesson_doc.trivia_athena_evidence = gen["review_evidence_id"]
				lesson_doc.insert(ignore_permissions=True)
				lessons_created.append(lesson_doc.name)
				chapter_new_lessons.append(lesson_doc.name)

			# Reload chapter before saving so Frappe LMS hooks on Course Lesson.insert don't cause TimestampMismatchError
			if hasattr(chapter_doc, "reload"):
				chapter_doc.reload()
			existing_lessons = {getattr(r, "lesson", None) for r in (getattr(chapter_doc, "lessons", None) or [])}
			added_any_lesson = False
			for les_name in chapter_new_lessons:
				if les_name not in existing_lessons:
					chapter_doc.append("lessons", {"lesson": les_name})
					added_any_lesson = True
			if added_any_lesson:
				chapter_doc.save(ignore_permissions=True)
			last_chapter_doc = chapter_doc

		selected: dict[str, Any] = {}
		if p.get("include_quiz", True):
			selected, ineligible = _validate_quiz_selection(blueprint.get("recommended_question_names"), lock=True)
			if ineligible:
				raise UnrecoverableJobError(
					f"Os itens selecionados deixaram de ser elegíveis para o quiz ({', '.join(ineligible)}). "
					"Devolva a seleção ao editor para revisar antes de gravar o quiz."
				)

		if p.get("include_quiz", True) and selected and last_chapter_doc is not None:
			quiz_title = _unique_quiz_title(blueprint.get("quiz_title") or f"Fixação · {course.title}")
			quiz_doc = frappe.new_doc("LMS Quiz")
			quiz_doc.title = quiz_title
			quiz_doc.show_answers = int(not p.get("theme"))
			if p.get("theme"):
				# LMS can expose explanations after submission even with show_answers off.
				quiz_doc.max_attempts = 1
			quiz_doc.passing_percentage = 70
			if hasattr(quiz_doc, "course"):
				quiz_doc.course = course.name

			total_marks = 0
			for q_doc in selected.values():
				q_marks = (
					0
					if int(getattr(q_doc, "trivia_deprecated", 0) or 0)
					else max(1, int(getattr(q_doc, "marks", 1) or 1))
				)
				total_marks += q_marks
				quiz_doc.append(
					"questions",
					{
						"question": q_doc.name,
						"question_detail": getattr(q_doc, "question", ""),
						"type": getattr(q_doc, "type", None) or "Choices",
						"marks": q_marks,
					},
				)
			quiz_doc.total_marks = total_marks
			quiz_doc.insert(ignore_permissions=True)
			quiz_name = quiz_doc.name

			practice = frappe.new_doc("Course Lesson")
			practice.title = f"Prática e Fixação · {quiz_title}"[:135]
			practice.chapter = last_chapter_doc.name
			practice.course = course.name
			if hasattr(practice, "include_in_preview"):
				practice.include_in_preview = 0
			if hasattr(practice, "quiz_id"):
				practice.quiz_id = quiz_doc.name
			feedback = (
				"Envie a tentativa e consulte a correção com o docente."
				if p.get("theme") else "Confira os comentários detalhados após responder."
			)
			practice.body = _sanitize_html(
				f"<p><strong>Hora de praticar!</strong> Resolva as questões selecionadas abaixo. {feedback}</p>"
			)
			practice.insert(ignore_permissions=True)
			lessons_created.append(practice.name)

			if hasattr(last_chapter_doc, "reload"):
				last_chapter_doc.reload()
			existing_last_lessons = {
				getattr(r, "lesson", None) for r in (getattr(last_chapter_doc, "lessons", None) or [])
			}
			if practice.name not in existing_last_lessons:
				last_chapter_doc.append("lessons", {"lesson": practice.name})
				last_chapter_doc.save(ignore_permissions=True)

		return {
			"course_name": course.name,
			"course_title": course.title,
			"course_created": course_created,
			"chapters_created": len(chapters_created),
			"lessons_created": len(lessons_created),
			"quiz_name": quiz_name,
			"quiz_questions": len(selected) if quiz_name else 0,
			"records": len(lessons_created)
			+ len(chapters_created)
			+ (1 if course_created else 0)
			+ (1 if quiz_name else 0),
		}
	except Exception:
		frappe.db.rollback(save_point=SAVEPOINT)
		raise


def _parse_edited_blueprint(raw):
	try:
		blueprint = json.loads(raw) if isinstance(raw, str) else raw
		if not isinstance(blueprint, dict):
			raise ValueError
		# Bind only the editable ementa. Coverage and citations are always assigned by the server.
		for field in ("course_title", "short_introduction", "course_description", "learning_outcome",
			"source_limitations", "quiz_title"):
			if not isinstance(blueprint.get(field, ""), str) or len(blueprint.get(field, "")) > 1500:
				raise ValueError
		selected = blueprint.get("recommended_question_names", [])
		if not isinstance(selected, list) or any(not isinstance(name, str) for name in selected):
			raise ValueError
		for chapter in blueprint["chapters"]:
			if any(not isinstance(chapter.get(key, ""), str) for key in ("title", "description")):
				raise ValueError
		for _, lesson in course_lessons(blueprint):
			if any(not isinstance(lesson.get(key, ""), str) for key in ("title", "objective", "retrieval")):
				raise ValueError
			if any(not isinstance(point, str) for point in lesson.get("key_points", [])):
				raise ValueError
			lesson.pop("legal_points", None)
		blueprint.pop("legal_claims", None)
		if problem := _validate_generated_blueprint(blueprint):
			frappe.throw(problem)
	except (TypeError, AttributeError, KeyError, ValueError):
		frappe.throw("Estrutura da ementa inválida.")
	return blueprint


def _course_run(run_name, *, lock=False):
	row = frappe.db.get_value(
		"Trivia Sync Run", run_name,
		["name", "owner", "operation", "status", "current_operation", "records_created", "error_log"],
		as_dict=True,
		**({"for_update": True} if lock else {}),
	)
	if not row or row.operation != "Create LMS Course":
		frappe.throw(f"Execução {run_name} não encontrada.")
	if row.owner != frappe.session.user and "System Manager" not in frappe.get_roles():
		frappe.throw("Apenas o autor da execução ou um System Manager pode acessá-la.")
	return row


def _course_evidence(p, settings, seed):
	blueprint = p["blueprint"]
	research_run = p.get("research_run")
	if not research_run:
		target_title = frappe.db.get_value("LMS Course", p["target_course"], "title") if p.get("target_course") else ""
		if _requires_course_research(settings, seed=seed, prompt=p["prompt"], subject=target_title, blueprint=blueprint):
			raise UnrecoverableJobError("Planeje a ementa com pesquisa jurídica antes de gerar o curso.")
		return None
	if not athena_research.enabled(settings):
		raise UnrecoverableJobError("Ative a pesquisa jurídica da Athena para gerar este curso.")
	snapshot = athena_research.load_snapshot(
		p["evidence_id"], owner=p["evidence_owner"], kind="course", subject=research_run,
	)
	return snapshot


def _lesson_snapshot(snapshot, lesson):
	source_ids = {source_id for point in lesson.get("legal_points", []) for source_id in point["source_ids"]}
	return {**snapshot, "sources": [source for source in snapshot["sources"] if source["id"] in source_ids]}


def _validate_grounded_lesson(data, lesson, snapshot):
	if problem := _validate_lesson(data):
		return problem
	if re.search(r"<a\b|https?://", data["html_content"], flags=re.IGNORECASE):
		return "Os links de referência serão adicionados pelo sistema."
	used = {claim["source_id"] for claim in data.get("legal_claims", [])}
	source_dates = {source["id"]: source.get("reference_date") for source in snapshot["sources"]}
	for point in lesson.get("legal_points", []):
		support = used.intersection(point["source_ids"])
		if not support or not set(point.get("reference_dates") or []) <= {source_dates[key] for key in support}:
			return f"Demonstre a fundamentação de {point['point']} com o trecho atribuído à aula."


def _verified_lesson_checkpoint(cached, snapshot, owner):
	if not cached.get("review_evidence_id") or not cached.get("review_evidence_subject"):
		return False
	review = athena_research.load_snapshot(
		cached["review_evidence_id"], owner=owner, kind="course", subject=cached["review_evidence_subject"],
	)
	return (
		review["status"] == "ready"
		and review["digest"] == cached.get("review_evidence_digest")
		and review["parent_evidence_id"] == snapshot["id"]
		and review["parent_evidence_digest"] == snapshot["digest"]
	)


def _execute_course_build(run_name: str, p: dict[str, Any]) -> dict[str, Any]:
	"""Fase 1 (LLM, sem escrita de domínio) + fase 2 (transação única)."""
	cache = frappe.cache()
	blueprint = p["blueprint"]
	level = p["level"]
	chapters = blueprint["chapters"]
	total = sum(len(c.get("lessons") or []) for c in chapters) or 1

	frappe.db.set_value(
		"Trivia Sync Run",
		run_name,
		{
			"status": "Running",
			"started_at": frappe.utils.now_datetime(),
			"current_operation": "Iniciando redação das aulas...",
			"error_log": None,
		},
		update_modified=False,
	)
	frappe.db.commit()

	try:
		settings = frappe.get_single("Trivia Sync Settings")
		if not settings.ai_enabled:
			raise UnrecoverableJobError("Ative a Athena em Trivia Sync Settings antes de gerar um curso.")
		if p.get("target_course") and not frappe.db.exists("LMS Course", p["target_course"]):
			raise UnrecoverableJobError(f"Curso de destino '{p['target_course']}' não existe mais.")
		if not chapters:
			raise UnrecoverableJobError("A ementa salva não possui capítulos válidos.")
		adapter = get_ai_adapter(settings)

		methodology_text = p["methodology_text"] if p.get("methodology_text") is not None else _load_methodology(p.get("methodology"))
		seed_doc = None
		if p.get("seed_question"):
			if not frappe.db.exists("LMS Question", p["seed_question"]):
				raise UnrecoverableJobError("A questão de referência não existe mais. Edite a ementa e escolha outra fonte.")
			seed_doc = frappe.get_doc("LMS Question", p["seed_question"])
		context = _pedagogical_context(seed_doc, p.get("prompt", ""), p.get("use_teacher_materials", True))
		snapshot = _course_evidence(p, settings, seed_doc)
		if snapshot:
			_course_target(p.get("target_course"))
			if not frappe.get_meta("Course Lesson").has_field("trivia_athena_evidence"):
				raise UnrecoverableJobError("Atualize o esquema do site antes de gerar aulas com evidências.")
			_progress(run_name, 5, "Verificando evidências da ementa editada")
			if p.get("plan_digest") != plan_digest(blueprint):
				p["gaps"] = _verify_course_plan(adapter, blueprint, snapshot)
			else:
				p["gaps"] = coverage_gap(blueprint, snapshot)
			p["plan_digest"] = plan_digest(blueprint)
			if p["gaps"]:
				return _course_evidence_blocked(run_name, p)
			_persist_course_params(run_name, p)
			frappe.db.commit()

		if p.get("target_course"):
			course_title = (
				frappe.db.get_value("LMS Course", p["target_course"], "title") or p["target_course"]
			)
		else:
			course_title = str(blueprint.get("course_title") or "Novo Curso · Athena").strip()[:135]

		syllabus = [
			{
				"capitulo": c.get("title"),
				"aulas": [
					{"titulo": lesson.get("title"), "objetivo": lesson.get("objective")}
					for lesson in c.get("lessons") or []
				],
			}
			for c in chapters
		]

		# Load durable checkpoint from MariaDB first (immune to bench clear-cache!), falling back to Redis if present
		db_ckpt = load_run_checkpoint(run_name)
		generated: dict[str, Any] = dict(
			db_ckpt.get("lessons") or cache.get_value(_lessons_key(run_name)) or {}
		)
		summaries: list[dict[str, str]] = []
		done = 0

		for ci, ch_spec in enumerate(chapters):
			ch_title = str(ch_spec.get("title") or "Capítulo").strip()[:135]
			for li, les_spec in enumerate(ch_spec.get("lessons") or []):
				key = f"{ci}.{li}"
				les_title = str(les_spec.get("title") or "Aula").strip()[:135]
				messages, schema = _build_lesson_writer_messages(
					course_title=course_title,
					chapter_title=ch_title,
					lesson_spec={
						"title": les_title,
						"objective": str(les_spec.get("objective") or ""),
						"key_points": les_spec.get("key_points") or [],
						"retrieval": les_spec.get("retrieval") or "",
					},
					level=level,
					methodology_text=methodology_text,
					pedagogical_context=context,
					syllabus=syllabus,
					previous_lessons=summaries,
					learning_outcome=blueprint.get("learning_outcome") or "",
					source_limitations=blueprint.get("source_limitations") or "",
				)
				lesson_evidence = None
				if snapshot:
					lesson_evidence = _lesson_snapshot(snapshot, les_spec)
					messages[0]["content"] += (
						" Desenvolva todos os pontos essenciais atribuídos à aula e use somente os trechos fornecidos "
						"para as afirmações normativas, inclusive no resumo. Não coloque URLs no texto."
					)
					messages.append({"role": "user", "content": json.dumps({
						"pontos_essenciais": les_spec.get("legal_points"), "codigo_aula": key,
					}, ensure_ascii=False)})
				hash_inputs = [adapter.model, messages, schema]
				if lesson_evidence:
					hash_inputs.append(lesson_evidence)
				elif athena_research.enabled(settings):
					hash_inputs.append("research-required-for-legal-lessons")
				input_hash = hashlib.sha256(
					json.dumps(hash_inputs, sort_keys=True, ensure_ascii=False).encode("utf-8")
				).hexdigest()
				cached_lesson = generated.get(key) or {}
				if (
					cached_lesson.get("input_hash") != input_hash or _validate_lesson(cached_lesson)
					or (lesson_evidence and not _verified_lesson_checkpoint(cached_lesson, lesson_evidence, p["owner_user"]))
				):
					_progress(
						run_name, done * 100 / total, f"Gerando aula {done + 1}/{total}: {les_title[:60]}"
					)
					if lesson_evidence:
						try:
							data = athena_research.grounded_json(
								adapter, messages, "athena_course_lesson", schema, 5500, lesson_evidence,
								validator=lambda draft, spec=les_spec, evidence=lesson_evidence: (
									_validate_grounded_lesson(draft, spec, evidence)
								),
								allow_no_claims=not les_spec.get("legal_points"),
							)
						except athena_research.ResearchBlocked as exc:
							p["gaps"] = [f"{les_title}. {exc}"]
							return _course_evidence_blocked(run_name, p)
					else:
						data = _chat_json_retry(
							adapter, messages, "athena_course_lesson", schema, 5500, validator=_validate_lesson
						)
						if _requires_course_research(settings, prompt=data["html_content"]):
							raise UnrecoverableJobError("A aula abordou conteúdo jurídico. Planeje a ementa com pesquisa oficial.")
					generated[key] = {
						"html_content": data["html_content"], "summary": data["summary"], "input_hash": input_hash,
						"model_metadata": _model_metadata(adapter),
					}
					if lesson_evidence:
						claims = data["legal_claims"]
						review_subject = f"{run_name}.{key}"
						review = athena_research.record_review_evidence(
							lesson_evidence, owner=p["owner_user"], kind="course", subject=review_subject, claims=claims,
						)
						generated[key].update(
							review_evidence_id=review["id"], review_evidence_digest=review["digest"],
							review_evidence_subject=review_subject,
						)
						generated[key]["references_html"] = reference_html(
							lesson_evidence, {claim["source_id"] for claim in claims},
						)
					save_run_checkpoint(
						run_name,
						{"lessons": generated},
						summary=f"{done + 1}/{total} aula(s) validada(s) no banco",
					)
					cache.set_value(_lessons_key(run_name), generated, expires_in_sec=RESUME_TTL)
				summaries.append({"titulo": les_title, "resumo": generated[key]["summary"]})
				done += 1

		_progress(run_name, 95, "Gravando curso, capítulos, aulas e quiz")
		result = _materialize_course(p, course_title, generated)
		if snapshot:
			p["lesson_model_metadata"] = {
				key: lesson["model_metadata"] for key, lesson in generated.items() if lesson.get("model_metadata")
			}
			_persist_course_params(run_name, p)

		clear_run_checkpoint_on_complete(run_name, summary=f"Curso concluído ({total} aulas)")
		frappe.db.set_value(
			"Trivia Sync Run",
			run_name,
			{
				"status": "Completed",
				"current_operation": f"Curso pronto: {result['course_name']}"[:140],
				"records_created": result["records"],
				"finished_at": frappe.utils.now_datetime(),
			},
			update_modified=False,
		)
		frappe.db.commit()
	except Exception as exc:
		tb = traceback.format_exc()
		frappe.db.rollback()
		frappe.log_error(tb, "Trivia Sync · Athena Course Builder")
		saved_count = len(load_run_checkpoint(run_name).get("lessons") or {})
		ckpt_label = f"{saved_count}/{total} aula(s) preservada(s) no banco" if saved_count else "0 aulas geradas (ementa salva)"
		record_run_outcome_on_failure(
			run_name,
			exc,
			tb,
			has_valid_params=bool(p and p.get("blueprint")),
			checkpoint_summary=ckpt_label,
		)
		raise
	finally:
		if fp := p.get("fingerprint"):
			with suppress(Exception):
				cache.delete_value(_lock_key(fp))

	for key in (_lessons_key(run_name), _payload_key(run_name)):
		with suppress(Exception):
			cache.delete_value(key)
	if hasattr(frappe, "publish_progress"):
		with suppress(Exception):
			frappe.publish_progress(100, title="Athena · Gerando curso", description="Concluído")
	result.pop("records", None)
	result["model"] = adapter.model
	return result


def _run_course_job(run_name: str, params: dict[str, Any]) -> None:
	"""Entrypoint do worker (fila `long`). O erro já é registrado no Trivia Sync Run."""
	try:
		_execute_course_build(run_name, params)
	except Exception:
		pass


def _prepare_params(
	blueprint,
	target_course,
	seed_question,
	prompt,
	level,
	methodology,
	use_teacher_materials,
	include_quiz,
	owner_user,
	research_run=None,
	theme=None,
	plan_token=None,
) -> dict[str, Any]:
	if isinstance(blueprint, str):
		blueprint = json.loads(blueprint or "{}")
	if not isinstance(blueprint, dict):
		frappe.throw("Estrutura de curso inválida.")
	prior = None
	owner = owner_user or frappe.session.user or "Administrator"
	if research_run:
		_course_run(research_run)
		prior = load_run_parameters(research_run)
	elif plan_token:
		if not isinstance(plan_token, str) or not re.fullmatch(r"[0-9a-f]{32}", plan_token):
			frappe.throw("Ementa inválida. Planeje novamente antes de gerar o curso.")
		prior = frappe.cache().get_value(_course_plan_key(owner, plan_token))
		if not prior:
			frappe.throw("A ementa expirou. Planeje novamente antes de gerar o curso.")
	identity = prior.get("course_identity") if prior else None
	if identity is not None:
		for key, submitted in (("level", level), ("methodology", methodology), ("theme", theme)):
			if submitted and submitted != identity[key]:
				frappe.throw("O tema, o nível ou a metodologia mudou. Planeje a ementa novamente.")
	elif theme or target_course:
		identity = resolve_course_identity(level, methodology, theme, target_course)
	if identity is not None:
		level, methodology, theme = (identity[key] for key in ("level", "methodology", "theme"))
	clean_level = level if level in VALID_LEVELS else "180"
	if problem := _blueprint_structure_error(blueprint):
		frappe.throw(problem)
	if include_quiz:
		_, ineligible = _validate_quiz_selection(blueprint.get("recommended_question_names"))
		if ineligible:
			frappe.throw(
				f"Itens selecionados para o quiz não são elegíveis ({', '.join(ineligible)}). "
				"Revise a seleção antes de gerar o curso; o rascunho foi preservado."
			)
	if target_course and not frappe.db.exists("LMS Course", target_course):
		frappe.throw(f"Curso de destino {target_course} não encontrado.")
	p = {
		"blueprint": blueprint,
		"target_course": target_course or None,
		"seed_question": seed_question or None,
		"prompt": str(prompt or "").strip(),
		"level": clean_level,
		"methodology": methodology or None,
		"theme": theme or None,
		"course_identity": identity,
		"use_teacher_materials": bool(use_teacher_materials),
		"include_quiz": bool(include_quiz),
		"owner_user": owner,
		"fingerprint": _fingerprint(blueprint, target_course, seed_question, clean_level, theme),
	}
	if identity is not None:
		p["methodology_text"] = identity["methodology_text"]
	if prior and any(p[key] != prior.get(key) for key in (
		"seed_question", "prompt", "target_course", "use_teacher_materials",
	)):
		frappe.throw("A base, os materiais ou o curso de destino mudou. Planeje a ementa novamente.")
	if research_run:
		if not (prior.get("evidence_id") and prior.get("blueprint")):
			frappe.throw("A execução ainda não possui pesquisa oficial para esta ementa.")
		if any(p[key] != prior.get(key) for key in (
			"seed_question", "prompt", "target_course", "level", "methodology", "theme", "use_teacher_materials",
		)):
			frappe.throw("A base, o nível ou o curso de destino mudou. Pesquise novamente a ementa.")
		_course_target(target_course)
		blueprint = p["blueprint"] = _parse_edited_blueprint(blueprint)
		p.update(
			research_run=prior.get("research_run") or research_run,
			evidence_id=prior["evidence_id"],
			evidence_owner=prior.get("evidence_owner") or prior["owner_user"],
			research_options=prior["research_options"],
			manual_sources_id=prior.get("manual_sources_id"),
		)
		if plan_digest(blueprint) == prior.get("plan_digest"):
			for (_, lesson), (_, validated) in zip(
				course_lessons(blueprint), course_lessons(prior["blueprint"]), strict=True,
			):
				if "legal_points" in validated:
					lesson["legal_points"] = validated["legal_points"]
			p["plan_digest"] = prior["plan_digest"]
	return p


def _guard_duplicates(p: dict[str, Any], force: bool) -> None:
	if not p["target_course"] and p.get("theme"):
		existing = frappe.db.get_value(
			"LMS Course", {"trivia_course_slot": course_slot(p["theme"], p["level"])}, "name",
		)
		if existing:
			frappe.throw(f"Já existe um curso com esta profundidade no tema: {existing}. Selecione-o como curso de destino.")
	if not p["target_course"] and not p.get("theme") and not force:
		title = str(p["blueprint"].get("course_title") or "").strip()[:135]
		existing = frappe.db.exists("LMS Course", {"title": title}) if title else None
		if existing:
			frappe.throw(
				f"Já existe o curso '{existing}' com este título. Use outro título, escolha-o como curso de destino ou confirme a duplicação (force)."
			)
	if frappe.cache().get_value(_lock_key(p["fingerprint"])):
		frappe.throw("Já existe uma geração em andamento para esta mesma ementa. Aguarde ela terminar.")


def _new_run(
	status: str = "Queued",
	current_operation: str = "Na fila para gerar curso...",
	parameters: dict[str, Any] | None = None,
) -> str:
	return create_sync_run(
		source="Athena",
		operation="Create LMS Course",
		status=status,
		current_operation=current_operation,
		parameters=parameters,
	)


@whitelist()
def start_course_generation(
	blueprint: dict[str, Any] | str,
	target_course: str | None = None,
	seed_question: str | None = None,
	prompt: str = "",
	level: str | None = None,
	methodology: str | None = None,
	use_teacher_materials: bool = True,
	include_quiz: bool = True,
	force: bool = False,
	reuse_from_run: str | None = None,
	research_run: str | None = None,
	theme: str | None = None,
	plan_token: str | None = None,
) -> dict[str, Any]:
	"""Enfileira a geração salvando parâmetros e checkpoints de forma durável no MariaDB."""
	_require_course_role()
	p = _prepare_params(
		blueprint,
		target_course,
		seed_question,
		prompt,
		level,
		methodology,
		frappe.parse_json(use_teacher_materials)
		if isinstance(use_teacher_materials, str)
		else use_teacher_materials,
		frappe.parse_json(include_quiz) if isinstance(include_quiz, str) else include_quiz,
		frappe.session.user,
		research_run,
		theme=theme,
		plan_token=plan_token,
	)
	_guard_duplicates(p, bool(frappe.parse_json(force)) if isinstance(force, str) else bool(force))

	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Ative a Athena em Trivia Sync Settings antes de gerar um curso.")

	if reuse_from_run:
		_course_run(reuse_from_run)
	course_label = str(p["blueprint"].get("course_title") or p.get("target_course") or "Curso")[:80]
	run_name = _new_run(status="Queued", current_operation=f"Na fila: {course_label}", parameters=p)

	# The worker verifies every copied lesson against its current generation inputs.
	if reuse_from_run:
		prior_lessons = {
			key: lesson
			for key, lesson in (load_run_checkpoint(reuse_from_run).get("lessons") or {}).items()
			if lesson.get("input_hash")
		}
		if prior_lessons:
			save_run_checkpoint(
				run_name,
				{"lessons": prior_lessons},
				summary=f"{len(prior_lessons)} aula(s) reaproveitada(s) da execução {reuse_from_run}",
			)

	cache = frappe.cache()
	cache.set_value(_lock_key(p["fingerprint"]), run_name, expires_in_sec=LOCK_TTL)
	cache.set_value(_payload_key(run_name), p, expires_in_sec=RESUME_TTL)
	frappe.db.commit()

	dispatched = dispatch_background_job(
		f"{__name__}._run_course_job",
		kwargs={"run_name": run_name, "params": p},
		queue="long",
		timeout=3600,
		job_name=f"athena_course_{run_name}",
		run_name=run_name,
	)
	return {"run": run_name, "status": "Queued", **dispatched}


@whitelist()
def resume_course_generation(run_name: str) -> dict[str, Any]:
	"""Retoma uma geração em Falha reaproveitando parâmetros e aulas salvas no MariaDB (ou cache Redis)."""
	_require_course_role()
	row = _course_run(run_name, lock=True)
	if row.status == "Error":
		frappe.throw(
			"Esta execução terminou com Erro irrecuperável. Use 'Editar ementa salva' para corrigir os parâmetros."
		)
	if row.status == "Blocked":
		frappe.throw("Edite a ementa salva e pesquise novamente para resolver as lacunas de evidência.")
	if row.status != "Failed":
		frappe.throw("Só é possível retomar execuções com status Failed (Falha retomável).")

	cache = frappe.cache()
	params = load_run_parameters(run_name) or cache.get_value(_payload_key(run_name))
	if params and params.get("course_phase") == "plan":
		frappe.db.set_value("Trivia Sync Run", run_name, "status", "Queued", update_modified=False)
		frappe.db.commit()
		return _dispatch_course_plan(run_name, params)
	if not params or not isinstance(params, dict) or not params.get("blueprint"):
		# Mark legacy pre-durable run explicitly as Error so the UI stops offering a dead Resume button
		record_run_outcome_on_failure(
			run_name,
			UnrecoverableJobError("Execução anterior ao checkpoint durável no banco (cache volátil já limpo)."),
			"Os parâmetros desta execução antiga estavam apenas no cache volátil (limpo por clear-cache/restart). "
			"A partir de agora todas as novas execuções salvam ementa e aulas de forma durável no MariaDB.",
			has_valid_params=False,
			checkpoint_summary="Sem checkpoint durável (execução legada)",
		)
		frappe.throw(
			"Esta execução antiga havia sido gravada antes do checkpoint durável no MariaDB (e o clear-cache limpou o Redis). "
			"Ela foi reclassificada como Erro; nas novas execuções todas as aulas ficam salvas no banco!"
		)
	if cache.get_value(_lock_key(params["fingerprint"])):
		frappe.throw("Já existe uma geração em andamento para esta mesma ementa.")

	cache.set_value(_lock_key(params["fingerprint"]), run_name, expires_in_sec=LOCK_TTL)
	frappe.db.set_value(
		"Trivia Sync Run",
		run_name,
		{"status": "Queued", "current_operation": "Retomando geração a partir do checkpoint salvo..."},
		update_modified=False,
	)
	frappe.db.commit()
	dispatched = dispatch_background_job(
		f"{__name__}._run_course_job",
		kwargs={"run_name": run_name, "params": params},
		queue="long",
		timeout=3600,
		job_name=f"athena_course_resume_{run_name}",
		run_name=run_name,
	)
	return {"run": run_name, "status": "Queued", **dispatched}


@whitelist()
def get_saved_course_blueprint(run_name: str) -> dict[str, Any]:
	"""Return saved blueprint + options from a Trivia Sync Run so the teacher can edit & reuse work in the modal."""
	_require_course_role()
	_course_run(run_name)
	params = load_run_parameters(run_name) or frappe.cache().get_value(_payload_key(run_name)) or {}
	if not params or not params.get("blueprint"):
		frappe.throw("Esta execução não possui uma ementa salva no banco para reabrir.")
	ckpt = load_run_checkpoint(run_name)
	saved_lessons = ckpt.get("lessons") or {}
	evidence = None
	if params.get("evidence_id"):
		snapshot = athena_research.load_snapshot(
			params["evidence_id"], owner=params.get("evidence_owner") or params["owner_user"],
			kind="course", subject=params.get("research_run") or run_name,
		)
		evidence = athena_research.citation_summary(snapshot)
	result = {
		"run_name": run_name,
		"blueprint": params["blueprint"],
		"target_course": params.get("target_course") or "",
		"seed_question": params.get("seed_question") or "",
		"prompt": params.get("prompt") or "",
		"level": params.get("level") or "180",
		"methodology": params.get("methodology") or "",
		"theme": params.get("theme") or "",
		"use_teacher_materials": 1 if params.get("use_teacher_materials", True) else 0,
		"include_quiz": 1 if params.get("include_quiz", True) else 0,
		"cached_lessons_count": len(saved_lessons),
		"bank_candidates": params.get("bank_candidates") or [],
		"model": params.get("model"),
		"research_run": run_name if params.get("research_options") else None,
		"research_options": _read_course_research_options(params) if params.get("research_options") else None,
		"evidence": evidence,
		"gaps": params.get("gaps") or (
			["A pesquisa da ementa ainda precisa ser concluída."] if params.get("research_options") and not evidence else []
		),
	}
	return result if result["research_run"] else _planned_course(result, params)


@whitelist()
def get_course_run_status(run_name: str) -> dict[str, Any]:
	_require_course_role()
	row = _course_run(run_name)
	row["error_log"] = (row.get("error_log") or "")[-2000:]
	return row


def create_course_from_blueprint(
	blueprint: dict[str, Any] | str,
	target_course: str | None = None,
	seed_question: str | None = None,
	prompt: str = "",
	level: str | None = None,
	methodology: str | None = None,
	use_teacher_materials: bool = True,
	include_quiz: bool = True,
	owner_user: str | None = None,
	force: bool = False,
	research_run: str | None = None,
	theme: str | None = None,
	plan_token: str | None = None,
) -> dict[str, Any]:
	"""Versão síncrona (testes, bench console, CLI). Para a UI use start_course_generation."""
	_require_course_role()
	p = _prepare_params(
		blueprint,
		target_course,
		seed_question,
		prompt,
		level,
		methodology,
		use_teacher_materials,
		include_quiz,
		owner_user,
		research_run,
		theme=theme,
		plan_token=plan_token,
	)
	_guard_duplicates(p, force)
	run_name = _new_run(status="Running", current_operation="Gerando curso (síncrono)...", parameters=p)
	frappe.cache().set_value(_lock_key(p["fingerprint"]), run_name, expires_in_sec=LOCK_TTL)
	frappe.db.commit()
	return _execute_course_build(run_name, p)
