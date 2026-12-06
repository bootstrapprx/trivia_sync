import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


class TestAthenaDesk(unittest.TestCase):
	def test_overview_checks_roles_and_exposes_only_operational_metadata(self):
		from trivia_sync.trivia_sync.page.trivia_athena import trivia_athena

		settings = SimpleNamespace(
			ai_enabled=1,
			ai_backend="OmniRoute",
			ai_legal_research_enabled=0,
			ai_batch_size=24,
			ai_api_key="private",
		)
		runs = [{"name": "RUN-1", "operation": "AI batch (full)", "status": "Queued", "started_at": None}]
		frappe = trivia_athena.frappe
		with (
			patch.object(frappe, "only_for") as only_for,
			patch.object(frappe, "get_single", return_value=settings) as get_single,
			patch.object(frappe, "get_list", return_value=runs) as get_list,
		):
			self.assertEqual(
				trivia_athena.overview(),
				{
					"enabled": True,
					"backend": "OmniRoute",
					"research_enabled": False,
					"batch_size": 24,
					"runs": runs,
				},
			)
			only_for.assert_called_once_with(
				("System Manager", "Trivia Editor", "Trivia Reviewer", "Trivia Integrator")
			)
			get_list.assert_called_once_with(
				"Trivia Sync Run",
				filters={"source": ["in", ["Athena", "IA"]]},
				fields=["name", "operation", "status", "started_at"],
				order_by="creation desc",
				limit_page_length=8,
			)
			get_single.return_value = SimpleNamespace(ai_api_key="legacy-key")
			self.assertEqual(
				trivia_athena.overview(),
				{
					"enabled": False,
					"backend": "Custom OpenAI-compatible",
					"research_enabled": False,
					"batch_size": 10,
					"runs": runs,
				},
			)
			only_for.side_effect = PermissionError
			get_single.reset_mock()
			get_list.reset_mock()
			with self.assertRaises(PermissionError):
				trivia_athena.overview()
			get_single.assert_not_called()
			get_list.assert_not_called()

	def test_workspace_opens_desk_page_and_athena_tab_keeps_existing_fields(self):
		module = Path(__file__).resolve().parents[1] / "trivia_sync"
		workspace = json.loads((module / "workspace/concursos/concursos.json").read_text())
		page = json.loads((module / "page/trivia_athena/trivia_athena.json").read_text())
		self.assertEqual({row["role"] for row in page["roles"]}, {row["role"] for row in workspace["roles"]})
		shortcut = next(row for row in workspace["shortcuts"] if row["link_to"] == page["name"])
		self.assertEqual(shortcut["type"], "Page")
		self.assertIn(
			shortcut["label"],
			[
				block["data"]["shortcut_name"]
				for block in json.loads(workspace["content"])
				if block["type"] == "shortcut"
			],
		)
		settings = json.loads((module / "doctype/trivia_sync_settings/trivia_sync_settings.json").read_text())
		fields = {field["fieldname"]: field for field in settings["fields"]}
		order = settings["field_order"]
		self.assertEqual(fields["athena_tab"]["fieldtype"], "Tab Break")
		athena = order[order.index("athena_tab") + 1 : order.index("whitelabel_tab")]
		self.assertEqual(set(athena), {field for field in fields if field.startswith("ai_")})
		for fieldname in ("ai_api_key", "ai_legal_brave_api_key", "ai_omniroute_api_key"):
			self.assertEqual(fields[fieldname]["fieldtype"], "Password")
