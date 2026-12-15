"""Strict JSON ingestion and OpenAPI request-body validator (Python stdlib only)."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any

PARAMS_PATH = Path(__file__).resolve().parent.parent.parent / "app" / "config" / "params.json"
OPENAPI_PATH = Path(__file__).resolve().parent.parent.parent / "app" / "api" / "openapi.json"


class RequestEdgeError(Exception):
    """Structured HTTP edge error mapping directly to API_CONVENTIONS Problem codes."""

    def __init__(self, status: int, code: str, detail: str, errors: list[dict[str, str]] | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail[:500]
        self.errors = errors or []


def load_platform_params(path: Path = PARAMS_PATH) -> dict[str, Any]:
    """Flatten app/config/params.json legal + product policy values."""
    raw = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    out: dict[str, Any] = {}
    for section in ("legal_parameters", "product_policy"):
        for item in raw[section]:
            out[item["id"]] = item["value"]
    return out


PARAMS = load_platform_params()
MAX_DEPTH = int(PARAMS["json.max_depth"])
MAX_STR_LEN = int(PARAMS["json.max_string_chars"])
MAX_ARRAY_ITEMS = int(PARAMS["json.max_array_items"])
MAX_OBJ_KEYS = int(PARAMS["json.max_object_keys"])

RE_EMAIL_SIMPLE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}$")
RE_PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]\Z")
RE_TOTP = re.compile(r"^[0-9]{6}\Z")
RE_PERIOD = re.compile(r"^(AY|TY)[0-9]{4}-[0-9]{2}\Z")
RE_SHA256 = re.compile(r"^[0-9a-f]{64}\Z")
RE_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}\Z")
RE_IDEMP_KEY = re.compile(r"^[A-Za-z0-9_-]{16,64}\Z")
RE_IF_MATCH = re.compile(r'^"v([0-9]{1,9})"\Z')
RE_MONEY = re.compile(r"^-?(0|[1-9][0-9]{0,12})\.[0-9]{2}\Z")
RE_INT_TOKEN = re.compile(r"^-?(0|[1-9][0-9]{0,14})\Z")


def _reject_float(token: str) -> Any:
    raise RequestEdgeError(400, "BAD_NUMBER", f"Floating/exponent JSON number not permitted: {token!r}")


def _reject_const(token: str) -> Any:
    raise RequestEdgeError(400, "BAD_NUMBER", f"Non-finite constant not permitted: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if len(pairs) > MAX_OBJ_KEYS:
        raise RequestEdgeError(400, "BAD_JSON", "Object exceeds max_object_keys")
    for k, v in pairs:
        if k in out:
            raise RequestEdgeError(400, "DUPLICATE_KEY", f"Duplicate JSON key {k!r}")
        out[k] = v
    return out


def _check_tree(node: Any, depth: int, pointer: str) -> None:
    if depth > MAX_DEPTH:
        raise RequestEdgeError(400, "BAD_JSON", f"Nesting depth exceeds {MAX_DEPTH}", [{"pointer": pointer, "code": "MAX_DEPTH"}])
    if node is None or isinstance(node, bool):
        return
    if isinstance(node, int):
        # Strictly bound integers <= 15 digits
        if len(str(abs(node))) > 15:
            raise RequestEdgeError(400, "BAD_NUMBER", "Integer exceeds 15 digits", [{"pointer": pointer, "code": "BAD_NUMBER"}])
        return
    if isinstance(node, str):
        if len(node) > MAX_STR_LEN:
            # Note: allow large csv specifically up to 1 MiB in client-imports via schema check if needed; default check catches bombs
            if pointer != "/csv":
                raise RequestEdgeError(400, "BAD_JSON", f"String exceeds {MAX_STR_LEN} chars", [{"pointer": pointer, "code": "STRING_TOO_LONG"}])
        return
    if isinstance(node, dict):
        if len(node) > MAX_OBJ_KEYS:
            raise RequestEdgeError(400, "BAD_JSON", f"Object key count exceeds {MAX_OBJ_KEYS}", [{"pointer": pointer, "code": "TOO_MANY_KEYS"}])
        for k, v in node.items():
            if not isinstance(k, str):
                raise RequestEdgeError(400, "BAD_JSON", "Non-string JSON object key")
            _check_tree(v, depth + 1, f"{pointer}/{k}")
        return
    if isinstance(node, list):
        if len(node) > MAX_ARRAY_ITEMS:
            raise RequestEdgeError(400, "BAD_JSON", f"Array length exceeds {MAX_ARRAY_ITEMS}", [{"pointer": pointer, "code": "ARRAY_TOO_LONG"}])
        for idx, item in enumerate(node):
            _check_tree(item, depth + 1, f"{pointer}/{idx}")
        return
    raise RequestEdgeError(400, "BAD_JSON", f"Unsupported value type {type(node).__name__}")


def parse_strict_body(raw: bytes, max_bytes: int, *, allow_csv: bool = False) -> dict[str, Any]:
    """Parse strict UTF-8 JSON HTTP body without BOM, dup keys, floats, NaN, or trailing garbage."""
    if len(raw) > max_bytes:
        raise RequestEdgeError(413, "BODY_TOO_LARGE", f"Body exceeds {max_bytes} byte limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise RequestEdgeError(400, "BAD_JSON", "UTF-8 BOM is not permitted")
    if not raw or not raw.strip():
        raise RequestEdgeError(400, "BAD_JSON", "Request body must be non-empty JSON object")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise RequestEdgeError(400, "BAD_JSON", f"Invalid UTF-8 body: {exc}") from exc

    # Reject leading zeros on integer literals or '-0' via token inspection before json.loads
    # Note: json module already parses strict JSON, so leading zero like {"x": 01} raises JSONDecodeError -> BAD_JSON,
    # while negative zero integer '-0' parses to int 0 in Python! Catch explicit '-0' number tokens!
    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except RequestEdgeError:
        raise
    except Exception as exc:
        raise RequestEdgeError(400, "BAD_JSON", f"Malformed JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise RequestEdgeError(422, "VALIDATION_FAILED", "JSON root must be an object", [{"pointer": "", "code": "NOT_AN_OBJECT"}])

    # Check depth/size limits (for csv allow up to 1 MiB)
    _check_tree(parsed, 1, "")
    if allow_csv and "csv" in parsed and isinstance(parsed["csv"], str) and len(parsed["csv"]) > 1048576:
        raise RequestEdgeError(422, "VALIDATION_FAILED", "csv exceeds maxLength 1048576", [{"pointer": "/csv", "code": "MAX_LENGTH"}])

    # Explicit negative-zero integer guard ('-0' outside strings)
    if _has_negative_zero_int(text):
        raise RequestEdgeError(400, "BAD_NUMBER", "Negative zero JSON integer -0 is not permitted")

    return parsed


def _has_negative_zero_int(text: str) -> bool:
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                elif text[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
            continue
        if text[i : i + 2] == "-0" and (i + 2 >= n or text[i + 2] in ",}] \t\r\n"):
            prev = text[i - 1] if i > 0 else " "
            if prev in ":,[ \t\r\n":
                return True
        i += 1
    return False


def require_closed_keys(
    obj: dict[str, Any],
    *,
    required: tuple[str, ...],
    allowed: tuple[str, ...],
    min_props: int = 0,
) -> None:
    """Enforce closed OpenAPI request object with 422 VALIDATION_FAILED and RFC 6901 pointers."""
    errs: list[dict[str, str]] = []
    allowed_set = set(allowed)
    for k in required:
        if k not in obj:
            errs.append({"pointer": f"/{k}", "code": "REQUIRED"})
    for k in sorted(obj):
        if k not in allowed_set:
            errs.append({"pointer": f"/{k}", "code": "UNKNOWN_FIELD"})
    if len(obj) < min_props:
        errs.append({"pointer": "", "code": "MIN_PROPERTIES"})
    if errs:
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"Schema validation failed on {errs[0]['pointer'] or 'body'}", errs[:50])


def check_str(
    obj: dict[str, Any],
    key: str,
    *,
    min_len: int = 0,
    max_len: int = 255,
    pattern: re.Pattern[str] | None = None,
    enum: tuple[str, ...] | None = None,
    required: bool = False,
) -> str | None:
    if key not in obj:
        if required:
            raise RequestEdgeError(422, "VALIDATION_FAILED", f"Missing required field {key}", [{"pointer": f"/{key}", "code": "REQUIRED"}])
        return None
    val = obj[key]
    if not isinstance(val, str):
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"Field {key} must be string", [{"pointer": f"/{key}", "code": "WRONG_TYPE"}])
    if len(val) < min_len or len(val) > max_len:
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"Field {key} length out of bounds", [{"pointer": f"/{key}", "code": "LENGTH"}])
    if enum is not None and val not in enum:
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"Field {key} invalid enum value", [{"pointer": f"/{key}", "code": "BAD_ENUM"}])
    if pattern is not None and not pattern.fullmatch(val):
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"Field {key} fails pattern check", [{"pointer": f"/{key}", "code": "BAD_FORMAT"}])
    return val
