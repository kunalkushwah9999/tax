"""Build or verify MANIFEST.sha256 for ops/ using integration/make_manifest.py."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

OPS_DIR = Path(__file__).resolve().parent
INTEGRATION_MM = OPS_DIR.parent / "integration" / "make_manifest.py"


def main(argv: list[str] | None = None) -> int:
    spec = importlib.util.spec_from_file_location("taxdesk_ops_mm", INTEGRATION_MM)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["taxdesk_ops_mm"] = mod
    spec.loader.exec_module(mod)
    args = list(sys.argv[1:] if argv is None else argv)
    return mod.main([str(OPS_DIR), *args])


if __name__ == "__main__":
    raise SystemExit(main())
