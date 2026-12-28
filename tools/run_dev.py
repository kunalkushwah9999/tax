"""Unified offline developer launcher for TaxDesk / AutoCA (Python stdlib only, Linux & Windows)."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
AUTOCA_DIR = REPO_ROOT / "autoca"
CPP_DIR = AUTOCA_DIR / "cpp_engine"
CPP_SRC = CPP_DIR / "tax_engine.cpp"
SERVER_PY = AUTOCA_DIR / "backend" / "server.py"
DEFAULT_PORT = 8795


def engine_binary_path(repo_root: Path = REPO_ROOT) -> Path:
    exe = "tax_engine.exe" if os.name == "nt" else "tax_engine"
    return repo_root / "autoca" / "cpp_engine" / exe


def select_build_command(
    repo_root: Path = REPO_ROOT,
    *,
    which_fn=shutil.which,
) -> tuple[list[str] | None, Path, str]:
    """Return (cmd_or_none, cwd, reason) for building autoca/cpp_engine."""
    cpp_dir = repo_root / "autoca" / "cpp_engine"
    if not (cpp_dir / "tax_engine.cpp").is_file():
        return None, cpp_dir, "missing autoca/cpp_engine/tax_engine.cpp"
    has_gxx = which_fn("g++") is not None
    has_make = which_fn("make") is not None
    if has_gxx and has_make and (cpp_dir / "Makefile").is_file():
        return ["make", "-C", str(cpp_dir)], repo_root, "make + g++ (C++20)"
    if has_gxx:
        out_name = "tax_engine.exe" if os.name == "nt" else "tax_engine"
        cmd = [
            "g++",
            "-std=c++20",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pedantic",
            "-fno-exceptions",
            "-o",
            out_name,
            "tax_engine.cpp",
        ]
        return cmd, cpp_dir, "direct g++ fallback (no make)"
    return (
        None,
        cpp_dir,
        "g++ not found; use Docker (autoca/deploy/Dockerfile) or a verified prebuilt binary",
    )


def ensure_engine_built(
    repo_root: Path = REPO_ROOT,
    *,
    no_build: bool = False,
    which_fn=shutil.which,
    run_fn=subprocess.run,
) -> tuple[bool, str]:
    """Ensure C++ engine binary exists (building when g++ is available)."""
    bin_path = engine_binary_path(repo_root)
    if no_build:
        if bin_path.is_file():
            return True, f"using existing binary: {bin_path.name}"
        return False, (
            f"--no-build passed but binary missing at {bin_path.relative_to(repo_root).as_posix()}; "
            "build with g++ or run via Docker (autoca/deploy/Dockerfile)"
        )
    cmd, cwd, reason = select_build_command(repo_root, which_fn=which_fn)
    if cmd is None:
        if bin_path.is_file():
            return True, f"using prebuilt binary: {bin_path.name} ({reason})"
        return False, reason
    res = run_fn(cmd, cwd=str(cwd), check=False)
    if res.returncode != 0:
        return False, f"engine build failed (exit {res.returncode}): {reason}"
    if not bin_path.is_file():
        return False, f"build exited 0 but binary missing: {bin_path.name}"
    return True, f"built engine via {reason}"


def build_server_command(
    repo_root: Path = REPO_ROOT,
    *,
    port: int = DEFAULT_PORT,
    db: str = ":memory:",
    python_exe: str = sys.executable,
) -> list[str]:
    server_py = repo_root / "autoca" / "backend" / "server.py"
    return [python_exe, "-I", "-B", str(server_py), "--port", str(port), "--db", db]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Start unified TaxDesk / AutoCA dev stack (synthetic data only).")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="Loopback HTTP port (default: 8795)")
    ap.add_argument("--db", default=":memory:", help="SQLite DB path or :memory: (synthetic dev seed only)")
    ap.add_argument("--no-build", action="store_true", help="Skip compiling autoca/cpp_engine")
    ap.add_argument("--check", action="store_true", help="Check prerequisites and print URL/command without starting")
    args = ap.parse_args(argv)

    if args.port < 1 or args.port > 65535:
        print("error: --port must be between 1 and 65535", file=sys.stderr)
        return 2
    if not SERVER_PY.is_file():
        print("error: missing autoca/backend/server.py", file=sys.stderr)
        return 2

    if args.check:
        cmd, _cwd, reason = select_build_command(REPO_ROOT)
        bin_exists = engine_binary_path(REPO_ROOT).is_file()
        print(f"STATUS: {'OK' if (cmd is not None or bin_exists) else 'MISSING_COMPILER'}")
        print(f"ENGINE_BUILD: {reason}")
        print(f"ENGINE_BINARY: {'present' if bin_exists else 'missing'}")
        print(f"URL: http://127.0.0.1:{args.port}/")
        print(f"NOTE: synthetic data only (DRAFT_UNAPPROVED, 0 of 30 golden & 0 of 12 ITR CA sign-offs)")
        return 0 if (cmd is not None or bin_exists) else 1

    ok, msg = ensure_engine_built(REPO_ROOT, no_build=args.no_build)
    print(f"[run_dev] {msg}", flush=True)
    if not ok:
        print("[run_dev] Docker route: docker build -t taxdesk-dev -f autoca/deploy/Dockerfile autoca", file=sys.stderr)
        return 1

    srv_cmd = build_server_command(REPO_ROOT, port=args.port, db=args.db)
    print(f"[run_dev] Synthetic-data draft server (DRAFT_UNAPPROVED): http://127.0.0.1:{args.port}/", flush=True)
    print(f"[run_dev] DB={args.db} (Ctrl+C to stop)", flush=True)
    try:
        return subprocess.run(srv_cmd, cwd=str(REPO_ROOT), check=False).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
