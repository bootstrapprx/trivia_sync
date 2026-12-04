import unittest
from types import SimpleNamespace
from unittest.mock import patch


class TestAthenaResearch(unittest.TestCase):
	def setUp(self):
		from trivia_sync.integrations import athena_research
		self.research = athena_research

	def test_normative_content_and_nonlegal_context(self):
		self.assertTrue(self.research.is_legal("Controle externo", "nos termos da Constituição Federal"))
		self.assertTrue(self.research.is_legal("Lei municipal nº 123/2020"))
		self.assertFalse(self.research.is_legal("Calcule 15% de 200", "Prefeitura de Manaus"))
		self.assertFalse(self.research.enabled(SimpleNamespace(ai_legal_research_enabled="0")))

	def test_extracts_current_article_without_deleted_wording(self):
		html = ("<p>Art. 71. Competências.</p><p><s>Regra revogada.</s></p>"
				"<p>VIII - aplicar sanções.</p><p>Art. 72. Outro artigo.</p>")
		with patch.object(self.research, "_get", return_value=(html.encode(), "text/html", "https://planalto.gov.br/lei")):
			text, _, _ = self.research._document("https://planalto.gov.br/lei")
		excerpt = self.research._article(text, "71")
		self.assertIn("VIII - aplicar sanções", excerpt)
		self.assertNotIn("Regra revogada", excerpt)
		self.assertNotIn("Outro artigo", excerpt)
		self.assertEqual(self.research._article(text, "7"), "")

	def test_discovery_urls_are_scoped_by_jurisdiction(self):
		self.assertTrue(self.research._official("https://sapl.cmm.am.gov.br/norma/6800", "manaus"))
		self.assertFalse(self.research._official("https://sapl.cmm.am.gov.br/norma/6800", "amazonas"))
		for url in ("https://planalto.gov.br.example.org/lei", "http://planalto.gov.br/lei",
			"https://planalto.gov.br:8080/lei", "https://user@planalto.gov.br/lei"):
			self.assertFalse(self.research._official(url, "federal"))

	def test_unsubstantiated_quote_is_rejected_even_with_existing_source_id(self):
		snapshot = {"status": "ready", "sources": [{"id": "F1", "text": "Art. 74. Metas do plano plurianual."}]}
		claim = {"claim": "O controle interno avalia o PPA.", "source_id": "F1", "quote": "metas da LDO"}
		self.assertIsNotNone(self.research._claims_issue({"legal_claims": [claim]}, snapshot))
		claim["quote"] = "Metas do plano plurianual."
		self.assertIsNone(self.research._claims_issue({"legal_claims": [claim]}, snapshot))

	def test_historical_excerpts_need_dated_scope(self):
		source = {"valid_from": "2014-01-01", "valid_until": "2015-06-01", "reference_date": ""}
		self.assertTrue(self.research._covers(source, "2015-05-31"))
		self.assertFalse(self.research._covers(source, "2015-06-01"))
		self.assertFalse(self.research._covers({}, "2015-05-31"))

	def test_official_gazette_article_is_scoped_to_the_matching_act(self):
		target = {"law_type": "lei", "number": "2946", "year": "2022"}
		gazette = (
			"LEI Nº 2.945, DE 2 DE SETEMBRO DE 2022\n"
			"Art. 1º. Nome dado à via pública.\n"
			"\n\nLEI\nNº 2.946, DE 2 DE SETEMBRO DE 2022\n"
			"Art. 1º. Fica instituído o Diário Oficial Municipal Eletrônico.\n"
			"LEI Nº 2.947, DE 2 DE SETEMBRO DE 2022\n"
			"Art. 2º. Texto do terceiro ato."
		)
		matching_text = self.research._law_text(gazette, target)
		self.assertIn("Diário Oficial Municipal Eletrônico", self.research._article(matching_text, "1"))
		self.assertNotIn("Nome dado", matching_text)
		self.assertNotIn("terceiro ato", matching_text)
		self.assertEqual(self.research._law_text(gazette, {**target, "year": "2023"}), "")

	def test_structured_history_keeps_only_text_proven_for_the_entire_year(self):
		urn = self.research.CONSTITUTION
		article = {"legislationIdentifier": f"{urn}!art71", "workExample": {"name": "Art. 71."},
			"hasPart": [
				{"workExample": {"legislationType": "Original_Version", "legislationDate": "1988-10-05",
					"name": "IX \u2013", "text": "assinar prazo necessário"}},
				{"workExample": [
					{"temporalCoverage": "1988-10-05/2015-06-03", "text": "texto inicial"},
					{"temporalCoverage": "2015-06-04/..", "text": "texto posterior"},
				]},
			]}
		data = {"hasPart": {"hasPart": [article]}}
		self.assertEqual(self.research._structured_article(data, urn, "71", "2015", "2026-12-03"),
			"Art. 71. IX \u2013 assinar prazo necessário")
		date_result = self.research._structured_article(data, urn, "71", "2015-06-04", "2026-12-03")
		self.assertIn("texto posterior", date_result)
		self.assertNotIn("texto inicial", date_result)

	def test_manual_historical_source_needs_editor_attestation_and_text(self):
		import sys

		date = "2015-03-15"
		entry = {"url": "https://www.planalto.gov.br/lei", "locator": "Art. 74", "edition": "Edição de 2015"}
		with patch.dict(sys.modules, {"frappe": SimpleNamespace()}), patch.object(
			self.research, "_today", return_value="2026-12-03"
		), patch.object(self.research, "_document") as download:
			with self.assertRaisesRegex(ValueError, "confirme"):
				self.research._manual(entry, "reviewer", "federal", [date], 1000)
			download.assert_not_called()
			entry["attested"] = 1
			with self.assertRaisesRegex(ValueError, "histórica"):
				self.research._manual(entry, "reviewer", "federal", [date], 1000)
			download.assert_not_called()
			entry["text"] = "Avaliar as metas do plano plurianual."
			source = self.research._manual(entry, "reviewer", "federal", [date], 1000)
			self.assertEqual(source["reference_date"], date)
			self.assertEqual(source["verification"], "editor_attested")

	def test_manual_pdf_checks_the_requesting_editors_permission(self):
		import sys
		from unittest.mock import Mock

		entry = {"url": "https://www.planalto.gov.br/norma", "locator": "pág. 2",
			"file": "EDICAO", "edition": "Edição oficial", "attested": 1}
		file = SimpleNamespace(has_permission=Mock(return_value=True), is_private=True,
			file_name="norma.pdf", file_url="/private/files/norma.pdf", get_content=Mock(return_value=b"%PDF-"))
		with patch.dict(sys.modules, {"frappe": SimpleNamespace(get_doc=lambda *a: file, PermissionError=PermissionError)}), patch.object(
			self.research, "_today", return_value="2026-12-04"
		), patch.object(self.research, "_pdf_text", return_value="Redação oficial do artigo.") as read_page:
			source = self.research._manual(entry, "editor", "federal", ["2026-12-04"], 1000)
			self.assertEqual(source["text"], "Redação oficial do artigo.")
			file.has_permission.assert_called_once_with("read", user="editor")
			read_page.assert_called_once_with(b"%PDF-", 2)
			file.has_permission.return_value = False
			with self.assertRaises(PermissionError):
				self.research._manual(entry, "outro-editor", "federal", ["2026-12-04"], 1000)

	def test_manual_precedent_is_usable_without_an_article_number(self):
		source = {
			"jurisdiction": "federal", "title": "Supremo Tribunal Federal",
			"locator": "Súmula 473", "reference_date": "2020-01-01",
		}
		target = {"jurisdiction": "federal", "law_type": "súmula", "number": "473", "year": "", "article": ""}
		self.assertTrue(self.research._manual_matches(source, target, "2020-01-01"))
		self.assertFalse(self.research._manual_matches(source, {**target, "number": "474"}, "2020-01-01"))
		self.assertFalse(self.research._manual_matches(source, {**target, "year": "1968"}, "2020-01-01"))
		source["locator"] = "Súmula 473/1968"
		self.assertTrue(self.research._manual_matches(source, {**target, "year": "1968"}, "2020-01-01"))

	def test_constitutional_subject_triggers_research_without_word_constitution(self):
		self.assertTrue(self.research.is_legal("A quem compete julgar as contas do Presidente?", "Controle Externo"))
		self.assertFalse(self.research.is_legal("Use as leis de Newton para calcular a força"))

	def test_divergent_manual_excerpts_for_the_same_provision_block_research(self):
		evidence = {"jurisdiction": "federal", "title": "Lei nº 8.112/1990", "locator": "Art. 20",
			"reference_date": "2026-12-04", "text": "Prazo de vinte e quatro meses."}
		other = {**evidence, "text": "Prazo de trinta e seis meses."}
		self.assertEqual(self.research._conflicts([evidence, other]), [
			"Trechos divergentes para Lei nº 8.112/1990, Art. 20. Confira a redação aplicável.",
		])
		self.assertEqual(self.research._conflicts([evidence, {**other, "reference_date": "2017-05-02"}]), [])

	def test_legal_critic_rejects_then_gives_one_corrective_attempt(self):
		from unittest.mock import Mock

		answer = {"explanation": "O art. 74 menciona o PPA.", "legal_claims": [
			{"claim": "O art. 74 menciona o PPA.", "source_id": "F1", "quote": "plano plurianual"}]}
		adapter = SimpleNamespace(_chat_json=Mock(side_effect=[
			answer, {"approved": False, "issues": ["Explique a data aplicável."]},
			answer, {"approved": True, "issues": []},
		]))
		snapshot = {"status": "ready", "sources": [{"id": "F1", "text": "Art. 74. Metas do plano plurianual."}]}
		schema = {"type": "object", "required": ["explanation"], "additionalProperties": False,
			"properties": {"explanation": {"type": "string"}}}
		result = self.research.grounded_json(adapter, [{"role": "user", "content": "Explique PPA"}],
			"test_athena", schema, 500, snapshot)
		self.assertEqual(result, answer)
		self.assertIn("Explique a data", adapter._chat_json.call_args_list[2].args[0][-1]["content"])


if __name__ == "__main__":
	unittest.main()
