from datetime import datetime, timedelta
import importlib
import json
import sys
import time
import types
import unittest
from unittest.mock import patch


class TestBackgroundDispatcher(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		frappe = sys.modules.setdefault("frappe", types.SimpleNamespace())
		frappe.ValidationError = ValueError
		frappe.DoesNotExistError = KeyError
		frappe.PermissionError = PermissionError
		frappe.throw = lambda msg, exc=None: (_ for _ in ()).throw((exc or ValueError)(msg))
		frappe.only_for = lambda roles: None
		frappe.session = types.SimpleNamespace(user="admin@example.com")
		frappe.local = types.SimpleNamespace(site=None)
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: datetime(2026, 11, 28, 13, 45, 0))
		frappe.log_error = lambda *a, **k: None
		cls.module = importlib.import_module("trivia_sync.integrations.background")

	def test_create_sync_run_inserts_queued_run_with_durable_parameters(self):
		inserted = []

		class FakeRun:
			def __init__(self):
				self.name = "RUN-QUEUED-1"
				self.flags = types.SimpleNamespace(ignore_validate=False)

			def insert(self, ignore_permissions=False):
				inserted.append(self)

		frappe = self.module.frappe
		frappe.new_doc = lambda dt: FakeRun()
		frappe.db = types.SimpleNamespace(commit=lambda: None, has_column=lambda dt, col: True)

		name = self.module.create_sync_run(
			source="Athena",
			operation="Create LMS Course",
			status="Queued",
			current_operation="Na fila: Direito Administrativo",
			parameters={"course": "ADM"},
		)
		self.assertEqual(name, "RUN-QUEUED-1")
		self.assertEqual(len(inserted), 1)
		self.assertTrue(inserted[0].flags.ignore_validate)
		self.assertEqual(inserted[0].status, "Queued")
		self.assertIn("ADM", inserted[0].parameters_json)

	def test_classify_failed_vs_error_and_durable_checkpoint_lifecycle(self):
		store: dict[str, dict] = {
			"RUN-1": {
				"status": "Running",
				"parameters_json": json.dumps({"mode": "full"}),
				"checkpoint_json": None,
				"checkpoint_summary": "",
				"resumable": 0,
			}
		}

		def fake_get_value(dt, name, field):
			return store[name].get(field)

		def fake_set_value(dt, name, field_or_dict, val=None, **kw):
			if isinstance(field_or_dict, dict):
				store[name].update(field_or_dict)
			else:
				store[name][field_or_dict] = val

		frappe = self.module.frappe
		frappe.db = types.SimpleNamespace(
			has_column=lambda dt, col: True,
			get_value=fake_get_value,
			set_value=fake_set_value,
			commit=lambda: None,
		)

		# 1. Save durable checkpoint into MariaDB
		self.module.save_run_checkpoint("RUN-1", {"lessons": {"0.0": {"html_content": "<p>Aula</p>"}}}, summary="1/2 aulas")
		loaded = self.module.load_run_checkpoint("RUN-1")
		self.assertIn("0.0", loaded["lessons"])
		self.assertEqual(store["RUN-1"]["resumable"], 1)

		# 2. Operational exception -> Failed (recoverable, resumable=1)
		st_fail, res_fail = self.module.record_run_outcome_on_failure(
			"RUN-1", RuntimeError("LLM timeout"), "tb", has_valid_params=True
		)
		self.assertEqual((st_fail, res_fail), ("Failed", True))
		self.assertEqual(store["RUN-1"]["status"], "Failed")
		self.assertEqual(store["RUN-1"]["resumable"], 1)

		# 3. UnrecoverableJobError -> Error (irrecoverable, resumable=0) e bloqueia resume_sync_run
		st_err, res_err = self.module.record_run_outcome_on_failure(
			"RUN-1", self.module.UnrecoverableJobError("Curso excluído"), "tb", has_valid_params=True
		)
		self.assertEqual((st_err, res_err), ("Error", False))
		self.assertEqual(store["RUN-1"]["status"], "Error")
		self.assertEqual(store["RUN-1"]["resumable"], 0)

		frappe.db.exists = lambda dt, name=None: name in store
		frappe.get_doc = lambda dt, name: types.SimpleNamespace(name=name, **store[name])
		with self.assertRaises(ValueError):
			self.module.resume_sync_run("RUN-1")

		# 4. On Completed, heavy checkpoint_json is cleared while parameters_json stays intact
		self.module.clear_run_checkpoint_on_complete("RUN-1", summary="Concluído")
		self.assertIsNone(store["RUN-1"]["checkpoint_json"])
		self.assertEqual(store["RUN-1"]["resumable"], 0)
		self.assertIn("full", store["RUN-1"]["parameters_json"])

	def test_reconcile_orphaned_runs_converts_interrupted_with_params_to_failed_and_empty_to_error(self):
		now = datetime(2026, 11, 28, 14, 0, 0)
		old = now - timedelta(minutes=20)
		updates = {}

		rows = [
			{
				"name": "RUN-WITH-PARAMS",
				"source": "Athena",
				"operation": "Create LMS Course",
				"status": "Running",
				"started_at": old,
				"heartbeat_at": old,
				"parameters_json": json.dumps({"blueprint": {"chapters": [1]}}),
				"checkpoint_json": None,
				"resume_operation": None,
			},
			{
				"name": "RUN-NO-PARAMS",
				"source": "Athena",
				"operation": "Create LMS Course",
				"status": "Queued",
				"started_at": old,
				"heartbeat_at": old,
				"parameters_json": "",
				"checkpoint_json": None,
				"resume_operation": None,
			},
		]

		frappe = self.module.frappe
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: now)
		frappe.get_all = lambda *a, **k: rows
		frappe.db = types.SimpleNamespace(
			has_column=lambda dt, col: True,
			set_value=lambda dt, name, vals, **kw: updates.__setitem__(name, vals),
			commit=lambda: None,
		)

		with patch.object(self.module, "has_active_rq_worker", return_value=False):
			count = self.module.reconcile_orphaned_runs()

		self.assertEqual(count, 2)
		self.assertEqual(updates["RUN-WITH-PARAMS"]["status"], "Failed")
		self.assertEqual(updates["RUN-WITH-PARAMS"]["resumable"], 1)
		self.assertEqual(updates["RUN-NO-PARAMS"]["status"], "Error")
		self.assertEqual(updates["RUN-NO-PARAMS"]["resumable"], 0)

	def test_old_course_run_waiting_in_rq_is_not_marked_orphaned(self):
		now = datetime(2026, 11, 28, 14, 0, 0)
		row = {"name": "COURSE-QUEUED", "operation": "Create LMS Course", "status": "Queued",
			"creation": now - timedelta(minutes=20), "parameters_json": '{"course_phase":"plan"}'}
		frappe = self.module.frappe
		frappe.utils = types.SimpleNamespace(now_datetime=lambda: now)
		frappe.get_all = lambda *a, **k: [row]
		updates = []
		frappe.db = types.SimpleNamespace(has_column=lambda dt, col: True,
			set_value=lambda *a, **kw: updates.append(a), commit=lambda: None)
		with patch.object(self.module, "has_active_rq_worker", return_value=True), patch.object(
			self.module, "_course_job_active", return_value=True, create=True
		):
			self.assertEqual(self.module.reconcile_orphaned_runs(), 0)
		self.assertEqual(updates, [])

	def test_dispatch_falls_back_to_local_thread_when_no_rq_worker(self):
		executed = []
		frappe = self.module.frappe
		frappe.local = types.SimpleNamespace(site=None)
		frappe.db = types.SimpleNamespace(commit=lambda: None, rollback=lambda: None)

		with patch.object(self.module, "has_active_rq_worker", return_value=False):
			res = self.module.dispatch_background_job(
				lambda val: executed.append(val),
				kwargs={"val": "done-in-thread"},
				run_name="RUN-OK",
			)
			for _ in range(40):
				if executed:
					break
				time.sleep(0.01)
		self.assertEqual(res["executor"], "local_thread")
		self.assertEqual(executed, ["done-in-thread"])


if __name__ == "__main__":
	unittest.main()
