"""Static first-load byte-budget checker for web/ (WP D05, NOT_REPRESENTATIVE)."""
from __future__ import annotations

import json
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent
BUDGET_TOTAL_BYTES = 250_000  # 250 KB uncompressed shell budget
BUDGET_CSS_BYTES = 60_000
BUDGET_JS_BYTES = 160_000


def measure_shell(web_dir: Path = WEB_DIR) -> dict:
    html_b = (web_dir / "index.html").stat().st_size if (web_dir / "index.html").is_file() else 0
    css_b = sum(p.stat().st_size for p in (web_dir / "styles").glob("*.css")) if (web_dir / "styles").is_dir() else 0
    js_b = sum(p.stat().st_size for p in (web_dir / "src").glob("*.js")) if (web_dir / "src").is_dir() else 0
    total = html_b + css_b + js_b
    ok = total <= BUDGET_TOTAL_BYTES and css_b <= BUDGET_CSS_BYTES and js_b <= BUDGET_JS_BYTES
    return {
        "benchmark_label": "NOT_REPRESENTATIVE",
        "html_bytes": html_b,
        "css_bytes": css_b,
        "js_bytes": js_b,
        "total_bytes": total,
        "budget_total_bytes": BUDGET_TOTAL_BYTES,
        "within_budget": ok,
    }


def main() -> int:
    rep = measure_shell()
    print(json.dumps(rep, sort_keys=True))
    return 0 if rep["within_budget"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
