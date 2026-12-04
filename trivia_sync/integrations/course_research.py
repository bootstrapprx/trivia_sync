"""Evidence assignment and public references for Athena's course builder."""

import hashlib
import json
import re
from datetime import date
from html import escape
from urllib.parse import urlsplit

import frappe

JURISDICTIONS = {"auto", "federal", "amazonas", "manaus", "outra"}

_POINT_SCHEMA = {
	"type": "object",
	"additionalProperties": False,
	"required": ["point", "source_ids", "reference_dates"],
	"properties": {
		"point": {"type": "string", "minLength": 3, "maxLength": 320},
		"source_ids": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
		"reference_dates": {"type": "array", "maxItems": 2, "items": {"type": "string"}},
	},
}
_POINTS = {"type": "array", "maxItems": 6, "items": _POINT_SCHEMA}
_ASSIGNMENT_PROMPT = (
	"Para cada aula liste em legal_points os pontos jurídicos essenciais ao objetivo e os IDs dos trechos oficiais "
	"que os sustentam integralmente na data aplicável. Um ponto sem evidência suficiente deve ter source_ids vazio. "
	"Aulas genuinamente não normativas usam legal_points vazio. Em reference_dates, indique as datas que o "
	"ponto abrange. Fundamente cada período relevante de uma comparação. Considere também afirmações jurídicas "
	"essenciais na descrição e na introdução do curso. Não inclua links nem respostas do banco."
)


def course_research_options(jurisdiction="", reference_date=None, comparison_date=None, manual_sources=None):
	scope = str(jurisdiction or "auto").strip().lower()
	if scope not in JURISDICTIONS:
		raise ValueError("Escolha a jurisdição da pesquisa.")
	today = getattr(getattr(frappe, "utils", None), "today", lambda: date.today().isoformat())
	try:
		now = date.fromisoformat(today())
		reference = date.fromisoformat(str(reference_date)) if reference_date else now
		comparison = date.fromisoformat(str(comparison_date)) if comparison_date else None
		if reference > now or (comparison and (not reference_date or reference >= comparison or comparison > now)):
			raise ValueError
	except ValueError:
		raise ValueError("Informe datas válidas, até hoje, em ordem cronológica para a comparação.") from None
	if isinstance(manual_sources, str):
		try:
			manual_sources = json.loads(manual_sources)
		except ValueError:
			raise ValueError("As fontes manuais precisam ser uma lista válida.") from None
	if manual_sources is not None and (
		not isinstance(manual_sources, list) or len(manual_sources) > 12
		or any(not isinstance(entry, dict) for entry in manual_sources)
	):
		raise ValueError("Informe até 12 fontes oficiais por ementa.")
	return {
		"jurisdiction": scope,
		"reference_date": reference.isoformat(),
		"comparison_date": comparison.isoformat() if comparison else None,
		"manual_sources": manual_sources or [],
	}


def _without_assignments(value):
	if isinstance(value, dict):
		return {key: _without_assignments(item) for key, item in value.items() if key != "legal_points"}
	if isinstance(value, list):
		return [_without_assignments(item) for item in value]
	return value


def plan_digest(blueprint):
	data = json.dumps(_without_assignments(blueprint), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
	return hashlib.sha256(data.encode()).hexdigest()


def course_lessons(blueprint):
	for ci, chapter in enumerate(blueprint["chapters"]):
		for li, lesson in enumerate(chapter["lessons"]):
			yield f"{ci}.{li}", lesson


def coverage_gap(blueprint, snapshot):
	from trivia_sync.integrations.athena_research import is_legal

	gaps = list(snapshot.get("gaps") or []) if snapshot.get("status") != "ready" else []
	known = {source["id"]: source.get("reference_date") for source in snapshot.get("sources", [])}
	periods = set(snapshot.get("reference_dates") or [])
	covered_dates = set()
	for _, lesson in course_lessons(blueprint):
		title = lesson.get("title") or "Aula sem título"
		points = lesson.get("legal_points")
		if not isinstance(points, list):
			gaps.append(f"{title}: a atribuição das fontes ainda precisa ser validada.")
			continue
		if not points and is_legal(title, lesson.get("objective"), *(lesson.get("key_points") or [])):
			gaps.append(f"{title}: informe os pontos jurídicos essenciais e os trechos aplicáveis.")
		lesson_dates = set()
		for entry in points:
			ids = entry.get("source_ids") if isinstance(entry, dict) else None
			point = entry.get("point") if isinstance(entry, dict) else ""
			if not isinstance(ids, list) or not ids or any(not isinstance(x, str) or x not in known for x in ids):
				gaps.append(f"{title}: falta evidência oficial para {point or 'um ponto jurídico essencial'}.")
				continue
			point_dates = set(entry.get("reference_dates") or [])
			if periods and (not point_dates or not point_dates <= periods or not point_dates <= {known[x] for x in ids}):
				gaps.append(f"{title}: falta uma fonte aplicável às datas de {point}.")
				continue
			lesson_dates.update(point_dates)
		covered_dates.update(lesson_dates)
		if points and len(periods) > 1 and re.search(
			r"\b(compar|evolu|mudan|altera|transi)", f"{title} {lesson.get('objective', '')}", re.IGNORECASE
		) and not periods <= lesson_dates:
			gaps.append(f"{title}: a comparação exige evidência dos dois períodos.")
	if not gaps and len(periods) > 1 and not periods <= covered_dates:
		gaps.append("A ementa precisa fundamentar os dois períodos da comparação.")
	if not gaps and not any(lesson.get("legal_points") for _, lesson in course_lessons(blueprint)):
		gaps.append("A ementa jurídica ainda não vincula pontos essenciais a trechos oficiais.")
	return list(dict.fromkeys(gaps))


def revalidate_blueprint(adapter, blueprint, snapshot):
	from trivia_sync.integrations.athena_research import grounded_json

	lessons = dict(course_lessons(blueprint))
	schema = {
		"type": "object",
		"additionalProperties": False,
		"required": ["assignments"],
		"properties": {
			"assignments": {"type": "array", "items": {
				"type": "object",
				"additionalProperties": False,
				"required": ["lesson", "legal_points"],
				"properties": {"lesson": {"type": "string", "enum": list(lessons)}, "legal_points": _POINTS},
			}},
		},
	}

	def validate(result):
		keys = [item["lesson"] for item in result["assignments"]]
		if sorted(keys) != sorted(lessons):
			return "Informe uma atribuição por aula da ementa."
		claimed = {claim["source_id"] for claim in result["legal_claims"]}
		for allocation in result["assignments"]:
			for point in allocation["legal_points"]:
				if not set(point["source_ids"]) <= claimed:
					return "Cada fonte atribuída a um ponto precisa de uma citação literal correspondente."

	messages = [
		{"role": "system", "content": f"Verifique a cobertura jurídica da ementa editada. {_ASSIGNMENT_PROMPT}"},
		{"role": "user", "content": json.dumps({
			"ementa": _without_assignments(blueprint),
			"aulas_por_codigo": _without_assignments(lessons),
		}, ensure_ascii=False)},
	]
	result = grounded_json(
		adapter, messages, "athena_course_coverage", schema, 4800, snapshot,
		validator=validate, allow_no_claims=True,
	)
	for allocation in result["assignments"]:
		lessons[allocation["lesson"]]["legal_points"] = allocation["legal_points"]
	return blueprint


def reference_html(snapshot, used):
	links = []
	for source in snapshot.get("sources", []):
		if source["id"] not in used:
			continue
		url = source["url"]
		parsed = urlsplit(url)
		if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
			continue
		label = " · ".join(
			str(source[key]) for key in ("title", "locator", "reference_date") if source.get(key)
		)
		links.append(f'<li><a href="{escape(url)}">{escape(label)}</a></li>')
	return f"<h3>Fontes oficiais</h3><ul>{''.join(links)}</ul>" if links else ""
