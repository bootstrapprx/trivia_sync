"""Deterministic checks for source-grounded answer keys and option feedback."""

import hashlib
import json
import re
from datetime import date
from html import unescape

_ROMAN = r"VIII|VII|VI|IV|III|II|IX|X|V|I"
_ITEM = rf"(?:{_ROMAN}|[1-9][0-9]?)"
_ITEM_LIST = rf"(?P<items>{_ITEM}(?:\s*(?:,\s*(?:e\s+)?|/|\s+e\s+|\s+ou\s+){_ITEM})*)"
_COMBINATION = re.compile(
	rf"^\s*(?:(?:apenas|somente)\s+)?{_ITEM_LIST}\s*(?:,?\s*(?:apenas|somente))?\s*[.;]?\s*$", re.I
)
_MENTION = re.compile(
	rf"\b(?:itens?|assertivas?|afirmativas?|proposiç(?:ão|ões))\s+{_ITEM_LIST}(?![\wº])", re.I
)
_ASSERTION = re.compile(rf"(?m)(?:^|;)[ \t]*({_ITEM})[ \t]*(?:[.)\u2013\u2014-]|:(?!\d))[ \t]+(?=\S)")
_SELECTION = re.compile(
	r"\b(?:assinale|marque|indique|selecione|quais|apenas|somente|est[áa]|est[ãa]o)\b"
	r"[^.?!\n]{0,180}?\b(incorret[ao]s?|fals[ao]s?|corret[ao]s?|verdadeir[ao]s?)\b",
	re.I,
)
_EXAM_CUTOFF = re.compile(
	r"(?:legislação|normas?|redação|dispositivos?)\s+(?:vigentes?|em vigor)\s+(?:em|até)\s+(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})",
	re.I,
)


def plain_text(value):
	text = re.sub(r"(?i)<(?:br\b[^>]*|/(?:p|div|li|tr|h[1-6])\s*)>", "\n", str(value or ""))
	return unescape(re.sub(r"<[^>]*>", "", text)).replace("\xa0", " ")


def assertion_ids(enunciado):
	items = _ASSERTION.findall(plain_text(enunciado))
	return list(dict.fromkeys(items)) if len(items) > 1 else []


def _item_tokens(value):
	return set(re.findall(rf"\b{_ITEM}\b", value.upper()))


def _option_items(option, universe):
	text = " ".join(plain_text(option).split()).casefold().rstrip(".;")
	if re.fullmatch(
		r"(?:todos? os|todas? as) (?:itens|assertivas|afirmativas|proposições)", text
	) or text in {"todas", "todos"}:
		return universe
	if re.fullmatch(
		r"nenhum[ao] (?:dos itens|das assertivas|das afirmativas|das proposições)", text
	) or text in {"nenhuma", "nenhum"}:
		return set()
	match = _COMBINATION.fullmatch(text)
	return _item_tokens(match["items"]) if match else None


def decision_error(payload, decision, source_ids):
	"""Check individual verdicts, then derive the answer from the option combinations."""
	options = payload.get("options") or {}
	items = assertion_ids(payload.get("enunciado"))
	expected = set(items or options)
	assessments = decision.get("assertions" if items else "alternatives")
	recommended = decision.get("correct_options")
	if not isinstance(assessments, list) or len(assessments) != len(expected):
		return "Avalie cada assertiva ou alternativa individualmente."
	seen = {}
	for assessment in assessments:
		item = assessment.get("item") if isinstance(assessment, dict) else None
		if not isinstance(item, str) or item not in expected or item in seen:
			return "Identifique cada assertiva ou alternativa uma única vez."
		verdict = assessment.get("verdict")
		citations = assessment.get("source_ids")
		if (
			verdict not in ("true", "false")
			or not isinstance(citations, list)
			or not citations
			or not all(isinstance(source, str) and source in source_ids for source in citations)
		):
			return f"Falta um veredito sustentado por fonte oficial para {item}."
		seen[item] = verdict
	selected = {item for item, verdict in seen.items() if verdict == "true"}
	if items:
		text = plain_text(payload.get("enunciado"))
		sections = _ASSERTION.split(text)
		ending = re.split(r"[.!?]\s+|\n", sections[-1].strip())[-1]
		commands = _SELECTION.findall(ending) or _SELECTION.findall(sections[0])
		if commands and commands[-1].lower().startswith(("incorret", "fals")):
			selected = expected - selected
		combinations = {letter: _option_items(option, expected) for letter, option in options.items()}
		if any(combo is None or not combo <= expected for combo in combinations.values()):
			return "Não foi possível decompor todas as alternativas em conjuntos de assertivas."
		selected = {letter for letter, combo in combinations.items() if combo == selected}
	if not selected or (not payload.get("multiple") and len(selected) != 1):
		return "As fontes e as alternativas não sustentam um gabarito inequívoco."
	if (
		not isinstance(recommended, list)
		or not all(isinstance(letter, str) for letter in recommended)
		or sorted(recommended) != sorted(selected)
	):
		return "O gabarito proposto diverge da avaliação individual das assertivas e alternativas."
	return None


def draft_error(payload, draft):
	options = payload.get("options") or {}
	explanations = draft.get("option_explanations")
	if not isinstance(explanations, dict) or explanations.keys() != options.keys():
		return "Inclua uma explicação para cada alternativa."
	universe = set(assertion_ids(payload.get("enunciado")))
	for letter, explanation in explanations.items():
		if not isinstance(explanation, str) or not explanation.strip():
			return f"Falta uma explicação para a alternativa {letter}."
		if universe:
			in_option = _option_items(options[letter], universe)
			mentioned = set().union(
				*(_item_tokens(m["items"]) for m in _MENTION.finditer(plain_text(explanation)))
			)
			if in_option is not None and mentioned - in_option:
				return f"A explicação de {letter} menciona assertivas ausentes dessa alternativa."
	return None


def question_reference_date(payload, explicit=None):
	"""Resolve an explicit cutoff before falling back to the exam year."""
	if explicit:
		return date.fromisoformat(str(explicit)).isoformat(), None
	match = _EXAM_CUTOFF.search(plain_text(payload.get("enunciado")))
	if match:
		raw = match[1]
		if "/" in raw:
			day, month, year = map(int, raw.split("/"))
			return date(year, month, day).isoformat(), None
		return date.fromisoformat(raw).isoformat(), None
	year = str(payload.get("ano") or "").strip()
	return None, int(year) if re.fullmatch(r"[12][0-9]{3}", year) else None


def question_revision(doc, payload):
	content = {
		key: payload.get(key)
		for key in (
			"enunciado",
			"options",
			"correct_options",
			"answer_key_pending",
			"current_explanations",
			"texto_apoio",
		)
	}
	content["modified"] = str(getattr(doc, "modified", "") or "")
	content["teacher_comment"] = getattr(doc, "trivia_general_explanation", None)
	return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
