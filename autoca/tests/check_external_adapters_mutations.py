"""Mutation checks for autoca/backend/external_adapters.py (consent, flags, HMAC, URI check, placeholders)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET = REPO_ROOT / "autoca" / "backend" / "external_adapters.py"
TEST = REPO_ROOT / "autoca" / "tests" / "test_external_adapters.py"

MUTANTS = [
    ("NOOP", "def _mask_email(", "def _mask_email(", False),
    ("M01_DROP_PLACEHOLDER_CHECK", 'if "REPLACE_" in up or "PLACEHOLDER" in up or ".INVALID" in up:', "if False:", True),
    ("M02_DROP_LIVE_FLAG_GATE", 'if not st["live_enabled"]:', "if False:", True),
    ("M03_DROP_WA_CONSENT_GATE", "if consent_granted is not True:", "if False:", True),
    ("M04_DROP_KMS_URI_CHECK", "if pref is None or not uri.startswith(pref):", "if False:", True),
    ("M05_MASK_EMAIL_LEAK", 'return (local[:1] + "***@" + dom) if (sep and dom) else "***"', "return addr", True),
    ("M06_FLIP_PROD_VERIFIED", '"production_verified": False,', '"production_verified": True,', True),
    ("M07_DROP_SMTP_CRLF_GUARD", "if _has_crlf(to_s) or _has_crlf(subj_s):", "if False:", True),
    ("M08_DROP_PG_PAISE_INT_CHECK", "if isinstance(amount_paise, bool) or not isinstance(amount_paise, int) or amount_paise < 100:", "if False:", True),
    ("M09_DROP_RZP_SIG_CHECK", "if not hmac.compare_digest(expected, sig):", "if False:", True),
    ("M10_DROP_ERI_HTTPS_CHECK", 'if not base_url.startswith("https://") or _has_crlf(base_url):', "if False:", True),
    ("M11_DROP_GSP_HTTPS_CHECK", 'if not gsp_url.startswith("https://") or _has_crlf(gsp_url):', "if False:", True),
    ("M12_DROP_TAN_FORMAT_CHECK", "if not _TAN_RE.match(tan):", "if False:", True),
]


def main() -> int:
    orig = TARGET.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(TEST)], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on external_adapters"
        planted = 0
        killed = 0
        for mid, old, new, must_kill in MUTANTS:
            assert old in orig, f"Missing anchor {mid}"
            TARGET.write_text(orig.replace(old, new, 1), encoding="utf-8")
            ok = _run()
            TARGET.write_text(orig, encoding="utf-8")
            if must_kill:
                planted += 1
                if not ok:
                    killed += 1
                    print(f"  KILLED   {mid}")
                else:
                    print(f"  SURVIVED {mid}")
                    return 1
            else:
                if not ok:
                    print(f"  BAD_NOOP {mid}")
                    return 1
                print(f"  NOOP_OK  {mid}")
        print(f"mutants planted: {planted}, killed: {killed}")
        return 0
    finally:
        TARGET.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
