import hashlib
import json
import os
import re
import select
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import frappe
import requests

from trivia_sync.integrations.background import (
	UnrecoverableJobError,
	clear_run_checkpoint_on_complete,
	load_run_checkpoint,
	record_run_outcome_on_failure,
	save_run_checkpoint,
)
from trivia_sync.integrations.lms_questions import (
	MAX_TITLE_CHARS,
	SHARED_QUESTION_FILTER,
	apply_explanations_to_lms_question,
	apply_formatted_options_to_lms_question,
	compose_lms_question_html,
	extract_lms_question_options,
	strip_question_embeds,
)
from trivia_sync.integrations.pedagogy import (
	EDITORIAL_GUIDANCE,
	GENERAL_PEDAGOGY,
	HISTORICAL_GUIDANCE,
	ITEM_EVIDENCE,
	REASONING_GUIDANCE,
	depth_guidance,
)

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OMNIROUTE_URL = "http://127.0.0.1:20128/v1"
DEFAULT_MODEL = "gpt-6-luna"
DIFFICULTY_LABELS = {
	1: "Muito fácil",
	2: "Fácil",
	3: "Média",
	4: "Difícil",
	5: "Muito difícil",
}


def stars_to_rating(stars: int) -> float:
	"""Convert 1..5 stars to Frappe's Rating field scale (0.2..1.0)."""
	clamped = max(1, min(5, int(stars)))
	return round(clamped / 5.0, 2)


def rating_to_stars(value: Any) -> int:
	"""Convert a Frappe Rating float (0.2..1.0) or legacy 1..5 integer into 1..5 stars."""
	num = float(value or 0)
	if num <= 0:
		return 0
	if num <= 1.0:
		return max(1, min(5, int(round(num * 5))))
	return max(1, min(5, int(round(num))))


class AIEnrichmentError(RuntimeError):
	pass


def _is_provider_rate_limit(error: BaseException | None) -> bool:
	while error is not None:
		if getattr(error, "status_code", None) == 429 or getattr(getattr(error, "response", None), "status_code", None) == 429:
			return True
		error = error.__cause__
	return False


def _is_transient_provider_error(error: BaseException | None) -> bool:
	transient_codes = {429, 500, 502, 503, 504}
	while error is not None:
		status = getattr(error, "status_code", None) or getattr(getattr(error, "response", None), "status_code", None)
		if status in transient_codes:
			return True
		name = type(error).__name__
		message = str(error)
		if name in {"ServiceUnavailableError", "RateLimitError", "APIConnectionError", "Timeout"}:
			return True
		if "503" in message or "UNAVAILABLE" in message or "high demand" in message.lower():
			return True
		error = error.__cause__
	return False


SCHEMA = {
	"type": "object",
	"additionalProperties": False,
	"properties": {
		"difficulty_stars": {"type": "integer", "minimum": 1, "maximum": 5},
		"difficulty_label": {"type": "string", "enum": ["Muito fácil", "Fácil", "Média", "Difícil", "Muito difícil"]},
		"reason": {"type": "string", "minLength": 20, "maxLength": 800},
		"learning_objective": {"type": "string", "minLength": 5, "maxLength": 300},
		"topics": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
	},
	"required": ["difficulty_stars", "difficulty_label", "reason", "learning_objective", "topics"],
}


EVIDENCE_FIELDS = {
	"evidence_status": {"type": "string", "enum": ["supported", "ambiguous", "insufficient"]},
	"evidence_limitations": {"type": "string", "maxLength": 500},
}
OPTION_FEEDBACK_GUIDANCE = (
	"Use evidence_status=supported se as evidências sustentarem o gabarito registrado; ambiguous se houver interpretações "
	"ou respostas concorrentes; insufficient se faltar evidência decisiva. Nos dois últimos casos explique a lacuna "
	"em evidence_limitations e devolva textos vazios em option_explanations. "
	"Com gabarito sustentado, explique o critério decisivo da opção correta. Nas demais opções, só atribua um erro conceitual "
	"quando sustentado. Diga qual condição a opção ignora ou em que passo falha, em vez de responder apenas com uma pergunta. "
	"Uma opção pode ser apenas irrelevante; quando a razão não pode ser determinada com segurança, "
	"diga isso sem atribuir uma intenção ao aluno. Nunca revele, cite ou dê dica de qual é a alternativa correta nesse feedback."
)


def _normalize_option_feedback(result: dict[str, Any], letters: list[str]) -> dict[str, str]:
	status = result.get("evidence_status")
	if status in ("ambiguous", "insufficient"):
		if not str(result.get("evidence_limitations") or "").strip():
			raise AIEnrichmentError("The AI provider did not explain why the answer key could not be supported.")
		return {}
	if status != "supported":
		raise AIEnrichmentError("The AI provider returned an invalid evidence status.")
	raw_explanations = result.get("option_explanations")
	if not isinstance(raw_explanations, dict):
		raise AIEnrichmentError("The AI provider returned invalid option_explanations.")
	explanations = {letter: str(raw_explanations.get(letter) or "").strip() for letter in letters}
	if any(not text for text in explanations.values()):
		raise AIEnrichmentError("The AI provider returned empty explanations for one or more alternatives.")
	return explanations


def _repair_json_text(candidate: str) -> str:
	"""Repair common LLM JSON quirks (trailing commas outside strings, raw control chars inside strings)."""
	out: list[str] = []
	in_string = False
	escape = False
	length = len(candidate)
	idx = 0
	while idx < length:
		ch = candidate[idx]
		if in_string:
			if escape:
				out.append(ch)
				escape = False
			elif ch == "\\":
				out.append(ch)
				escape = True
			elif ch == '"':
				out.append(ch)
				in_string = False
			elif ch == "\n":
				out.append("\\n")
			elif ch == "\r":
				out.append("\\r")
			elif ch == "\t":
				out.append("\\t")
			else:
				out.append(ch)
		else:
			if ch == '"':
				out.append(ch)
				in_string = True
			elif ch == ",":
				lookahead = idx + 1
				while lookahead < length and candidate[lookahead] in " \t\r\n":
					lookahead += 1
				if lookahead < length and candidate[lookahead] in "}]":
					idx += 1
					continue
				out.append(ch)
			else:
				out.append(ch)
		idx += 1
	return "".join(out)


def _extract_json(raw_content: Any) -> dict[str, Any]:
	if isinstance(raw_content, dict):
		return raw_content
	text = str(raw_content or "").strip()
	if text.startswith("```"):
		text = re.sub(r"^```(?:json)?\s*", "", text)
		text = re.sub(r"\s*```$", "", text).strip()

	candidates = [text]
	match = re.search(r"\{[\s\S]*\}", text)
	if match and match.group(0) != text:
		candidates.append(match.group(0))

	last_error: Exception | None = None
	for candidate in candidates:
		for attempt in (candidate, _repair_json_text(candidate)):
			try:
				parsed = json.loads(attempt)
				if isinstance(parsed, dict):
					return parsed
			except ValueError as exc:
				last_error = exc
	if last_error:
		raise last_error
	raise ValueError("Empty or non-object JSON payload.")


def _build_enrich_messages(question: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any]]:
	options = question.get("options") or {}
	if isinstance(options, str):
		options = json.loads(options or "{}")
	ordered_letters = sorted(str(letter).upper() for letter, value in options.items() if value not in (None, ""))
	properties: dict[str, Any] = {
		**SCHEMA["properties"],
		"friendly_title": {"type": "string", "minLength": 8, "maxLength": 110},
	}
	required = [*SCHEMA["required"], "friendly_title"]
	if ordered_letters:
		properties["formatted_options"] = {
			"type": "object",
			"additionalProperties": False,
			"properties": {letter: {"type": "string", "minLength": 1, "maxLength": 2000} for letter in ordered_letters},
			"required": ordered_letters,
		}
		required.append("formatted_options")
	schema = {"type": "object", "additionalProperties": False, "properties": properties, "required": required}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena, especialista em avaliação de concursos públicos brasileiros. "
				"Classifique a dificuldade usando a exigência efetiva da questão e as evidências disponíveis, "
				"sem alterar o conteúdo do enunciado, das alternativas ou do gabarito. "
				"Considere conhecimento prévio exigido, quantidade de inferências, ambiguidades e dependência de legislação específica. "
				f"{ITEM_EVIDENCE} Expresse learning_objective como uma ação observável do aluno, ligada ao conhecimento efetivamente avaliado. "
				"Não confunda dificuldade do item com profundidade conceitual do tema nem com extensão de uma aula ou curso. "
				"1) Em friendly_title, crie um nome reduzido, amigável e altamente buscável (máx. 110 caracteres) que resuma o tema central da questão "
				"(ex.: 'PCASP · Registro contábil de contribuição patronal ao RPPS (FCC 2015)'). Nunca copie mecanicamente o começo do enunciado com reticências. "
				"2) Em formatted_options (quando houver alternativas), melhore APENAS a estética/legibilidade visual de cada alternativa "
				"(quebras de linha <br>, negrito <strong> em rótulos como 'D -', 'C -', 'I.', 'II.', 'III.'), "
				"SEM ALTERAR, ADICIONAR OU REMOVER NENHUMA PALAVRA, NÚMERO OU PONTUAÇÃO do texto original. Se já estiver limpa e curta, devolva-a exatamente igual. "
				"Responda exclusivamente no JSON Schema solicitado."
			),
		},
		{
			"role": "user",
			"content": json.dumps(
				{
					"qcode": question.get("qcode"),
					"texto_apoio": question.get("texto_apoio") or "",
					"enunciado": question.get("enunciado"),
					"alternativas": options,
					"gabarito": question.get("correct_option"),
					"gabarito_pendente": bool(question.get("answer_key_pending")),
					"materia": question.get("materia"),
					"assunto": question.get("assunto"),
					"banca": question.get("banca"),
					"ano": question.get("ano"),
				},
				ensure_ascii=False,
			),
		},
	]
	return messages, schema


def _build_material_messages(prompt: str, level: str, material_kind: str) -> tuple[list[dict[str, str]], dict[str, Any]]:
	schema = {
		"type": "object",
		"additionalProperties": False,
		"properties": {"title": {"type": "string"}, "content": {"type": "string"}, "summary": {"type": "string"}},
		"required": ["title", "content", "summary"],
	}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena, uma professora que ensina para compreensão e transferência, não para produzir texto por volume. "
				"Escreva em português brasileiro e siga o objetivo cognitivo abaixo, sem impor estrutura fixa. "
				f"{depth_guidance(level)} {ITEM_EVIDENCE} {HISTORICAL_GUIDANCE} {EDITORIAL_GUIDANCE} "
				"Conecte os conceitos por dependência ou contraste quando houver base. Use prática ou reflexão original para verificar o objetivo, com critério de resposta, quando útil. "
				"Não revele respostas diretas de questões de prática. Retorne apenas o JSON solicitado."
			),
		},
		{"role": "user", "content": f"Tipo: {material_kind}. Nível: {level}.\n\n{prompt}"},
	]
	return messages, schema


def _build_option_explanations_messages(question: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any], list[str]]:
	options = question.get("options") or {}
	if isinstance(options, str):
		options = json.loads(options or "{}")
	ordered_letters = sorted(str(letter).upper() for letter, value in options.items() if value not in (None, ""))
	if not ordered_letters:
		raise AIEnrichmentError("Question has no alternatives to explain.")
	option_schema = {
		"type": "object",
		"additionalProperties": False,
		"properties": {letter: {"type": "string", "maxLength": 1200} for letter in ordered_letters},
		"required": ordered_letters,
	}
	schema = {
		"type": "object",
		"additionalProperties": False,
		"properties": {**EVIDENCE_FIELDS, "option_explanations": option_schema},
		"required": [*EVIDENCE_FIELDS, "option_explanations"],
	}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena, professora especialista em concursos públicos brasileiros. "
				f"{GENERAL_PEDAGOGY} {ITEM_EVIDENCE} {HISTORICAL_GUIDANCE} {REASONING_GUIDANCE} {OPTION_FEEDBACK_GUIDANCE} "
				"Responda em português brasileiro no JSON solicitado."
			),
		},
		{
			"role": "user",
			"content": json.dumps(
				{
					"texto_apoio": question.get("texto_apoio") or "",
					"enunciado": question.get("enunciado"),
					"alternativas": options,
					"gabarito_registrado": question.get("correct_options") or [],
					"gabarito_pendente": bool(question.get("answer_key_pending")),
					"rascunho_anterior_da_ia": question.get("explanation") or "",
					"materia": question.get("materia"),
					"assunto": question.get("assunto"),
					"banca": question.get("banca"),
					"orgao": question.get("orgao") or "",
					"ano": question.get("ano"),
					"depreciada": bool(question.get("deprecated")),
					"especifica": bool(question.get("specific_only")),
					"norma_revogada": question.get("deprecated_law") or "",
					"substituida_por": question.get("replacement_law") or "",
					"resumo_mudanca": question.get("deprecation_note") or "",
				},
				ensure_ascii=False,
			),
		},
	]
	return messages, schema, ordered_letters


def _build_full_enrich_messages(question: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any], list[str]]:
	options = question.get("options") or {}
	if isinstance(options, str):
		options = json.loads(options or "{}")
	ordered_letters = sorted(str(letter).upper() for letter, value in options.items() if value not in (None, ""))
	if not ordered_letters:
		raise AIEnrichmentError("Question has no alternatives to enrich.")
	syllabus_candidates = question.get("syllabus_candidates") or []
	properties: dict[str, Any] = {
		**EVIDENCE_FIELDS,
		"difficulty_stars": {"type": "integer", "minimum": 1, "maximum": 5},
		"difficulty_label": {"type": "string", "enum": ["Muito fácil", "Fácil", "Média", "Difícil", "Muito difícil"]},
		"reason": {"type": "string", "minLength": 20, "maxLength": 800},
		"learning_objective": {"type": "string", "minLength": 5, "maxLength": 300},
		"topics": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
		"general_explanation": {"type": "string", "minLength": 15, "maxLength": 1200},
		"suggested_materia": {"type": "string", "maxLength": 140},
		"suggested_assunto": {"type": "string", "maxLength": 140},
		"friendly_title": {"type": "string", "minLength": 8, "maxLength": 110},
		"formatted_options": {
			"type": "object",
			"additionalProperties": False,
			"properties": {letter: {"type": "string", "minLength": 1, "maxLength": 2000} for letter in ordered_letters},
			"required": ordered_letters,
		},
		"is_deprecated": {"type": "boolean"},
		"deprecation_evidence": {"type": "string", "maxLength": 500},
		"deprecated_law": {"type": "string", "maxLength": 160},
		"replacement_law": {"type": "string", "maxLength": 160},
		"deprecation_note": {"type": "string", "maxLength": 500},
		"is_specific_only": {"type": "boolean"},
		"specific_orgao": {"type": "string", "maxLength": 160},
		"specific_reason": {"type": "string", "maxLength": 300},
		"option_explanations": {
			"type": "object",
			"additionalProperties": False,
			"properties": {letter: {"type": "string", "maxLength": 1200} for letter in ordered_letters},
			"required": ordered_letters,
		},
	}
	required_fields = [
		*EVIDENCE_FIELDS,
		"deprecation_evidence",
		"difficulty_stars",
		"difficulty_label",
		"reason",
		"learning_objective",
		"topics",
		"general_explanation",
		"suggested_materia",
		"suggested_assunto",
		"friendly_title",
		"formatted_options",
		"is_deprecated",
		"deprecated_law",
		"replacement_law",
		"deprecation_note",
		"is_specific_only",
		"specific_orgao",
		"specific_reason",
		"option_explanations",
	]
	if syllabus_candidates:
		properties["syllabus_topic_ids"] = {"type": "array", "items": {"type": "string"}, "maxItems": 6}
		required_fields.append("syllabus_topic_ids")
	schema = {"type": "object", "additionalProperties": False, "properties": properties, "required": required_fields}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena, professora especialista em avaliação de concursos públicos brasileiros. "
				f"{GENERAL_PEDAGOGY} {ITEM_EVIDENCE} {HISTORICAL_GUIDANCE} {REASONING_GUIDANCE} {OPTION_FEEDBACK_GUIDANCE} "
				"1) Classifique a dificuldade do item (1 a 5 estrelas), com justificativa técnica, separada da profundidade de ensino. Em learning_objective, identifique o conhecimento central e a ação que demonstra domínio. Use tópicos diretamente relacionados. "
				"2) Em friendly_title, crie um nome reduzido, amigável e altamente buscável (máx. 110 caracteres) que resuma o tema central da questão "
				"(ex.: 'PCASP · Registro contábil de contribuição patronal ao RPPS (FCC 2015)'). Nunca copie mecanicamente o começo do enunciado com reticências. "
				"3) Em formatted_options, melhore APENAS a estética/legibilidade visual de cada alternativa "
				"(quebras de linha <br>, negrito <strong> em rótulos como 'D -', 'C -', 'I.', 'II.', 'III.'), "
				"SEM ALTERAR, ADICIONAR OU REMOVER NENHUMA PALAVRA, NÚMERO OU PONTUAÇÃO do texto original. Se a alternativa já estiver limpa e curta, devolva-a exatamente igual. "
				"4) Se houver itens em ementa_candidatos, selecione em syllabus_topic_ids apenas os IDs (campo 'name') que correspondem diretamente à questão (ou lista vazia se nenhum se aplicar). "
				"5) Preserve a marcação histórica fornecida. Para propor nova depreciação ou dados novos sobre a mudança, informe em deprecation_evidence "
				"um trecho literal do texto_apoio que documente a substituição e limite os campos à mudança descrita nele. "
				"Se faltar esse trecho, deixe os campos novos vazios e não proponha depreciação; indique a necessidade de revisão se houver dúvida de vigência. "
				"6) Preserve especifica=true. Para uma nova marcação, use is_specific_only=true quando a resposta depender "
				"de uma regra local ou própria de uma instituição, como lei municipal, regimento, estatuto ou atribuições "
				"definidas para um cargo naquele órgão. Exemplo: 'Segundo a Lei Municipal nº 870/90, qual é o prazo para posse?' "
				"Órgão e cargo indicam a origem da prova e só ajudam a identificar o contexto quando o item já exige essa regra. "
				"Português, Matemática, Constituição Federal e Contabilidade aplicável a outros concursos ficam no banco geral, "
				"mesmo em prova municipal ou especializada. Uma citação incidental de norma local também fica no banco geral. "
				"Para a nova marcação, indique em specific_reason o trecho do enunciado ou texto_apoio que demonstra a dependência "
				"e preencha specific_orgao se puder identificar a entidade. Para questão geral, use false e deixe os dois campos vazios. "
				"7) Em general_explanation, ensine a ideia central e deixe uma intervenção breve que valha lembrar: uma pista decisiva, distinção, "
				"cuidado ou princípio transferível, conforme o caso. Com evidência insuficiente, ensine apenas o que for sustentado. "
				"Responda exclusivamente no JSON Schema solicitado."
			),
		},
		{
			"role": "user",
			"content": json.dumps(
				{
					"qcode": question.get("qcode"),
					"texto_apoio": question.get("texto_apoio") or "",
					"enunciado": question.get("enunciado"),
					"alternativas": options,
					"gabarito_registrado": question.get("correct_options") or [],
					"gabarito_pendente": bool(question.get("answer_key_pending")),
					"rascunho_anterior_da_ia": question.get("explanation") or "",
					"materia": question.get("materia"),
					"assunto": question.get("assunto"),
					"banca": question.get("banca"),
					"orgao": question.get("orgao") or "",
					"cargo": question.get("cargo") or "",
					"ano": question.get("ano"),
					"depreciada": bool(question.get("deprecated")),
					"especifica": bool(question.get("specific_only")),
					"norma_revogada": question.get("deprecated_law") or "",
					"substituida_por": question.get("replacement_law") or "",
					"resumo_mudanca": question.get("deprecation_note") or "",
					"ementa_candidatos": syllabus_candidates,
				},
				ensure_ascii=False,
			),
		},
	]
	return messages, schema, ordered_letters


def _build_knowledge_concepts_messages(question: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any]]:
	sub_schema = {
		"type": "object",
		"additionalProperties": False,
		"properties": {
			"title": {"type": "string", "minLength": 2, "maxLength": 140},
			"summary": {"type": "string", "minLength": 10, "maxLength": 400},
			"explanation": {"type": "string", "minLength": 20, "maxLength": 2000},
			"examples": {"type": "string", "maxLength": 1000},
			"exam_traps": {"type": "string", "maxLength": 800},
			"relationship": {"type": "string", "enum": ["component", "prerequisite", "supporting", "extension"]},
			"connection": {"type": "string", "maxLength": 400},
		},
		"required": ["title", "summary", "explanation", "examples", "exam_traps", "relationship", "connection"],
	}
	concept_schema = {
		"type": "object",
		"additionalProperties": False,
		"properties": {
			"title": {"type": "string", "minLength": 2, "maxLength": 140},
			"summary": {"type": "string", "minLength": 10, "maxLength": 400},
			"explanation": {"type": "string", "minLength": 30, "maxLength": 3000},
			"examples": {"type": "string", "maxLength": 1200},
			"exam_traps": {"type": "string", "maxLength": 1000},
			"sub_concepts": {"type": "array", "items": sub_schema, "maxItems": 4},
		},
		"required": ["title", "summary", "explanation", "examples", "exam_traps", "sub_concepts"],
	}
	schema = {
		"type": "object",
		"additionalProperties": False,
		"properties": {
			"concepts": {"type": "array", "items": concept_schema, "maxItems": 3},
			"limitations": {"type": "string", "maxLength": 500},
		},
		"required": ["concepts", "limitations"],
	}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena e reconstrói o conhecimento da questão para páginas didáticas reutilizáveis. "
				f"{GENERAL_PEDAGOGY} {ITEM_EVIDENCE} {HISTORICAL_GUIDANCE} "
				"Use concepts para o núcleo realmente avaliado. Em sub_concepts, inclua somente conceitos com relação direta e útil: "
				"component é parte do núcleo; prerequisite é conhecimento necessário antes dele; supporting esclarece, distingue ou ajuda a aplicar; extension aprofunda seus limites. "
				"Em connection, descreva como o conceito se relaciona com o núcleo e qual evidência sustenta essa relação. Inclua a conexão na própria explicação para que a página a preserve. "
				"Omita ligações por afinidade de assunto. Se a questão não sustentar um núcleo identificável, retorne concepts vazio e descreva a lacuna em limitations. "
				"Descreva conceitos em português brasileiro, com exemplos independentes e armadilhas somente quando úteis e sustentados. Preserve o sigilo do gabarito. "
				"Responda exclusivamente no JSON Schema solicitado."
			),
		},
		{
			"role": "user",
			"content": json.dumps(
				{
					"texto_apoio": question.get("texto_apoio") or "",
					"enunciado": question.get("enunciado"),
					"alternativas": question.get("options"),
					"gabarito_registrado": question.get("correct_options") or [],
					"gabarito_pendente": bool(question.get("answer_key_pending")),
					"objetivo_de_aprendizagem": question.get("learning_objective"),
					"limites_da_analise": question.get("evidence_limitations"),
					"materia": question.get("materia"),
					"assunto": question.get("assunto"),
					"topicos": question.get("topics") or [],
					"banca": question.get("banca"),
				},
				ensure_ascii=False,
			),
		},
	]
	return messages, schema


def _build_review_debate_messages(
	question: dict[str, Any],
	reviewer_feedback: str,
	proposed_correct: list[str] | None = None,
	history: list[dict[str, str]] | None = None,
) -> tuple[list[dict[str, str]], dict[str, Any], list[str]]:
	options = question.get("options") or {}
	if isinstance(options, str):
		options = json.loads(options or "{}")
	ordered_letters = sorted(str(letter).upper() for letter, value in options.items() if value not in (None, ""))
	if not ordered_letters:
		raise AIEnrichmentError("Question has no alternatives to review.")

	schema = {
		"type": "object",
		"additionalProperties": False,
		"properties": {
			"agrees_with_reviewer": {"type": "boolean"},
			"review_outcome": {
				"type": "string",
				"enum": ["accepted", "partially_accepted", "not_accepted", "needs_evidence"],
			},
			"ai_reply": {"type": "string", "minLength": 20, "maxLength": 2500},
			"recommended_correct_options": {
				"type": "array",
				"items": {"type": "string", "enum": ordered_letters},
				"minItems": 0,
				"maxItems": len(ordered_letters),
			},
			"evidence_summary": {"type": "string", "minLength": 20, "maxLength": 1000},
			"evidence_limitations": {"type": "string", "minLength": 10, "maxLength": 1000},
			"difficulty_stars": {"type": "integer", "minimum": 1, "maximum": 5},
			"difficulty_label": {"type": "string", "enum": ["Muito fácil", "Fácil", "Média", "Difícil", "Muito difícil"]},
			"reason": {"type": "string", "minLength": 20, "maxLength": 800},
			"option_explanations": {
				"type": "object",
				"additionalProperties": False,
				"properties": {letter: {"type": "string", "minLength": 10, "maxLength": 1200} for letter in ordered_letters},
				"required": ordered_letters,
			},
		},
		"required": [
			"agrees_with_reviewer",
			"review_outcome",
			"ai_reply",
			"recommended_correct_options",
			"evidence_summary",
			"evidence_limitations",
			"difficulty_stars",
			"difficulty_label",
			"reason",
			"option_explanations",
		],
	}

	messages: list[dict[str, str]] = [
		{
			"role": "system",
			"content": (
				"Você é um professor especialista em concursos públicos brasileiros em diálogo técnico (réplica e tréplica) com um revisor humano. "
				"Avalie a questão e a argumentação do revisor com rigor técnico, jurídico, imparcialidade e atenção explícita às evidências disponíveis. "
				"REGRAS OBRIGATÓRIAS: "
				"1) Separe as alegações verificáveis do revisor e avalie cada uma contra o enunciado, o texto de apoio, o comentário do professor e as demais fontes efetivamente fornecidas. O gabarito cadastrado não é evidência infalível; se `gabarito_pendente` for true, ele é apenas um marcador provisório. "
				"2) Escolha `review_outcome` com nuance: `accepted` quando a crítica central estiver sustentada; `partially_accepted` quando parte relevante procede, mas outra permanece incorreta ou não resolvida; `not_accepted` somente quando as evidências disponíveis contradisserem claramente a crítica; `needs_evidence` quando não for possível decidir com segurança. "
				"3) Em `evidence_summary`, identifique concretamente o que sustenta a decisão (trecho, regra fornecida, cálculo ou inferência). Em `evidence_limitations`, diga o que falta ou não pode ser verificado; nunca apresente uma norma, citação, vigência ou fonte externa como conferida se ela não foi fornecida. "
				"4) Use `agrees_with_reviewer: true` somente para `accepted`; para os demais resultados, use false. Explique resultados parciais e inconclusivos em `ai_reply`, sem forçar uma conclusão binária. "
				"5) Para `needs_evidence`, retorne `recommended_correct_options: []` e não invente um gabarito. Nos demais resultados, proponha somente alternativas que as evidências sustentem e alinhe todas as `option_explanations` a elas. "
				"6) Em `option_explanations`, explique cada alternativa sem extrapolar as evidências; em `needs_evidence`, descreva o que é possível sem classificar as alternativas como certas ou erradas. Para alternativas incorretas, nunca revele, cite ou aponte qual outra alternativa é correta (nunca cite outra letra). "
				"A revisão é consultiva: não altere a questão nem trate sua própria resposta como verificação independente. Responda exclusivamente no JSON Schema solicitado."
			),
		},
		{
			"role": "user",
			"content": json.dumps(
				{
					"qcode": question.get("qcode"),
					"texto_apoio": question.get("texto_apoio") or "",
					"enunciado": question.get("enunciado"),
					"alternativas": options,
					"gabarito_atual": question.get("correct_options") or [],
					"gabarito_pendente": bool(question.get("answer_key_pending")),
					"explicacoes_atuais": question.get("current_explanations") or {},
					"comentario_geral": question.get("explanation") or "",
					"materia": question.get("materia"),
					"assunto": question.get("assunto"),
					"banca": question.get("banca"),
					"ano": question.get("ano"),
				},
				ensure_ascii=False,
			),
		},
	]
	for turn in (history or [])[-6:]:
		role = "assistant" if turn.get("role") == "assistant" else "user"
		content = str(turn.get("content") or "").strip()
		if content:
			messages.append({"role": role, "content": content})

	feedback_payload: dict[str, Any] = {"replica_do_revisor": reviewer_feedback.strip()}
	if proposed_correct:
		feedback_payload["gabarito_proposto_pelo_revisor"] = proposed_correct
	messages.append({"role": "user", "content": json.dumps(feedback_payload, ensure_ascii=False)})
	return messages, schema, ordered_letters


class _BaseAIAdapter:
	model: str = ""

	def _chat_json(self, messages: list[dict[str, str]], schema_name: str, schema: dict[str, Any], max_tokens: int) -> dict[str, Any]:
		raise NotImplementedError

	def enrich(self, question: dict[str, Any]) -> dict[str, Any]:
		source = json.dumps(question, ensure_ascii=False, sort_keys=True, default=str)
		enrichment_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
		messages, schema = _build_enrich_messages(question)
		result = self._chat_json(messages, "question_enrichment", schema, 2000)
		stars = int(result.get("difficulty_stars", 0))
		if stars not in range(1, 6):
			raise AIEnrichmentError("The AI adapter returned a difficulty outside the 1 to 5 star range.")
		result["difficulty_stars"] = stars
		result["difficulty_label"] = DIFFICULTY_LABELS[stars]
		result["enrichment_hash"] = enrichment_hash
		result["model"] = self.model
		return result

	def generate_material(self, prompt: str, level: str, material_kind: str = "lesson") -> dict[str, str]:
		messages, schema = _build_material_messages(prompt, level, material_kind)
		result = self._chat_json(messages, "trivia_learning_material", schema, 6000)
		if not result.get("title") or not result.get("content"):
			raise AIEnrichmentError("The provider returned empty material.")
		return {**result, "model": self.model}

	def draft_option_explanations(self, question: dict[str, Any]) -> dict[str, Any]:
		messages, schema, ordered_letters = _build_option_explanations_messages(question)
		result = self._chat_json(messages, "option_explanations_draft", schema, 2500)
		return {
			"explanations": _normalize_option_feedback(result, ordered_letters),
			"evidence_limitations": str(result.get("evidence_limitations") or "").strip(),
			"model": self.model,
		}

	def enrich_full(self, question: dict[str, Any]) -> dict[str, Any]:
		source = json.dumps(
			{
				"qcode": question.get("qcode"),
				"enunciado": question.get("enunciado"),
				"options": question.get("options"),
				"correct_option": question.get("correct_option"),
				"materia": question.get("materia"),
				"assunto": question.get("assunto"),
				"banca": question.get("banca"),
				"ano": question.get("ano"),
			},
			ensure_ascii=False,
			sort_keys=True,
			default=str,
		)
		enrichment_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
		messages, schema, ordered_letters = _build_full_enrich_messages(question)
		result = self._chat_json(messages, "question_full_enrichment", schema, 3500)
		stars = int(result.get("difficulty_stars", 0))
		if stars not in range(1, 6):
			raise AIEnrichmentError("The AI adapter returned a difficulty outside the 1 to 5 star range.")
		result["difficulty_stars"] = stars
		result["difficulty_label"] = DIFFICULTY_LABELS[stars]
		quoted_evidence = " ".join(str(result.get("deprecation_evidence") or "").split())
		source_text = " ".join(str(question.get("texto_apoio") or "").split())
		if len(quoted_evidence) < 20 or quoted_evidence not in source_text:
			claims_change = (result.get("is_deprecated") and not question.get("deprecated")) or any(
				result.get(key) and result[key] != question.get(key)
				for key in ("deprecated_law", "replacement_law", "deprecation_note")
			)
			for key in ("deprecated_law", "replacement_law", "deprecation_note"):
				result[key] = ""
			result["is_deprecated"] = bool(question.get("deprecated"))
			if claims_change:
				limitation = "O material fornecido não confirma a mudança de vigência. A questão precisa de revisão da fonte."
				result.update(evidence_status="insufficient", evidence_limitations=limitation, general_explanation=limitation)
		result["is_specific_only"] = bool(question.get("specific_only")) or result.get("is_specific_only") is True
		result["specific_orgao"] = str(result.get("specific_orgao") or "").strip()[:140]
		result["specific_reason"] = str(result.get("specific_reason") or "").strip()[:300]
		result["option_explanations"] = _normalize_option_feedback(result, ordered_letters)
		result["enrichment_hash"] = enrichment_hash
		result["model"] = self.model
		return result

	def extract_knowledge_concepts(self, question: dict[str, Any]) -> dict[str, Any]:
		messages, schema = _build_knowledge_concepts_messages(question)
		result = self._chat_json(messages, "question_knowledge_concepts", schema, 3500)
		concepts = result.get("concepts")
		limitations = str(result.get("limitations") or "").strip()
		if not isinstance(concepts, list) or (not concepts and not limitations):
			raise AIEnrichmentError("The AI provider did not return usable concepts or explain the source limitation.")
		return {"concepts": concepts, "limitations": limitations, "model": self.model}

	def review_with_feedback(
		self,
		question: dict[str, Any],
		reviewer_feedback: str,
		proposed_correct: list[str] | None = None,
		history: list[dict[str, str]] | None = None,
	) -> dict[str, Any]:
		messages, schema, ordered_letters = _build_review_debate_messages(
			question,
			reviewer_feedback=reviewer_feedback,
			proposed_correct=proposed_correct,
			history=history,
		)
		result = self._chat_json(messages, "question_review_debate", schema, 3500)
		stars = int(result.get("difficulty_stars", 3))
		if stars not in range(1, 6):
			stars = 3
		raw_exp = result.get("option_explanations") or {}
		if not isinstance(raw_exp, dict):
			raise AIEnrichmentError("The AI provider returned invalid option_explanations during review.")
		explanations = {letter: str(raw_exp.get(letter) or "").strip() for letter in ordered_letters}
		if any(not text for text in explanations.values()):
			raise AIEnrichmentError("The AI provider returned empty explanations during review.")
		review_outcome = result.get("review_outcome")
		if review_outcome not in {"accepted", "partially_accepted", "not_accepted", "needs_evidence"}:
			review_outcome = "accepted" if result.get("agrees_with_reviewer") else "not_accepted"
		rec_correct = [
			str(l).strip().upper()
			for l in (result.get("recommended_correct_options") or [])
			if str(l).strip().upper() in ordered_letters
		]
		if review_outcome == "needs_evidence":
			rec_correct = []
		elif not rec_correct:
			raise AIEnrichmentError("The AI provider did not return a valid recommended answer key.")
		evidence_summary = str(result.get("evidence_summary") or "").strip()
		evidence_limitations = str(result.get("evidence_limitations") or "").strip()
		if review_outcome == "needs_evidence":
			evidence_limitations = evidence_limitations or "As fontes fornecidas não permitem determinar um gabarito com segurança."
		return {
			"agrees_with_reviewer": review_outcome == "accepted",
			"review_outcome": review_outcome,
			"ai_reply": str(result.get("ai_reply") or "").strip(),
			"recommended_correct_options": list(dict.fromkeys(rec_correct)),
			"evidence_summary": evidence_summary,
			"evidence_limitations": evidence_limitations,
			"difficulty_stars": stars,
			"difficulty_label": DIFFICULTY_LABELS[stars],
			"reason": str(result.get("reason") or "").strip(),
			"option_explanations": explanations,
			"model": self.model,
		}


	def grade_student_reflection(
		self,
		question: dict[str, Any],
		teacher_comment: str,
		student_answer: str,
	) -> dict[str, Any]:
		messages, schema = _build_student_reflection_messages(
			question,
			teacher_comment=teacher_comment,
			student_answer=student_answer,
		)
		result = self._chat_json(messages, "student_reflection_grading", schema, 2000)
		verdict = str(result.get("verdict") or "Reflexão registrada").strip()
		if verdict not in ("Correta", "Parcialmente correta", "Incorreta", "Reflexão registrada"):
			verdict = "Reflexão registrada"
		feedback = str(result.get("feedback") or "").strip()
		if not feedback:
			raise AIEnrichmentError("Athena não retornou comentário para a resposta.")
		return {
			"verdict": verdict,
			"feedback": feedback,
			"key_takeaway": str(result.get("key_takeaway") or "").strip(),
			"model": self.model,
		}


class OpenAICompatibleAdapter(_BaseAIAdapter):
	"""Adapter for OpenAI-compatible chat endpoints; credentials stay in Frappe Password fields."""

	def __init__(self, settings_doc=None):
		self.settings = settings_doc or frappe.get_single("Trivia Sync Settings")
		self.base_url = (self.settings.ai_base_url or DEFAULT_BASE_URL).rstrip("/")
		self.api_key = self.settings.get_password("ai_api_key") if self.settings.ai_api_key else ""
		self.model = self.settings.ai_model or DEFAULT_MODEL
		self.timeout = max(15, int(self.settings.ai_timeout or 90))
		if not self.api_key:
			raise AIEnrichmentError("Configure an AI provider key before enriching questions.")

	def _chat_json(self, messages: list[dict[str, str]], schema_name: str, schema: dict[str, Any], max_tokens: int) -> dict[str, Any]:
		body: dict[str, Any] = {
			"model": self.model,
			"messages": messages,
			"response_format": {"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": schema}},
			"max_completion_tokens": max_tokens,
		}
		if schema_name == "question_enrichment":
			body["reasoning"] = {"effort": "low"}
		response = requests.post(
			f"{self.base_url}/chat/completions",
			headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json", "Accept": "application/json"},
			json=body,
			timeout=self.timeout,
		)
		try:
			response.raise_for_status()
			payload = response.json()
			content = payload["choices"][0]["message"]["content"]
			return _extract_json(content)
		except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
			raise AIEnrichmentError(f"AI adapter failed: {exc}") from exc


def _omniroute_headers(api_key: str | None) -> dict[str, str]:
	headers = {"Content-Type": "application/json", "Accept": "application/json"}
	if api_key:
		headers["Authorization"] = f"Bearer {api_key}"
	return headers


def list_omniroute_models(settings_doc=None) -> dict[str, Any]:
	settings = settings_doc or frappe.get_single("Trivia Sync Settings")
	base_url = (getattr(settings, "ai_omniroute_base_url", None) or DEFAULT_OMNIROUTE_URL).strip().rstrip("/")
	api_key = ""
	if getattr(settings, "ai_omniroute_api_key", None):
		api_key = settings.get_password("ai_omniroute_api_key") if hasattr(settings, "get_password") else str(settings.ai_omniroute_api_key)
	try:
		response = requests.get(
			f"{base_url}/models",
			headers=_omniroute_headers(api_key),
			timeout=5,
		)
		response.raise_for_status()
		payload = response.json()
		raw_models = payload.get("data") if isinstance(payload, dict) else []
		models = [
			str(item.get("id") or "").strip()
			for item in (raw_models or [])
			if isinstance(item, dict) and str(item.get("id") or "").strip()
		]
		return {"ok": True, "base_url": base_url, "models": models}
	except Exception as exc:
		return {"ok": False, "base_url": base_url, "models": [], "error": str(exc)}


class OmniRouteAdapter(_BaseAIAdapter):
	"""Adapter for a local or private OmniRoute router (default http://127.0.0.1:20128/v1)."""

	def __init__(self, settings_doc=None):
		self.settings = settings_doc or frappe.get_single("Trivia Sync Settings")
		self.base_url = (getattr(self.settings, "ai_omniroute_base_url", None) or DEFAULT_OMNIROUTE_URL).strip().rstrip("/")
		self.api_key = ""
		self.last_call_metadata: dict[str, Any] = {}
		if getattr(self.settings, "ai_omniroute_api_key", None):
			self.api_key = (
				self.settings.get_password("ai_omniroute_api_key")
				if hasattr(self.settings, "get_password")
				else str(self.settings.ai_omniroute_api_key)
			)
		self.timeout = max(15, int(getattr(self.settings, "ai_timeout", None) or 90))
		configured_model = (getattr(self.settings, "ai_omniroute_model", None) or "").strip()
		if configured_model:
			self.model = configured_model
		else:
			discovered = list_omniroute_models(self.settings)
			if not discovered["ok"] or not discovered["models"]:
				raise AIEnrichmentError(
					f"OmniRoute indisponível ou sem modelos em {self.base_url}: {discovered.get('error') or 'nenhum modelo encontrado'}."
				)
			self.model = discovered["models"][0]

	def _post_chat(self, body: dict[str, Any]) -> dict[str, Any]:
		last_exc: Exception | None = None
		self.last_call_metadata = {"requested_model": self.model}
		for attempt in range(3):
			started = time.monotonic()
			try:
				response = requests.post(
					f"{self.base_url}/chat/completions",
					headers=_omniroute_headers(self.api_key),
					json=body,
					timeout=(5, self.timeout),
				)
				if response.status_code in {429, 500, 502, 503, 504} and attempt < 2:
					time.sleep(1.5 * (attempt + 1))
					continue
				response.raise_for_status()
				payload = response.json()
				headers = getattr(response, "headers", {}) or {}
				usage = payload.get("usage") or {}
				details = usage.get("completion_tokens_details") or {}
				effort = headers.get("X-OmniRoute-Reasoning-Effort") or payload.get("reasoning_effort")
				self.last_call_metadata = {
					"requested_model": self.model,
					"model": headers.get("X-OmniRoute-Model") or payload.get("model"),
					"provider": headers.get("X-OmniRoute-Provider"),
					"reasoning_effort": effort,
					"requested_effort": next((tier for tier in ("xhigh", "high", "medium", "low", "none")
						if self.model.endswith(f"-{tier}")), None),
					"input_tokens": usage.get("prompt_tokens", usage.get("input_tokens")),
					"output_tokens": usage.get("completion_tokens", usage.get("output_tokens")),
					"reasoning_tokens": details.get("reasoning_tokens"),
					"duration_ms": round((time.monotonic() - started) * 1000),
					"status": response.status_code,
				}
				return payload
			except requests.RequestException as exc:
				last_exc = exc
				if isinstance(exc, (requests.ConnectionError, requests.Timeout)):
					raise
				if attempt < 2 and _is_transient_provider_error(exc):
					time.sleep(1.5 * (attempt + 1))
					continue
				raise
		raise last_exc  # pragma: no cover

	def _chat_json(self, messages: list[dict[str, str]], schema_name: str, schema: dict[str, Any], max_tokens: int) -> dict[str, Any]:
		body: dict[str, Any] = {
			"model": self.model,
			"messages": messages,
			"response_format": {"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": schema}},
			"max_tokens": max_tokens,
		}
		try:
			payload = self._post_chat(body)
		except requests.RequestException as exc:
			if isinstance(exc, requests.Timeout) and not isinstance(exc, requests.ConnectionError):
				raise AIEnrichmentError(
					f"O OmniRoute demorou mais de {self.timeout}s para responder usando o modelo '{self.model}'. "
					"Escolha um modelo mais rápido no OmniRoute ou reduza o escopo da solicitação."
				) from exc
			if isinstance(exc, requests.ConnectionError):
				raise AIEnrichmentError(
					f"Não foi possível conectar ao OmniRoute em {self.base_url}. "
					"Verifique se o serviço OmniRoute está ativo na porta 20128 (se o Frappe rodar em container Docker, use o IP do host ou http://host.docker.internal:20128/v1)."
				) from exc
			if _is_transient_provider_error(exc):
				raise AIEnrichmentError(f"OmniRoute temporariamente indisponível ({self.base_url}): {exc}") from exc
			fallback_body: dict[str, Any] = {
				"model": self.model,
				"messages": [
					*messages,
					{
						"role": "user",
						"content": f"Responda APENAS com um objeto JSON válido seguindo exatamente este schema:\n{json.dumps(schema, ensure_ascii=False)}",
					},
				],
				"max_tokens": max_tokens,
			}
			try:
				payload = self._post_chat(fallback_body)
			except Exception as fallback_exc:
				raise AIEnrichmentError(f"OmniRoute AI call failed ({self.base_url}): {fallback_exc}") from fallback_exc
		try:
			content = payload["choices"][0]["message"]["content"]
			return _extract_json(content)
		except (KeyError, IndexError, AttributeError, TypeError, ValueError) as exc:
			raise AIEnrichmentError(f"OmniRoute returned invalid JSON: {exc}") from exc


def resolve_flow_model_name(settings_doc=None) -> str:
	settings = settings_doc or frappe.get_single("Trivia Sync Settings")
	configured = (getattr(settings, "ai_flow_model", None) or "").strip()
	if configured:
		return configured
	try:
		flow_settings = frappe.get_single("Flow Settings")
		small_model = (getattr(flow_settings, "small_model", None) or "").strip()
		if small_model and frappe.db.get_value("Flow Model", small_model, "enabled"):
			return small_model
	except Exception:
		pass
	models = frappe.get_all(
		"Flow Model",
		filters={"enabled": 1, "embedding": 0},
		pluck="name",
		order_by="modified desc",
		limit_page_length=1,
	)
	if models:
		return models[0]
	raise AIEnrichmentError(
		"No enabled chat Flow Model found. Configure a Flow Provider and Flow Model in Frappe Flow, or select one in Trivia Sync Settings."
	)


class FlowAdapter(_BaseAIAdapter):
	"""Adapter that reuses Frappe Flow's configured Flow Provider & Flow Model via LiteLLM."""

	def __init__(self, settings_doc=None):
		self.settings = settings_doc or frappe.get_single("Trivia Sync Settings")
		self.timeout = max(15, int(self.settings.ai_timeout or 90))
		self.flow_model_name = resolve_flow_model_name(self.settings)
		try:
			from frappe.flow.lib.model import litellm_route, model_config
		except ImportError as exc:
			raise AIEnrichmentError("Frappe Flow is not available on this site.") from exc
		cfg = model_config(self.flow_model_name, check_permission=False)
		self.model, self.api_base = litellm_route(cfg["model"], cfg.get("api_base"))
		self.api_key = cfg.get("api_key")
		self.model_params = dict(cfg.get("model_params") or {})

	def _completion(self, messages: list[dict[str, str]], max_tokens: int, response_format: dict[str, Any] | None = None):
		try:
			import litellm
		except ImportError as exc:
			raise AIEnrichmentError("LiteLLM is required for Frappe Flow execution.") from exc
		kwargs: dict[str, Any] = {
			**self.model_params,
			"model": self.model,
			"messages": messages,
			"max_tokens": max_tokens,
			"timeout": self.timeout,
		}
		if self.api_key:
			kwargs["api_key"] = self.api_key
		if self.api_base:
			kwargs["api_base"] = self.api_base
		if response_format:
			kwargs["response_format"] = response_format
		last_exc: Exception | None = None
		for attempt in range(3):
			try:
				return litellm.completion(**kwargs)
			except Exception as exc:
				last_exc = exc
				if attempt < 2 and _is_transient_provider_error(exc) and not _is_provider_rate_limit(exc):
					time.sleep(1.5 * (attempt + 1))
					continue
				raise
		raise last_exc  # pragma: no cover

	def _chat_json(self, messages: list[dict[str, str]], schema_name: str, schema: dict[str, Any], max_tokens: int) -> dict[str, Any]:
		schema_format = {"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": schema}}
		try:
			response = self._completion(messages, max_tokens=max_tokens, response_format=schema_format)
		except Exception as exc:
			if _is_provider_rate_limit(exc):
				raise
			if _is_transient_provider_error(exc):
				raise AIEnrichmentError(
					"O modelo de IA está temporariamente indisponível por alta demanda (503). Tente novamente em alguns instantes."
				) from exc
			fallback_messages = [
				*messages,
				{
					"role": "user",
					"content": f"Responda APENAS com um objeto JSON válido seguindo exatamente este schema:\n{json.dumps(schema, ensure_ascii=False)}",
				},
			]
			try:
				response = self._completion(fallback_messages, max_tokens=max_tokens, response_format=None)
			except Exception as exc:
				raise AIEnrichmentError(f"Frappe Flow AI call failed: {exc}") from exc
		try:
			choice = response["choices"][0] if isinstance(response, dict) else response.choices[0]
			message = choice["message"] if isinstance(choice, dict) else choice.message
			content = message["content"] if isinstance(message, dict) else message.content
			return _extract_json(content)
		except (KeyError, IndexError, AttributeError, TypeError, ValueError) as exc:
			raise AIEnrichmentError(f"Frappe Flow returned invalid JSON: {exc}") from exc


_CODEX_AUTH_LOCK = threading.Lock()
_CODEX_AUTH_PROC: subprocess.Popen | None = None
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _strip_ansi(text: str) -> str:
	return _ANSI_RE.sub("", str(text or ""))


def _trivia_app_root() -> Path:
	return Path(__file__).resolve().parents[2]


def _resolve_codex_binary(settings_doc=None) -> str:
	configured = str(getattr(settings_doc, "ai_codex_binary", None) or "").strip() if settings_doc else ""
	if configured:
		if os.path.isfile(configured) and os.access(configured, os.X_OK):
			return configured
		raise AIEnrichmentError(f"Binário codex configurado não encontrado ou sem permissão de execução: {configured}")

	found = shutil.which("codex")
	if found:
		return found

	app_root = _trivia_app_root()
	home = Path.home()
	candidates: list[Path] = [
		app_root / "node_modules" / ".bin" / "codex",
		Path.cwd() / "node_modules" / ".bin" / "codex",
	]
	nvm_root = home / ".nvm" / "versions" / "node"
	if nvm_root.is_dir():
		candidates.extend(sorted(nvm_root.glob("*/bin/codex"), reverse=True))
	candidates.extend([
		home / ".local" / "bin" / "codex",
		Path("/usr/local/bin/codex"),
		Path("/usr/bin/codex"),
	])
	for path in candidates:
		if path.is_file() and os.access(str(path), os.X_OK):
			return str(path)

	raise AIEnrichmentError(
		"Codex CLI não encontrado no servidor. Use Athena → Instalar / verificar Codex CLI ou execute `yarn install` em apps/trivia_sync."
	)


def _codex_home_dir() -> str | None:
	if (Path.home() / ".codex" / "auth.json").is_file():
		return None
	get_site_path = getattr(frappe, "get_site_path", None)
	if not callable(get_site_path):
		return None
	try:
		site_codex = Path(get_site_path("private", "codex"))
		site_codex.mkdir(parents=True, exist_ok=True)
		return str(site_codex)
	except Exception:
		return None


def _codex_env(binary_path: str) -> dict[str, str]:
	env = dict(os.environ)
	# Force OAuth session instead of accidentally billing an OpenAI API key in the environment
	env.pop("OPENAI_API_KEY", None)
	env.pop("CODEX_API_KEY", None)
	if not env.get("CODEX_HOME"):
		persistent_home = _codex_home_dir()
		if persistent_home:
			env["CODEX_HOME"] = persistent_home
	bin_dir = str(Path(binary_path).parent)
	current_path = env.get("PATH") or ""
	if bin_dir and bin_dir not in current_path.split(os.pathsep):
		env["PATH"] = f"{bin_dir}{os.pathsep}{current_path}" if current_path else bin_dir
	return env


def ensure_codex_cli_installed(force: bool = False) -> dict[str, Any]:
	if not force:
		try:
			binary = _resolve_codex_binary()
			return {"ok": True, "already_installed": True, "binary": binary}
		except AIEnrichmentError:
			pass

	app_root = _trivia_app_root()
	if not (app_root / "package.json").is_file():
		return {"ok": False, "error": f"package.json não encontrado em {app_root}."}

	yarn_bin = shutil.which("yarn")
	npm_bin = shutil.which("npm")
	cmd = (
		[yarn_bin, "install", "--non-interactive"]
		if yarn_bin
		else ([npm_bin, "install", "--no-audit", "--no-fund"] if npm_bin else None)
	)
	if not cmd:
		return {"ok": False, "error": "Nem yarn nem npm estão disponíveis no container para instalar @openai/codex."}

	try:
		proc = subprocess.run(cmd, cwd=str(app_root), capture_output=True, text=True, timeout=180)
	except Exception as exc:
		return {"ok": False, "error": str(exc)}

	if proc.returncode != 0:
		err = _strip_ansi((proc.stderr or "") or (proc.stdout or "")).strip()
		return {"ok": False, "error": err[:400] or f"Falha ao instalar @openai/codex (código {proc.returncode})."}

	try:
		binary = _resolve_codex_binary()
		return {"ok": True, "already_installed": False, "binary": binary}
	except AIEnrichmentError as exc:
		return {"ok": False, "error": str(exc)}


def ensure_codex_cli_after_migrate() -> None:
	try:
		res = ensure_codex_cli_installed(force=False)
		if not res.get("ok") and hasattr(frappe, "logger"):
			frappe.logger("trivia_sync").warning(f"Codex CLI auto-install skipped: {res.get('error')}")
	except Exception:
		pass


def codex_login_status(settings_doc=None) -> dict[str, Any]:
	settings = settings_doc or frappe.get_single("Trivia Sync Settings")
	binary = _resolve_codex_binary(settings)
	proc = subprocess.run(
		[binary, "login", "status"],
		capture_output=True,
		text=True,
		timeout=15,
		env=_codex_env(binary),
	)
	combined = _strip_ansi((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
	lower = combined.lower()
	not_logged = any(marker in lower for marker in ("not logged in", "logged out", "unauthenticated", "no credentials"))
	authenticated = proc.returncode == 0 and not not_logged
	return {
		"ok": authenticated,
		"authenticated": authenticated,
		"backend": "Codex CLI (OAuth)",
		"binary": binary,
		"model": (getattr(settings, "ai_codex_model", None) or "").strip() or "codex-default",
		"status_text": combined or ("Logged in" if authenticated else "Not logged in"),
	}


def start_codex_device_auth(settings_doc=None) -> dict[str, Any]:
	"""Start `codex login --device-auth` in the background and return verification URL + one-time code."""
	global _CODEX_AUTH_PROC
	frappe.only_for("System Manager")
	settings = settings_doc or frappe.get_single("Trivia Sync Settings")
	binary = _resolve_codex_binary(settings)

	status = codex_login_status(settings)
	if status["authenticated"]:
		return {
			"ok": True,
			"already_authenticated": True,
			"status_text": status["status_text"],
			"binary": binary,
		}

	with _CODEX_AUTH_LOCK:
		if _CODEX_AUTH_PROC is not None and _CODEX_AUTH_PROC.poll() is None:
			try:
				_CODEX_AUTH_PROC.terminate()
			except Exception:
				pass
		proc = subprocess.Popen(
			[binary, "login", "--device-auth"],
			stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE,
			stderr=subprocess.STDOUT,
			text=True,
			env=_codex_env(binary),
		)
		_CODEX_AUTH_PROC = proc

	lines: list[str] = []
	verification_url = ""
	user_code = ""
	deadline = time.monotonic() + 10.0

	url_re = re.compile(r"https?://[^\s]+")
	code_re = re.compile(r"\b([A-Z0-9]{4,5}-[A-Z0-9]{4,5})\b")

	while time.monotonic() < deadline and proc.stdout is not None:
		ready, _, _ = select.select([proc.stdout], [], [], 0.25)
		if ready:
			chunk = proc.stdout.readline()
			if not chunk:
				break
			clean = _strip_ansi(chunk).strip()
			if clean:
				lines.append(clean)
				if not verification_url:
					m_url = url_re.search(clean)
					if m_url:
						verification_url = m_url.group(0).rstrip(".,)")
				if not user_code:
					m_code = code_re.search(clean)
					if m_code:
						user_code = m_code.group(1)
				if verification_url and user_code:
					break
		elif proc.poll() is not None:
			break

	def _reap(p: subprocess.Popen):
		try:
			p.wait(timeout=900)
		except Exception:
			try:
				p.kill()
			except Exception:
				pass

	threading.Thread(target=_reap, args=(proc,), daemon=True).start()

	raw_output = "\n".join(lines).strip()
	if not verification_url and proc.poll() not in (None, 0):
		raise AIEnrichmentError(f"Não foi possível iniciar o login OAuth do Codex: {raw_output or 'erro desconhecido'}")

	return {
		"ok": True,
		"already_authenticated": False,
		"verification_url": verification_url or "https://auth.openai.com/codex/device",
		"user_code": user_code,
		"raw_output": raw_output,
		"binary": binary,
	}


class CodexCLIAdapter(_BaseAIAdapter):
	"""Adapter that executes OpenAI Codex CLI non-interactively using the user's OAuth session (no API key)."""

	def __init__(self, settings_doc=None):
		self.settings = settings_doc or frappe.get_single("Trivia Sync Settings")
		self.binary = _resolve_codex_binary(self.settings)
		self.explicit_model = str(getattr(self.settings, "ai_codex_model", None) or "").strip()
		self.model = self.explicit_model or "codex-default"
		self.timeout = max(30, int(getattr(self.settings, "ai_timeout", None) or 120))

	def _chat_json(self, messages: list[dict[str, str]], schema_name: str, schema: dict[str, Any], max_tokens: int) -> dict[str, Any]:
		prompt_parts: list[str] = []
		for msg in messages:
			role = str(msg.get("role") or "user").upper()
			content = str(msg.get("content") or "").strip()
			if content:
				prompt_parts.append(f"[{role}]\n{content}")
		prompt_parts.append(
			"[OUTPUT_REQUIREMENT]\nResponda EXCLUSIVAMENTE com um objeto JSON válido seguindo o JSON Schema fornecido. "
			"Não execute comandos de shell, não leia arquivos locais e não adicione texto fora do JSON."
		)
		prompt_text = "\n\n".join(prompt_parts)

		with tempfile.TemporaryDirectory(prefix="trivia_codex_") as tmpdir:
			schema_path = os.path.join(tmpdir, f"{schema_name}.schema.json")
			output_path = os.path.join(tmpdir, f"{schema_name}.out.json")
			with open(schema_path, "w", encoding="utf-8") as sf:
				json.dump(schema, sf, ensure_ascii=False)

			cmd = [
				self.binary,
				"exec",
				"--ephemeral",
				"--skip-git-repo-check",
				"--sandbox",
				"read-only",
				"--color",
				"never",
				"--output-schema",
				schema_path,
				"-o",
				output_path,
			]
			if self.explicit_model:
				cmd.extend(["-m", self.explicit_model])
			cmd.append("-")

			try:
				proc = subprocess.run(
					cmd,
					input=prompt_text,
					capture_output=True,
					text=True,
					timeout=self.timeout,
					env=_codex_env(self.binary),
					cwd=tmpdir,
				)
			except subprocess.TimeoutExpired as exc:
				raise AIEnrichmentError(
					f"Codex CLI excedeu o tempo limite de {self.timeout}s."
				) from exc
			except OSError as exc:
				raise AIEnrichmentError(f"Falha ao executar Codex CLI ({self.binary}): {exc}") from exc

			content = ""
			if os.path.isfile(output_path):
				with open(output_path, "r", encoding="utf-8") as of:
					content = of.read().strip()
			if not content:
				content = (proc.stdout or "").strip()

			if proc.returncode != 0 and not content:
				err_text = _strip_ansi(proc.stderr or proc.stdout or "").strip()
				if any(k in err_text.lower() for k in ("not logged in", "login", "unauthorized", "auth", "sign in")):
					raise AIEnrichmentError(
						"Sessão OAuth do Codex não autenticada ou expirada. "
						"Clique em 'Conectar Codex (OAuth)' em Trivia Sync Settings."
					)
				raise AIEnrichmentError(f"Codex CLI falhou (código {proc.returncode}): {err_text[:400]}")

			try:
				return _extract_json(content)
			except ValueError as exc:
				raise AIEnrichmentError(f"Codex CLI retornou JSON inválido: {exc}") from exc


def get_ai_adapter(settings_doc=None) -> _BaseAIAdapter:
	settings = settings_doc or frappe.get_single("Trivia Sync Settings")
	backend = (getattr(settings, "ai_backend", None) or "").strip()
	if backend == "Codex CLI (OAuth)":
		return CodexCLIAdapter(settings)
	if backend == "OmniRoute":
		return OmniRouteAdapter(settings)
	if backend == "Custom OpenAI-compatible":
		return OpenAICompatibleAdapter(settings)
	if backend == "Frappe Flow":
		return FlowAdapter(settings)
	if getattr(settings, "ai_api_key", None):
		return OpenAICompatibleAdapter(settings)
	return FlowAdapter(settings)


def test_ai_connection(settings_doc=None) -> dict[str, Any]:
	settings = settings_doc or frappe.get_single("Trivia Sync Settings")
	try:
		adapter = get_ai_adapter(settings)
		if isinstance(adapter, CodexCLIAdapter):
			return codex_login_status(settings)
		backend = (
			"Frappe Flow"
			if isinstance(adapter, FlowAdapter)
			else "OmniRoute"
			if isinstance(adapter, OmniRouteAdapter)
			else "Custom OpenAI-compatible"
		)
		result = adapter._chat_json(
			[{"role": "user", "content": 'Respond with JSON: {"ok": true}'}],
			"ai_healthcheck",
			{"type": "object", "additionalProperties": False, "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
			64,
		)
		return {
			"ok": bool(result.get("ok", True)),
			"backend": backend,
			"model": adapter.model,
			"flow_model": getattr(adapter, "flow_model_name", None),
		}
	except Exception as exc:
		return {"ok": False, "error": str(exc)}


def _supporting_text_content(doc, *, lock=False) -> str:
	name = getattr(doc, "trivia_texto_apoio", None) or getattr(doc, "texto_apoio", None)
	if not name:
		return ""
	try:
		if hasattr(frappe, "db") and hasattr(frappe.db, "get_value"):
			options = {"for_update": True} if lock else {}
			return str(frappe.db.get_value("Trivia Supporting Text", name, "conteudo", **options) or "").strip()
	except Exception:
		if lock:
			raise
		return ""
	return ""


def _question_payload(doc, include_teacher_comment: bool = False, *, lock_supporting_text=False) -> dict[str, Any]:
	options, correct, explanations = extract_lms_question_options(doc)
	enunciado = strip_question_embeds(getattr(doc, "question", None) or getattr(doc, "enunciado", None) or "")
	if not options and getattr(doc, "options", None):
		options = json.loads(doc.options) if isinstance(doc.options, str) else doc.options
	if not correct and getattr(doc, "correct_option", None):
		correct = [doc.correct_option]
	answer_key_pending = bool(int(getattr(doc, "trivia_answer_key_pending", 0) or 0))
	effective_correct = [] if answer_key_pending else correct
	# Teacher comment (`trivia_general_explanation`) is strictly isolated from initial AI analysis;
	# it is only shared when explicitly requested during a Réplica/Tréplica debate.
	explanation_for_ai = (
		(getattr(doc, "trivia_general_explanation", None) or "")
		if include_teacher_comment
		else (getattr(doc, "trivia_ai_comment", None) or "")
	)
	payload: dict[str, Any] = {
		"qcode": getattr(doc, "trivia_qcode", None) or getattr(doc, "qcode", None),
		"enunciado": enunciado,
		"options": options,
		"correct_option": effective_correct[0] if effective_correct else None,
		"correct_options": effective_correct,
		"answer_key_pending": answer_key_pending,
		"current_explanations": explanations,
		"learning_objective": getattr(doc, "trivia_ai_learning_objective", None) or "",
		"explanation": explanation_for_ai,
		"materia": getattr(doc, "trivia_materia", None) or getattr(doc, "materia", None),
		"assunto": getattr(doc, "trivia_assunto", None) or getattr(doc, "assunto", None),
		"banca": getattr(doc, "trivia_banca", None) or getattr(doc, "banca", None),
		"orgao": getattr(doc, "trivia_orgao", None) or "",
		"cargo": getattr(doc, "trivia_cargo", None) or "",
		"ano": getattr(doc, "trivia_ano", None) or getattr(doc, "ano", None),
		"deprecated": bool(int(getattr(doc, "trivia_deprecated", 0) or 0)),
		"specific_only": bool(int(getattr(doc, "trivia_specific_only", 0) or 0)),
		"multiple": bool(int(getattr(doc, "multiple", 0) or 0)),
		"deprecated_law": getattr(doc, "trivia_deprecated_law", None) or "",
		"replacement_law": getattr(doc, "trivia_replacement_law", None) or "",
		"deprecation_note": getattr(doc, "trivia_deprecation_note", None) or "",
	}
	supporting = _supporting_text_content(doc, lock=lock_supporting_text)
	if supporting:
		payload["texto_apoio"] = supporting
	return payload


def _requires_question_research(settings, payload, *extra, requested=False):
	from trivia_sync.integrations.athena_research import enabled, is_legal

	return enabled(settings) and (requested or is_legal(
		payload.get("materia"), payload.get("assunto"), payload.get("enunciado"),
		payload.get("texto_apoio"), *(payload.get("options") or {}).values(), *extra,
	))


def _question_proposal_key(owner, question, proposal_id="latest"):
	return f"trivia:athena_question_review:{owner}:{question}:{proposal_id}"


def _grounded_question_decision(adapter, payload, snapshot):
	from trivia_sync.integrations.athena_questions import assertion_ids, decision_error
	from trivia_sync.integrations.athena_research import grounded_json

	assertions = assertion_ids(payload.get("enunciado"))
	field = "assertions" if assertions else "alternatives"
	options = payload["options"]
	schema = {
		"type": "object", "additionalProperties": False, "required": [field, "correct_options"],
		"properties": {
			field: {"type": "array", "items": {
				"type": "object", "additionalProperties": False, "required": ["item", "verdict", "source_ids", "justification"],
				"properties": {
					"item": {"type": "string", "enum": assertions or list(options)},
					"verdict": {"type": "string", "enum": ["true", "false", "unknown"]},
					"source_ids": {"type": "array", "items": {"type": "string"}},
					"justification": {"type": "string", "minLength": 10, "maxLength": 450},
				},
			}},
			"correct_options": {"type": "array", "items": {"type": "string", "enum": list(options)}},
		},
	}
	primary_date = (snapshot.get("reference_dates") or [None])[0]
	primary_ids = {source["id"] for source in snapshot["sources"] if source.get("reference_date") == primary_date}

	def validate(result):
		cited_ids = {claim["source_id"] for claim in result["legal_claims"]}
		return decision_error(payload, result, cited_ids & primary_ids)

	messages = [
		{"role": "system", "content": (
			"Resolva a questão pela redação oficial aplicável à data de referência do exame. "
			"Julgue individualmente cada assertiva numerada (verdade jurídica independente do comando) ou, "
			"se não houver assertivas numeradas, cada alternativa (true se satisfaz o comando). "
			"Em justification, explique por que a assertiva é verdadeira ou falsa, ou por que a alternativa "
			"satisfaz ou não o comando. Associe a cada juízo as citações da fundamentação em legal_claims. "
			"Se faltar fonte ou o resultado for ambíguo, indique unknown "
			"e deixe o gabarito vazio. Deduza as letras do confronto entre os juízos e as alternativas. "
			"Fontes de outra data só podem contextualizar a comparação, sem alterar o gabarito histórico."
		)},
		{"role": "user", "content": json.dumps({
			"enunciado": payload.get("enunciado"), "texto_apoio": payload.get("texto_apoio"),
			"alternativas": options, "materia": payload.get("materia"), "assunto": payload.get("assunto"),
			"ano": payload.get("ano"),
		}, ensure_ascii=False)},
	]
	return grounded_json(adapter, messages, "athena_question_decision", schema, 2800, snapshot, validator=validate)


def _grounded_question_proposal(
	doc, settings, adapter, payload, *, feedback="", proposed_correct=None, history=None,
	jurisdiction=None, reference_date=None, comparison_date=None, manual_sources=None,
	include_knowledge=True,
):
	from trivia_sync.integrations.athena_questions import (
		draft_error,
		question_reference_date,
		question_revision,
	)
	from trivia_sync.integrations.athena_research import (
		ResearchBlocked,
		citation_summary,
		grounded_json,
		research,
	)

	owner = frappe.session.user
	base = {
		"name": doc.name,
		"grounded_review": True,
		"current_correct_options": payload.get("correct_options") or [],
		"answer_key_pending": bool(payload.get("answer_key_pending")),
		"model": adapter.model,
	}
	snapshot = None
	stored = None
	jurisdiction = str(jurisdiction or "auto").strip().lower()
	if jurisdiction not in {"auto", "federal", "amazonas", "manaus", "outra"}:
		frappe.throw("Escolha a jurisdição da pesquisa jurídica.")
	try:
		if isinstance(manual_sources, str):
			manual_sources = json.loads(manual_sources)
		if manual_sources is not None and (
			not isinstance(manual_sources, list) or len(manual_sources) > 12
			or any(not isinstance(entry, dict) for entry in manual_sources)
		):
			raise ValueError
		reference_date, exam_year = question_reference_date(payload, reference_date)
		if comparison_date:
			comparison_date, _ = question_reference_date({}, comparison_date)
	except (ValueError, TypeError):
		frappe.throw("Informe datas válidas e até 12 fontes oficiais em uma lista válida.")
	try:
		snapshot = research(
			settings, adapter, owner=owner, kind="question", subject=doc.name,
			context=json.dumps(
				{key: payload[key] for key in ("enunciado", "options", "materia", "assunto", "orgao", "texto_apoio") if key in payload}
				| ({"questao_do_revisor": feedback} if feedback else {}),
				ensure_ascii=False,
			),
			jurisdiction=jurisdiction, reference_date=reference_date,
			historical_year=exam_year, comparison_date=comparison_date, manual_sources=manual_sources,
		)
		if snapshot["status"] != "ready":
			raise ResearchBlocked(" ".join(snapshot.get("gaps") or []) or "Faltam fontes oficiais para decidir a questão.")
		decision = _grounded_question_decision(adapter, payload, snapshot)
		decision_model = (getattr(adapter, "last_call_metadata", None) or {}).get("model") or adapter.model
		correct = decision["correct_options"]
		verified_payload = {**payload, "correct_option": correct[0], "correct_options": correct, "answer_key_pending": False}

		if feedback:
			messages, schema, _ = _build_review_debate_messages(payload, feedback, proposed_correct, history)
			name = "athena_question_grounded_debate"
		else:
			messages, schema, _ = _build_full_enrich_messages(verified_payload)
			name = "athena_question_grounded_analysis"

		messages.append({"role": "user", "content": json.dumps({
			"decisao_independente_verificada": decision,
			"instrucao": (
				"Respeite o gabarito verificado e fundamente cada explicação pelos trechos oficiais. "
				"Para as alternativas combinatórias, mencione na explicação somente as assertivas que constam nela. "
				"Separe qualquer diferença de redação entre a data da prova e a data de comparação. "
				"O comentário do professor, a réplica, o histórico da conversa e o gabarito cadastrado são contexto editorial."
			),
		}, ensure_ascii=False)})

		def validate(result):
			if feedback:
				if result.get("review_outcome") == "needs_evidence":
					return "A argumentação ainda exige evidências adicionais."
				if sorted(result.get("recommended_correct_options") or []) != sorted(correct):
					return "A recomendação diverge da decisão jurídica independente."
			elif result.get("evidence_status") != "supported":
				return "A explicação carece de evidências suficientes."
			return draft_error(payload, result)

		draft = grounded_json(adapter, messages, name, schema, 3500, snapshot, validator=validate)
		draft_model = (getattr(adapter, "last_call_metadata", None) or {}).get("model") or adapter.model
		stars = draft["difficulty_stars"]
		proposal_id = uuid.uuid4().hex
		proposal = {
			**base,
			"proposal_id": proposal_id,
			"model": draft_model,
			"decision_model": decision_model,
			"review_outcome": draft.get("review_outcome", "review_ready"),
			"recommended_correct_options": correct,
			"option_explanations": draft["option_explanations"],
			"ai_reply": draft.get("ai_reply") or draft.get("general_explanation"),
			"evidence_summary": draft.get("evidence_summary") or "",
			"evidence_limitations": draft.get("evidence_limitations") or "",
			"difficulty_stars": stars,
			"difficulty_label": DIFFICULTY_LABELS[stars],
			"reason": draft["reason"],
			"assertion_judgments": decision.get("assertions") or decision.get("alternatives") or [],
			"evidence": citation_summary(snapshot),
			"reference_dates": snapshot.get("reference_dates", []),
			"legal_claims": [*decision["legal_claims"], *draft["legal_claims"]],
		}
		enrichment = {}
		concepts = []
		if not feedback:
			enrichment = {**draft, "model": draft_model, "difficulty_label": DIFFICULTY_LABELS[stars]}
			proposal["learning_objective"] = draft["learning_objective"]
			proposal["topics"] = draft["topics"]
			proposal["is_specific_only"] = draft["is_specific_only"]
			proposal["specific_reason"] = draft["specific_reason"]
			if include_knowledge:
				knowledge_messages, knowledge_schema = _build_knowledge_concepts_messages({
					**verified_payload, "learning_objective": draft["learning_objective"], "topics": draft["topics"],
				})
				try:
					knowledge = grounded_json(
						adapter, knowledge_messages, "athena_question_grounded_knowledge",
						knowledge_schema, 3500, snapshot, allow_no_claims=True,
						validator=lambda result: (
							"Vincule os conceitos jurídicos a trechos oficiais."
							if result["concepts"] and not result["legal_claims"] else None
						),
					)
				except ResearchBlocked as exc:
					proposal["knowledge_limitation"] = str(exc)
				else:
					concepts = knowledge["concepts"]
					proposal["knowledge_concepts"] = concepts
					proposal["legal_claims"].extend(knowledge["legal_claims"])
					proposal["knowledge_limitation"] = knowledge["limitations"]
		stored = {
			"proposal": proposal, "revision": question_revision(doc, payload),
			"snapshot_id": snapshot["id"], "snapshot_digest": snapshot["digest"],
			"enrichment": enrichment, "concepts": concepts,
		}
	except ResearchBlocked as exc:
		proposal = {
			**base,
			"review_outcome": "needs_evidence",
			"recommended_correct_options": [],
			"ai_reply": "A pesquisa jurídica ainda não sustenta uma revisão desta questão.",
			"evidence_limitations": str(exc),
			"evidence": citation_summary(snapshot) if snapshot else [],
			"reference_dates": snapshot.get("reference_dates", []) if snapshot else [],
		}
	def publish_proposal():
		cache = frappe.cache()
		if stored:
			key = _question_proposal_key(owner, doc.name, proposal["proposal_id"])
			cache.set_value(key, stored, expires_in_sec=86400)
		cache.set_value(_question_proposal_key(owner, doc.name), proposal, expires_in_sec=86400)

	frappe.db.after_commit.add(publish_proposal)
	return proposal


def _apply_difficulty_fields(doc, data):
	doc.trivia_ai_difficulty_stars = stars_to_rating(data["difficulty_stars"])
	doc.trivia_ai_difficulty_label = data["difficulty_label"]
	doc.trivia_ai_difficulty_reason = data["reason"]
	doc.trivia_ai_learning_objective = data["learning_objective"]
	doc.trivia_ai_topics = json.dumps(data.get("topics") or [], ensure_ascii=False)
	doc.trivia_ai_model = data["model"]
	doc.trivia_ai_enriched_at = frappe.utils.now_datetime()


def _apply_deprecation_fields(doc, data):
	if not data.get("is_deprecated"):
		return
	doc.trivia_deprecated = 1
	if data.get("deprecated_law") and not getattr(doc, "trivia_deprecated_law", None):
		doc.trivia_deprecated_law = str(data["deprecated_law"]).strip()[:140]
	if data.get("replacement_law") and not getattr(doc, "trivia_replacement_law", None):
		doc.trivia_replacement_law = str(data["replacement_law"]).strip()[:140]
	if data.get("deprecation_note") and not getattr(doc, "trivia_deprecation_note", None):
		doc.trivia_deprecation_note = str(data["deprecation_note"]).strip()[:500]


def _apply_specific_fields(doc, data):
	if data.get("is_specific_only") is not True:
		return
	doc.trivia_specific_only = 1
	if data.get("specific_orgao") and not getattr(doc, "trivia_orgao", None):
		doc.trivia_orgao = str(data["specific_orgao"]).strip()[:140]


def _apply_full_enrichment(doc, data, *, overwrite_explanations=True):
	_apply_difficulty_fields(doc, data)
	_apply_deprecation_fields(doc, data)
	_apply_specific_fields(doc, data)
	_apply_presentation_fields(doc, data)
	if data["option_explanations"]:
		apply_explanations_to_lms_question(doc, data["option_explanations"], overwrite=overwrite_explanations)
	comment = str(data.get("general_explanation") or "").strip()
	limitation = str(data.get("evidence_limitations") or "").strip()
	if limitation and limitation not in comment:
		comment = f"{limitation}\n\n{comment}".strip()
	if comment:
		doc.trivia_ai_comment = comment
	return _safe_apply_ai_topics(
		doc,
		topics=data.get("topics") or [],
		suggested_materia=data.get("suggested_materia"),
		suggested_assunto=data.get("suggested_assunto"),
		syllabus_topic_names=data.get("syllabus_topic_ids") or [],
	)


def _apply_presentation_fields(doc, data):
	friendly = re.sub(r"\s+", " ", str(data.get("friendly_title") or "")).strip()
	if friendly:
		doc.trivia_title = friendly[:MAX_TITLE_CHARS]
	formatted_options = data.get("formatted_options")
	if isinstance(formatted_options, dict):
		apply_formatted_options_to_lms_question(doc, formatted_options)


def _safe_apply_ai_topics(doc, topics=None, suggested_materia=None, suggested_assunto=None, syllabus_topic_names=None):
	try:
		from trivia_sync.integrations.reconciliation import apply_ai_topics_to_question

		return apply_ai_topics_to_question(
			doc,
			topics=topics,
			suggested_materia=suggested_materia,
			suggested_assunto=suggested_assunto,
			syllabus_topic_names=syllabus_topic_names,
		)
	except Exception:
		return {"trivia_subject_link": None, "trivia_topic_link": None, "syllabus_topics_added": [], "tags_added": []}


def _refresh_question_html(doc):
	if hasattr(doc, "question"):
		doc.question = compose_lms_question_html(
			doc.question,
			texto_apoio=getattr(doc, "trivia_texto_apoio", None),
			knowledge_rows=getattr(doc, "trivia_knowledge_pages", None),
			deprecated=bool(int(getattr(doc, "trivia_deprecated", 0) or 0)),
			deprecated_law=getattr(doc, "trivia_deprecated_law", None),
			replacement_law=getattr(doc, "trivia_replacement_law", None),
			deprecation_note=getattr(doc, "trivia_deprecation_note", None),
		)


def apply_ai_topics(question_name: str):
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	doc = frappe.get_doc("LMS Question", question_name)
	from trivia_sync.integrations.reconciliation import apply_ai_topics_to_question

	applied = apply_ai_topics_to_question(doc)
	doc.save(ignore_permissions=True)
	return {"name": doc.name, **applied}


def draft_question_option_explanations(question_name: str):
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Enable AI enrichment in settings before generating explanation drafts.")
	doc = frappe.get_doc("LMS Question", question_name)
	payload = _question_payload(doc)
	if _requires_question_research(settings, payload):
		return _grounded_question_proposal(doc, settings, get_ai_adapter(settings), payload, include_knowledge=False)
	if getattr(doc, "trivia_answer_key_pending", 0):
		frappe.throw(
			"Esta questão está com gabarito pendente (Answer key pending). "
			"Informe ou confirme o gabarito primeiro (ou use 'Contestar / Réplica (IA)') para evitar explicações baseadas no marcador provisório."
		)
	adapter = get_ai_adapter(settings)
	draft = adapter.draft_option_explanations(payload)
	if draft["explanations"]:
		apply_explanations_to_lms_question(doc, draft["explanations"])
		doc.save(ignore_permissions=True)
	return {
		"name": doc.name,
		"option_explanations": draft["explanations"],
		"evidence_limitations": draft.get("evidence_limitations", ""),
		"model": draft["model"],
		"trivia_status": doc.trivia_status,
	}


def enrich_question_doc(doc, settings_doc=None):
	settings_doc = settings_doc or frappe.get_single("Trivia Sync Settings")
	adapter = get_ai_adapter(settings_doc)
	payload = _question_payload(doc)
	if _requires_question_research(settings_doc, payload):
		return _grounded_question_proposal(doc, settings_doc, adapter, payload, include_knowledge=False)
	result = adapter.enrich(payload)
	_apply_difficulty_fields(doc, result)
	_apply_presentation_fields(doc, result)
	_safe_apply_ai_topics(doc, topics=result.get("topics") or [])
	doc.save(ignore_permissions=True)
	return result


def enrich_single_question_difficulty(question_name: str):
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Enable AI enrichment in settings before classifying difficulty.")
	doc = frappe.get_doc("LMS Question", question_name)
	result = enrich_question_doc(doc, settings)
	if result.get("grounded_review"):
		return result
	return {
		"name": doc.name,
		"difficulty_stars": result["difficulty_stars"],
		"difficulty_label": result["difficulty_label"],
		"learning_objective": result["learning_objective"],
		"topics": result["topics"],
		"model": result["model"],
	}


def extract_question_knowledge(question_name: str):
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Enable AI enrichment in settings before extracting knowledge concepts.")
	doc = frappe.get_doc("LMS Question", question_name)
	payload = _question_payload(doc)
	if _requires_question_research(settings, payload):
		return _grounded_question_proposal(doc, settings, get_ai_adapter(settings), payload)
	try:
		payload["topics"] = json.loads(getattr(doc, "trivia_ai_topics", None) or "[]")
	except (TypeError, ValueError):
		payload["topics"] = []
	adapter = get_ai_adapter(settings)
	extracted = adapter.extract_knowledge_concepts(payload)
	from trivia_sync.integrations.knowledge import link_knowledge_concepts

	summary = link_knowledge_concepts(doc, extracted["concepts"], ai_model=extracted["model"])
	if extracted["concepts"]:
		_refresh_question_html(doc)
		doc.save(ignore_permissions=True)
	return {"name": doc.name, "model": extracted["model"], "evidence_limitations": extracted.get("limitations", ""), **summary}


def enrich_question_full(question_name: str):
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Enable AI enrichment in settings before enriching questions.")
	doc = frappe.get_doc("LMS Question", question_name)
	payload = _question_payload(doc)
	if _requires_question_research(settings, payload):
		return _grounded_question_proposal(doc, settings, get_ai_adapter(settings), payload)
	pending_key = bool(payload.get("answer_key_pending"))
	try:
		from trivia_sync.integrations.reconciliation import candidate_syllabus_topics

		payload["syllabus_candidates"] = [
			{"name": row.get("name"), "titulo": row.get("titulo")}
			for row in candidate_syllabus_topics(concurso_cargo=getattr(doc, "trivia_concurso_cargo", None), limit=60)
		]
	except Exception:
		payload["syllabus_candidates"] = []

	adapter = get_ai_adapter(settings)
	if pending_key:
		# Never generate per-option explanations from the temporary placeholder answer key
		data = adapter.enrich(payload)
		_apply_difficulty_fields(doc, data)
		_apply_presentation_fields(doc, data)
		applied = _safe_apply_ai_topics(doc, topics=data.get("topics") or [])
		explanations_out = {}
	else:
		data = adapter.enrich_full(payload)
		applied = _apply_full_enrichment(doc, data)
		explanations_out = data["option_explanations"]
	knowledge_summary = {"knowledge_pages_linked": [], "knowledge_pages_created": [], "knowledge_pages_reused": []}
	knowledge_limitations = ""
	try:
		from trivia_sync.integrations.knowledge import link_knowledge_concepts

		extracted = adapter.extract_knowledge_concepts(
			{**payload, **{key: data.get(key) for key in ("learning_objective", "topics", "evidence_limitations")}}
		)
		knowledge_summary = link_knowledge_concepts(doc, extracted["concepts"], ai_model=extracted["model"])
		knowledge_limitations = extracted.get("limitations", "")
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Trivia Sync · Athena knowledge extraction")
	_refresh_question_html(doc)
	doc.save(ignore_permissions=True)
	return {
		"name": doc.name,
		"trivia_status": getattr(doc, "trivia_status", None),
		"explanations_skipped_pending_key": pending_key,
		"difficulty_stars": data["difficulty_stars"],
		"difficulty_label": data["difficulty_label"],
		"learning_objective": data["learning_objective"],
		"topics": data["topics"],
		"option_explanations": explanations_out,
		"evidence_limitations": data.get("evidence_limitations") or knowledge_limitations,
		"model": data["model"],
		**applied,
		**knowledge_summary,
	}


def _athena_progress_key(question_name: str) -> str:
	return f"trivia:athena_progress:{question_name}"


def _publish_athena_progress(question_name: str, payload: dict[str, Any]) -> None:
	state = {"question_name": question_name, **payload}
	try:
		frappe.cache().set_value(_athena_progress_key(question_name), state, expires_in_sec=3600)
	except Exception:
		pass
	try:
		frappe.publish_realtime("trivia_athena_progress", state)
	except Exception:
		pass


def get_question_analysis_status(question_name: str, review_request_id: str | None = None) -> dict[str, Any]:
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	if review_request_id:
		if not isinstance(review_request_id, str) or not re.fullmatch(r"[a-f0-9]{32}", review_request_id):
			return {"status": "expired"}
		key = _question_proposal_key(frappe.session.user, question_name, f"debate:{review_request_id}")
		return frappe.cache().get_value(key) or {"status": "expired"}
	try:
		state = frappe.cache().get_value(_athena_progress_key(question_name))
		proposal = frappe.cache().get_value(_question_proposal_key(frappe.session.user, question_name))
		if isinstance(proposal, dict) and (not state or state.get("status") not in ("queued", "running")):
			proposal_id = proposal.get("proposal_id")
			if not proposal_id or frappe.cache().get_value(_question_proposal_key(frappe.session.user, question_name, proposal_id)):
				return {"question_name": question_name, "status": "review", "proposal": proposal}
		if isinstance(state, dict):
			if state.get("status") == "review":
				return {"question_name": question_name, "status": "review_unavailable"}
			return state
	except Exception:
		pass
	return {"question_name": question_name, "status": "idle", "stage": 0, "total_stages": 2}


def enrich_question_core_stage(
	question_name: str, chain_knowledge: bool = False, grounded_required: bool = False,
) -> dict[str, Any]:
	"""Stage 1 of consecutive Athena analysis: difficulty, topics, scope, formatting, explanations."""
	_publish_athena_progress(
		question_name,
		{
			"status": "running",
			"stage": 1,
			"total_stages": 1 if grounded_required else 2,
			"message": (
				"Athena · Pesquisando e verificando fontes oficiais..."
				if grounded_required else "Etapa 1/2 · Analisando enunciado, dificuldade, escopo e explicações..."
			),
		},
	)
	try:
		from trivia_sync.integrations.athena_research import enabled

		settings = frappe.get_single("Trivia Sync Settings")
		if not settings.ai_enabled:
			raise AIEnrichmentError("Enable AI enrichment in settings before enriching questions.")
		if grounded_required and not enabled(settings):
			raise AIEnrichmentError("A pesquisa jurídica da Athena está desativada. Análise interrompida.")
		doc = frappe.get_doc("LMS Question", question_name)
		payload = _question_payload(doc)
		if grounded_required or _requires_question_research(settings, payload):
			proposal = _grounded_question_proposal(doc, settings, get_ai_adapter(settings), payload)
			frappe.db.after_commit.add(lambda: _publish_athena_progress(
				question_name, {"status": "review", "stage": 1, "total_stages": 1},
			))
			return proposal
		pending_key = bool(payload.get("answer_key_pending"))
		try:
			from trivia_sync.integrations.reconciliation import candidate_syllabus_topics

			payload["syllabus_candidates"] = [
				{"name": row.get("name"), "titulo": row.get("titulo")}
				for row in candidate_syllabus_topics(concurso_cargo=getattr(doc, "trivia_concurso_cargo", None), limit=60)
			]
		except Exception:
			payload["syllabus_candidates"] = []

		adapter = get_ai_adapter(settings)
		if pending_key:
			data = adapter.enrich(payload)
			_apply_difficulty_fields(doc, data)
			_apply_presentation_fields(doc, data)
			applied = _safe_apply_ai_topics(doc, topics=data.get("topics") or [])
		else:
			data = adapter.enrich_full(payload)
			applied = _apply_full_enrichment(doc, data)
		_refresh_question_html(doc)
		doc.save(ignore_permissions=True)

		if chain_knowledge:
			_publish_athena_progress(
				question_name,
				{
					"status": "running",
					"stage": 2,
					"total_stages": 2,
					"reload": True,
					"explanations_skipped_pending_key": pending_key,
					"evidence_limitations": data.get("evidence_limitations") or "",
					"message": "Etapa 2/2 · Extraindo e vinculando páginas de conhecimento...",
				},
			)
			frappe.enqueue(
				"trivia_sync.integrations.ai_enricher.enrich_question_knowledge_stage",
				queue="long",
				timeout=600,
				question_name=question_name,
				context={
					"learning_objective": data.get("learning_objective"),
					"topics": data.get("topics"),
					"evidence_limitations": data.get("evidence_limitations"),
					"explanations_skipped_pending_key": pending_key,
				},
			)
		else:
			_publish_athena_progress(
				question_name,
				{
					"status": "done",
					"stage": 1,
					"total_stages": 1,
					"reload": True,
					"message": "Análise da questão concluída pela Athena.",
				},
			)
		return {"name": doc.name, "stage": 1, "chained": chain_knowledge, **applied}
	except Exception as exc:
		frappe.log_error(frappe.get_traceback(), f"Trivia Sync · Athena Stage 1 · {question_name}")
		_publish_athena_progress(
			question_name,
			{
				"status": "error",
				"stage": 1,
				"total_stages": 2,
				"error": str(exc),
				"message": f"Erro na Etapa 1/2 da Athena: {exc}",
			},
		)
		raise


def enrich_question_knowledge_stage(question_name: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
	"""Stage 2 of consecutive Athena analysis: extract and link knowledge pages."""
	_publish_athena_progress(
		question_name,
		{
			"status": "running",
			"stage": 2,
			"total_stages": 2,
			"message": "Etapa 2/2 · Extraindo e vinculando páginas de conhecimento...",
		},
	)
	try:
		settings = frappe.get_single("Trivia Sync Settings")
		if not settings.ai_enabled:
			raise AIEnrichmentError("Enable AI enrichment in settings before enriching questions.")
		doc = frappe.get_doc("LMS Question", question_name)
		payload = _question_payload(doc)
		if _requires_question_research(settings, payload):
			proposal = _grounded_question_proposal(doc, settings, get_ai_adapter(settings), payload)
			frappe.db.after_commit.add(lambda: _publish_athena_progress(
				question_name, {"status": "review", "stage": 2, "total_stages": 2},
			))
			return proposal
		ctx = context or {}
		adapter = get_ai_adapter(settings)
		from trivia_sync.integrations.knowledge import link_knowledge_concepts

		extracted = adapter.extract_knowledge_concepts({**payload, **ctx})
		knowledge_summary = link_knowledge_concepts(doc, extracted["concepts"], ai_model=extracted["model"])
		knowledge_limitations = extracted.get("limitations", "")
		_refresh_question_html(doc)
		doc.save(ignore_permissions=True)
		_publish_athena_progress(
			question_name,
			{
				"status": "done",
				"stage": 2,
				"total_stages": 2,
				"reload": True,
				"explanations_skipped_pending_key": bool(ctx.get("explanations_skipped_pending_key")),
				"evidence_limitations": ctx.get("evidence_limitations") or knowledge_limitations,
				"message": "Análise completa da Athena concluída.",
				**knowledge_summary,
			},
		)
		return {"name": doc.name, "stage": 2, "model": extracted["model"], **knowledge_summary}
	except Exception as exc:
		frappe.log_error(frappe.get_traceback(), f"Trivia Sync · Athena Stage 2 · {question_name}")
		_publish_athena_progress(
			question_name,
			{
				"status": "error",
				"stage": 2,
				"total_stages": 2,
				"error": str(exc),
				"message": f"Erro na Etapa 2/2 (Conhecimento): {exc}",
			},
		)
		raise


def enqueue_question_full_analysis(question_name: str) -> dict[str, Any]:
	"""Default non-blocking consecutive-jobs entrypoint for 'Athena · Analisar tudo'."""
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Enable AI enrichment in settings before enriching questions.")
	doc = frappe.get_doc("LMS Question", question_name)
	grounded_required = _requires_question_research(settings, _question_payload(doc))
	total_stages = 1 if grounded_required else 2
	_publish_athena_progress(
		question_name,
		{
			"status": "queued",
			"stage": 1,
			"total_stages": total_stages,
			"message": "Athena · Pesquisa jurídica enfileirada..." if grounded_required else "Athena · Etapa 1/2 enfileirada...",
		},
	)
	job = frappe.enqueue(
		"trivia_sync.integrations.ai_enricher.enrich_question_core_stage",
		queue="long",
		timeout=600,
		question_name=question_name,
		chain_knowledge=True,
		grounded_required=grounded_required,
	)
	return {
		"status": "queued",
		"mode": "grounded_review" if grounded_required else "consecutive_jobs",
		"stage": 1,
		"total_stages": total_stages,
		"question_name": question_name,
		"job_id": getattr(job, "id", None),
	}


def run_grounded_question_debate(question_name, review_request_id, include_general_comment, **options):
	from trivia_sync.integrations.athena_research import enabled

	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	key = _question_proposal_key(frappe.session.user, question_name, f"debate:{review_request_id}")
	cache = frappe.cache()
	cache.set_value(key, {"status": "running"}, expires_in_sec=900)
	try:
		settings = frappe.get_single("Trivia Sync Settings")
		if not settings.ai_enabled or not enabled(settings):
			cache.set_value(
				key,
				{"status": "error", "message": "A pesquisa jurídica da Athena está desativada. Ative-a antes de reenviar a réplica."},
				expires_in_sec=900,
			)
			return
		doc = frappe.get_doc("LMS Question", question_name)
		payload = _question_payload(doc, include_teacher_comment=include_general_comment)
		proposal = _grounded_question_proposal(doc, settings, get_ai_adapter(settings), payload, **options)
		frappe.db.after_commit.add(lambda: cache.set_value(
			key, {"status": "done", "proposal": proposal}, expires_in_sec=900,
		))
	except Exception:
		cache.set_value(
			key,
			{"status": "error", "message": "A revisão jurídica falhou. Confira os dados e envie a réplica novamente."},
			expires_in_sec=900,
		)
		raise


def review_question_with_feedback(
	question_name: str,
	feedback: str,
	proposed_correct: str | list[str] | None = None,
	history: str | list[dict[str, str]] | None = None,
	include_general_comment: bool = True,
	jurisdiction: str | None = None,
	reference_date: str | None = None,
	comparison_date: str | None = None,
	manual_sources: str | list | None = None,
	run_async: bool = False,
) -> dict[str, Any]:
	"""Run an interactive Réplica/Tréplica review with the AI without mutating the question yet."""
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		frappe.throw("Enable AI enrichment in settings before starting an AI review.")
	cleaned_feedback = str(feedback or "").strip()
	if not cleaned_feedback:
		frappe.throw("Provide your argument / feedback for the AI review.")
	doc = frappe.get_doc("LMS Question", question_name)
	payload = _question_payload(doc, include_teacher_comment=bool(include_general_comment))

	parsed_proposed: list[str] | None = None
	if proposed_correct:
		if isinstance(proposed_correct, str):
			try:
				maybe = json.loads(proposed_correct)
				parsed_proposed = [str(x).strip().upper() for x in maybe] if isinstance(maybe, list) else [proposed_correct.strip().upper()]
			except ValueError:
				parsed_proposed = [p.strip().upper() for p in re.split(r"[,;/\s]+", proposed_correct) if p.strip()]
		elif isinstance(proposed_correct, list):
			parsed_proposed = [str(x).strip().upper() for x in proposed_correct if str(x).strip()]

	parsed_history: list[dict[str, str]] = []
	if history:
		if isinstance(history, str):
			try:
				parsed_history = json.loads(history) or []
			except ValueError:
				parsed_history = []
		elif isinstance(history, list):
			parsed_history = history

	parsed_history = [turn for turn in parsed_history if isinstance(turn, dict)] if isinstance(parsed_history, list) else []
	requested = bool(reference_date or comparison_date or jurisdiction not in (None, "", "auto")
		or (manual_sources and manual_sources != "[]"))
	if _requires_question_research(settings, payload, cleaned_feedback, requested=requested):
		options = {
			"feedback": cleaned_feedback, "proposed_correct": parsed_proposed, "history": parsed_history,
			"jurisdiction": jurisdiction, "reference_date": reference_date, "comparison_date": comparison_date,
			"manual_sources": manual_sources,
		}
		if run_async:
			request_id = uuid.uuid4().hex
			key = _question_proposal_key(frappe.session.user, question_name, f"debate:{request_id}")
			frappe.cache().set_value(key, {"status": "queued"}, expires_in_sec=900)
			frappe.enqueue(
				"trivia_sync.integrations.ai_enricher.run_grounded_question_debate",
				queue="long", timeout=600, question_name=question_name, review_request_id=request_id,
				include_general_comment=include_general_comment, **options,
			)
			return {"status": "queued", "review_request_id": request_id}
		return _grounded_question_proposal(doc, settings, get_ai_adapter(settings), payload, **options)
	review = get_ai_adapter(settings).review_with_feedback(
		payload,
		reviewer_feedback=cleaned_feedback,
		proposed_correct=parsed_proposed,
		history=parsed_history,
	)
	return {
		"name": doc.name,
		"current_correct_options": payload.get("correct_options") or [],
		"answer_key_pending": bool(payload.get("answer_key_pending")),
		**review,
	}


def apply_question_ai_review(
	question_name: str,
	correct_options: str | list[str] | None = None,
	option_explanations: str | dict[str, str] | None = None,
	difficulty_stars: int | None = None,
	difficulty_label: str | None = None,
	reason: str | None = None,
	model: str | None = None,
	proposal_id: str | None = None,
) -> dict[str, Any]:
	"""Apply an approved AI review (answer key, per-option explanations, difficulty) to LMS Question."""
	from trivia_sync.integrations.athena_research import enabled

	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	settings = frappe.get_single("Trivia Sync Settings")
	stored = None
	if proposal_id:
		if not isinstance(proposal_id, str) or not re.fullmatch(r"[a-f0-9]{32}", proposal_id):
			frappe.throw("Proposta jurídica inválida.")
		owner = frappe.session.user
		cache = frappe.cache()
		proposal_key = _question_proposal_key(owner, question_name, proposal_id)
		if not settings.ai_enabled or not enabled(settings):
			cache.delete_value(proposal_key)
			frappe.throw("A pesquisa jurídica está desativada. Ative-a e gere uma nova proposta.")
		stored = cache.get_value(proposal_key)
		if not stored:
			frappe.throw("A proposta jurídica expirou ou pertence a outra revisão. Gere uma nova proposta.")
	doc = frappe.get_doc("LMS Question", question_name, **({"for_update": True} if stored else {}))
	if getattr(doc, "trivia_assessment_quiz", None):
		frappe.throw("Uma questão autoral aprovada é imutável.", frappe.PermissionError)
	payload = _question_payload(doc, lock_supporting_text=bool(stored))
	if stored:
		from trivia_sync.integrations.athena_questions import question_revision
		from trivia_sync.integrations.athena_research import (
			ResearchBlocked,
			load_snapshot,
			record_review_evidence,
		)

		if question_revision(doc, payload) != stored["revision"]:
			frappe.throw("A questão ou o texto de apoio mudou depois da pesquisa. Gere uma nova proposta.")
		try:
			snapshot = load_snapshot(stored["snapshot_id"], owner=owner, kind="question", subject=question_name)
			if not snapshot or snapshot["status"] != "ready" or snapshot["digest"] != stored["snapshot_digest"]:
				raise ResearchBlocked("As fontes da proposta precisam ser verificadas novamente.")
		except ResearchBlocked as exc:
			frappe.throw(str(exc))
		proposal = stored["proposal"]
		correct_options = proposal["recommended_correct_options"]
		option_explanations = proposal["option_explanations"]
		difficulty_stars = proposal["difficulty_stars"]
		difficulty_label = proposal["difficulty_label"]
		reason = proposal["reason"]
		model = proposal["model"]
	elif _requires_question_research(settings, payload):
		frappe.throw("Aplique uma proposta jurídica verificada pela Athena para revisar esta questão.")
	if isinstance(correct_options, str):
		try:
			parsed_corr = json.loads(correct_options)
		except ValueError:
			parsed_corr = [p.strip().upper() for p in re.split(r"[,;/\s]+", correct_options) if p.strip()]
	else:
		parsed_corr = list(correct_options or [])
	chosen = {str(x).strip().upper() for x in parsed_corr if str(x).strip()}
	if not chosen:
		frappe.throw("Provide at least one correct option letter to apply.")

	if isinstance(option_explanations, str):
		explanations = json.loads(option_explanations or "{}")
	else:
		explanations = dict(option_explanations or {})

	options, _, _ = extract_lms_question_options(doc)
	if not chosen.issubset(set(options.keys())):
		frappe.throw("Selected correct options do not match the question's alternatives.")

	from trivia_sync.integrations.lms_questions import OPTION_LETTERS

	for idx, letter in enumerate(OPTION_LETTERS, start=1):
		if letter in options:
			doc.set(f"is_correct_{idx}", int(letter in chosen))
		else:
			doc.set(f"is_correct_{idx}", 0)
	doc.multiple = int(len(chosen) > 1)
	doc.trivia_answer_key_pending = 0

	if difficulty_stars:
		doc.trivia_ai_difficulty_stars = stars_to_rating(int(difficulty_stars))
		doc.trivia_ai_difficulty_label = difficulty_label or DIFFICULTY_LABELS[max(1, min(5, int(difficulty_stars)))]
	if reason:
		doc.trivia_ai_difficulty_reason = reason
	if model:
		doc.trivia_ai_model = model
	doc.trivia_ai_enriched_at = frappe.utils.now_datetime()

	apply_explanations_to_lms_question(doc, explanations)
	if stored and stored["enrichment"]:
		data = stored["enrichment"]
		_apply_difficulty_fields(doc, data)
		_apply_specific_fields(doc, data)
		doc.trivia_ai_comment = data["general_explanation"]
		_safe_apply_ai_topics(
			doc, topics=data["topics"],
			suggested_materia=data.get("suggested_materia"), suggested_assunto=data.get("suggested_assunto"),
			syllabus_topic_names=data.get("syllabus_topic_ids") or [],
		)
	if stored and stored["concepts"]:
		from trivia_sync.integrations.knowledge import link_knowledge_concepts

		link_knowledge_concepts(doc, stored["concepts"], ai_model=model)
		_refresh_question_html(doc)
	if stored:
		record = record_review_evidence(
			snapshot, owner=owner, kind="question", subject=question_name, claims=proposal["legal_claims"],
		)
		doc.trivia_athena_evidence = record["id"]
	doc.save(ignore_permissions=True)
	if stored:
		frappe.db.after_commit.add(lambda: cache.delete_value(proposal_key))
	return {
		"name": doc.name,
		"correct_options": sorted(chosen),
		"trivia_answer_key_pending": 0,
		"trivia_status": getattr(doc, "trivia_status", None),
	}


def _has_all_lms_explanations(doc) -> bool:
	options, _, explanations = extract_lms_question_options(doc)
	if len(options) < 2:
		return False
	return all(bool(explanations.get(letter)) for letter in options)


def enrich_questions_batch(
	question_names: list[str] | None = None,
	mode: str = "full",
	limit: int | None = None,
	include_knowledge: bool = True,
	force: bool = False,
	filters: dict[str, Any] | None = None,
	run_name: str | None = None,
):
	if mode not in ("full", "difficulty", "explanations", "knowledge"):
		raise frappe.ValidationError("Invalid AI batch mode.")
	settings = frappe.get_single("Trivia Sync Settings")
	if not settings.ai_enabled:
		raise frappe.ValidationError("Enable AI enrichment in settings before running it.")
	adapter = get_ai_adapter(settings)
	default_limit = len(question_names) if question_names else int(settings.ai_batch_size or 10)
	batch_limit = max(1, min(int(limit or default_limit), 200))

	if question_names:
		targets = list(dict.fromkeys(str(name) for name in question_names if name))[:batch_limit]
	else:
		query_filters = {"type": "Choices", **(filters or {}), **SHARED_QUESTION_FILTER}
		if mode in ("full", "explanations"):
			query_filters.setdefault("trivia_answer_key_pending", 0)
		if not force and mode == "difficulty":
			query_filters.setdefault("trivia_ai_enriched_at", ["is", "not set"])
		elif not force and mode in ("full", "explanations"):
			query_filters.setdefault("trivia_status", ["!=", "Ready"])
		targets = frappe.get_all(
			"LMS Question",
			filters=query_filters,
			pluck="name",
			order_by="creation asc",
			limit_page_length=batch_limit,
		) or []

	is_existing_run = bool(run_name and hasattr(frappe, "db") and frappe.db.exists("Trivia Sync Run", run_name))
	run = frappe.get_doc("Trivia Sync Run", run_name) if is_existing_run else frappe.new_doc("Trivia Sync Run")
	run_id = getattr(run, "name", None)
	ckpt = load_run_checkpoint(run_id) if is_existing_run and run_id else {}
	completed_names: set[str] = set(ckpt.get("completed_names") or [])

	run.source = "Athena"
	run.operation = f"AI batch ({mode})"
	run.status = "Running"
	run.started_at = frappe.utils.now_datetime()
	run.records_received = len(targets)
	run.current_operation = (
		f"Retomando lote ({len(completed_names)}/{len(targets)} já concluídas)"
		if completed_names
		else (f"Iniciando lote ({len(targets)} questão(ões))" if targets else "Nenhuma questão pendente no filtro")
	)
	run.parameters_json = json.dumps(
		{
			"question_names": targets,
			"mode": mode,
			"limit": batch_limit,
			"include_knowledge": bool(include_knowledge),
			"force": bool(force),
			"filters": filters,
			"count": len(targets),
		},
		ensure_ascii=False,
	)
	if getattr(run, "flags", None) is not None:
		run.flags.ignore_validate = True
	if is_existing_run:
		run.save(ignore_permissions=True)
	else:
		run.insert(ignore_permissions=True)
	run_id = getattr(run, "name", None)
	if run_id and ckpt:
		save_run_checkpoint(run_id, ckpt, summary=run.current_operation)
	frappe.db.commit()

	result = {"processed": 0, "enriched": 0, "skipped": 0, "errors": 0, "run": run_id, "proposed": 0, "needs_evidence": 0}
	provider_rate_limited = False
	try:
		for name in targets:
			if name in completed_names:
				result["processed"] += 1
				result["skipped"] += 1
				continue
			run.current_operation = f"Analisando {result['processed'] + 1}/{len(targets)}: {name}"[:140]
			try:
				doc = frappe.get_doc("LMS Question", name)
				payload = {} if getattr(doc, "trivia_assessment_quiz", None) else _question_payload(doc)
				if not payload.get("options"):
					result["skipped"] += 1
				elif _requires_question_research(settings, payload):
					has_explanations = _has_all_lms_explanations(doc)
					has_difficulty = bool(getattr(doc, "trivia_ai_enriched_at", None))
					has_knowledge = bool(getattr(doc, "trivia_knowledge_pages", None))
					already_complete = {
						"difficulty": has_difficulty,
						"explanations": has_explanations,
						"knowledge": has_knowledge,
						"full": has_difficulty and has_explanations and (not include_knowledge or has_knowledge),
					}[mode]
					if force or not already_complete:
						proposal = _grounded_question_proposal(
							doc, settings, adapter, payload,
							include_knowledge=mode == "knowledge" or (mode == "full" and include_knowledge),
						)
						result["proposed" if proposal.get("proposal_id") else "needs_evidence"] += 1
					result["skipped"] += 1
				elif mode == "difficulty":
					if not force and getattr(doc, "trivia_ai_enriched_at", None):
						result["skipped"] += 1
					else:
						data = adapter.enrich(payload)
						_apply_difficulty_fields(doc, data)
						_apply_presentation_fields(doc, data)
						_safe_apply_ai_topics(doc, topics=data.get("topics") or [])
						doc.save(ignore_permissions=True)
						result["enriched"] += 1
				elif mode == "explanations":
					if payload.get("answer_key_pending") or (not force and _has_all_lms_explanations(doc)):
						result["skipped"] += 1
					else:
						draft = adapter.draft_option_explanations(payload)
						if draft["explanations"]:
							apply_explanations_to_lms_question(doc, draft["explanations"], overwrite=force)
							doc.save(ignore_permissions=True)
							result["enriched"] += 1
						else:
							result["skipped"] += 1
				elif mode == "knowledge":
					if not force and getattr(doc, "trivia_knowledge_pages", None):
						result["skipped"] += 1
					else:
						try:
							payload["topics"] = json.loads(getattr(doc, "trivia_ai_topics", None) or "[]")
						except (TypeError, ValueError):
							payload["topics"] = []
						extracted = adapter.extract_knowledge_concepts(payload)
						if extracted["concepts"]:
							from trivia_sync.integrations.knowledge import link_knowledge_concepts

							link_knowledge_concepts(doc, extracted["concepts"], ai_model=extracted["model"])
							_refresh_question_html(doc)
							doc.save(ignore_permissions=True)
							result["enriched"] += 1
						else:
							result["skipped"] += 1
				else:  # full
					already_complete = (
						bool(getattr(doc, "trivia_ai_enriched_at", None))
						and _has_all_lms_explanations(doc)
						and (not include_knowledge or bool(getattr(doc, "trivia_knowledge_pages", None)))
					)
					if not force and already_complete:
						result["skipped"] += 1
					else:
						if payload.get("answer_key_pending"):
							data = adapter.enrich(payload)
							_apply_difficulty_fields(doc, data)
							_apply_presentation_fields(doc, data)
							_safe_apply_ai_topics(doc, topics=data.get("topics") or [])
						else:
							try:
								from trivia_sync.integrations.reconciliation import candidate_syllabus_topics

								payload["syllabus_candidates"] = [
									{"name": row.get("name"), "titulo": row.get("titulo")}
									for row in candidate_syllabus_topics(concurso_cargo=getattr(doc, "trivia_concurso_cargo", None), limit=60)
								]
							except Exception:
								payload["syllabus_candidates"] = []
							data = adapter.enrich_full(payload)
							_apply_full_enrichment(doc, data, overwrite_explanations=force)
						if include_knowledge:
							try:
								from trivia_sync.integrations.knowledge import link_knowledge_concepts

								extracted = adapter.extract_knowledge_concepts(
									{**payload, **{key: data.get(key) for key in ("learning_objective", "topics", "evidence_limitations")}}
								)
								link_knowledge_concepts(doc, extracted["concepts"], ai_model=extracted["model"])
							except Exception as exc:
								if _is_provider_rate_limit(exc):
									raise
								frappe.log_error(frappe.get_traceback(), "Trivia Sync · Athena knowledge extraction")
						_refresh_question_html(doc)
						doc.save(ignore_permissions=True)
						result["enriched"] += 1
				completed_names.add(name)
			except Exception as exc:
				result["errors"] += 1
				provider_rate_limited = _is_provider_rate_limit(exc)
				frappe.log_error(frappe.get_traceback(), f"Trivia Sync · AI batch ({mode}) · {name}")
			result["processed"] += 1
			run.records_created = result["enriched"]
			run.records_skipped = result["skipped"]
			run.records_errors = result["errors"]
			if getattr(run, "flags", None) is not None:
				run.flags.ignore_validate = True
			run.save(ignore_permissions=True)
			if run_id:
				save_run_checkpoint(
					run_id,
					{"completed_names": sorted(completed_names)},
					summary=f"{len(completed_names)}/{len(targets)} questão(ões) concluída(s)",
				)
			frappe.db.commit()
			if provider_rate_limited:
				break
		if result["errors"]:
			run.status = "Partial"
			if hasattr(run, "resumable"):
				run.resumable = 1
		else:
			run.status = "Completed"
		if provider_rate_limited:
			run.current_operation = f"Lote pausado (HTTP 429 do provedor). {len(completed_names)}/{len(targets)} concluídas. Retome após a liberação da cota."
		else:
			run.current_operation = (
				f"Concluído: {result['enriched']} analisada(s), {result['skipped']} sem alterações, {result['errors']} erro(s)"
				+ (
					f". Jurídicas: {result['proposed']} proposta(s), {result['needs_evidence']} sem fontes suficientes"
					if result["proposed"] or result["needs_evidence"] else ""
				)
			)[:140]
	except Exception as exc:
		tb = frappe.get_traceback()
		frappe.log_error(tb, f"Trivia Sync · AI batch ({mode})")
		if run_id:
			record_run_outcome_on_failure(
				run_id,
				exc,
				tb,
				has_valid_params=bool(targets),
				checkpoint_summary=f"{len(completed_names)}/{len(targets)} questão(ões) preservada(s)",
			)
		else:
			run.status = "Failed"
			run.error_log = tb
			run.finished_at = frappe.utils.now_datetime()
			run.save(ignore_permissions=True)
			frappe.db.commit()
		raise

	run.finished_at = frappe.utils.now_datetime()
	run.save(ignore_permissions=True)
	if run_id and run.status == "Completed":
		clear_run_checkpoint_on_complete(run_id, summary=f"Lote concluído ({result['enriched']} analisadas)")
	elif run_id:
		save_run_checkpoint(
			run_id,
			{"completed_names": sorted(completed_names)},
			summary=f"{len(completed_names)}/{len(targets)} questão(ões) concluída(s)",
		)
	frappe.db.commit()
	return result


def _build_student_reflection_messages(
	question: dict[str, Any],
	teacher_comment: str,
	student_answer: str,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
	schema = {
		"type": "object",
		"additionalProperties": False,
		"required": ["verdict", "feedback", "key_takeaway"],
		"properties": {
			"verdict": {
				"type": "string",
				"enum": ["Correta", "Parcialmente correta", "Incorreta", "Reflexão registrada"],
			},
			"feedback": {"type": "string", "minLength": 20},
			"key_takeaway": {"type": "string", "minLength": 10},
		},
	}
	payload = {
		"questao": {
			"codigo": question.get("qcode"),
			"materia": question.get("materia"),
			"assunto": question.get("assunto"),
			"banca": question.get("banca"),
			"ano": question.get("ano"),
			"enunciado": question.get("enunciado"),
			"objetivo_de_aprendizagem": question.get("learning_objective"),
			"alternativas": question.get("options") or {},
			"gabarito_registrado": question.get("correct_options") or [],
			"gabarito_pendente": bool(question.get("answer_key_pending")),
			"explicacoes_por_alternativa": question.get("current_explanations") or {},
			"texto_apoio": question.get("texto_apoio") or "",
		},
		"comentario_do_professor": teacher_comment,
		"resposta_do_aluno": student_answer,
	}
	messages = [
		{
			"role": "system",
			"content": (
				"Você é Athena, tutora pedagógica especialista em concursos públicos brasileiros. "
				"O professor deixou um Comentário do Professor que pode conter uma pergunta retórica, exercício de cálculo ou desafio de fixação para o aluno. "
				"Um aluno decidiu responder a esse desafio. Avalie a resposta do aluno com clareza, cordialidade e rigor técnico, "
				"tomando o Comentário do Professor e as evidências da questão como referência principal. O gabarito registrado não é fonte infalível; "
				"não o use se estiver pendente, nem force um veredito único em uma reflexão aberta. Não invente critérios ausentes e não presuma que toda resposta errada revela a mesma concepção equivocada. "
				f"{GENERAL_PEDAGOGY} {REASONING_GUIDANCE} "
				"Identifique o critério do desafio e o que a resposta efetivamente demonstra: reconhecimento, recordação, compreensão, aplicação, raciocínio, transferência ou análise crítica. "
				"Quando faltar evidência para avaliar, use 'Reflexão registrada' e indique o que permitiria avançar. "
				"Se o aluno acertou, confirme e reforce o raciocínio; se errou ou acertou parcialmente, identifique o que a resposta demonstra e aponte o ajuste sustentado pelas fontes, sem desanimá-lo. "
				"Se a resposta for uma reflexão aberta sem gabarito único, use o veredito 'Reflexão registrada' e comente construtivamente. "
				"Responda sempre em português brasileiro."
			),
		},
		{"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
	]
	return messages, schema


def get_question_deep_dive(question_name: str) -> dict[str, Any]:
	"""Return teacher commentary, question context, published knowledge links, and the logged-in student's reflection history."""
	user = getattr(getattr(frappe, "session", None), "user", None)
	if not user or user == "Guest":
		frappe.throw("Faça login para acessar o aprofundamento da questão.", frappe.PermissionError)
	if not question_name or not frappe.db.exists("LMS Question", question_name):
		frappe.throw("Questão não encontrada.", frappe.DoesNotExistError)

	doc = frappe.get_doc("LMS Question", question_name)
	if getattr(doc, "trivia_assessment_quiz", None):
		frappe.throw("A questão autoral está disponível no quiz de origem.", frappe.PermissionError)
	teacher_comment = getattr(doc, "trivia_general_explanation", None) or ""
	if hasattr(frappe, "utils") and hasattr(frappe.utils, "sanitize_html"):
		teacher_comment = frappe.utils.sanitize_html(teacher_comment)
		enunciado_html = frappe.utils.sanitize_html(strip_question_embeds(getattr(doc, "question", "") or ""))
	else:
		enunciado_html = strip_question_embeds(getattr(doc, "question", "") or "")

	supporting_html = _supporting_text_content(doc)
	if supporting_html and hasattr(frappe, "utils") and hasattr(frappe.utils, "sanitize_html"):
		supporting_html = frappe.utils.sanitize_html(supporting_html)

	knowledge_pages = []
	try:
		from trivia_sync.integrations.knowledge import get_question_knowledge_pages

		knowledge_pages = [
			p for p in (get_question_knowledge_pages(doc.name) or [])
			if p.get("status") == "Published" and p.get("slug")
		]
	except Exception:
		knowledge_pages = []

	reflections = []
	if frappe.db.exists("DocType", "Trivia Student Reflection"):
		reflections = frappe.get_all(
			"Trivia Student Reflection",
			filters={"question": doc.name, "user": user},
			fields=["name", "student_answer", "verdict", "athena_feedback", "key_takeaway", "athena_model", "submitted_at"],
			order_by="submitted_at desc, creation desc",
			limit=20,
		) or []

	return {
		"question_name": doc.name,
		"qcode": getattr(doc, "trivia_qcode", None) or doc.name,
		"title": getattr(doc, "trivia_title", None) or doc.name,
		"materia": getattr(doc, "trivia_materia", None) or "",
		"assunto": getattr(doc, "trivia_assunto", None) or "",
		"banca": getattr(doc, "trivia_banca", None) or "",
		"ano": getattr(doc, "trivia_ano", None) or "",
		"deprecated": bool(int(getattr(doc, "trivia_deprecated", 0) or 0)),
		"deprecated_law": getattr(doc, "trivia_deprecated_law", None) or "",
		"replacement_law": getattr(doc, "trivia_replacement_law", None) or "",
		"deprecation_note": getattr(doc, "trivia_deprecation_note", None) or "",
		"supporting_html": supporting_html,
		"enunciado_html": enunciado_html,
		"teacher_comment_html": teacher_comment,
		"knowledge_pages": knowledge_pages,
		"reflections": reflections,
	}


def submit_student_reflection(question_name: str, student_answer: str) -> dict[str, Any]:
	"""Grade a logged-in student's answer to the teacher's challenge with Athena and persist the attempt."""
	user = getattr(getattr(frappe, "session", None), "user", None)
	if not user or user == "Guest":
		frappe.throw("Faça login para enviar sua resposta à Athena.", frappe.PermissionError)
	answer = str(student_answer or "").strip()
	if not answer:
		frappe.throw("Escreva sua resposta antes de enviar para a Athena.")
	if len(answer) > 6000:
		frappe.throw("Sua resposta excedeu o limite máximo de 6.000 caracteres.")
	if not question_name or not frappe.db.exists("LMS Question", question_name):
		frappe.throw("Questão não encontrada.", frappe.DoesNotExistError)

	doc = frappe.get_doc("LMS Question", question_name)
	if getattr(doc, "trivia_assessment_quiz", None):
		frappe.throw("A questão autoral está disponível no quiz de origem.", frappe.PermissionError)
	teacher_comment = str(getattr(doc, "trivia_general_explanation", None) or "").strip()
	if not teacher_comment:
		frappe.throw("Esta questão ainda não possui Comentário do Professor para correção.")

	payload = _question_payload(doc, include_teacher_comment=True)
	adapter = get_ai_adapter()
	graded = adapter.grade_student_reflection(
		payload,
		teacher_comment=teacher_comment,
		student_answer=answer,
	)

	feedback_text = graded["feedback"]
	if hasattr(frappe, "utils") and hasattr(frappe.utils, "sanitize_html"):
		feedback_text = frappe.utils.sanitize_html(feedback_text)

	submitted_at = frappe.utils.now_datetime()
	saved_name = None
	if frappe.db.exists("DocType", "Trivia Student Reflection"):
		reflection = frappe.new_doc("Trivia Student Reflection")
		reflection.question = doc.name
		reflection.user = user
		reflection.student_answer = answer
		reflection.verdict = graded["verdict"]
		reflection.athena_feedback = feedback_text
		reflection.key_takeaway = graded.get("key_takeaway") or ""
		reflection.athena_model = graded.get("model") or ""
		reflection.submitted_at = submitted_at
		reflection.insert(ignore_permissions=True)
		saved_name = reflection.name

	return {
		"name": saved_name,
		"question": doc.name,
		"student_answer": answer,
		"verdict": graded["verdict"],
		"athena_feedback": feedback_text,
		"key_takeaway": graded.get("key_takeaway") or "",
		"athena_model": graded.get("model") or "",
		"submitted_at": str(submitted_at),
	}


def enrich_pending_questions():
	return enrich_questions_batch(mode="full")
