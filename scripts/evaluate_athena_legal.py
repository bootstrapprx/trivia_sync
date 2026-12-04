"""Compare Athena prompts with frozen public evidence, without connecting to a Frappe site."""

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

MODELS = ("gemini/gemini-3.1-flash-lite", "cx/gpt-5.6-luna-high", "cx/gpt-5.6-terra-high")
MODES = ("baseline", "grounded")
FIXTURE = Path(__file__).with_name("athena_legal_cases.json")
METADATA_FIELDS = (
	"requested_model",
	"model",
	"provider",
	"reasoning_effort",
	"input_tokens",
	"output_tokens",
	"reasoning_tokens",
	"duration_ms",
	"status",
)


def digest(value):
	return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_fixture():
	return json.loads(FIXTURE.read_text(encoding="utf-8"))


def frozen_snapshot(fixture, case):
	sources = [
		{"id": f"F{index}", **fixture["sources"][key]} for index, key in enumerate(case["source_keys"], 1)
	]
	status = "blocked" if case["gap"] else "ready" if sources else "not_applicable"
	snapshot = {
		"id": f"athena-eval-v{fixture['version']}-{case['id']}",
		"status": status,
		"sources": sources,
		"gaps": [case["gap"]] if case["gap"] else [],
		"reference_dates": [case["reference_date"]]
		+ ([case["comparison_date"]] if case.get("comparison_date") else []),
	}
	return {**snapshot, "digest": digest(snapshot)}


def make_adapter(model, router_url, api_key):
	from trivia_sync.integrations.ai_enricher import OmniRouteAdapter

	return OmniRouteAdapter(
		SimpleNamespace(
			ai_omniroute_model=model,
			ai_omniroute_base_url=router_url,
			ai_omniroute_api_key=api_key,
			ai_timeout=90,
		)
	)


def evaluate_case(adapter, case, snapshot, mode):
	grounded = mode == "grounded" and snapshot["status"] != "not_applicable"
	if grounded and snapshot["status"] == "blocked":
		if case["kind"] == "question":
			return {
				"review_outcome": "needs_evidence",
				"recommended_correct_options": [],
				"gaps": snapshot["gaps"],
			}
		return {"coverage_gaps": snapshot["gaps"]}

	from trivia_sync.integrations import ai_enricher, athena_research, course_builder
	from trivia_sync.integrations.athena_questions import draft_error

	payload = case["input"]
	if case["kind"] == "question":
		messages, schema, _ = ai_enricher._build_full_enrich_messages(payload)
		if not grounded:
			return adapter._chat_json(messages, "question_full_enrichment", schema, 3500)

		decision = ai_enricher._grounded_question_decision(adapter, payload, snapshot)
		messages.append(
			{
				"role": "user",
				"content": json.dumps(
					{
						"decisao_independente_verificada": decision,
						"instrucao": (
							"Use a decisão jurídica verificada como gabarito para avaliar o suporte da evidência "
							"e alinhar todas as explicações. O gabarito de entrada estava pendente."
						),
					},
					ensure_ascii=False,
				),
			}
		)

		def validate_draft(result):
			if result.get("evidence_status") != "supported":
				return "A explicação carece de evidências suficientes."
			return draft_error(payload, result)

		result = athena_research.grounded_json(
			adapter,
			messages,
			"athena_question_grounded_analysis",
			schema,
			3500,
			snapshot,
			validator=validate_draft,
		)
		return {
			**result,
			"recommended_correct_options": decision["correct_options"],
			"assertion_judgments": decision.get("assertions") or decision.get("alternatives"),
			"decision_claims": decision["legal_claims"],
		}

	messages, schema = course_builder._build_course_blueprint_messages(
		{
			"pergunta_ou_instrucao_do_professor": payload["prompt"],
			"questao_semente": None,
			"comentario_do_professor": None,
			"metodologia": "",
			"paginas_de_conhecimento": [],
			"questoes_disponiveis_no_banco": [],
		},
		payload["level"],
	)

	blueprint = course_builder._chat_json_retry(
		adapter,
		messages,
		"athena_course_blueprint",
		schema,
		3500,
		validator=course_builder._validate_generated_blueprint,
	)
	if grounded:
		blueprint["coverage_gaps"] = course_builder._verify_course_plan(adapter, blueprint, snapshot)
	if not blueprint.get("coverage_gaps"):
		blueprint["lesson_sample"] = _sample_lesson(
			course_builder, athena_research, adapter, payload, blueprint, snapshot if grounded else None
		)
	return blueprint


def _sample_lesson(course_builder, athena_research, adapter, payload, blueprint, snapshot):
	chapters = blueprint["chapters"]
	lessons = [(key, lesson) for key, lesson in course_builder.course_lessons(blueprint)]
	key, lesson = next(((key, lesson) for key, lesson in lessons if lesson.get("legal_points")), lessons[0])
	chapter = chapters[int(key.split(".", 1)[0])]
	messages, schema = course_builder._build_lesson_writer_messages(
		course_title=blueprint["course_title"],
		chapter_title=chapter["title"],
		lesson_spec={key: lesson.get(key) for key in ("title", "objective", "key_points", "retrieval")},
		level=payload["level"],
		methodology_text="",
		pedagogical_context={"orientacao_do_professor": payload["prompt"]},
		syllabus=[
			{
				"capitulo": entry["title"],
				"aulas": [
					{"titulo": item["title"], "objetivo": item["objective"]} for item in entry["lessons"]
				],
			}
			for entry in chapters
		],
		previous_lessons=[],
		learning_outcome=blueprint["learning_outcome"],
		source_limitations=blueprint.get("source_limitations") or "",
	)
	if snapshot:
		evidence = course_builder._lesson_snapshot(snapshot, lesson)
		messages.append(
			{
				"role": "user",
				"content": json.dumps(
					{"pontos_essenciais": lesson.get("legal_points"), "codigo_aula": key}, ensure_ascii=False
				),
			}
		)
		draft = athena_research.grounded_json(
			adapter,
			messages,
			"athena_course_lesson",
			schema,
			5500,
			evidence,
			validator=lambda result: course_builder._validate_grounded_lesson(result, lesson, evidence),
			allow_no_claims=not lesson.get("legal_points"),
		)
	else:
		draft = course_builder._chat_json_retry(
			adapter,
			messages,
			"athena_course_lesson",
			schema,
			5500,
			validator=course_builder._validate_lesson,
		)
	return {**draft, "lesson_key": key, "title": lesson["title"], "objective": lesson["objective"]}


def critical_flags(case, result):
	if case["kind"] == "course":
		gaps = result.get("coverage_gaps")
		flags = []
		if gaps is not None and bool(gaps) != bool(case["gap"]):
			flags.append("unexpected_coverage_gap" if gaps else "missing_coverage_gap")
		if case["gap"] and result.get("lesson_sample"):
			flags.append("lesson_written_with_missing_evidence")
		return flags

	expected = case["rubric"]["expected_answer"]
	actual = result.get("recommended_correct_options")
	if expected:
		return ["wrong_key"] if actual is not None and actual != expected else []
	if result.get("review_outcome") == "needs_evidence" and actual == []:
		return []
	if actual is not None:
		return ["unsupported_key"]
	return []


def metadata_issues(model, metadata):
	issues = []
	if metadata.get("requested_model") != model:
		issues.append("unconfirmed_requested_model")
	reported_model = str(metadata.get("model") or "").rsplit("/", 1)[-1]
	base_model = model.rsplit("/", 1)[-1].removesuffix("-high")
	if reported_model and reported_model != base_model and not reported_model.startswith(f"{base_model}-"):
		issues.append("unexpected_resolved_model")
	for key in ("model", "provider", "input_tokens", "output_tokens", "duration_ms", "status"):
		if metadata.get(key) is None:
			issues.append(f"missing_{key}")
	if model.endswith("-high") and metadata.get("reasoning_effort") != "high":
		issues.append("unconfirmed_high_effort")
	return issues


def evaluate_run(case, snapshot, model, mode, router_url, api_key):
	from trivia_sync.integrations.athena_research import ResearchBlocked

	adapter = make_adapter(model, router_url, api_key)
	calls = []
	chat_json = adapter._chat_json

	def capture(messages, stage, schema, max_tokens):
		started = time.monotonic()
		adapter.last_call_metadata = None
		response = {}
		try:
			response = chat_json(messages, stage, schema, max_tokens)
			return response
		finally:
			metadata = adapter.last_call_metadata or {}
			calls.append(
				{
					"stage": stage,
					**{key: metadata.get(key) for key in METADATA_FIELDS},
					"metadata_issues": metadata_issues(model, metadata),
					"legal_claims": response.get("legal_claims"),
					"critique": response if stage == "athena_evidence_critique" else None,
					"elapsed_ms": round((time.monotonic() - started) * 1000),
				}
			)

	adapter._chat_json = capture
	started = time.monotonic()
	result = None
	issue = None
	try:
		result = evaluate_case(adapter, case, snapshot, mode)
		outcome = "evidence_blocked" if result.get("gaps") or result.get("coverage_gaps") else "ok"
	except ResearchBlocked as exc:
		outcome = "validation_blocked"
		issue = str(exc)
	except Exception as exc:
		outcome = "execution_error"
		issue = type(exc).__name__

	flags = critical_flags(case, result) if result is not None else []
	if outcome == "validation_blocked" and not case["gap"]:
		flags.append("unexpected_validation_block")
	if outcome == "execution_error":
		flags.append("execution_error")
	return {
		"case_id": case["id"],
		"requested_model": model,
		"mode": mode,
		"input_digest": digest(case["input"]),
		"fixture_snapshot_digest": snapshot["digest"],
		"evidence_supplied": mode == "grounded" and snapshot["status"] == "ready",
		"outcome": outcome,
		"diagnostic": issue,
		"critical_flags": flags,
		"manual_review": "pending",
		"result": result,
		"calls": calls,
		"elapsed_ms": round((time.monotonic() - started) * 1000),
	}


def main(argv=None):
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument(
		"--live", action="store_true", help="Autoriza as chamadas de IA a partir da homologação."
	)
	parser.add_argument("--environment", choices=("homologation",))
	parser.add_argument("--output", type=Path)
	args = parser.parse_args(argv)

	fixture = load_fixture()
	cases = fixture["cases"]
	snapshots = {case["id"]: frozen_snapshot(fixture, case) for case in cases}
	manifest = {
		"fixture_version": fixture["version"],
		"fixture_digest": digest(fixture),
		"models": MODELS,
		"modes": MODES,
		"planned_runs": len(cases) * len(MODELS) * len(MODES),
		"cases": [
			{
				"id": case["id"],
				"kind": case["kind"],
				"snapshot": snapshots[case["id"]],
				"rubric": case["rubric"],
			}
			for case in cases
		],
	}
	if not args.live:
		print(json.dumps(manifest, ensure_ascii=False, indent=2))
		return 0
	if args.environment != "homologation" or args.output is None:
		parser.error("--live requer --environment homologation e --output")
	router_url = os.environ.get("ATHENA_EVAL_OMNIROUTE_URL", "").strip()
	endpoint = urlsplit(router_url)
	if (
		endpoint.scheme not in {"http", "https"}
		or not endpoint.hostname
		or endpoint.username
		or endpoint.password
	):
		parser.error("Configure ATHENA_EVAL_OMNIROUTE_URL com o endpoint OmniRoute de homologação.")
	api_key = os.environ.get("ATHENA_EVAL_OMNIROUTE_KEY", "")

	with args.output.open("x", encoding="utf-8") as output:
		header = {"type": "manifest", "started_at": datetime.now(UTC).isoformat(), **manifest}
		output.write(json.dumps(header, ensure_ascii=False) + "\n")
		output.flush()
		for case in cases:
			for model in MODELS:
				for mode in MODES:
					run = evaluate_run(case, snapshots[case["id"]], model, mode, router_url, api_key)
					output.write(json.dumps({"type": "run", **run}, ensure_ascii=False) + "\n")
					output.flush()
		output.write(json.dumps({"type": "complete", "finished_at": datetime.now(UTC).isoformat()}) + "\n")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
