"""Tests for Z3 team governance artifacts (DOC_HYGIENE.patch, ADR-014_stack-decision.md, verify_team_docs.py)."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

TEAM_DIR = Path(__file__).resolve().parent
REPO_ROOT = TEAM_DIR.parent
if str(TEAM_DIR) not in sys.path:
    sys.path.insert(0, str(TEAM_DIR))

from verify_team_docs import (  # noqa: E402
    TARGET_PATCH_FILES,
    UnifiedPatchError,
    parse_and_apply_patch,
    run_gnu_patch_dry_run,
    verify_adr014,
    verify_patched_texts,
)


def _baseline_fixture_texts() -> dict[str, str]:
    if all((REPO_ROOT / r).is_file() for r in TARGET_PATCH_FILES):
        return {r: (REPO_ROOT / r).read_text(encoding="utf-8") for r in TARGET_PATCH_FILES}
    # Standalone synthetic fallback matching original hunk context when unzipped in empty dir
    return {}


class TeamDocsTests(unittest.TestCase):
    """Comprehensive verification for Z3 patch and ADR-014."""

    def test_01_adr014_valid_and_complete(self) -> None:
        adr = (TEAM_DIR / "ADR-014_stack-decision.md").read_text(encoding="utf-8")
        self.assertEqual(verify_adr014(adr), [])

    def test_02_adr014_rejects_missing_owner_risks_or_triggers(self) -> None:
        adr = (TEAM_DIR / "ADR-014_stack-decision.md").read_text(encoding="utf-8")
        self.assertTrue(verify_adr014(adr.replace("Founder", "Nobody")))
        self.assertTrue(verify_adr014(adr.replace("Horizontal", "Scaling").replace("horizontal", "scaling")))
        self.assertTrue(verify_adr014(adr.replace("SQLITE_BUSY", "LOCK_WAIT")))
        self.assertTrue(verify_adr014(adr.replace("deferred", "removed").replace("Defer", "Skip")))

    def test_03_adr014_rejects_capacity_or_approval_overclaims_and_cr(self) -> None:
        adr = (TEAM_DIR / "ADR-014_stack-decision.md").read_text(encoding="utf-8")
        self.assertTrue(verify_adr014(adr + "\nSystem supports " + "1000 users\n"))
        self.assertTrue(verify_adr014(adr + "\nCA " + "approved\n"))
        self.assertTrue(verify_adr014(adr.replace("\n", "\r\n")))

    def test_04_patch_file_lf_only_and_covers_all_four_targets(self) -> None:
        patch_path = TEAM_DIR / "DOC_HYGIENE.patch"
        raw = patch_path.read_bytes()
        self.assertNotIn(b"\r", raw)
        txt = raw.decode("utf-8")
        for target in TARGET_PATCH_FILES:
            self.assertIn(f"--- {target}\n", txt)
            self.assertIn(f"+++ {target}\n", txt)

    def test_05_patch_applies_cleanly_in_repo_and_passes_gnu_patch_dry_run(self) -> None:
        patch_path = TEAM_DIR / "DOC_HYGIENE.patch"
        patch_txt = patch_path.read_text(encoding="utf-8")
        originals = _baseline_fixture_texts()
        if originals:
            if verify_patched_texts(originals) == []:
                ok_rev, msg_rev = run_gnu_patch_dry_run(REPO_ROOT, patch_path)
                # Once applied by WP E04, forward dry-run no longer applies; confirm patched texts pass hygiene.
                self.assertFalse(ok_rev, msg=f"unexpected forward apply after E04: {msg_rev}")
            else:
                patched = parse_and_apply_patch(patch_txt, originals)
                self.assertEqual(verify_patched_texts(patched), [])
                ok, msg = run_gnu_patch_dry_run(REPO_ROOT, patch_path)
                self.assertTrue(ok, msg=f"gnu patch dry-run failed: {msg}")
        else:
            # Isolated unzip self-check: test stdlib parser/applier end-to-end on clean synthetic target set
            syn_orig = {
                "README.md": "# R\nOne founder (Kunal Kushwah) and nine AI developers via Drive.\n",
                "HANDOFF.md": "# H\nDEV-01 ... DEV-09 deliver to Drive.\n",
                "team/README.md": "# team/\nThis repository is **public**. Shared Drive.\n",
                "INTEGRATION_LOG.md": "# LOG\n- waiting (on Drive)\n",
            }
            syn_patch = (
                "--- README.md\n+++ README.md\n@@ -1,2 +1,2 @@\n # R\n"
                "-One founder (Kunal Kushwah) and nine AI developers via Drive.\n"
                "+One founder (Kunal Kushwah), 11 developers, neon/work, verify_delivery.py.\n"
                "--- HANDOFF.md\n+++ HANDOFF.md\n@@ -1,2 +1,2 @@\n # H\n"
                "-DEV-01 ... DEV-09 deliver to Drive.\n"
                "+11 developers on neon/work and zips via verify_delivery.py.\n"
                "--- team/README.md\n+++ team/README.md\n@@ -1,2 +1,2 @@\n # team/\n"
                "-This repository is **public**. Shared Drive.\n"
                "+This repository is **public**. 11-developer workflow on neon/work.\n"
                "--- INTEGRATION_LOG.md\n+++ INTEGRATION_LOG.md\n@@ -1,2 +1,2 @@\n # LOG\n"
                "-- waiting (on Drive)\n"
                "+- updated 11 developers on neon/work gated by verify_delivery.py\n"
            )
            patched = parse_and_apply_patch(syn_patch, syn_orig)
            self.assertEqual(verify_patched_texts(patched), [])

    def test_06_patch_parser_rejects_bad_headers_mismatches_cr_and_missing_target(self) -> None:
        base = {"README.md": "a\nb\n", "HANDOFF.md": "c\n", "team/README.md": "d\n", "INTEGRATION_LOG.md": "e\n"}
        good = (
            "--- README.md\n+++ README.md\n@@ -1,2 +1,2 @@\n a\n-b\n+B\n"
            "--- HANDOFF.md\n+++ HANDOFF.md\n@@ -1,1 +1,1 @@\n-c\n+C\n"
            "--- team/README.md\n+++ team/README.md\n@@ -1,1 +1,1 @@\n-d\n+D\n"
            "--- INTEGRATION_LOG.md\n+++ INTEGRATION_LOG.md\n@@ -1,1 +1,1 @@\n-e\n+E\n"
        )
        self.assertEqual(parse_and_apply_patch(good, base)["README.md"], "a\nB\n")
        cr_bad = good.replace("\n", "\r\n")
        with self.assertRaises(UnifiedPatchError) as cr_ctx:
            parse_and_apply_patch(cr_bad, base)
        self.assertIn("CR", str(cr_ctx.exception))

        for bad in (
            good.replace(" a\n", " WRONG_CTX\n"),
            good.replace("+++ README.md", "+++ WRONG.md"),
            good.replace("-b\n", "-WRONG\n"),
            good.replace("--- HANDOFF.md", "--- MISSING.md"),
            good.replace("@@ -1,2 +1,2 @@", "@@ bad @@"),
            good.rsplit("--- INTEGRATION_LOG.md", 1)[0],
        ):
            with self.assertRaises(UnifiedPatchError):
                parse_and_apply_patch(bad, base)

    def test_07_verify_patched_texts_rejects_remaining_drive_or_nine_dev_phrases(self) -> None:
        clean = {
            "README.md": "11 developers neon/work",
            "HANDOFF.md": "neon/work verify_delivery.py",
            "team/README.md": "11-developer neon/work",
            "INTEGRATION_LOG.md": "neon/work verify_delivery.py",
        }
        self.assertEqual(verify_patched_texts(clean), [])
        for bad_line in ("uploaded to Drive", "working through Drive", "AI-DEVELOPMENT-TEAM", "nine AI developers", "shared Google Drive"):
            tampered = dict(clean)
            tampered["HANDOFF.md"] = tampered["HANDOFF.md"] + " " + bad_line
            self.assertTrue(verify_patched_texts(tampered), msg=bad_line)
        for key, empty_replacement in (
            ("README.md", "zero workflow details"),
            ("HANDOFF.md", "zero workflow details"),
            ("team/README.md", "zero workflow details"),
            ("INTEGRATION_LOG.md", "zero workflow details"),
        ):
            missing_req = dict(clean)
            missing_req[key] = empty_replacement
            self.assertTrue(verify_patched_texts(missing_req), msg=key)

    def test_08_z3_non_patch_files_pure_ascii_and_zero_cr(self) -> None:
        for p in sorted(TEAM_DIR.iterdir()):
            if not p.is_file() or p.name in ("README.md", "ADR-011_order-dependent-results.md", "ADR-012_set-off-ownership.md"):
                continue
            raw = p.read_bytes()
            self.assertNotIn(b"\r", raw, msg=p.name)
            if p.name != "DOC_HYGIENE.patch":
                raw.decode("ascii")


if __name__ == "__main__":
    unittest.main()
