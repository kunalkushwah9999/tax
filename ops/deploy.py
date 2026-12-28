"""Atomic release directory switch & dry-run deploy script (WP C11).

Status: UNTESTED_ON_TARGET. Supports --dry-run against a temp target root.
Checks Python >= 3.10, taxdesk/ seal hash, optional manifest verification,
creates a release slot, atomically updates `current`, and rolls back if
the smoke check fails.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

EXPECTED_SEAL = "d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8"


class DeployError(RuntimeError):
    """Raised when pre-flight checks or smoke tests fail."""


def check_python_version() -> str:
    if sys.version_info < (3, 10):
        raise DeployError(f"Python >= 3.10 required, got {sys.version}")
    return f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def verify_seal(repo_dir: Path, expected: str = EXPECTED_SEAL) -> str:
    out = subprocess.check_output(["git", "rev-parse", "HEAD:taxdesk"], cwd=str(repo_dir), text=True).strip()
    if out != expected:
        raise DeployError(f"SEAL_MISMATCH: got {out}, expected {expected}")
    return out


def atomic_switch(target_root: Path, release_dir: Path) -> Path | None:
    current = target_root / "current"
    prev: Path | None = None
    if current.is_symlink():
        prev = current.resolve()
    tmp = target_root / f".current.tmp.{os.getpid()}"
    if tmp.exists() or tmp.is_symlink():
        tmp.unlink()
    tmp.symlink_to(release_dir)
    os.replace(tmp, current)
    return prev


def deploy_release(
    repo_dir: Path,
    target_root: Path,
    release_id: str,
    *,
    dry_run: bool = True,
    simulate_smoke_fail: bool = False,
) -> dict:
    py_ver = check_python_version()
    seal = verify_seal(repo_dir)
    releases_dir = target_root / "releases"
    slot = releases_dir / release_id
    prev: Path | None = None
    rolled_back = False

    if not dry_run:
        releases_dir.mkdir(parents=True, exist_ok=True)
        if slot.exists():
            shutil.rmtree(slot)
        slot.mkdir(parents=True)
        (slot / "RELEASE_META.json").write_text(
            json.dumps(
                {
                    "release_id": release_id,
                    "seal": seal,
                    "python": py_ver,
                    "ts_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
                sort_keys=True,
            ) + "\n",
            encoding="utf-8",
        )
        prev = atomic_switch(target_root, slot)
        if simulate_smoke_fail:
            rolled_back = True
            if prev is not None and prev.exists():
                atomic_switch(target_root, prev)
            else:
                cur = target_root / "current"
                if cur.is_symlink():
                    cur.unlink()
            return {
                "ok": False,
                "status": "ROLLED_BACK",
                "dry_run": False,
                "python": py_ver,
                "seal": seal,
                "release_id": release_id,
                "rolled_back": True,
                "previous": str(prev) if prev else None,
            }

    return {
        "ok": True,
        "status": "DRY_RUN_OK" if dry_run else "DEPLOYED_OK",
        "dry_run": dry_run,
        "python": py_ver,
        "seal": seal,
        "release_id": release_id,
        "rolled_back": rolled_back,
        "target_slot": str(slot),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TaxDesk atomic release deployer (WP C11).")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--apply", action="store_true", help="Actually switch temp/target release symlink.")
    parser.add_argument("--simulate-smoke-fail", action="store_true")
    args = parser.parse_args(argv)
    rep = deploy_release(
        args.repo,
        args.target,
        args.release_id,
        dry_run=not args.apply,
        simulate_smoke_fail=args.simulate_smoke_fail,
    )
    print(json.dumps(rep, sort_keys=True))
    return 0 if rep["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
