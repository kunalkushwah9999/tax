"""WP B00 generator for docs/ca_review/PARAM_LEVELS.md across every rulepack."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
RULEPACKS_DIR = REPO_ROOT / "rulepacks"
OUT_PATH = Path(__file__).resolve().parent / "PARAM_LEVELS.md"
VALID_LEVELS = (
    "PRIMARY_TEXT_READ",
    "EXCERPT",
    "SECONDARY_SOURCE",
    "OFFICIAL_SUMMARY_READ",
    "MEMORY_ONLY",
    "NEEDS_VERIFICATION",
)


def _walk_params(obj: Any, prefix: str = "") -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    if isinstance(obj, dict):
        rl = obj.get("reading_level") or obj.get("reading")
        if isinstance(rl, str):
            pid = str(obj.get("id") or prefix or "root")
            cit = str(obj.get("citation_1961") or obj.get("citation") or obj.get("source_ref") or obj.get("source") or "-")
            rows.append((pid, rl, cit.replace("|", "/")))
            return rows
        for k, v in sorted(obj.items()):
            rows.extend(_walk_params(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            rows.extend(_walk_params(item, f"{prefix}[{i}]"))
    return rows


def collect_pack_rows(rulepacks_dir: Path = RULEPACKS_DIR) -> tuple[list[tuple[str, str, str, str]], Counter[str]]:
    all_rows: list[tuple[str, str, str, str]] = []
    counts: Counter[str] = Counter()
    for pack_dir in sorted(p for p in rulepacks_dir.iterdir() if p.is_dir() and not p.name.startswith("_")):
        params_dir = pack_dir / "params"
        if not params_dir.is_dir():
            continue
        for pfile in sorted(params_dir.glob("*.json")):
            data = json.loads(pfile.read_text(encoding="utf-8"))
            for pid, rl, cit in _walk_params(data):
                all_rows.append((pack_dir.name, pid, rl, cit))
                counts[rl] += 1
    return all_rows, counts


def render_markdown(rows: list[tuple[str, str, str, str]], counts: Counter[str]) -> str:
    lines = [
        "# TaxDesk Parameter Reading-Level Audit (`PARAM_LEVELS.md`)",
        "",
        "Generated offline by `docs/ca_review/make_param_levels.py` (WP B00).",
        "Independent CA sign-offs remain `0/30` golden and `0/12` ITR-form; status `DRAFT_UNAPPROVED`.",
        "",
        "## Summary Histogram",
        "",
        "| Reading level | Count |",
        "|---|---|",
    ]
    for lvl in VALID_LEVELS:
        lines.append(f"| `{lvl}` | {counts.get(lvl, 0)} |")
    for lvl, cnt in sorted(counts.items()):
        if lvl not in VALID_LEVELS:
            lines.append(f"| `{lvl}` (NON-H7) | {cnt} |")
    lines.extend([
        f"| **TOTAL** | **{sum(counts.values())}** |",
        "",
        "## Parameter Detail",
        "",
        "| Pack | Parameter ID | Reading Level | Citation / Source |",
        "|---|---|---|---|",
    ])
    for pack, pid, rl, cit in rows:
        lines.append(f"| `{pack}` | `{pid}` | `{rl}` | {cit} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    rows, counts = collect_pack_rows()
    OUT_PATH.write_text(render_markdown(rows, counts), encoding="utf-8")
    print(f"wrote {OUT_PATH.name}: {len(rows)} params, counts={dict(sorted(counts.items()))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
