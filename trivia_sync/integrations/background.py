import importlib
import json
import os
import socket
import threading
import traceback
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import frappe

_ACTIVE_LOCAL_RUNS: set[str] = set()
_ACTIVE_LOCK = threading.Lock()


class UnrecoverableJobError(RuntimeError):
	"""Raised when job inputs, target resources, or schema premises are invalid and cannot be resumed as-is."""


def set_ignore_validate(doc) -> None:
	flags = getattr(doc, "flags", None)
	if flags is not None:
		flags.ignore_validate = True


def _now():
	if hasattr(frappe, "utils") and hasattr(frappe.utils, "now_datetime"):
		return frappe.utils.now_datetime()
	return None


def _has_db_column(doctype: str, column: str) -> bool:
	if not hasattr(frappe, "db") or not hasattr(frappe.db, "has_column"):
		return True
	try:
		return bool(frappe.db.has_column(doctype, column))
	except Exception:
		return False


def _filter_supported_updates(values: dict[str, Any]) -> dict[str, Any]:
	optional_cols = {"resumable", "checkpoint_summary", "checkpoint_json", "heartbeat_at"}
	out: dict[str, Any] = {}
	for k, v in values.items():
		if k in optional_cols and not _has_db_column("Trivia Sync Run", k):
			continue
		out[k] = v
	return out


def classify_job_exception(exc: BaseException, has_valid_params: bool = True) -> tuple[str, bool]:
	"""Distinguish recoverable Falha ('Failed', resumable=True) from unrecoverable Erro ('Error', resumable=False)."""
	if not has_valid_params or isinstance(exc, UnrecoverableJobError):
		return ("Error", False)
	unrecoverable_types = tuple(
		t
		for t in (
			getattr(frappe, "DoesNotExistError", None),
			getattr(frappe, "PermissionError", None),
			getattr(frappe, "MandatoryError", None),
		)
		if isinstance(t, type)
	)
	if unrecoverable_types and isinstance(exc, unrecoverable_types):
		return ("Error", False)
	return ("Failed", True)


def create_sync_run(
	source: str,
	operation: str,
	status: str = "Queued",
	current_operation: str = "",
	parameters: dict[str, Any] | None = None,
	records_received: int = 0,
	checkpoint: dict[str, Any] | None = None,
	checkpoint_summary: str = "",
) -> str:
	"""Create and immediately commit a Trivia Sync Run with durable parameters in MariaDB."""
	run = frappe.new_doc("Trivia Sync Run")
	run.source = source
	run.operation = str(operation or "")[:140]
	run.status = status
	user = getattr(getattr(frappe, "session", None), "user", None)
	if user:
		run.operator = user
	now = _now()
	if status == "Running" and now is not None:
		run.started_at = now
	if now is not None and _has_db_column("Trivia Sync Run", "heartbeat_at"):
		run.heartbeat_at = now
	if current_operation:
		run.current_operation = str(current_operation)[:140]
	if records_received:
		run.records_received = int(records_received)
	if parameters is not None:
		run.parameters_json = json.dumps(parameters, ensure_ascii=False, default=str)
	if checkpoint is not None and _has_db_column("Trivia Sync Run", "checkpoint_json"):
		run.checkpoint_json = json.dumps(checkpoint, ensure_ascii=False, default=str)
	if checkpoint_summary and _has_db_column("Trivia Sync Run", "checkpoint_summary"):
		run.checkpoint_summary = str(checkpoint_summary)[:140]
	if _has_db_column("Trivia Sync Run", "resumable"):
		run.resumable = 0
	set_ignore_validate(run)
	run.insert(ignore_permissions=True)
	if hasattr(frappe, "db") and hasattr(frappe.db, "commit"):
		frappe.db.commit()
	return run.name


def save_run_checkpoint(run_name: str, checkpoint: dict[str, Any], summary: str = "") -> None:
	"""Persist intermediate progress durably in MariaDB so `bench clear-cache` or restarts never lose work."""
	if not run_name or not hasattr(frappe, "db") or not hasattr(frappe.db, "set_value"):
		return
	serialized = json.dumps(checkpoint or {}, ensure_ascii=False, default=str)
	now = _now()
	if _has_db_column("Trivia Sync Run", "checkpoint_json"):
		updates = _filter_supported_updates(
			{
				"checkpoint_json": serialized,
				"checkpoint_summary": str(summary or "")[:140],
				"resumable": 1,
				"heartbeat_at": now,
			}
		)
		frappe.db.set_value("Trivia Sync Run", run_name, updates, update_modified=False)
	else:
		# Pre-migrate fallback: embed checkpoint inside parameters_json so nothing is lost even before `bench migrate`
		raw_params = frappe.db.get_value("Trivia Sync Run", run_name, "parameters_json") or "{}"
		try:
			parsed = json.loads(raw_params) if isinstance(raw_params, str) else dict(raw_params)
		except Exception:
			parsed = {}
		parsed["__checkpoint__"] = checkpoint
		parsed["__checkpoint_summary__"] = str(summary or "")[:140]
		frappe.db.set_value(
			"Trivia Sync Run",
			run_name,
			"parameters_json",
			json.dumps(parsed, ensure_ascii=False, default=str),
			update_modified=False,
		)
	if hasattr(frappe.db, "commit"):
		frappe.db.commit()


def load_run_checkpoint(run_name: str) -> dict[str, Any]:
	"""Load durable checkpoint from MariaDB (with transparent fallback to parameters_json)."""
	if not run_name or not hasattr(frappe, "db") or not hasattr(frappe.db, "get_value"):
		return {}
	if _has_db_column("Trivia Sync Run", "checkpoint_json"):
		raw = frappe.db.get_value("Trivia Sync Run", run_name, "checkpoint_json")
		if raw:
			try:
				data = json.loads(raw) if isinstance(raw, str) else raw
				if isinstance(data, dict):
					return data
			except Exception:
				pass
	raw_params = frappe.db.get_value("Trivia Sync Run", run_name, "parameters_json")
	if raw_params:
		try:
			parsed = json.loads(raw_params) if isinstance(raw_params, str) else raw_params
			if isinstance(parsed, dict) and isinstance(parsed.get("__checkpoint__"), dict):
				return parsed["__checkpoint__"]
		except Exception:
			pass
	return {}


def load_run_parameters(run_name: str) -> dict[str, Any]:
	if not run_name or not hasattr(frappe, "db") or not hasattr(frappe.db, "get_value"):
		return {}
	raw = frappe.db.get_value("Trivia Sync Run", run_name, "parameters_json")
	if not raw:
		return {}
	try:
		parsed = json.loads(raw) if isinstance(raw, str) else raw
		if isinstance(parsed, dict):
			return {k: v for k, v in parsed.items() if k not in ("__checkpoint__", "__checkpoint_summary__")}
	except Exception:
		pass
	return {}


def clear_run_checkpoint_on_complete(run_name: str, summary: str = "") -> None:
	"""Clear heavy intermediate checkpoint payload once Completed while keeping audit parameters."""
	if not run_name or not hasattr(frappe, "db") or not hasattr(frappe.db, "set_value"):
		return
	updates = _filter_supported_updates(
		{
			"checkpoint_json": None,
			"resumable": 0,
			"checkpoint_summary": str(summary or "")[:140],
			"heartbeat_at": _now(),
		}
	)
	if updates:
		frappe.db.set_value("Trivia Sync Run", run_name, updates, update_modified=False)


def record_run_outcome_on_failure(
	run_name: str | None,
	exc: BaseException,
	tb: str,
	has_valid_params: bool = True,
	checkpoint_summary: str | None = None,
) -> tuple[str, bool]:
	"""Mark a Trivia Sync Run as either 'Failed' (Retomável) or 'Error' (Irrecuperável)."""
	status, resumable = classify_job_exception(exc, has_valid_params=has_valid_params)
	if not run_name or not hasattr(frappe, "db") or not hasattr(frappe.db, "set_value"):
		return status, resumable
	label_msg = (
		"Falha operacional (progresso preservado · pronto para retomar)"
		if resumable
		else "Erro irrecuperável (verifique parâmetros/causa no log)"
	)
	updates: dict[str, Any] = {
		"status": status,
		"error_log": tb,
		"current_operation": label_msg,
		"finished_at": _now(),
		"resumable": 1 if resumable else 0,
	}
	if checkpoint_summary is not None:
		updates["checkpoint_summary"] = str(checkpoint_summary)[:140]
	frappe.db.set_value("Trivia Sync Run", run_name, _filter_supported_updates(updates), update_modified=False)
	if hasattr(frappe.db, "commit"):
		frappe.db.commit()
	return status, resumable


def has_active_rq_worker(queue: str = "long") -> bool:
	"""Return True iff at least one live RQ worker process is actively listening on `queue`."""
	try:
		from frappe.utils.background_jobs import generate_qname, get_redis_conn
		from rq import Worker
	except Exception:
		return False

	try:
		conn = get_redis_conn()
		target_qnames = {queue, generate_qname(queue)}
		local_host = socket.gethostname()
		for worker in Worker.all(connection=conn):
			state = getattr(worker, "get_state", lambda: getattr(worker, "state", ""))()
			if state == "suspended":
				continue
			worker_queues = set(worker.queue_names() or [])
			if not (worker_queues & target_qnames):
				continue
			w_host = getattr(worker, "hostname", None)
			w_pid = getattr(worker, "pid", None)
			if w_host and w_pid and w_host == local_host:
				try:
					os.kill(int(w_pid), 0)
				except OSError:
					continue
			return True
	except Exception:
		return False
	return False


def is_run_recoverable(run_row: Any) -> bool:
	"""Determine whether a Trivia Sync Run row carries salvageable/resumable state."""
	get = (lambda k: run_row.get(k)) if isinstance(run_row, dict) else (lambda k: getattr(run_row, k, None))
	status = get("status")
	if status not in ("Failed", "Partial", "Blocked"):
		return False
	explicit = get("resumable")
	operation = str(get("operation") or "")
	if operation == "Create LMS Course" and status == "Blocked":
		return False
	source = str(get("source") or "")
	if source == "QAPI" and operation in ("QAPI ingestion", "Full QAPI sync", "Pull questions"):
		return bool(get("resume_operation") or get("parameters_json"))
	if explicit is not None and int(explicit or 0) == 1:
		return True
	params_raw = get("parameters_json")
	if params_raw and str(params_raw).strip() not in ("", "{}", "null"):
		return True
	if get("checkpoint_json"):
		return True
	return False


def _course_job_active(run_name: str) -> bool:
	try:
		from frappe.utils.background_jobs import get_job_status
	except ImportError:
		return False
	try:
		return any(
			get_job_status(f"{prefix}{run_name}") in {"queued", "started", "deferred", "scheduled"}
			for prefix in ("athena_course_", "athena_course_plan_", "athena_course_resume_")
		)
	except Exception:
		# Redis failure alone is insufficient evidence to mark a live run orphaned.
		return True


def reconcile_orphaned_runs(stale_minutes: int = 12) -> int:
	"""Convert orphaned Queued/Running jobs (e.g. interrupted by server restart) into Failed (recoverable) or Error."""
	if not hasattr(frappe, "get_all") or not hasattr(frappe, "db") or not callable(getattr(frappe, "get_all", None)):
		return 0
	now = _now()
	if not isinstance(now, datetime):
		return 0
	rq_online = has_active_rq_worker("long")
	fields = ["name", "source", "operation", "status", "started_at", "creation", "modified", "parameters_json", "resume_operation"]
	if _has_db_column("Trivia Sync Run", "heartbeat_at"):
		fields.append("heartbeat_at")
	if _has_db_column("Trivia Sync Run", "checkpoint_json"):
		fields.append("checkpoint_json")

	try:
		candidates = frappe.get_all(
			"Trivia Sync Run",
			filters={"status": ["in", ["Running", "Queued"]]},
			fields=fields,
			limit_page_length=30,
		) or []
	except Exception:
		return 0

	reconciled = 0
	with _ACTIVE_LOCK:
		active_local = set(_ACTIVE_LOCAL_RUNS)

	for row in candidates:
		r_name = row.get("name") if isinstance(row, dict) else getattr(row, "name", None)
		if not r_name or r_name in active_local:
			continue
		ref_time = (
			(row.get("heartbeat_at") if isinstance(row, dict) else getattr(row, "heartbeat_at", None))
			or (row.get("modified") if isinstance(row, dict) else getattr(row, "modified", None))
			or (row.get("started_at") if isinstance(row, dict) else getattr(row, "started_at", None))
			or (row.get("creation") if isinstance(row, dict) else getattr(row, "creation", None))
		)
		if not isinstance(ref_time, datetime):
			continue
		age_seconds = (now - ref_time).total_seconds()
		threshold = stale_minutes * 60 if rq_online else 90
		if age_seconds < threshold:
			continue
		operation = row.get("operation") if isinstance(row, dict) else getattr(row, "operation", None)
		if operation == "Create LMS Course" and _course_job_active(r_name):
			continue

		params_raw = row.get("parameters_json") if isinstance(row, dict) else getattr(row, "parameters_json", None)
		ckpt_raw = row.get("checkpoint_json") if isinstance(row, dict) else getattr(row, "checkpoint_json", None)
		resume_op = row.get("resume_operation") if isinstance(row, dict) else getattr(row, "resume_operation", None)
		can_recover = bool(
			(params_raw and str(params_raw).strip() not in ("", "{}", "null"))
			or ckpt_raw
			or resume_op
		)
		new_status = "Failed" if can_recover else "Error"
		msg = (
			"Execução interrompida (ex.: reinício do servidor) · pronta para retomar"
			if can_recover
			else "Execução órfã sem parâmetros salvos · inicie uma nova execução"
		)
		frappe.db.set_value(
			"Trivia Sync Run",
			r_name,
			_filter_supported_updates(
				{
					"status": new_status,
					"resumable": 1 if can_recover else 0,
					"current_operation": msg,
					"finished_at": now,
				}
			),
			update_modified=False,
		)
		reconciled += 1

	if reconciled and hasattr(frappe.db, "commit"):
		frappe.db.commit()
	return reconciled


def _resolve_callable(target: str | Callable) -> Callable:
	if callable(target):
		return target
	if hasattr(frappe, "get_attr"):
		try:
			return frappe.get_attr(target)
		except Exception:
			pass
	mod_name, _, attr_name = str(target).rpartition(".")
	mod = importlib.import_module(mod_name)
	return getattr(mod, attr_name)


def _mark_run_failed_safely(run_name: str | None, exc: BaseException, tb: str) -> None:
	if not run_name or not hasattr(frappe, "db"):
		return
	try:
		current_status = frappe.db.get_value("Trivia Sync Run", run_name, "status")
		if current_status in ("Queued", "Running", None):
			has_params = bool(load_run_parameters(run_name) or load_run_checkpoint(run_name))
			record_run_outcome_on_failure(run_name, exc, tb, has_valid_params=has_params)
	except Exception:
		pass


def dispatch_background_job(
	target: str | Callable,
	*,
	kwargs: dict[str, Any] | None = None,
	queue: str = "long",
	timeout: int = 3600,
	job_name: str | None = None,
	run_name: str | None = None,
) -> dict[str, Any]:
	"""Dispatch via Frappe RQ if a worker is online on `queue`; otherwise execute in an isolated daemon thread."""
	call_kwargs = dict(kwargs or {})
	final_job_name = job_name or f"trivia_sync_{uuid.uuid4().hex[:10]}"

	if has_active_rq_worker(queue):
		identity = (
			{"job_id": final_job_name, "deduplicate": True}
			if run_name and final_job_name.startswith("athena_course_")
			else {"job_name": final_job_name}
		)
		job = frappe.enqueue(
			target,
			queue=queue,
			timeout=timeout,
			enqueue_after_commit=False,
			**identity,
			**call_kwargs,
		)
		return {
			"queued": True,
			"executor": "rq",
			"queue": queue,
			"job": final_job_name,
			"job_id": getattr(job, "id", None),
			"run": run_name,
		}

	site = getattr(getattr(frappe, "local", None), "site", None)
	user = getattr(getattr(frappe, "session", None), "user", None) or "Administrator"

	def _thread_entry() -> None:
		initialized_site = False
		if run_name:
			with _ACTIVE_LOCK:
				_ACTIVE_LOCAL_RUNS.add(run_name)
		try:
			if site and hasattr(frappe, "init") and hasattr(frappe, "connect"):
				frappe.init(site=site)
				frappe.connect()
				initialized_site = True
				if hasattr(frappe, "set_user"):
					frappe.set_user(user)
			fn = _resolve_callable(target)
			fn(**call_kwargs)
			if hasattr(frappe, "db") and hasattr(frappe.db, "commit"):
				frappe.db.commit()
		except Exception as exc:
			tb = traceback.format_exc()
			try:
				if hasattr(frappe, "db") and hasattr(frappe.db, "rollback"):
					frappe.db.rollback()
				if hasattr(frappe, "log_error"):
					frappe.log_error(tb, f"Trivia Sync · background thread · {final_job_name}")
				_mark_run_failed_safely(run_name, exc, tb)
			except Exception:
				pass
		finally:
			if run_name:
				with _ACTIVE_LOCK:
					_ACTIVE_LOCAL_RUNS.discard(run_name)
			if initialized_site and hasattr(frappe, "destroy"):
				try:
					frappe.destroy()
				except Exception:
					pass

	worker_thread = threading.Thread(target=_thread_entry, name=final_job_name[:60], daemon=True)
	worker_thread.start()
	return {
		"queued": True,
		"executor": "local_thread",
		"queue": queue,
		"job": final_job_name,
		"job_id": final_job_name,
		"run": run_name,
	}


def resume_sync_run(run_name: str, budget: int | None = None) -> dict[str, Any]:
	"""Unified resumption entrypoint across all recoverable ('Failed' / 'Partial' / 'Blocked') Trivia Sync Runs."""
	frappe.only_for(("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator"))
	if not run_name or not frappe.db.exists("Trivia Sync Run", run_name):
		frappe.throw(f"Execução {run_name} não encontrada.")

	run = frappe.get_doc("Trivia Sync Run", run_name)
	if run.status == "Error":
		frappe.throw(
			"Esta execução terminou com Erro irrecuperável (os dados/premissas impedem o reaproveitamento direto). "
			"Corrija a causa apontada no log ou inicie uma nova execução."
		)
	if run.status not in ("Failed", "Partial", "Blocked"):
		frappe.throw(f"Apenas execuções em Falha, Parcial ou Bloqueada podem ser retomadas (status atual: {run.status}).")

	op = str(run.operation or "")
	src = str(run.source or "")

	# 1. Athena Course Builder
	if op == "Create LMS Course":
		from trivia_sync.integrations.course_builder import resume_course_generation

		return resume_course_generation(run_name)

	# 2. Athena / AI Question Batch
	if op.startswith("AI batch") or op == "AI enrichment":
		params = load_run_parameters(run_name)
		ckpt = load_run_checkpoint(run_name)
		if not params and not ckpt:
			frappe.db.set_value(
				"Trivia Sync Run",
				run_name,
				_filter_supported_updates(
					{
						"status": "Error",
						"resumable": 0,
						"current_operation": "Execução antiga sem parâmetros salvos · inicie um novo lote",
					}
				),
				update_modified=False,
			)
			frappe.db.commit()
			frappe.throw("Esta execução é anterior ao salvamento durável de parâmetros no banco. Inicie um novo lote.")

		frappe.db.set_value(
			"Trivia Sync Run",
			run_name,
			_filter_supported_updates({"status": "Queued", "current_operation": "Retomando lote da Athena..."}),
			update_modified=False,
		)
		frappe.db.commit()
		dispatched = dispatch_background_job(
			"trivia_sync.integrations.ai_enricher.enrich_questions_batch",
			kwargs={
				"question_names": params.get("question_names") or None,
				"mode": params.get("mode") or "full",
				"limit": params.get("limit"),
				"include_knowledge": bool(params.get("include_knowledge", True)),
				"force": bool(params.get("force", False)),
				"filters": params.get("filters") or None,
				"run_name": run_name,
			},
			queue="long",
			job_name=f"trivia_sync_ai_resume_{run_name}",
			run_name=run_name,
		)
		return {"run": run_name, "status": "Queued", **dispatched}

	# 3. QAPI Ingestion / Sync
	if src == "QAPI" and op in ("QAPI ingestion", "Full QAPI sync", "Pull questions"):
		params = load_run_parameters(run_name)
		frappe.db.set_value(
			"Trivia Sync Run",
			run_name,
			_filter_supported_updates({"status": "Queued", "current_operation": "Retomando sincronização QAPI..."}),
			update_modified=False,
		)
		frappe.db.commit()
		dispatched = dispatch_background_job(
			"trivia_sync.integrations.sync.ingest_source",
			kwargs={
				"source_name": "QAPI",
				"filters": params.get("filters"),
				"max_pages": params.get("max_pages", 0),
				"include_catalogs": params.get("include_catalogs", True),
				"budget": budget,
				"resume_run": run_name,
			},
			queue="long",
			job_name=f"trivia_sync_qapi_resume_{run_name}",
			run_name=run_name,
		)
		return {"run": run_name, "status": "Queued", **dispatched}

	# 4. QAPI Rich Reformat
	if op == "QAPI reformat":
		params = load_run_parameters(run_name)
		frappe.db.set_value(
			"Trivia Sync Run",
			run_name,
			_filter_supported_updates({"status": "Queued", "current_operation": "Retomando formatação QAPI..."}),
			update_modified=False,
		)
		frappe.db.commit()
		dispatched = dispatch_background_job(
			"trivia_sync.integrations.sync.reformat_qapi_questions",
			kwargs={"limit": int(params.get("limit") or 10000), "run_name": run_name},
			queue="long",
			job_name=f"trivia_sync_reformat_resume_{run_name}",
			run_name=run_name,
		)
		return {"run": run_name, "status": "Queued", **dispatched}

	# 5. Frappe LMS -> Trivia Sync
	if src == "Frappe LMS" or op == "Push LMS content":
		frappe.db.set_value(
			"Trivia Sync Run",
			run_name,
			_filter_supported_updates({"status": "Queued", "current_operation": "Retomando sincronização LMS → Trivia..."}),
			update_modified=False,
		)
		frappe.db.commit()
		dispatched = dispatch_background_job(
			"trivia_sync.integrations.frappe_lms.sync_existing_lms_to_trivia",
			kwargs={"run_name": run_name},
			queue="long",
			job_name=f"trivia_sync_lms_resume_{run_name}",
			run_name=run_name,
		)
		return {"run": run_name, "status": "Queued", **dispatched}

	frappe.throw(f"Tipo de operação '{op}' não suporta retomada automática.")
