"""Standard reference_model entrypoint wrapper for LIABILITY_FY2526 (stdlib only)."""

from __future__ import annotations

import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

PACK_DIR = Path(__file__).resolve().parent


def _load_impl() -> Any:
    mod = sys.modules.get("liability_reference_impl")
    if mod is not None:
        return mod
    spec = importlib.util.spec_from_file_location("liability_reference_impl", PACK_DIR / "reference_impl.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["liability_reference_impl"] = mod
    spec.loader.exec_module(mod)
    return mod


_impl = _load_impl()
PackInputError = _impl.PackInputError
compute = _impl.compute


def run(doc: Any) -> dict[str, Any]:
    """Run LIABILITY calculation and map PackInputError into standard INPUT_REJECTED envelope."""
    try:
        return compute(doc)
    except PackInputError as exc:
        return {
            "pack_id": _impl.PACK_ID,
            "pack_version": _impl.PACK_VERSION,
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": exc.code, "field": exc.field, "message": str(exc)}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }


def run_json(raw: str | bytes) -> dict[str, Any]:
    """Parse strict JSON input and execute LIABILITY calculation."""
    try:
        text = raw.decode("utf-8", errors="strict") if isinstance(raw, bytes) else raw
        parsed = json.loads(text, parse_float=Decimal)
    except Exception as exc:
        return {
            "pack_id": _impl.PACK_ID,
            "pack_version": _impl.PACK_VERSION,
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": "BAD_JSON", "field": "$", "message": str(exc)}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed)
