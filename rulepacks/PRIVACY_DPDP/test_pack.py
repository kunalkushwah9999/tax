"""Tests for PRIVACY_DPDP (WIP chunk 1 of M1). Run from this folder: python3 -m unittest -v"""
import copy
import hashlib
import json
import os
import random
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reference_model as rm  # noqa: E402

REQUIRED_NOW = ["pack.json", "README.md", "OPEN_QUESTIONS.md", "sources.json", "SPEC.md", "data_inventory.json",
                "retention_schedule.json", "reference_model.py", "test_pack.py", "MANIFEST.sha256"]
NOT_YET = ["scenarios.json", "check_mutations.py", "mutation_results.json"]


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class PackTests(unittest.TestCase):
    def setUp(self):
        self.p = rm.load_pack(HERE)

    def run_validate(self, d):
        return rm.validate(d["pack"], d["inventory"], d["retention"], d["sources"], d["oq_ids"], d["documents"])

    def codes(self, d):
        return {f["code"] for f in self.run_validate(d)}

    def mutated(self):
        return copy.deepcopy(self.p)

    # ---- the real files
    def test_required_files_exist_and_not_yet_files_are_declared_missing(self):
        for name in REQUIRED_NOW:
            self.assertTrue(os.path.isfile(os.path.join(HERE, name)), name)
        readme = self.p["documents"]["README.md"]
        for name in ("scenarios.json", "check_mutations.py", "mutation_results.json"):
            self.assertFalse(os.path.exists(os.path.join(HERE, name)), name + " must not exist yet")
        self.assertIn("NOT_RUN", readme)

    def test_clean_pack_has_no_findings(self):
        self.assertEqual(self.run_validate(self.p), [])

    def test_counts(self):
        self.assertEqual(len(self.p["inventory"]["items"]), 31)
        self.assertEqual(len(self.p["retention"]["classes"]), 12)
        self.assertEqual(len(self.p["oq_ids"]), 26)

    def test_manifest_matches_files(self):
        with open(os.path.join(HERE, "MANIFEST.sha256"), "r", encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        listed = {}
        for line in lines:
            digest, rel = line.split(None, 1)
            listed[rel] = digest
        on_disk = sorted(n for n in os.listdir(HERE)
                         if n not in ("MANIFEST.sha256", "__pycache__") and os.path.isfile(os.path.join(HERE, n)))
        self.assertEqual(sorted(listed), on_disk)
        for rel, digest in listed.items():
            self.assertEqual(sha256_file(os.path.join(HERE, rel)), digest, rel)

    def test_json_files_use_standard_formatting_and_lf(self):
        for name in rm.PACK_FILES:
            with open(os.path.join(HERE, name), "r", encoding="utf-8", newline="") as handle:
                text = handle.read()
            self.assertNotIn("\r", text, name)
            expected = json.dumps(json.loads(text), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
            self.assertEqual(text, expected, name)
        for name in rm.DOC_FILES:
            with open(os.path.join(HERE, name), "r", encoding="utf-8", newline="") as handle:
                self.assertNotIn("\r", handle.read(), name)

    def test_claims_are_false_and_status_is_draft(self):
        self.assertEqual(self.p["pack"]["status"], "DRAFT_UNAPPROVED")
        self.assertEqual(sorted(self.p["pack"]["claims"]), sorted(rm.CLAIM_KEYS))
        self.assertTrue(all(v is False for v in self.p["pack"]["claims"].values()))

    def test_spec_mentions_every_item_and_class(self):
        spec = self.p["documents"]["SPEC.md"]
        for it in self.p["inventory"]["items"]:
            self.assertIn(it["item_id"], spec)
        for c in self.p["retention"]["classes"]:
            self.assertIn(c["retention_id"], spec)

    def test_every_open_question_has_two_readings_and_a_decider(self):
        text = self.p["documents"]["OPEN_QUESTIONS.md"]
        sections = text.split("\n## OQ-")[1:]
        self.assertEqual(len(sections), 26)
        for sec in sections:
            for label in ("- Applies to:", "- Unsure of:", "- Reading A:", "- Reading B:", "- This pack uses:",
                          "- Who can settle it:"):
                self.assertIn(label, sec)

    def test_every_retention_class_is_undecided_and_has_no_number(self):
        for c in self.p["retention"]["classes"]:
            self.assertEqual(c["proposed_retention"], "UNDECIDED")
        self.assertFalse(rm._has_float(self.p["retention"]))

    def test_no_float_anywhere(self):
        for key in ("pack", "inventory", "retention", "sources"):
            self.assertFalse(rm._has_float(self.p[key]), key)

    def test_validate_is_deterministic(self):
        self.assertEqual(self.run_validate(self.p), self.run_validate(self.p))
        bad = self.mutated()
        bad["inventory"]["items"][0]["purposes"] = ["P-NOPE"]
        self.assertEqual(self.run_validate(bad), self.run_validate(bad))

    def test_validate_does_not_mutate_its_input(self):
        bad = self.mutated()
        bad["inventory"]["items"][3]["basis"] = "GUESS"
        before = copy.deepcopy(bad)
        self.run_validate(bad)
        self.assertEqual(bad, before)

    # ---- negative cases: each planted defect must be reported with the right code
    def test_unknown_purpose_is_reported(self):
        d = self.mutated()
        d["inventory"]["items"][0]["purposes"] = ["P-NOPE"]
        self.assertIn("UNKNOWN_PURPOSE", self.codes(d))

    def test_missing_purpose_is_reported(self):
        d = self.mutated()
        d["inventory"]["items"][0]["purposes"] = []
        self.assertIn("NO_PURPOSE", self.codes(d))

    def test_unknown_retention_ref_is_reported(self):
        d = self.mutated()
        d["inventory"]["items"][0]["retention_ref"] = "RS-99"
        self.assertIn("UNKNOWN_RETENTION_REF", self.codes(d))

    def test_bad_enums_are_reported(self):
        for field, value in (("basis", "GUESS"), ("sensitivity_class", "S9"), ("storage", ["SOMEWHERE"]),
                             ("visible_to", ["EVERYONE"])):
            d = self.mutated()
            d["inventory"]["items"][1][field] = value
            self.assertIn("BAD_ENUM", self.codes(d), field)

    def test_inferred_item_without_open_question_is_reported(self):
        d = self.mutated()
        target = next(i for i in d["inventory"]["items"] if i["basis"] == "INFERRED_FROM_API")
        target["open_questions"] = []
        self.assertIn("MISSING_OPEN_QUESTION", self.codes(d))

    def test_not_stated_storage_without_open_question_is_reported(self):
        d = self.mutated()
        target = next(i for i in d["inventory"]["items"] if "NOT_STATED" in i["storage"])
        target["open_questions"] = []
        self.assertIn("MISSING_OPEN_QUESTION", self.codes(d))

    def test_unknown_open_question_is_reported(self):
        d = self.mutated()
        d["inventory"]["items"][0]["open_questions"] = ["OQ-999"]
        self.assertIn("UNKNOWN_OPEN_QUESTION", self.codes(d))

    def test_unreferenced_open_question_is_reported(self):
        d = self.mutated()
        d["oq_ids"].add("OQ-777")
        self.assertIn("UNREFERENCED_OPEN_QUESTION", self.codes(d))

    def test_duplicate_item_id_is_reported(self):
        d = self.mutated()
        d["inventory"]["items"][1]["item_id"] = d["inventory"]["items"][0]["item_id"]
        self.assertIn("DUPLICATE_ID", self.codes(d))

    def test_item_missing_from_its_class_is_reported(self):
        d = self.mutated()
        d["retention"]["classes"][0]["item_ids"].remove("DI-001")
        self.assertIn("ITEM_NOT_IN_CLASS", self.codes(d))

    def test_item_in_two_classes_is_reported(self):
        d = self.mutated()
        d["retention"]["classes"][1]["item_ids"].append("DI-001")
        self.assertIn("ITEM_IN_MANY_CLASSES", self.codes(d))

    def test_class_with_unknown_item_is_reported(self):
        d = self.mutated()
        d["retention"]["classes"][0]["item_ids"].append("DI-999")
        self.assertIn("UNKNOWN_ITEM", self.codes(d))

    def test_decided_retention_is_reported(self):
        d = self.mutated()
        d["retention"]["classes"][0]["proposed_retention"] = "P7Y"
        self.assertIn("RETENTION_NOT_UNDECIDED", self.codes(d))

    def test_bad_decision_owner_is_reported(self):
        d = self.mutated()
        d["retention"]["classes"][0]["decision_owner"] = "NOBODY"
        self.assertIn("BAD_ENUM", self.codes(d))

    def test_memory_only_driver_cannot_claim_verified_status(self):
        d = self.mutated()
        target = next(dr for c in d["retention"]["classes"] for dr in c["candidate_drivers"]
                      if dr["reading"] != "PRIMARY_TEXT_READ")
        target["status"] = "VERIFIED_FROM_PRIMARY"
        self.assertIn("DRIVER_STATUS_MISMATCH", self.codes(d))

    def test_unknown_source_in_driver_is_reported(self):
        d = self.mutated()
        target = next(c for c in d["retention"]["classes"] if c["candidate_drivers"])
        target["candidate_drivers"][0]["source_id"] = "S-nowhere"
        self.assertIn("UNKNOWN_SOURCE", self.codes(d))

    def test_primary_read_without_date_is_reported(self):
        d = self.mutated()
        target = next(s for s in d["sources"] if s["reading"] == "MEMORY_ONLY")
        target["reading"] = "PRIMARY_TEXT_READ"
        target["checked_on"] = None
        self.assertIn("SOURCE_DATE_MISSING", self.codes(d))

    def test_memory_only_with_check_date_is_reported(self):
        d = self.mutated()
        target = next(s for s in d["sources"] if s["reading"] == "MEMORY_ONLY")
        target["checked_on"] = "2026-12-07"
        self.assertIn("SOURCE_DATE_UNEXPECTED", self.codes(d))

    def test_flow_with_unknown_item_is_reported(self):
        d = self.mutated()
        d["inventory"]["flows"][0]["item_ids"].append("DI-999")
        self.assertIn("UNKNOWN_ITEM", self.codes(d))

    def test_true_claim_is_reported(self):
        for key in rm.CLAIM_KEYS:
            d = self.mutated()
            d["pack"]["claims"][key] = True
            self.assertIn("CLAIM_TRUE", self.codes(d), key)

    def test_wrong_status_is_reported(self):
        d = self.mutated()
        d["pack"]["status"] = "DONE"
        self.assertIn("BAD_STATUS", self.codes(d))

    def test_float_is_reported(self):
        d = self.mutated()
        d["retention"]["classes"][0]["retention_days"] = 365.0  # not money
        self.assertIn("FLOAT_FOUND", self.codes(d))

    def test_forbidden_words_are_reported(self):
        for word in ("approved", "verified", "certified", "compliant", "filing-ready", "production-ready"):
            d = self.mutated()
            d["documents"]["SPEC.md"] += "\nThis is %s.\n" % word
            self.assertIn("FORBIDDEN_WORD", self.codes(d), word)

    def test_claim_key_names_and_status_word_do_not_trigger_forbidden_scan(self):
        self.assertNotIn("FORBIDDEN_WORD", self.codes(self.p))

    def test_excerpt_reading_is_accepted_but_cannot_claim_verified_status(self):
        d = self.mutated()
        d["sources"].append({"id": "S-x", "citation": "x", "url": None, "kind": "OFFICIAL_PAGE",
                             "reading": "EXCERPT", "checked_on": "2026-12-09", "note": "x"})
        self.assertEqual(self.run_validate(d), [])
        target = next(dr for c in d["retention"]["classes"] for dr in c["candidate_drivers"])
        target.update(source_id="S-x", reading="EXCERPT", status="VERIFIED_FROM_PRIMARY")
        self.assertIn("DRIVER_STATUS_MISMATCH", self.codes(d))

    def test_legal_sources_that_were_read_carry_a_url_and_a_date(self):
        for s in self.p["sources"]:
            if s["kind"] in ("STATUTE", "RULE", "NOTIFICATION") and s["reading"] != "MEMORY_ONLY":
                self.assertTrue(s["url"], s["id"])
                self.assertTrue(s["checked_on"], s["id"])

    def test_reading_levels_of_the_three_legal_texts(self):
        by_id = {s["id"]: s for s in self.p["sources"]}
        self.assertEqual(by_id["S-dpdp-act-2023"]["reading"], "PRIMARY_TEXT_READ")
        self.assertEqual(by_id["S-dpdp-rules-2025"]["reading"], "SECONDARY_SOURCE")
        self.assertEqual(by_id["S-certin-directions-2022"]["reading"], "SECONDARY_SOURCE")

    def test_inventory_still_has_no_code_observation_fields(self):
        for it in self.p["inventory"]["items"]:
            self.assertNotIn("code_evidence", it)
            self.assertNotEqual(it["basis"], "OBSERVED_IN_CODE")

    def test_loader_rejects_duplicate_keys(self):
        with self.assertRaises(ValueError):
            rm.loads_strict('{"a": 1, "a": 2}')
        with self.assertRaises(ValueError):
            rm.loads_strict('{"outer": {"k": 1, "k": 2}}')
        self.assertEqual(rm.loads_strict('{"a": 1, "b": [{"c": 2}]}'), {"a": 1, "b": [{"c": 2}]})

    # ---- property test, fixed seed (STANDARDS s6)
    def test_random_single_corruptions_are_always_detected(self):
        rng = random.Random(20261206)
        corruptions = [("purposes", ["P-NOPE"]), ("purposes", []), ("retention_ref", "RS-99"), ("basis", "GUESS"),
                       ("sensitivity_class", "S9"), ("storage", ["SOMEWHERE"]), ("visible_to", ["EVERYONE"])]
        count = len(self.p["inventory"]["items"])
        for _ in range(60):
            d = self.mutated()
            idx = rng.randrange(count)
            field, value = corruptions[rng.randrange(len(corruptions))]
            d["inventory"]["items"][idx][field] = copy.deepcopy(value)
            self.assertTrue(self.run_validate(d), (idx, field))

    def test_oq_heading_parser(self):
        self.assertEqual(rm.oq_ids_from_markdown("## OQ-001\nx\n## OQ-002  \ny\n## OQ-12\n"), {"OQ-001", "OQ-002"})


if __name__ == "__main__":
    unittest.main()
