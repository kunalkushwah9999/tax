"""Tests for integration/engine/pack_intake.py and zero-code-change HEAD config wiring."""
from __future__ import annotations

import copy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from orchestrator import Orchestrator  # noqa: E402
from pack_intake import (  # noqa: E402
    ALLOWED_READING_LEVELS,
    STANDARD_HOSTILE_INPUTS,
    evaluate_pack,
    format_report_table,
)


def _snapshot_tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def _rewrite_manifest(pack_dir: Path) -> None:
    rels = sorted(
        p.relative_to(pack_dir).as_posix()
        for p in pack_dir.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.name != "MANIFEST.sha256"
    )
    entries = [
        f"{hashlib.sha256((pack_dir / rel).read_bytes()).hexdigest()}  {rel}"
        for rel in rels
    ]
    (pack_dir / "MANIFEST.sha256").write_bytes(("\n".join(entries) + "\n").encode("utf-8"))


class PackIntakeGateTests(unittest.TestCase):
    """Verify read-only pack_intake checks, hostile suite, table output, and config-only HEAD wiring."""

    def test_existing_complete_packs_pass_without_modification(self) -> None:
        self.assertGreaterEqual(len(STANDARD_HOSTILE_INPUTS), 10)
        for pid in ("SALEXEMP_FY2526", "ASSEMBLER_FY2526", "HPOS_FY2526", "LIABILITY_FY2526"):
            pdir = REPO_ROOT / "rulepacks" / pid
            before = _snapshot_tree(pdir)
            rep = evaluate_pack(pdir, repo_root=REPO_ROOT)
            after = _snapshot_tree(pdir)
            self.assertEqual(before, after, msg=f"pack_intake modified {pid}!")
            self.assertTrue(rep["overall_ok"], msg=format_report_table(rep))
            table = format_report_table(rep)
            self.assertIn("READING-LEVEL HISTOGRAM:", table)
            for lvl in ALLOWED_READING_LEVELS:
                self.assertIn(f"{lvl}=", table)

    def test_cli_table_and_json_output(self) -> None:
        p = subprocess.run(
            [sys.executable, "-I", "-B", str(ENGINE_DIR / "pack_intake.py"), str(REPO_ROOT / "rulepacks" / "SALEXEMP_FY2526")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p.returncode, 0, msg=p.stdout + p.stderr)
        self.assertIn("PACK INTAKE: SALEXEMP_FY2526 -> PASS", p.stdout)
        self.assertIn("READING-LEVEL HISTOGRAM:", p.stdout)

        pj = subprocess.run(
            [sys.executable, "-I", "-B", str(ENGINE_DIR / "pack_intake.py"), str(REPO_ROOT / "rulepacks" / "SALEXEMP_FY2526"), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(pj.returncode, 0)
        obj = json.loads(pj.stdout, parse_float=Decimal)
        self.assertTrue(obj["overall_ok"])
        self.assertEqual(len(obj["checks"]), 7)

    def test_gate_failures_on_mutated_temp_pack_copies(self) -> None:
        src_sal = REPO_ROOT / "rulepacks" / "SALEXEMP_FY2526"
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)

            def _clone(tag: str) -> Path:
                d = base / tag
                shutil.copytree(src_sal, d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
                return d

            # 01: Empty required file
            p = _clone("c01_empty")
            (p / "OPEN_QUESTIONS.md").write_bytes(b"")
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][0]["ok"])

            # 02: Empty examples/valid dir
            p = _clone("c02_no_valid")
            for f in (p / "examples" / "valid").glob("*.json"):
                f.unlink()
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][0]["ok"])

            # 03: Non-DRAFT status in pack.json
            p = _clone("c03_approved_status")
            pj = json.loads((p / "pack.json").read_text(encoding="utf-8"))
            pj["status"] = "APPROVED"
            (p / "pack.json").write_bytes(json.dumps(pj, indent=2).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][1]["ok"])

            # 04: Claim flag true in pack.json
            p = _clone("c04_claim_true")
            pj = json.loads((p / "pack.json").read_text(encoding="utf-8"))
            pj["claims"]["approved"] = True
            (p / "pack.json").write_bytes(json.dumps(pj, indent=2).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][1]["ok"])

            # 05: Duplicate JSON key in pack.json
            p = _clone("c05_dup_key")
            raw_pj = (p / "pack.json").read_text(encoding="utf-8")
            (p / "pack.json").write_bytes(raw_pj.replace('"kind": "RULES",', '"kind": "RULES", "kind": "RULES",', 1).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][1]["ok"])

            # 06: Float literal inside pack.json
            p = _clone("c06_json_float")
            raw_pj = (p / "pack.json").read_text(encoding="utf-8")
            (p / "pack.json").write_bytes(raw_pj.replace('"kind": "RULES",', '"kind": "RULES", "extra": 1.5,', 1).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][1]["ok"])

            # 07: CRLF inside MANIFEST.sha256
            p = _clone("c07_crlf_man")
            mraw = (p / "MANIFEST.sha256").read_bytes().replace(b"\n", b"\r\n")
            (p / "MANIFEST.sha256").write_bytes(mraw)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][2]["ok"])

            # 08: Tampered file digest mismatch in MANIFEST.sha256
            p = _clone("c08_digest_mismatch")
            (p / "SPEC.md").write_bytes((p / "SPEC.md").read_bytes() + b"\n# tampered\n")
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][2]["ok"])

            # 09: Unlisted extra file on disk fails reverse manifest check
            p = _clone("c09_unlisted")
            (p / "extra_unlisted.txt").write_text("stray", encoding="utf-8")
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][2]["ok"])

            # 10 & 23: Unsorted manifest entries
            p = _clone("c23_unsorted")
            mlines = (p / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines()
            (p / "MANIFEST.sha256").write_bytes(("\n".join(reversed(mlines)) + "\n").encode("utf-8"))
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][2]["ok"])

            # 11: Symlink check on MANIFEST.sha256 (mocked for unprivileged Windows hosts)
            p = _clone("c22_symlink")
            with mock.patch.object(Path, "is_symlink", autospec=True, side_effect=lambda self_p: self_p.name == "MANIFEST.sha256"):
                self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][2]["ok"])

            # 12: Missing Act 2025 citation
            p = _clone("c10_no_act2025")
            rj = json.loads((p / "rules.json").read_text(encoding="utf-8"))
            del rj[1]["legal_basis"]["ita_2025"]
            (p / "rules.json").write_bytes(json.dumps(rj, indent=2).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][3]["ok"])

            # 13: Bad reading level in rules.json (on unreferenced param)
            p = _clone("c11_bad_reading")
            rj = json.loads((p / "rules.json").read_text(encoding="utf-8"))
            rj[0]["parameters"]["supported_period"]["reading_level"] = "GUESSED_FROM_MEMORY"
            (p / "rules.json").write_bytes(json.dumps(rj, indent=2).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][3]["ok"])

            # 14: Bad reading level inside sources.json
            p = _clone("c12_bad_src_reading")
            sj = json.loads((p / "sources.json").read_text(encoding="utf-8"))
            src0 = sj[0] if isinstance(sj, list) else sj["sources"][0]
            src0["reading" if "reading" in src0 else "reading_level"] = "FAKE_LEVEL"
            (p / "sources.json").write_bytes(json.dumps(sj, indent=2).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][3]["ok"])

            # 15: Isolated network import in reference_model.py
            p = _clone("c13_net_import")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            (p / "reference_model.py").write_bytes(("import urllib.request\n" + rm).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][4]["ok"])

            # 16: Isolated eval() call in reference_model.py
            p = _clone("c14_eval_call")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            (p / "reference_model.py").write_bytes((rm + "\ndef _bad():\n    return eval('1')\n").encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][4]["ok"])

            # 17: Isolated bare float literal in reference_model.py
            p = _clone("c15_bare_float")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            (p / "reference_model.py").write_bytes((rm + "\n_LEAK = 1.5\n").encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][4]["ok"])

            # 18: Hostile None input returns CALCULATED_UNAPPROVED while invalid fixtures reject
            p = _clone("c16_hostile_calc")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            hook16 = (
                "\n_r16 = run\n"
                "def run(doc, params=None):\n"
                "    if doc is None:\n"
                "        return {'status': 'CALCULATED_UNAPPROVED', 'results': {}}\n"
                "    return _r16(doc, params)\n"
            )
            (p / "reference_model.py").write_bytes((rm + hook16).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][5]["ok"])

            # 19: Invalid fixture returns CALCULATED_UNAPPROVED while hostile passes
            p = _clone("c17_invalid_calc")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            hook17 = (
                "\n_r17 = run\n"
                "def run(doc, params=None):\n"
                "    if isinstance(doc, dict) and doc.get('period') == 'FY2024-25':\n"
                "        return {'status': 'CALCULATED_UNAPPROVED', 'results': {}}\n"
                "    return _r17(doc, params)\n"
            )
            (p / "reference_model.py").write_bytes((rm + hook17).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][5]["ok"])

            # 20: Hostile input raises uncaught exception instead of returning envelope
            p = _clone("c21_hostile_exc")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            (p / "reference_model.py").write_bytes((rm + '\ndef run(doc, params=None):\n    raise RuntimeError("boom")\n').encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][5]["ok"])

            # 21: Output emits invalid COMPUTE_RESULT_V1
            p = _clone("c18_bad_cr")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            hook18 = (
                "\n_r18 = run\n"
                "def run(doc, params=None):\n"
                "    out = _r18(doc, params)\n"
                "    if out.get('status') == 'CALCULATED_UNAPPROVED':\n"
                "        return {'compute_result_version': '1.0', 'status': 'APPROVED', 'bad': True}\n"
                "    return out\n"
            )
            (p / "reference_model.py").write_bytes((rm + hook18).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][6]["ok"])

            # 22: Output embeds invalid ICI 0.1 document
            p = _clone("c19_bad_ici")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            hook19 = (
                "\n_r19 = run\n"
                "def run(doc, params=None):\n"
                "    out = _r19(doc, params)\n"
                "    if out.get('status') == 'CALCULATED_UNAPPROVED':\n"
                "        out['results'] = {'ici_version': '0.1', 'bad': True}\n"
                "    return out\n"
            )
            (p / "reference_model.py").write_bytes((rm + hook19).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][6]["ok"])

            # 23: Runtime output leaks claims.approved = True
            p = _clone("c20_runtime_claim_true")
            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            hook20 = (
                "\n_r20 = run\n"
                "def run(doc, params=None):\n"
                "    out = _r20(doc, params)\n"
                "    if out.get('status') == 'CALCULATED_UNAPPROVED':\n"
                "        out['results']['claims']['approved'] = True\n"
                "    return out\n"
            )
            (p / "reference_model.py").write_bytes((rm + hook20).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][6]["ok"])

            # 24: Raw-text duplicate-key invalid fixture checked via run_json()
            # (validates when run_json rejects duplicate keys even though parsed dict would pass run(dict),
            # and fails if run_json wrongly computes CALCULATED_UNAPPROVED)
            p = _clone("c21_dup_key_run_json")
            inv_dup = sorted((p / "examples" / "invalid").glob("*.json"))[0]
            v01_txt = sorted((p / "examples" / "valid").glob("*.json"))[0].read_text(encoding="utf-8")
            dup_txt = v01_txt.replace('"period":', '"period": "FY2025-26", "period":', 1)
            inv_dup.write_bytes(dup_txt.encode("utf-8"))
            _rewrite_manifest(p)
            self.assertTrue(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][5]["ok"])

            rm = (p / "reference_model.py").read_text(encoding="utf-8")
            hook21 = (
                "\nimport json as _json21\n"
                "def run_json(raw, params=None):\n"
                "    return run(_json21.loads(raw.decode('utf-8')), params=params)\n"
            )
            (p / "reference_model.py").write_bytes((rm + hook21).encode("utf-8"))
            _rewrite_manifest(p)
            self.assertFalse(evaluate_pack(p, repo_root=REPO_ROOT)["checks"][5]["ok"])

    def test_plain_head_pack_config_only_registration_needs_zero_engine_code_edit(self) -> None:
        ign = shutil.ignore_patterns("__pycache__", "*.pyc")
        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            shutil.copytree(REPO_ROOT / "rulepacks", troot / "rulepacks", ignore=ign)
            shutil.copytree(REPO_ROOT / "integration", troot / "integration", ignore=ign)
            shutil.copytree(REPO_ROOT / "contrib", troot / "contrib", ignore=ign)

            dummy_dir = troot / "rulepacks" / "OSRC_TEST_FY2526"
            shutil.copytree(troot / "rulepacks" / "SALEXEMP_FY2526", dummy_dir, ignore=ign)
            pj = json.loads((dummy_dir / "pack.json").read_text(encoding="utf-8"))
            pj["id"] = "OSRC_TEST_FY2526"
            pj["owner"] = "DEV-05"
            (dummy_dir / "pack.json").write_bytes(json.dumps(pj, indent=2).encode("utf-8"))
            rm = (dummy_dir / "reference_model.py").read_text(encoding="utf-8").replace('"SALEXEMP_FY2526"', '"OSRC_TEST_FY2526"')
            (dummy_dir / "reference_model.py").write_bytes(rm.encode("utf-8"))
            _rewrite_manifest(dummy_dir)

            cfg_path = troot / "integration" / "engine" / "config.json"
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            old_pipe = list(cfg["pipeline"])
            head_items = [row for row in old_pipe if row["stage"] == "HEAD"]
            tail_items = [row for row in old_pipe if row["stage"] != "HEAD"]
            ins_idx = len(head_items)
            new_head = {"dir": "rulepacks/OSRC_TEST_FY2526", "stage": "HEAD", "order_index": ins_idx, "fn": "run", "contract_ver": "0.1"}
            cfg["pipeline"] = head_items + [new_head] + [
                {**row, "order_index": ins_idx + 1 + idx} for idx, row in enumerate(tail_items)
            ]
            cfg_path.write_bytes(json.dumps(cfg, indent=2).encode("utf-8"))

            self.assertTrue(evaluate_pack(dummy_dir, repo_root=troot)["overall_ok"])
            orch = Orchestrator(repo_root=troot, config=copy.deepcopy(cfg))
            self.assertEqual(len(orch.pack_ref_list), len(old_pipe) + 1)
            self.assertIn("OSRC_TEST_FY2526", [p["pack_id"] for p in orch.pack_ref_list])


if __name__ == "__main__":
    unittest.main()
