"""Exercise extractive synthesis using persisted business records and explicit queries."""
from service.domain import synthesis
from tests.test_business_cycle import EvidenceCase


class SynthesisTests(EvidenceCase):
    def test_expected_citations_reference_exact_source_records(self):
        self.seed()
        result = self.search()
        published = {row["source"]: row for row in self.sample["import"]["rows"][:-1]}
        self.assertEqual(result["decision"], self.sample["first"])
        self.assertTrue(result["citations"])
        for reference in result["citations"]:
            source = published[reference["source"]]
            self.assertEqual(reference["revision"], source["revision"])
            self.assertEqual(reference["excerpt"], synthesis.validate(source["record"])["excerpt"])
            self.assertEqual(len(reference["fingerprint"]), 64)

    def test_domain_data_rejects_malformed_record(self):
        record = self.sample["import"]["rows"][-1]["record"]
        with self.assertRaises(ValueError):
            synthesis.validate(record)

    def test_pub_date_changes_proof_and_forces_domain_decision(self):
        self.seed()
        before = self.search()
        self.import_correction()
        staged = self.search()
        self.assertNotEqual(staged["catalog_generation"], before["catalog_generation"])
        self.assertEqual(staged["proof"], before["proof"])
        self.advance(20)
        corrected = self.search()
        self.assertEqual(corrected["decision"], self.sample["second"])
        self.assertNotEqual(corrected["proof"], before["proof"])

    def test_query_contract_rejects_unknown_context(self):
        data = self.sample["request"]["query"]
        with self.assertRaises(ValueError):
            synthesis.query(data | {"scope_override": "staff"})

    def test_corrections_trigger_decision_without_lexical_overlap(self):
        self.seed()
        values = self.search(words="anachronistic unmatched wording")
        self.assertEqual(values["decision"], self.sample["first"])
        self.import_correction()
        self.advance(20)
        self.assertEqual(self.search(words="anachronistic unmatched wording")["decision"], self.sample["second"])


class BorrowingGuides(EvidenceCase):
    def test_fallback_requires_same_language_family(self):
        self.seed()
        unavailable = self.search(language="en-ca")["decision"]
        self.assertEqual(unavailable["state"], "evidence_unavailable")
        self.assertFalse(unavailable["handoff"])

    def test_partial_regional_instructions_cannot_mix_with_other_locale(self):
        self.seed()
        self.add_record("district-counter", {"language": "fr-ca", "instruction": "Allez au comptoir sud."}, sample_index=1)
        fallback = self.search()["decision"]
        strict = self.search(fallback=False)["decision"]
        self.assertEqual(fallback["locale"], "fr")
        self.assertEqual(strict["missing_steps"], ["reservation", "receipt"])
        self.assertFalse(strict["handoff"])

    def test_alias_collision_requires_model_confirmation(self):
        self.seed()
        self.add_record("another-model", {"model": "metro-fold-b"})
        self.assertEqual(self.search(model="metro-a")["decision"]["state"], "model_alias_ambiguous")
        self.assertEqual(self.search()["decision"]["model"], "metro-fold-a")

    def test_branch_cannot_use_other_locations_counter(self):
        self.seed()
        self.add_record("other-counter", {"branch": "overlook", "instruction": "Présentez-vous au comptoir est."}, sample_index=1)
        chosen = self.search()["decision"]
        self.assertEqual(chosen["path"][1]["instruction"], "Présentez-vous au comptoir nord.")
        self.assertEqual(self.search(branch="overlook")["decision"]["missing_steps"], ["reservation", "receipt"])

    def test_phase_limits_allowed_step_types(self):
        self.seed()
        raw = self.sample["import"]["rows"][0]["record"] | {"phase": "return"}
        with self.assertRaises(ValueError):
            synthesis.validate(raw)
        self.assertEqual(self.search(phase="return")["decision"]["state"], "evidence_unavailable")
