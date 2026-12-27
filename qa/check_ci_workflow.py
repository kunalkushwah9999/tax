"""CI workflow static checker (WP E02).

Inspects .github/workflows/ci.yml honestly (never invents fake commit SHAs).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
RE_USES = re.compile(r"uses:\s*([^\s#]+)")


def inspect_workflow(path: Path) -> dict[str, Any]:
    txt = path.read_text(encoding="utf-8")
    uses = RE_USES.findall(txt)
    unpinned_tags = [u for u in uses if "@" in u and not re.fullmatch(r"[0-9a-f]{40}", u.split("@", 1)[1])]
    has_or_true = "|| true" in txt
    return {
        "file": str(path.relative_to(REPO_ROOT)),
        "uses_count": len(uses),
        "unpinned_tag_actions": unpinned_tags,
        "has_or_true_gate": has_or_true,
        "has_seal_check": "d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8" in txt,
        "has_permissions_read": "contents: read" in txt,
        "has_mysql_job": "mysql:8.4" in txt,
        "has_container_job": "docker build" in txt,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect CI workflow hygiene (WP E02).")
    parser.add_argument("--file", type=Path, default=REPO_ROOT / ".github" / "workflows" / "ci.yml")
    args = parser.parse_args(argv)
    print(json.dumps(inspect_workflow(args.file), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
