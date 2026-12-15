"""Build or verify MANIFEST.sha256 for docs/privacy/ using integration/make_manifest.py."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

PRIV_DIR = Path(__file__).resolve().parent
INTEGRATION_MM = PRIV_DIR.parent.parent / "integration" / "make_manifest.py"


def main(argv: list[str] | None = None) -> int:
    spec = importlib.util.spec_from_file_location("taxdesk_priv_mm", INTEGRATION_MM)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["taxdesk_priv_mm"] = mod
    spec.loader.exec_module(mod)
    args = list(sys.argv[1:] if argv is None else argv)
    return mod.main([str(PRIV_DIR), *args])


if __name__ == "__main__":
    raise SystemExit(main())
