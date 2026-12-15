"""Comprehensive test suite for PACK_MANIFEST_V1 including live disk tamper checks (stdlib only)."""

from __future__ import annotations

import copy
import hashlib
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as pm


class TestPackManifestV1(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.vdir = PACK_DIR / "examples" / "valid"
        self.idir = PACK_DIR / "examples" / "invalid"
        self.v01 = json.loads((self.vdir / "V01_full_adr012_pipeline.json").read_text(encoding="utf-8"))

    def test_all_valid_examples_and_projections(self) -> None:
        files = sorted(self.vdir.glob("*.json"))
        self.assertGreaterEqual(len(files), 12)
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, errors, summary = pm.validate_json(raw)
                self.assertTrue(ok, msg=f"{fp.name}: {errors}")
                env = pm.run_json(raw)
                self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
                self.assertTrue(env["results"]["valid"])
                for k, v in env["results"]["claims"].items():
                    self.assertIs(v, False, msg=k)

                doc = json.loads(raw.decode("utf-8"))
                oas_refs = pm.to_openapi_pack_manifest(doc)
                self.assertEqual(len(oas_refs), len(doc["pipeline"]))
                for item in oas_refs:
                    self.assertEqual(set(item.keys()), {"pack_id", "pack_version"})
                cr_refs = pm.to_compute_result_manifest(doc)
                self.assertEqual(len(cr_refs), len(doc["pipeline"]))
                for item in cr_refs:
                    self.assertEqual(set(item.keys()), {"pack_id", "pack_version", "manifest_sha256"})

    def test_all_invalid_examples(self) -> None:
        files = sorted(self.idir.glob("*.json"))
        self.assertGreaterEqual(len(files), 18)
        expected = {
            "I01_swapped_dedvia_before_setoff.json": "ADR012_ORDER_VIOLATION",
            "I02_swapped_liability_before_dedvia.json": "ADR012_ORDER_VIOLATION",
            "I03_duplicate_singleton_stage_setoff.json": "DUPLICATE_STAGE",
            "I04_non_contiguous_order_index.json": "BAD_ORDER_INDEX",
            "I05_duplicate_pack_id.json": "DUPLICATE_PACK_ID",
            "I06_bundle_sha256_tamper.json": "BUNDLE_SHA256_MISMATCH",
            "I07_path_traversal_contract_dir.json": "PATH_TRAVERSAL",
            "I08_path_traversal_module.json": "PATH_TRAVERSAL",
            "I09_non_py_entrypoint_module.json": "INVALID_PATH",
            "I10_bad_entrypoint_fn.json": "BAD_ENTRYPOINT",
            "I11_period_mismatch_entry.json": "PERIOD_MISMATCH",
            "I12_bad_manifest_status.json": "BAD_STATUS",
            "I13_claim_non_bool_string.json": "CLAIM_FLAG_MUST_BE_FALSE",
            "I14_entry_claim_non_bool_int.json": "CLAIM_FLAG_MUST_BE_FALSE",
            "I15_bad_sha_upper_hex.json": "INVALID_SHA256",
            "I16_unknown_top_field.json": "UNKNOWN_FIELD",
            "I17_empty_contracts_array.json": "ARRAY_BOUNDS",
            "I18_bad_contract_version.json": "BAD_CONTRACT_VERSION",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, errors, _ = pm.validate_json(raw)
                self.assertFalse(ok, msg=f"{fp.name} unexpectedly passed")
                self.assertIn(expected[fp.name], {e["code"] for e in errors}, msg=errors)
                env = pm.run_json(raw)
                self.assertEqual(env["status"], "INPUT_REJECTED")

    def test_hand_derived_scenarios(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(scenarios), 12)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                raw = (PACK_DIR / sc["file"]).read_bytes()
                ok, errors, summary = pm.validate_json(raw)
                if sc["expect_valid"]:
                    self.assertTrue(ok, msg=errors)
                    self.assertEqual(summary["stages"], sc["expected_stages"])
                    doc = json.loads(raw.decode("utf-8"))
                    self.assertEqual(pm.compute_bundle_sha256(doc), doc["bundle_sha256"])
                else:
                    self.assertFalse(ok)
                    self.assertIn(sc["expected_code"], {e["code"] for e in errors})

    def test_temp_repo_binding_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pm_bind_") as tmp:
            root = Path(tmp)
            cdir = root / "rulepacks" / "_contracts" / "ICI_MINI"
            pdir = root / "rulepacks" / "MINI_PACK"
            cdir.mkdir(parents=True)
            pdir.mkdir(parents=True)

            def init_dir(d: Path, pack_meta: dict[str, object], extra_files: dict[str, bytes]) -> None:
                (d / "pack.json").write_text(json.dumps(pack_meta, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
                for name, data in extra_files.items():
                    (d / name).write_bytes(data)
                lines = []
                for f in sorted(x for x in d.iterdir() if x.name != "MANIFEST.sha256"):
                    digest = hashlib.sha256(f.read_bytes()).hexdigest()
                    lines.append(f"{digest}  {f.name}")
                (d / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

            claims_false = {k: False for k in pm.CLAIMS_KEYS}
            init_dir(cdir, {"id": "ICI_MINI", "version": "0.1.0", "claims": claims_false}, {"SPEC.md": b"# mini\n"})
            init_dir(
                pdir,
                {"pack_id": "MINI_PACK", "pack_version": "0.1.0", "claim_flags": claims_false},
                {"reference_model.py": b"def run(x):\n    return {}\n"},
            )

            c_entry = pm.build_entry_from_dir(root, "rulepacks/_contracts/ICI_MINI")
            p_entry = pm.build_entry_from_dir(
                root,
                "rulepacks/MINI_PACK",
                stage="SETOFF",
                order_index=0,
                entrypoint_module="reference_model.py",
                entrypoint_fn="run",
                contract_version="0.1",
            )
            doc = {
                "manifest_version": "1.0",
                "period": "FY2025-26",
                "assessment_year": "AY2026-27",
                "status": "DRAFT_UNAPPROVED",
                "claims": copy.deepcopy(claims_false),
                "contracts": [c_entry],
                "pipeline": [p_entry],
                "bundle_sha256": "0" * 64,
            }
            doc["bundle_sha256"] = pm.compute_bundle_sha256(doc)

            ok, errs = pm.verify_repo_bindings(doc, root)
            self.assertTrue(ok, msg=errs)

            # 1. Tamper entrypoint file without regenerating MANIFEST -> PINNED_FILE_HASH_MISMATCH & ENTRYPOINT_SHA256_MISMATCH
            (pdir / "reference_model.py").write_bytes(b"def run(x):\n    return {'evil': 1}\n")
            ok_t, errs_t = pm.verify_repo_bindings(doc, root)
            self.assertFalse(ok_t)
            codes_t = {e["code"] for e in errs_t}
            self.assertIn("PINNED_FILE_HASH_MISMATCH", codes_t)
            self.assertIn("ENTRYPOINT_SHA256_MISMATCH", codes_t)

            # Restore and verify unpinned extra disk file detection
            (pdir / "reference_model.py").write_bytes(b"def run(x):\n    return {}\n")
            (pdir / "sneaky.py").write_bytes(b"pass\n")
            ok_e, errs_e = pm.verify_repo_bindings(doc, root)
            self.assertFalse(ok_e)
            self.assertIn("UNPINNED_DISK_FILE", {e["code"] for e in errs_e})
            (pdir / "sneaky.py").unlink()

            # Tamper pack.json claim_flags without failing MANIFEST (rebuild manifest digest test)
            unsafe_claims = copy.deepcopy(claims_false)
            unsafe_claims["approved"] = not False
            init_dir(
                pdir,
                {"pack_id": "MINI_PACK", "pack_version": "0.1.0", "claim_flags": unsafe_claims},
                {"reference_model.py": b"def run(x):\n    return {}\n"},
            )
            doc["pipeline"][0] = pm.build_entry_from_dir(
                root,
                "rulepacks/MINI_PACK",
                stage="SETOFF",
                order_index=0,
                entrypoint_module="reference_model.py",
                entrypoint_fn="run",
            )
            doc["bundle_sha256"] = pm.compute_bundle_sha256(doc)
            ok_c, errs_c = pm.verify_repo_bindings(doc, root)
            self.assertFalse(ok_c)
            self.assertIn("PACK_CLAIM_UNSAFE", {e["code"] for e in errs_c})

    def test_hostile_json_and_python_inputs(self) -> None:
        vbytes = (self.vdir / "V01_full_adr012_pipeline.json").read_bytes()
        for label, payload, code in (
            ("bom", b"\xef\xbb\xbf" + vbytes, "BAD_JSON"),
            ("bad_utf8", b"\xff\xfe" + vbytes, "BAD_JSON"),
            ("trailing", vbytes + b"0", "BAD_JSON"),
            ("dup_key", b'{"manifest_version":"1.0","manifest_version":"1.0"}', "DUPLICATE_KEY"),
            ("json_float", vbytes.replace(b'"order_index": 0', b'"order_index": 0.5'), "BAD_NUMBER"),
            ("json_nan", b'{"x":NaN}', "BAD_NUMBER"),
            ("oversize", b" " * (pm.PARAMS["max_json_bytes"] + 1), "BODY_TOO_LARGE"),
            ("deep", '{"a":' * 18 + "1" + "}" * 18, "BAD_JSON"),
        ):
            with self.subTest(raw=label):
                ok, errs, _ = pm.validate_json(payload)
                self.assertFalse(ok)
                self.assertEqual(errs[0]["code"], code)

        def _mut(fn, *, rehash: bool = False):
            d = copy.deepcopy(self.v01)
            fn(d)
            if rehash and isinstance(d.get("contracts"), list) and isinstance(d.get("pipeline"), list):
                d["bundle_sha256"] = pm.compute_bundle_sha256(d)
            return d

        for label, cand in (
            ("python_float", _mut(lambda d: d.__setitem__("extra_float", float("1.5")))),  # not money
            ("claim_approved_true", _mut(lambda d: d["claims"].__setitem__("approved", True), rehash=True)),
            ("entry_claim_true", _mut(lambda d: d["pipeline"][0]["claims"].__setitem__("ca_reviewed", True), rehash=True)),
            ("missing_bundle_sha", _mut(lambda d: d.pop("bundle_sha256"))),
            ("bad_ay", _mut(lambda d: d.__setitem__("assessment_year", "AY2025-26"), rehash=True)),
            ("bad_period", _mut(lambda d: (d.__setitem__("period", "FY2024-25"), [e.__setitem__("period", "FY2024-25") for e in d["pipeline"]]), rehash=True)),
            ("bad_version", _mut(lambda d: d.__setitem__("manifest_version", "2.0"), rehash=True)),
            ("order_index_bool", _mut(lambda d: d["pipeline"][0].__setitem__("order_index", False), rehash=True)),
            ("sha_newline", _mut(lambda d: d.__setitem__("bundle_sha256", d["bundle_sha256"] + "\n"))),
            ("invalid_pack_id", _mut(lambda d: d["contracts"][0].__setitem__("pack_id", "bad"), rehash=True)),
            ("invalid_semver", _mut(lambda d: d["contracts"][0].__setitem__("pack_version", "v1"), rehash=True)),
            ("dup_pipeline_pack_id", _mut(lambda d: d["pipeline"][1].__setitem__("pack_id", "HPOS_FY2526"), rehash=True)),
            ("backslash_in_path", _mut(lambda d: d["contracts"][0].__setitem__("relative_dir", "rulepacks\\_contracts\\ICI_0_1"), rehash=True)),
        ):
            with self.subTest(py=label):
                ok, errs, _ = pm.validate(cand)
                self.assertFalse(ok, msg=f"{label} unexpectedly passed")

        bad_doc = copy.deepcopy(self.v01)
        bad_doc["bundle_sha256"] = "0" * 64
        with self.assertRaises(pm.InputError):
            pm.to_openapi_pack_manifest(bad_doc)
        with self.assertRaises(pm.InputError):
            pm.to_compute_result_manifest(bad_doc)

    def test_seeded_random_order_and_determinism(self) -> None:
        rng = random.Random(20261215)
        for trial in range(30):
            n_heads = rng.randint(1, 3)
            contracts = [copy.deepcopy(self.v01["contracts"][0])]
            pipeline = []
            for h in range(n_heads):
                entry = copy.deepcopy(self.v01["pipeline"][0])
                entry["pack_id"] = f"HEAD_{h}_FY2526"
                entry["order_index"] = len(pipeline)
                pipeline.append(entry)
            for idx, tmpl in enumerate(self.v01["pipeline"][1:]):
                if trial % 2 == 0 or idx < 2:
                    e = copy.deepcopy(tmpl)
                    e["order_index"] = len(pipeline)
                    pipeline.append(e)
            doc = copy.deepcopy(self.v01)
            doc["contracts"] = contracts
            doc["pipeline"] = pipeline
            doc["bundle_sha256"] = pm.compute_bundle_sha256(doc)
            ok1, e1, s1 = pm.validate(doc)
            ok2, e2, s2 = pm.validate(doc)
            self.assertTrue(ok1, msg=e1)
            self.assertEqual((ok1, e1, s1), (ok2, e2, s2))

            # Swap last two non-HEAD stages -> must fail ADR012_ORDER_VIOLATION
            if len(pipeline) >= n_heads + 2:
                bad = copy.deepcopy(doc)
                a, b = bad["pipeline"][-2], bad["pipeline"][-1]
                a["order_index"], b["order_index"] = b["order_index"], a["order_index"]
                bad["pipeline"][-2], bad["pipeline"][-1] = b, a
                bad["bundle_sha256"] = pm.compute_bundle_sha256(bad)
                ok_b, e_b, _ = pm.validate(bad)
                self.assertFalse(ok_b)
                self.assertIn("ADR012_ORDER_VIOLATION", {x["code"] for x in e_b})

    def test_live_repo_contracts_and_packs(self) -> None:
        repo_root = PACK_DIR.parent.parent.parent
        required_dirs = (
            "rulepacks/_contracts/ICI_0_1",
            "rulepacks/_contracts/RETURN_INPUT_V1",
            "rulepacks/_contracts/COMPUTE_RESULT_V1",
            "rulepacks/_contracts/ICI_0_1_1",
            "rulepacks/SETOFF_FY2526",
            "rulepacks/DEDVIA_FY2526",
        )
        if not all((repo_root / rd / "MANIFEST.sha256").is_file() for rd in required_dirs):
            self.skipTest("Full repo rulepacks not present inside isolated copy")

        claims_false = {k: False for k in pm.CLAIMS_KEYS}
        contracts = [
            pm.build_entry_from_dir(repo_root, "rulepacks/_contracts/ICI_0_1"),
            pm.build_entry_from_dir(repo_root, "rulepacks/_contracts/RETURN_INPUT_V1"),
            pm.build_entry_from_dir(repo_root, "rulepacks/_contracts/COMPUTE_RESULT_V1"),
            pm.build_entry_from_dir(repo_root, "rulepacks/_contracts/ICI_0_1_1"),
        ]
        pipeline = [
            pm.build_entry_from_dir(
                repo_root,
                "rulepacks/SETOFF_FY2526",
                stage="SETOFF",
                order_index=0,
                entrypoint_module="reference_model.py",
                entrypoint_fn="run",
                contract_version="0.1",
            ),
            pm.build_entry_from_dir(
                repo_root,
                "rulepacks/DEDVIA_FY2526",
                stage="DEDVIA",
                order_index=1,
                entrypoint_module="reference_model.py",
                entrypoint_fn="run",
                contract_version="0.1",
            ),
        ]
        doc = {
            "manifest_version": "1.0",
            "period": "FY2025-26",
            "assessment_year": "AY2026-27",
            "status": "DRAFT_UNAPPROVED",
            "claims": claims_false,
            "contracts": contracts,
            "pipeline": pipeline,
            "bundle_sha256": "0" * 64,
        }
        doc["bundle_sha256"] = pm.compute_bundle_sha256(doc)
        ok, bind_errs = pm.verify_repo_bindings(doc, repo_root)
        self.assertTrue(ok, msg=bind_errs)


if __name__ == "__main__":
    unittest.main()
