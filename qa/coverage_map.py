"""QA traceability coverage map generator across all rulepacks (WP E03)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

QA_DIR = Path(__file__).resolve().parent
REPO_ROOT = QA_DIR.parent


def build_map(repo_root: Path = REPO_ROOT) -> list[dict[str, Any]]:
    rp = repo_root / "rulepacks"
    rows: list[dict[str, Any]] = []
    for d in sorted(rp.iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue
        has_params = (d / "params").is_dir() or any(d.glob("params*.json"))
        has_tests = any(d.glob("test*.py"))
        has_muts = any(d.glob("*mutation*.py"))
        has_manifest = (d / "MANIFEST.sha256").is_file()
        has_spec = (d / "SPEC.md").is_file()
        rows.append({
            "pack": d.name,
            "spec": has_spec,
            "params": has_params,
            "tests": has_tests,
            "mutants": has_muts,
            "manifest": has_manifest,
        })
    return rows


def render_md(rows: list[dict[str, Any]]) -> str:
    lines = [
        "# QA Pack Traceability Coverage Map (`qa/COVERAGE_MAP.md`, WP E03)",
        "",
        f"- Packs indexed: **{len(rows)}** | Practicing CA approvals: **0/30** golden & **0/12** ITR.",
        "",
        "| Pack | SPEC | Params | Tests | Mutants | Manifest |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        def _c(v: bool) -> str:
            return "YES" if v else "NO"
        lines.append(f"| `{r['pack']}` | {_c(r['spec'])} | {_c(r['params'])} | {_c(r['tests'])} | {_c(r['mutants'])} | {_c(r['manifest'])} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    rows = build_map()
    (QA_DIR / "COVERAGE_MAP.md").write_text(render_md(rows), encoding="utf-8")
    gaps = [r["pack"] for r in rows if not (r["spec"] and r["tests"] and r["mutants"] and r["manifest"])]
    print(json.dumps({"packs": len(rows), "packs_with_any_gap": gaps}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
