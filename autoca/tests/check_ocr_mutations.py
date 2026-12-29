"""Mutation checks for plug-and-play local Tesseract OCR adapter in doc_parser.py."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET = REPO_ROOT / "autoca" / "backend" / "doc_parser.py"
TEST = REPO_ROOT / "autoca" / "tests" / "test_local_ocr_adapter.py"

MUTANTS = [
    ("NOOP", "def parse_tesseract_tsv(", "def parse_tesseract_tsv(", False),
    ("M01_DROP_LOW_CONF_CHECK", "if conf_int < low_conf_threshold and len(low_tokens) < 50:", "if False:", True),
    ("M02_DROP_MIN_TEXT_GATE", 'if isinstance(ocr_res, dict) and ocr_res.get("ok") and len(str(ocr_res.get("text") or "")) >= 10:', 'if isinstance(ocr_res, dict) and ocr_res.get("ok"):', True),
    ("M03_ALLOW_AUTO_APPLY", '                    "human_confirmation_required": True,\n                    "auto_applied_to_tax_engine": False,', '                    "human_confirmation_required": True,\n                    "auto_applied_to_tax_engine": True,', True),
    ("M04_DROP_HUMAN_CONFIRM", '                    "untrusted_ocr_data": True,\n                    "human_confirmation_required": True,', '                    "untrusted_ocr_data": True,\n                    "human_confirmation_required": False,', True),
    ("M05_IGNORE_OCR_ENABLE_FLAG", "if ocr_on and (ocr_runner is not None or has_ocr):", "if (ocr_runner is not None or has_ocr):", True),
]


def main() -> int:
    orig = TARGET.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(TEST)], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on local_ocr_adapter"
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
