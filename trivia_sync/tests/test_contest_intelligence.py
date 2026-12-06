import json
import sys
import types
import unittest
from unittest.mock import patch


def _make_fake_frappe():
	store = {
		"Trivia Contest": {},
		"Trivia Contest Position": {},
		"Trivia Contest Draft": {},
		"Trivia Syllabus Topic": {},
		"Trivia Subject": {},
		"Trivia Topic": {},
		"Trivia Discipline": {},
		"LMS Question": {},
		"File": {},
	}
	seq = {"n": 0}

	class FakeDoc:
		def __init__(self, doctype, data=None):
			self.doctype = doctype
			self.flags = types.SimpleNamespace(athena_contest=False)
			for k, v in (data or {}).items():
				setattr(self, k, v)
			if not getattr(self, "name", None):
				seq["n"] += 1
				self.name = f"{doctype[:3].upper()}-{seq['n']}"

		def get(self, key, default=None):
			return getattr(self, key, default)

		def check_permission(self, ptype="read"):
			return True

		def has_permission(self, ptype="read", user=None):
			return getattr(self, "_allow_read", True)

		def get_content(self):
			return getattr(self, "_content", b"")

		def insert(self, ignore_permissions=False):
			if self.doctype == "Trivia Contest Draft" and not self.flags.athena_contest:
				raise ValueError("Missing athena_contest flag")
			store.setdefault(self.doctype, {})[self.name] = self
			return self

		def save(self, ignore_permissions=False):
			if self.doctype == "Trivia Contest Draft" and not self.flags.athena_contest:
				raise ValueError("Missing athena_contest flag")
			store.setdefault(self.doctype, {})[self.name] = self
			return self

	def _matches(doc, filters):
		if not filters:
			return True
		for k, cond in filters.items():
			val = getattr(doc, k, None)
			if isinstance(cond, list) and len(cond) == 2:
				op, target = cond
				if op == "in" and val not in target:
					return False
				if op == "not in" and val in target:
					return False
				if op == "!=" and val == target:
					return False
				if op == "is" and target == "not set" and val:
					return False
			elif val != cond:
				return False
		return True

	def get_all(doctype, filters=None, fields=None, pluck=None, **kwargs):
		docs = [d for d in store.get(doctype, {}).values() if _matches(d, filters)]
		if pluck:
			return [getattr(d, pluck, None) for d in docs]
		out = []
		for d in docs:
			if fields:
				out.append({f: getattr(d, f, None) for f in fields})
			else:
				out.append({"name": d.name})
		return out

	def db_exists(doctype, name=None):
		if doctype == "DocType":
			return True
		if isinstance(name, dict):
			return any(_matches(d, name) for d in store.get(doctype, {}).values())
		return name in store.get(doctype, {})

	def db_get_value(doctype, filters, fieldname="name", as_dict=False):
		if isinstance(filters, str):
			doc = store.get(doctype, {}).get(filters)
			if not doc:
				return None
			if isinstance(fieldname, list):
				res = {f: getattr(doc, f, None) for f in fieldname}
				return res if as_dict else tuple(res.values())
			return getattr(doc, fieldname, None)
		for d in store.get(doctype, {}).values():
			if _matches(d, filters):
				return getattr(d, fieldname, None)
		return None

	def db_set_value(doctype, name, field, val):
		if name in store.get(doctype, {}):
			setattr(store[doctype][name], field, val)

	fake = types.SimpleNamespace(
		store=store,
		FakeDoc=FakeDoc,
		PermissionError=PermissionError,
		session=types.SimpleNamespace(user="editor@example.com"),
		only_for=lambda roles: None,
		throw=lambda msg, exc=ValueError: (_ for _ in ()).throw((exc or ValueError)(msg)),
		new_doc=lambda dt: FakeDoc(dt),
		get_doc=lambda dt, name, **kw: store[dt][name],
		get_single=lambda dt: types.SimpleNamespace(ai_enabled=0),
		get_all=get_all,
		db=types.SimpleNamespace(exists=db_exists, get_value=db_get_value, set_value=db_set_value),
	)
	return fake


class TestContestIntelligence(unittest.TestCase):
	def setUp(self):
		sys.modules.setdefault("frappe", _make_fake_frappe())
		from trivia_sync.integrations import contest_intelligence as ci

		self.ci = ci
		self.fake = _make_fake_frappe()
		self._patcher = patch.object(self.ci, "frappe", self.fake)
		self._patcher.start()

		contest = self.fake.FakeDoc(
			"Trivia Contest",
			{"name": "CONC-1", "titulo": "Concurso TCU 2026", "orgao": "TCU", "banca": "Cebraspe", "ano": 2026},
		).insert()
		self.position = self.fake.FakeDoc(
			"Trivia Contest Position",
			{"name": "POS-1", "concurso": contest.name, "titulo": "Auditor Federal de Controle Externo", "cargo": "CARGO-AUD"},
		).insert()

	def tearDown(self):
		self._patcher.stop()

	def test_published_notice_parses_blocks_certo_errado_and_persists_syllabus_without_touching_qapi(self):
		# Pre-existing QAPI node must never be marked obsolete by Athena Notice apply
		qapi_node = self.fake.FakeDoc(
			"Trivia Syllabus Topic",
			{
				"name": "SYL-QAPI-1",
				"concurso_cargo": self.position.name,
				"source_path": "qapi/1",
				"source_type": "QAPI",
				"titulo": "Tópico QAPI",
				"is_obsolete": 0,
			},
		).insert()
		old_notice_node = self.fake.FakeDoc(
			"Trivia Syllabus Topic",
			{
				"name": "SYL-OLD-NOTICE",
				"concurso_cargo": self.position.name,
				"source_path": "b1/old",
				"source_type": "Notice",
				"titulo": "Antigo",
				"is_obsolete": 0,
			},
		).insert()

		notice = (
			"A prova objetiva conterá 120 itens para julgamento Certo ou Errado, com duração de 4 horas e 30 min. "
			"Uma resposta em desacordo com o gabarito anulará uma resposta certa. Mínimo de 50%.\n"
			"CONHECIMENTOS BÁSICOS\n"
			"Língua Portuguesa: 1 Compreensão e interpretação de textos; 2 Reescrita e coesão.\n"
			"CONHECIMENTOS ESPECÍFICOS\n"
			"Direito Administrativo: 1 Atos administrativos; 2 Licitações e contratos (Lei 14.133/2021); 3 Controle externo.\n"
		)
		draft_res = self.ci.plan_published_notice(self.position.name, notice_text=notice, use_ai=False)
		self.assertEqual(draft_res["status"], "Review")
		prof = draft_res["data"]["exam_profile"]
		self.assertEqual(prof["exam_format"], "True/False (Certo/Errado)")
		self.assertEqual(prof["exam_duration_minutes"], 270)
		self.assertEqual(prof["passing_percentage"], 50)
		self.assertTrue(prof["enable_negative_marking"])
		self.assertEqual(len(draft_res["data"]["blocks"]), 2)
		self.assertEqual(draft_res["data"]["blocks"][1]["weight"], 2.0)

		applied = self.ci.apply_contest_matrix(draft_res["draft"], draft_res["revision"])
		self.assertEqual(applied["status"], "Materialized")
		self.assertGreaterEqual(applied["created"], 7)  # 2 groups + 5 leaf topics
		self.assertEqual(applied["obsoleted"], 1)
		self.assertEqual(qapi_node.is_obsolete, 0)
		self.assertEqual(old_notice_node.is_obsolete, 1)
		self.assertEqual(self.position.exam_format, "True/False (Certo/Errado)")
		self.assertEqual(self.position.enable_negative_marking, 1)

	def test_private_pdf_validation_enforces_permissions_and_private_path(self):
		unreadable = self.fake.FakeDoc(
			"File",
			{"name": "F-NO-PERM", "is_private": 1, "file_name": "edital.pdf", "file_url": "/private/files/edital.pdf", "_allow_read": False},
		).insert()
		with self.assertRaises(PermissionError):
			self.ci.plan_published_notice(self.position.name, notice_pdf_file=unreadable.name, use_ai=False)

		public_file = self.fake.FakeDoc(
			"File",
			{"name": "F-PUB", "is_private": 0, "file_name": "edital.pdf", "file_url": "/files/edital.pdf", "_content": b"%PDF-1.4"},
		).insert()
		with self.assertRaises(ValueError) as ctx:
			self.ci.plan_published_notice(self.position.name, notice_pdf_file=public_file.name, use_ai=False)
		self.assertIn("PDF privado", str(ctx.exception))

		bad_magic = self.fake.FakeDoc(
			"File",
			{"name": "F-BAD", "is_private": 1, "file_name": "edital.pdf", "file_url": "/private/files/edital.pdf", "_content": b"NOT-A-PDF"},
		).insert()
		with self.assertRaises(ValueError) as ctx:
			self.ci.plan_published_notice(self.position.name, notice_pdf_file=bad_magic.name, use_ai=False)
		self.assertIn("PDF válido", str(ctx.exception))

	def test_historical_extrapolation_replaces_deprecated_laws_excludes_dead_laws_and_badges_ai_hypotheses(self):
		# Cohort A: active question on Controle Externo (2 options -> Certo/Errado)
		for i in range(6):
			self.fake.FakeDoc(
				"LMS Question",
				{
					"name": f"Q-HIST-{i}",
					"type": "Choices",
					"trivia_source_type": "QAPI",
					"trivia_source_license": "Public",
					"trivia_status": "Ready",
					"trivia_orgao": "TCU",
					"trivia_banca": "Cebraspe",
					"trivia_cargo": "Auditor Federal",
					"trivia_ano": 2024,
					"trivia_materia": "Controle Externo",
					"trivia_assunto": "Competências do TCU (art. 71 da CF)",
					"trivia_deprecated": 0,
					"option_1": "Certo",
					"option_2": "Errado",
				},
			).insert()

		# Deprecated law WITH replacement -> should become normative_replacement
		self.fake.FakeDoc(
			"LMS Question",
			{
				"name": "Q-OLD-LAW-REPLACED",
				"type": "Choices",
				"trivia_source_type": "QAPI",
				"trivia_orgao": "TCU",
				"trivia_banca": "Cebraspe",
				"trivia_cargo": "Auditor Federal",
				"trivia_ano": 2018,
				"trivia_materia": "Direito Administrativo",
				"trivia_assunto": "Modalidades de Licitação",
				"trivia_deprecated": 1,
				"trivia_deprecated_law": "Lei 8.666/1993",
				"trivia_replacement_law": "Lei 14.133/2021",
				"option_1": "Certo",
				"option_2": "Errado",
			},
		).insert()

		# Deprecated law WITHOUT replacement -> must NOT be extrapolated!
		self.fake.FakeDoc(
			"LMS Question",
			{
				"name": "Q-DEAD-LAW",
				"type": "Choices",
				"trivia_source_type": "QAPI",
				"trivia_orgao": "TCU",
				"trivia_banca": "Cebraspe",
				"trivia_cargo": "Auditor Federal",
				"trivia_ano": 2015,
				"trivia_materia": "Direito Administrativo",
				"trivia_assunto": "Decreto Revogado Sem Substituto",
				"trivia_deprecated": 1,
				"trivia_deprecated_law": "Decreto Antigo",
				"trivia_replacement_law": "",
				"option_1": "Certo",
				"option_2": "Errado",
			},
		).insert()

		class FakeAdapter:
			def _chat_json(self, messages, schema_name, schema, max_tokens):
				return {
					"suggestions": [
						{
							"discipline": "Auditoria Governamental",
							"title": "Auditoria Baseada em Riscos (NBASP)",
							"rationale": "Padrão contemporâneo aplicável às atribuições de controle externo.",
						}
					]
				}

		self.fake.get_single = lambda dt: types.SimpleNamespace(ai_enabled=1)
		fake_enricher = types.SimpleNamespace(get_ai_adapter=lambda settings: FakeAdapter())
		with patch.dict(sys.modules, {"trivia_sync.integrations.ai_enricher": fake_enricher}):
			res = self.ci.extrapolate_contest_history(self.position.name, total_questions=60, include_ai_hypotheses=True)

		self.assertEqual(res["data"]["exam_profile"]["exam_format"], "True/False (Certo/Errado)")
		all_topics = [
			t
			for b in res["data"]["blocks"]
			for d in b["disciplines"]
			for t in d["topics"]
		]
		titles = {t["title"]: t for t in all_topics}
		self.assertNotIn("Decreto Revogado Sem Substituto", titles)
		self.assertIn("Competências do TCU (art. 71 da CF)", titles)
		self.assertEqual(titles["Competências do TCU (art. 71 da CF)"]["provenance"], "historical_measured")
		self.assertEqual(titles["Competências do TCU (art. 71 da CF)"]["evidence_level"], "E2")

		replaced = next(t for t in all_topics if "Lei 14.133/2021" in t["title"])
		self.assertEqual(replaced["provenance"], "normative_replacement")

		hyp = titles["Auditoria Baseada em Riscos (NBASP)"]
		self.assertEqual(hyp["provenance"], "editorial_hypothesis")
		self.assertEqual(hyp["evidence_level"], "E0")
		self.assertEqual(hyp["sample_count"], 0)
		self.assertEqual(hyp["comparability"], "D")

	def test_hybrid_matrix_enriches_edital_with_historical_incidence(self):
		self.fake.FakeDoc(
			"LMS Question",
			{
				"name": "Q-HYB-1",
				"type": "Choices",
				"trivia_source_type": "QAPI",
				"trivia_orgao": "TCU",
				"trivia_banca": "Cebraspe",
				"trivia_cargo": "Auditor Federal",
				"trivia_ano": 2025,
				"trivia_materia": "Direito Constitucional",
				"trivia_assunto": "Controle de Constitucionalidade",
				"trivia_deprecated": 0,
				"option_1": "Certo",
				"option_2": "Errado",
			},
		).insert()
		res = self.ci.plan_hybrid_matrix(
			self.position.name,
			notice_text="Direito Constitucional: 1 Controle de Constitucionalidade; 2 Direitos Fundamentais.",
			use_ai=False,
		)
		self.assertEqual(res["data"]["planning_mode"], "Hybrid")
		topics = res["data"]["blocks"][0]["disciplines"][0]["topics"]
		by_title = {t["title"]: t for t in topics}
		self.assertEqual(by_title["Controle de Constitucionalidade"]["sample_count"], 1)
		self.assertGreater(by_title["Controle de Constitucionalidade"]["incidence_pct"], 0)
		self.assertEqual(by_title["Direitos Fundamentais"]["sample_count"], 0)


if __name__ == "__main__":
	unittest.main()
