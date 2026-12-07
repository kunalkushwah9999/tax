#!/usr/bin/env python3
"""Differential and corpus tests for the ITR form-applicability guide.

Compares the Java service logic with the separate Python verifier, checks the reviewer-case file and proves that the
reviewer tooling never creates an approval. This is engineering verification only. It is not independent tax or CA review.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import review_forms  # noqa: E402
import verifier  # noqa: E402

APP = HERE.parent / "startup_app"
CASES = HERE / "reviewer_cases_v1.json"
COUNTS = {"valid": 0, "invalid": 0, "scope_pairs": 0}


def java_classpath() -> str:
    explicit = os.environ.get("ITR_FORMS_CLASSPATH")
    if explicit:
        return explicit
    build = APP / "build"
    libs = [HERE.parent / "java_result_safety/build/tax-result-safety-0.1.4.jar", HERE.parent / "tax_engine/build/tax-planner-workbench-0.1.0.jar",
            HERE.parent / "local_app/build/tax-preparation-local-demo-0.4.0.jar"]
    return os.pathsep.join([str(build / "test-classes"), str(build / "classes"), str(APP / "src/main/resources"), *map(str, libs)])


def run_java(lines: list[str]) -> list[dict]:
    done = subprocess.run(["java", "--add-modules", "jdk.httpserver", "-cp", java_classpath(), "com.taxplatform.startup.FormEligibilityCli"],
                          input="".join(line + "\n" for line in lines), capture_output=True, text=True, encoding="utf-8", check=True)
    replies = done.stdout.splitlines()
    if len(replies) != len(lines):
        raise AssertionError(f"expected {len(lines)} replies, got {len(replies)}")
    return [json.loads(r) for r in replies]


def baseline(**overrides) -> dict:
    facts = dict(individual="YES", residency="ROR", income_above_50_lakh="NO", business_profession="NONE", capital_gains="NONE",
                 losses_carried="NO", house_property="NONE", agricultural_income="NONE", winnings="NO", virtual_digital_assets="NO",
                 foreign_assets="NO", foreign_income="NO", foreign_tax_relief="NO", director="NO", unlisted_equity="NO",
                 esop_deferred_tax="NO", tds_194n="NO")
    facts.update(overrides)
    return facts


def compare(test: unittest.TestCase, facts_list: list[dict]) -> None:
    replies = run_java([json.dumps(f) for f in facts_list])
    for facts, reply in zip(facts_list, replies):
        test.assertTrue(reply["ok"], (facts, reply))
        result = reply["result"]
        expected = verifier.evaluate(facts)
        actual = verifier.normalise_service_output(result)
        test.assertEqual(actual, expected, verifier.describe_difference(actual, expected) + " for " + json.dumps(facts))
        test.assertIs(result["stored"], False)
        for flag in ("filing_available", "tax_values_released", "ca_required_determined", "statutory_form_eligibility_approved"):
            test.assertIs(result[flag], False)
        test.assertIs(result["official_instruction_check_required"], True)
        test.assertEqual(result["facts"], facts)
    COUNTS["valid"] += len(facts_list)


def deviations(base: dict) -> list[tuple[str, str]]:
    return [(fact, value) for fact, allowed in verifier.DOMAIN.items() for value in (*allowed, verifier.UNKNOWN) if value != base[fact]]


class Differential(unittest.TestCase):
    def test_01_baselines_singles_and_all_pairs_match_the_verifier(self):
        facts_list = []
        for base in (baseline(), baseline(business_profession="PRESUMPTIVE_ONLY"), baseline(business_profession="REGULAR_OR_OTHER", residency="NON_RESIDENT")):
            facts_list.append(base)
            devs = deviations(base)
            for first, second in itertools.combinations(devs, 2):
                if first[0] == second[0]:
                    continue
                facts_list.append({**base, first[0]: first[1], second[0]: second[1]})
            facts_list += [{**base, fact: value} for fact, value in devs]
        self.assertGreater(len(facts_list), 2300)
        compare(self, facts_list)

    def test_02_forty_thousand_seeded_random_declarations_match_the_verifier(self):
        rng = random.Random(20261108)
        facts_list = []
        for _ in range(40000):
            facts = {}
            for fact, allowed in verifier.DOMAIN.items():
                facts[fact] = verifier.UNKNOWN if rng.randrange(8) == 0 else rng.choice(allowed)
            facts_list.append(facts)
        compare(self, facts_list)

    def test_03_sparse_declarations_with_many_unknowns_match_the_verifier(self):
        rng = random.Random(7)
        facts_list = []
        for _ in range(10000):
            facts = {fact: verifier.UNKNOWN for fact in verifier.DOMAIN}
            for fact in rng.sample(list(verifier.DOMAIN), rng.randrange(0, 6)):
                facts[fact] = rng.choice(verifier.DOMAIN[fact])
            facts_list.append(facts)
        compare(self, facts_list)

    def test_04_invalid_shapes_and_values_are_rejected_with_identical_codes(self):
        base = baseline()
        cases, expected = [], []

        def add(raw: str, code: str):
            cases.append(raw)
            expected.append(code)

        for fact in base:
            missing = {k: v for k, v in base.items() if k != fact}
            add(json.dumps(missing), "FORM_FACTS_REQUIRED")
            for bad in (True, False, 0, 1, None, [], {}, "yes", "Yes", " YES", "YES ", "", "MAYBE", "NONE" if fact not in ("business_profession", "capital_gains", "house_property", "agricultural_income") else "X"):
                add(json.dumps({**base, fact: bad}), "FORM_FACT_VALUE_INVALID")
        add(json.dumps({**base, "tax_approved": "YES"}), "FORM_FACTS_REQUIRED")
        add(json.dumps({**base, "Individual": "YES"}), "FORM_FACTS_REQUIRED")
        add("{}", "FORM_FACTS_REQUIRED")
        for raw in ("[]", '"YES"', "123", "null", "true", "", "{", "{\"a\":1.5}", '{"individual":"YES","individual":"NO"}', "not json", "{\"individual\":\"\\ud800\"}"):
            add(raw, "INVALID_REQUEST")
        replies = run_java(cases)
        for raw, code, reply in zip(cases, expected, replies):
            self.assertFalse(reply["ok"], raw)
            self.assertEqual(reply["error"], code, raw)
        for raw, code in zip(cases, expected):
            try:
                value = json.loads(raw)
            except ValueError:
                continue
            if isinstance(value, dict) and len(value) == len(base) + 0 and set(value) == set(base):
                with self.assertRaises(verifier.Rejected) as caught:
                    verifier.validate(value)
                self.assertEqual(caught.exception.code, code)
        COUNTS["invalid"] += len(cases)

    def test_15_scope_answers_against_form_declarations_match_the_verifier(self):
        """Every scope question and answer against every combination of the declarations it is linked to (everything else
        unknown), then seeded random full sets of both. The verifier's table is written the opposite way round from the engine's."""
        unknown_facts = {fact: verifier.UNKNOWN for fact in verifier.DOMAIN}
        unknown_scope = {question: verifier.UNKNOWN for question in verifier.SCOPE_QUESTIONS}
        pairs = []
        for question, by_answer in verifier.SCOPE_CONTRADICTIONS:
            linked = sorted({fact for _, condition in by_answer.values() for fact in condition})
            options = [(verifier.UNKNOWN, *verifier.DOMAIN[fact]) for fact in linked]
            for answer in ("YES", "NO", verifier.UNKNOWN):
                for combination in itertools.product(*options):
                    pairs.append(({**unknown_scope, question: answer}, {**unknown_facts, **dict(zip(linked, combination))}))
        for question in verifier.SCOPE_QUESTIONS:
            if question not in dict(verifier.SCOPE_CONTRADICTIONS):
                for answer in ("YES", "NO"):
                    pairs.append(({**unknown_scope, question: answer}, baseline(business_profession="REGULAR_OR_OTHER", capital_gains="OTHER")))
        rng = random.Random(20261111)
        for _ in range(8000):
            scope = {question: rng.choice(("YES", "NO", verifier.UNKNOWN)) for question in verifier.SCOPE_QUESTIONS}
            facts = {fact: verifier.UNKNOWN if rng.randrange(8) == 0 else rng.choice(allowed) for fact, allowed in verifier.DOMAIN.items()}
            pairs.append((scope, facts))
        self.assertGreater(len(pairs), 30000)
        replies = run_java([json.dumps({"scope_answers": scope, "facts": facts}) for scope, facts in pairs])
        reported = 0
        for (scope, facts), reply in zip(pairs, replies):
            self.assertTrue(reply["ok"], (scope, facts, reply))
            actual = [{key: item[key] for key in ("scope_question", "scope_answer", "form_facts")} for item in reply["conflicts"]]
            self.assertEqual(actual, verifier.scope_conflicts(scope, facts), json.dumps({"scope": scope, "facts": facts}))
            for item in reply["conflicts"]:
                self.assertEqual(item["code"], "SCOPE_FORM_CONFLICT")
                self.assertTrue(item["message"].startswith("The ITR scope answer is " + item["scope_answer"].capitalize() + ' to "'), item["message"])
                self.assertNotIn('."', item["message"])
                self.assertTrue(item["message"].endswith("."), item["message"])
            reported += len(actual)
        self.assertGreater(reported, 1000)
        COUNTS["scope_pairs"] += len(pairs)

    def test_05_every_reviewer_case_evaluates_and_matches_the_verifier(self):
        doc = review_forms.load(CASES)
        compare(self, [c["facts"] for c in doc["cases"]])


class ReviewerCorpus(unittest.TestCase):
    def setUp(self):
        self.doc = review_forms.load(CASES)

    def test_06_corpus_structure_and_blank_expectations(self):
        self.assertEqual(review_forms.structure_problems(self.doc), [])
        self.assertEqual(self.doc["case_count"], 12)
        self.assertEqual(self.doc["approved_case_count"], 0)
        self.assertEqual(self.doc["release_status"], "BLOCKED_PENDING_INDEPENDENT_EXPECTATIONS")
        for case in self.doc["cases"]:
            self.assertTrue(all(v is None for v in case["expected"].values()), case["case_id"])
            self.assertEqual(case["review"]["decision"], "PENDING")
            self.assertTrue(all(case["review"][k] is None for k in ("method", "evidence_id", "reference_version", "reviewer", "reviewed_on", "independent_of_engine_output")))
            self.assertTrue(case["synthetic"])
            self.assertEqual(set(case), {"case_id", "title", "persona", "synthetic", "facts", "topic", "reviewer_question", "expected", "review"})
        self.assertEqual(len({json.dumps(c["facts"], sort_keys=True) for c in self.doc["cases"]}), 12)

    def test_07_cases_do_not_leak_engine_answers(self):
        text = CASES.read_text(encoding="utf-8")
        for leak in ("SUGGESTED", "POSSIBLY_WITHIN", "NEEDS_INFORMATION", "UNDETERMINED", "Expected to", "STARTER"):
            self.assertNotIn(leak, text)
        for case in self.doc["cases"]:
            words = " ".join(str(case[k] or "") for k in ("title", "persona", "topic", "reviewer_question")).lower()
            for hint in ("should file", "must file", "must use", "expected", "eligible", "blocked", "is a bar", "not allowed", "needs itr", "move"):
                self.assertNotIn(hint, words, case["case_id"])

    def test_08_cases_cover_the_declared_rule_areas(self):
        facts = [c["facts"] for c in self.doc["cases"]]
        self.assertTrue(any(f["house_property"] == "TWO" for f in facts))
        self.assertTrue(any(f["capital_gains"] == "LTCG_112A_WITHIN_LIMIT" and f["business_profession"] == "NONE" for f in facts))
        self.assertTrue(any(f["capital_gains"] == "LTCG_112A_WITHIN_LIMIT" and f["business_profession"] == "PRESUMPTIVE_ONLY" for f in facts))
        self.assertTrue(any(f["capital_gains"] == "OTHER" for f in facts))
        self.assertTrue(any(f["agricultural_income"] == "UP_TO_5000" for f in facts))
        self.assertTrue(any(f["director"] == "YES" for f in facts))
        self.assertTrue(any(f["residency"] == "NON_RESIDENT" for f in facts))
        self.assertTrue(any(f["foreign_assets"] == "YES" for f in facts))
        self.assertTrue(any(f["business_profession"] == "PRESUMPTIVE_ONLY" and f["capital_gains"] == "NONE" for f in facts))
        self.assertTrue(any(f["business_profession"] == "REGULAR_OR_OTHER" for f in facts))
        self.assertTrue(any(f["income_above_50_lakh"] == "YES" for f in facts))

    def run_check(self, path: Path) -> tuple[int, dict]:
        done = subprocess.run([sys.executable, "-I", str(HERE / "review_forms.py"), "check", "--cases", str(path)], capture_output=True, text=True,
                              env={**os.environ, "ITR_FORMS_CLASSPATH": java_classpath()})
        return done.returncode, json.loads(done.stdout)

    def fixture(self, directory: str, mutate) -> Path:
        doc = copy.deepcopy(self.doc)
        mutate(doc)
        path = Path(directory) / "cases.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    @staticmethod
    def complete(case: dict, statuses: dict, attested: bool = True) -> None:
        case["expected"].update({**{f: statuses[f] for f in review_forms.FORMS}, "form_to_file": statuses["file"], "notes": "TEST FIXTURE ONLY"})
        case["review"].update({"method": "TEST_FIXTURE", "evidence_id": "TEST_FIXTURE_NOT_EVIDENCE", "reference_version": "TEST", "reviewer": "TEST_FIXTURE_NOT_A_REVIEWER",
                               "reviewed_on": "2026-11-08", "independent_of_engine_output": attested, "decision": "APPROVED"})

    def test_09_shipped_file_counts_zero_approvals(self):
        code, report = self.run_check(CASES)
        self.assertEqual(code, 0)
        self.assertEqual(report["approved_references"], 0)
        self.assertFalse(report["independent_review_complete"])
        self.assertEqual(report["engine_source"], "JAVA_SERVICE_LOGIC")
        self.assertEqual(report["problems"], [])

    def test_10_tool_refuses_decisions_without_complete_human_records(self):
        with tempfile.TemporaryDirectory() as directory:
            code, report = self.run_check(self.fixture(directory, lambda d: d["cases"][0]["review"].update(decision="APPROVED")))
            self.assertEqual(code, 1)
            self.assertIn("INCOMPLETE_APPROVAL", report["problems"])
            self.assertEqual(report["approved_references"], 0)
            statuses = {"ITR-1": "ELIGIBLE", "ITR-2": "ELIGIBLE", "ITR-3": "NOT_ELIGIBLE", "ITR-4": "NOT_ELIGIBLE", "file": "ITR-1"}
            code, report = self.run_check(self.fixture(directory, lambda d: self.complete(d["cases"][0], statuses, attested=False)))
            self.assertEqual(code, 1)
            self.assertIn("INDEPENDENCE_NOT_ATTESTED", report["incomplete_approvals"][0]["gaps"])
            for key in ("reviewer", "evidence_id", "reference_version", "reviewed_on"):
                def blank(d, key=key):
                    self.complete(d["cases"][0], statuses)
                    d["cases"][0]["review"][key] = None
                code, report = self.run_check(self.fixture(directory, blank))
                self.assertEqual(code, 1, key)
                self.assertEqual(report["approved_references"], 0)

    def test_11_approvals_are_counted_only_when_file_count_and_records_agree(self):
        statuses = {"ITR-1": "ELIGIBLE", "ITR-2": "ELIGIBLE", "ITR-3": "NOT_ELIGIBLE", "ITR-4": "NOT_ELIGIBLE", "file": "ITR-1"}
        with tempfile.TemporaryDirectory() as directory:
            code, report = self.run_check(self.fixture(directory, lambda d: self.complete(d["cases"][0], statuses)))
            self.assertEqual(code, 1)
            self.assertTrue(any(p.startswith("APPROVED_COUNT_MISMATCH") for p in report["problems"]))

            def agree(d):
                self.complete(d["cases"][0], statuses)
                d["approved_case_count"] = 1
            code, report = self.run_check(self.fixture(directory, agree))
            self.assertEqual((code, report["approved_references"], report["engine_agrees_on_approved"]), (0, 1, 1))
            self.assertFalse(report["independent_review_complete"])

            def disagree(d):
                self.complete(d["cases"][0], {**statuses, "ITR-2": "NOT_ELIGIBLE"})
                d["approved_case_count"] = 1
            code, report = self.run_check(self.fixture(directory, disagree))
            self.assertEqual((code, report["approved_references"], report["engine_agrees_on_approved"]), (0, 1, 0))
            self.assertEqual(report["engine_disagreements"][0]["case"], "F01")
            self.assertFalse(report["independent_review_complete"])

            def tampered(d):
                d["approved_case_count"] = 12
            code, report = self.run_check(self.fixture(directory, tampered))
            self.assertEqual(code, 1)
            self.assertTrue(any(p.startswith("APPROVED_COUNT_MISMATCH") for p in report["problems"]))

    def test_12_packet_has_inputs_only_and_blank_cells(self):
        with tempfile.TemporaryDirectory() as directory:
            done = subprocess.run([sys.executable, "-I", str(HERE / "review_forms.py"), "packet", "--out", directory], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            text = (Path(directory) / "reviewer_packet.md").read_text(encoding="utf-8")
            for case in self.doc["cases"]:
                self.assertIn(case["case_id"] + ": " + case["title"], text)
                self.assertIn(case["persona"], text)
            for leak in ("SUGGESTED", "POSSIBLY_WITHIN", "NEEDS_INFORMATION", "UNDETERMINED", "starter", "TaxDesk output suggests"):
                self.assertNotIn(leak, text)
            rows = list(csv.reader(io.StringIO((Path(directory) / "reviewer_expectations.csv").read_text(encoding="utf-8"))))
            self.assertEqual(rows[0], review_forms.CSV_COLUMNS)
            self.assertEqual(len(rows), 13)
            for row in rows[1:]:
                self.assertEqual([c for c in row[1:-1] if c], [])
                self.assertEqual(row[-1], "PENDING")

    def test_13_csv_import_never_overwrites_and_counts_only_complete_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            packet = Path(directory) / "packet"
            subprocess.run([sys.executable, "-I", str(HERE / "review_forms.py"), "packet", "--out", str(packet)], check=True, capture_output=True)
            rows = list(csv.reader(io.StringIO((packet / "reviewer_expectations.csv").read_text(encoding="utf-8"))))
            header = rows[0]
            filled = Path(directory) / "filled.csv"
            with filled.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(header)
                first = dict(zip(header, rows[1]))
                first.update({"ITR-1": "ELIGIBLE", "ITR-2": "ELIGIBLE", "ITR-3": "NOT_ELIGIBLE", "ITR-4": "NOT_ELIGIBLE", "form_to_file": "ITR-1", "notes": "TEST FIXTURE ONLY",
                              "reviewer": "TEST_FIXTURE_NOT_A_REVIEWER", "reviewed_on": "2026-11-08", "evidence_id": "TEST_FIXTURE_NOT_EVIDENCE", "reference_version": "TEST",
                              "independent_of_engine_output": "TRUE", "decision": "APPROVED"})
                writer.writerow([first[c] for c in header])
                second = dict(zip(header, rows[2]))
                second.update({"ITR-1": "ELIGIBLE", "decision": "APPROVED"})
                writer.writerow([second[c] for c in header])
                for row in rows[3:]:
                    writer.writerow(row)
            target = Path(directory) / "reviewed.json"
            done = subprocess.run([sys.executable, "-I", str(HERE / "review_forms.py"), "import", str(filled), "--out", str(target)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            imported = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(imported["approved_case_count"], 1)
            self.assertEqual(imported["cases"][1]["review"]["decision"], "APPROVED")
            code, report = self.run_check(target)
            self.assertEqual(code, 1)
            self.assertEqual([c["case"] for c in report["incomplete_approvals"]], ["F02"])
            refused = subprocess.run([sys.executable, "-I", str(HERE / "review_forms.py"), "import", str(filled), "--out", str(CASES), "--replace"], capture_output=True, text=True)
            self.assertEqual(refused.returncode, 1)
            self.assertIn("REFUSING_TO_OVERWRITE", refused.stdout)
            self.assertEqual(review_forms.load(CASES)["approved_case_count"], 0)

    def test_14_verifier_table_is_internally_consistent(self):
        for form, tolerated in verifier.TOLERATES.items():
            for fact, values in tolerated.items():
                self.assertTrue(values <= set(verifier.DOMAIN[fact]), (form, fact))
        self.assertEqual(set(verifier.TOLERATES["ITR-1"]), set(verifier.DOMAIN))
        # Section 194N is a bar to ITR-1 only: the notified ITR-4 form and the portal overview do not list it for ITR-4.
        self.assertEqual(set(verifier.TOLERATES["ITR-4"]), set(verifier.DOMAIN) - {"tds_194n"})
        self.assertEqual(set(verifier.TOLERATES["ITR-2"]), {"individual", "business_profession"})
        self.assertEqual(set(verifier.TOLERATES["ITR-3"]), {"individual", "business_profession"})
        self.assertEqual(len(verifier.DOMAIN), 17)
        self.assertEqual(self.readme_table(), {form: {fact: set(values) for fact, values in verifier.TOLERATES[form].items()} for form in verifier.FORMS},
                         "README rule table and verifier.TOLERATES must say the same thing")

    @staticmethod
    def readme_table() -> dict:
        """Parses the plain-language rule table in README.md: columns are ITR-1, ITR-4, ITR-2, ITR-3."""
        order = ("ITR-1", "ITR-4", "ITR-2", "ITR-3")
        parsed: dict = {form: {} for form in order}
        for line in (HERE / "README.md").read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 6 and cells[0].startswith("`") and cells[0].endswith("`"):
                for form, cell in zip(order, cells[2:]):
                    if cell != "any":
                        parsed[form][cells[0].strip("`")] = {v.strip().strip("`") for v in cell.split(",")}
        return parsed


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    jar = APP / "build/tax-platform-startup-5.5.0.jar"
    sources = {"../itr_forms/" + n: hashlib.sha256((HERE / n).read_bytes()).hexdigest() for n in ("verifier.py", "review_forms.py", "test_forms.py", "reviewer_cases_v1.json")}
    sources.update({"src/main/java/com/taxplatform/startup/FormEligibility.java": hashlib.sha256((APP / "src/main/java/com/taxplatform/startup/FormEligibility.java").read_bytes()).hexdigest(),
                    "src/test/java/com/taxplatform/startup/FormEligibilityCli.java": hashlib.sha256((APP / "src/test/java/com/taxplatform/startup/FormEligibilityCli.java").read_bytes()).hexdigest()})
    report = {"form_differential_groups": result.testsRun, "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped),
              "valid_inputs_compared": COUNTS["valid"], "invalid_inputs_compared": COUNTS["invalid"], "scope_declaration_pairs_compared": COUNTS["scope_pairs"],
              "jar_sha256": hashlib.sha256(jar.read_bytes()).hexdigest() if jar.is_file() else "NO_JAR_BUILT",
              "independent_tax_approval": False, "reviewer_cases_approved": 0, "synthetic_data_only": True, "test_sources": sources}
    (APP / "build").mkdir(exist_ok=True)
    (APP / "build/form_differential_test_results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "test_sources"}))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
