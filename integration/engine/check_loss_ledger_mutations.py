"""H14 mutation checker for WP A12 loss_ledger_hook.py."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
TARGET = "loss_ledger_hook.py"
TEST_FILE = "test_loss_ledger_hook.py"

MUTANTS = [
    ("LL01_bypass_chain_check", 'if prior_chain is not None and not verify_ledger_chain(prior_chain):', 'if False:', "test_tampered_chain_fails_closed"),
    ("LL02_ignore_prev_hash", 'if not isinstance(entry, dict) or entry.get("prev_hash") != prev:', 'if not isinstance(entry, dict):', "test_verify_chain_rejects_broken_link"),
    ("LL03_ignore_event_hash", 'if _event_hash(prev, payload) != entry.get("hash"):', 'if False:', "test_tampered_chain_fails_closed"),
    ("LL04_drop_prior_entries", '"brought_forward_losses": list(prior_entries),', '"brought_forward_losses": [],', "test_three_year_chain_and_8yr_expiry"),
    ("LL05_fake_approved_claim", '"approved": False,', '"approved": True,', "test_three_year_chain_and_8yr_expiry"),
]


def _run_probe(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / TEST_FILE)], capture_output=True, text=True, timeout=60)


def main() -> int:
    src = (ENGINE_DIR / TARGET).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "engine"
        work.mkdir()
        c_src = src.replace("REPO_ROOT = ENGINE_DIR.parent.parent", f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})")
        t_src = (ENGINE_DIR / TEST_FILE).read_text(encoding="utf-8")
        (work / TARGET).write_text(c_src, encoding="utf-8")
        (work / TEST_FILE).write_text(t_src, encoding="utf-8")
        if _run_probe(work).returncode != 0:
            print("BASELINE FAILED")
            return 1
        print("BASELINE: PASS")
        if _run_probe(work).returncode != 0:
            print("NOOP KILLED")
            return 1
        print("NOOP: SURVIVED")
        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in c_src, f"Anchor missing for {mid}"
            (work / TARGET).write_text(c_src.replace(old, new, 1), encoding="utf-8")
            if _run_probe(work).returncode != 0:
                killed += 1
                print(f"KILLED {mid} by {attr}")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
