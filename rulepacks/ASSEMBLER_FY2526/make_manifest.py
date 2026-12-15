"""Build or verify MANIFEST.sha256 for ASSEMBLER_FY2526 using integration/make_manifest.py."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

PACK_DIR = Path(__file__).resolve().parent
INTEGRATION_MM = PACK_DIR.parent.parent / "integration" / "make_manifest.py"


def _load_mm():
    spec = importlib.util.spec_from_file_location("taxdesk_integration_mm", INTEGRATION_MM)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["taxdesk_integration_mm"] = mod
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str] | None = None) -> int:
    mod = _load_mm()
    args = list(sys.argv[1:] if argv is None else argv)
    return mod.main([str(PACK_DIR), *args])


if __name__ == "__main__":
    raise SystemExit(main())
