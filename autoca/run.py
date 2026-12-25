"""One-click AutoCA v3 launcher: compiles C++20 engine if missing/stale, starts server on 127.0.0.1."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

AUTOCA_DIR = Path(__file__).resolve().parent
REPO_ROOT = AUTOCA_DIR.parent
CPP_DIR = AUTOCA_DIR / "cpp_engine"
BIN_PATH = CPP_DIR / "tax_engine"
SRC_PATH = CPP_DIR / "tax_engine.cpp"


def ensure_binary() -> None:
    if not BIN_PATH.is_file() or BIN_PATH.stat().st_mtime < SRC_PATH.stat().st_mtime:
        print("Building C++20 exact-integer engine...", flush=True)
        subprocess.run(["make", "-C", str(CPP_DIR)], check=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Start AutoCA v3 full-stack Indian tax workbench.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8795)
    ap.add_argument("--db", default=str(AUTOCA_DIR / "data" / "autoca.db"))
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)

    ensure_binary()
    if args.db != ":memory:":
        Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from autoca.backend.server import main as server_main  # noqa: E402
    return server_main(["--host", args.host, "--port", str(args.port), "--db", args.db, "--workers", str(args.workers)])


if __name__ == "__main__":
    raise SystemExit(main())
