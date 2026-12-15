"""Reference framing codec, validator, and correlation verifier for ENGINE_PROTOCOL_V1 (stdlib only)."""

from __future__ import annotations

import json
import re
import struct
from decimal import Decimal
from pathlib import Path
from typing import Any, BinaryIO, Callable

PACK_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = PACK_DIR / "engine_protocol.schema.json"

RE_REQ_ID = re.compile(r"^[A-Za-z0-9_-]+\Z")
RE_SHA256 = re.compile(r"^[0-9a-f]+\Z")

WRAPPER_KEYS = ("kind", "message")
CLAIMS_KEYS = (
    "approved",
    "filing_ready",
    "ca_reviewed",
    "production_ready",
    "independent_ca_approved",
    "measured_scale_claim",
    "official_utility_verified",
    "public_release_authorized",
)
PING_REQ_KEYS = ("protocol_version", "request_id", "op")
SHUTDOWN_REQ_KEYS = ("protocol_version", "request_id", "op")
COMPUTE_REQ_KEYS = (
    "protocol_version",
    "request_id",
    "op",
    "period",
    "include_workings",
    "expected_bundle_sha256",
    "payload",
)
PING_RESP_KEYS = ("protocol_version", "request_id", "op", "status", "pack_manifest_sha256", "calls_served", "claims")
SHUTDOWN_RESP_KEYS = ("protocol_version", "request_id", "op", "status", "calls_served", "claims")
COMPUTE_RESP_KEYS = (
    "protocol_version",
    "request_id",
    "op",
    "status",
    "result",
    "error",
    "pack_manifest",
    "duration_ms",
    "claims",
)
ERROR_KEYS = ("code", "detail")
PACKREF_KEYS = ("pack_id", "pack_version")


class ProtocolError(ValueError):
    """Structured error raised on invalid JSON or wire frame violation."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


def load_params(schema_path: Path = SCHEMA_PATH) -> dict[str, Any]:
    """Load parameters from schema x-parameters."""
    schema = json.loads(schema_path.read_text(encoding="utf-8"), parse_float=Decimal)
    return dict(schema["x-parameters"])


PARAMS = load_params()


def _reject_float(token: str) -> Any:
    raise ProtocolError("BAD_NUMBER", "$", f"Float literal not allowed on wire: {token!r}")


def _reject_const(token: str) -> Any:
    raise ProtocolError("BAD_NUMBER", "$", f"Non-finite constant not allowed on wire: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ProtocolError("DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth_and_types(obj: Any, path: str, depth: int, max_depth: int) -> None:
    if depth > max_depth:
        raise ProtocolError("BAD_JSON", path, f"Depth exceeds {max_depth}")
    if isinstance(obj, (bool, int, str)) or obj is None:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ProtocolError("BAD_JSON", path, "Object keys must be strings")
            _check_depth_and_types(v, f"{path}.{k}", depth + 1, max_depth)
        return
    if isinstance(obj, list):
        for idx, item in enumerate(obj):
            _check_depth_and_types(item, f"{path}[{idx}]", depth + 1, max_depth)
        return
    raise ProtocolError("BAD_TYPE", path, f"Unsupported type {type(obj).__name__}")


def parse_strict_json(raw: str | bytes, params: dict[str, Any] | None = None) -> Any:
    """Parse strict UTF-8 JSON frame without BOM, floats, duplicates, or deep nesting."""
    cfg = PARAMS if params is None else params
    if isinstance(raw, bytes):
        if len(raw) > cfg["max_frame_bytes"]:
            raise ProtocolError("OVERSIZE_FRAME", "$", "Payload exceeds max_frame_bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ProtocolError("BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > cfg["max_frame_bytes"]:
            raise ProtocolError("OVERSIZE_FRAME", "$", "Payload exceeds max_frame_bytes")
        text = raw
    else:
        raise ProtocolError("BAD_TYPE", "$", "Expected JSON str or bytes")
    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except ProtocolError:
        raise
    except json.JSONDecodeError as exc:
        raise ProtocolError("BAD_JSON", "$", f"Malformed JSON: {exc.msg}") from exc
    _check_depth_and_types(parsed, "$", 1, cfg["max_json_depth"])
    return parsed


def _err(errors: list[dict[str, str]], code: str, path: str, message: str) -> None:
    errors.append({"code": code, "path": path, "message": message})


def _check_closed(node: Any, keys: tuple[str, ...], path: str, errors: list[dict[str, str]]) -> bool:
    if not isinstance(node, dict):
        _err(errors, "BAD_TYPE", path, f"Expected object, got {type(node).__name__}")
        return False
    ok = True
    allowed = set(keys)
    for k in keys:
        if k not in node:
            _err(errors, "MISSING_FIELD", f"{path}.{k}", f"Missing {k!r}")
            ok = False
    for k in sorted(node):
        if k not in allowed:
            _err(errors, "UNKNOWN_FIELD", f"{path}.{k}", f"Unknown field {k!r}")
            ok = False
    return ok


def _check_req_id(val: Any, path: str, cfg: dict[str, Any], errors: list[dict[str, str]]) -> bool:
    if (
        not isinstance(val, str)
        or len(val) < cfg["min_request_id_len"]
        or len(val) > cfg["max_request_id_len"]
        or not RE_REQ_ID.fullmatch(val)
    ):
        _err(errors, "BAD_REQUEST_ID", path, "Invalid request_id format or length")
        return False
    return True


def _check_sha(val: Any, path: str, cfg: dict[str, Any], errors: list[dict[str, str]]) -> bool:
    if not isinstance(val, str) or len(val) != cfg["sha256_hex_length"] or not RE_SHA256.fullmatch(val):
        _err(errors, "INVALID_SHA256", path, "Expected 64 lowercase hex characters")
        return False
    return True


def _check_claims(node: Any, path: str, errors: list[dict[str, str]]) -> None:
    if not _check_closed(node, CLAIMS_KEYS, path, errors):
        return
    for k in CLAIMS_KEYS:
        if node[k] is not False:
            _err(errors, "CLAIM_FLAG_MUST_BE_FALSE", f"{path}.{k}", f"claims.{k} must be strictly false")


def validate_request(msg: Any, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]]]:
    """Validate an unpacked wire REQUEST message."""
    cfg = PARAMS if params is None else params
    errors: list[dict[str, str]] = []
    if not isinstance(msg, dict):
        _err(errors, "BAD_TYPE", "$", "Request must be an object")
        return False, errors

    op = msg.get("op")
    if op not in cfg["allowed_ops"]:
        _err(errors, "BAD_OP", "$.op", f"Unknown op {op!r}")
        return False, errors

    req_keys = PING_REQ_KEYS if op == "PING" else (SHUTDOWN_REQ_KEYS if op == "SHUTDOWN" else COMPUTE_REQ_KEYS)
    if not _check_closed(msg, req_keys, "$", errors):
        return False, errors

    if msg["protocol_version"] != cfg["protocol_version"]:
        _err(errors, "BAD_PROTOCOL_VERSION", "$.protocol_version", "Invalid protocol_version")
    _check_req_id(msg["request_id"], "$.request_id", cfg, errors)

    if op == "COMPUTE":
        if msg["period"] != cfg["period"]:
            _err(errors, "BAD_PERIOD", "$.period", "Invalid period")
        if not isinstance(msg["include_workings"], bool):
            _err(errors, "BAD_TYPE", "$.include_workings", "Expected boolean")
        if msg["expected_bundle_sha256"] is not None:
            _check_sha(msg["expected_bundle_sha256"], "$.expected_bundle_sha256", cfg, errors)
        if not isinstance(msg["payload"], dict):
            _err(errors, "BAD_TYPE", "$.payload", "payload must be object")

    return len(errors) == 0, errors


def validate_response(msg: Any, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]]]:
    """Validate an unpacked wire RESPONSE message."""
    cfg = PARAMS if params is None else params
    errors: list[dict[str, str]] = []
    if not isinstance(msg, dict):
        _err(errors, "BAD_TYPE", "$", "Response must be an object")
        return False, errors

    op = msg.get("op")
    if op not in cfg["allowed_ops"]:
        _err(errors, "BAD_OP", "$.op", f"Unknown op {op!r}")
        return False, errors

    resp_keys = PING_RESP_KEYS if op == "PING" else (SHUTDOWN_RESP_KEYS if op == "SHUTDOWN" else COMPUTE_RESP_KEYS)
    if not _check_closed(msg, resp_keys, "$", errors):
        return False, errors

    if msg["protocol_version"] != cfg["protocol_version"]:
        _err(errors, "BAD_PROTOCOL_VERSION", "$.protocol_version", "Invalid protocol_version")
    _check_req_id(msg["request_id"], "$.request_id", cfg, errors)
    _check_claims(msg["claims"], "$.claims", errors)

    if op == "PING":
        if msg["status"] != "OK":
            _err(errors, "BAD_STATUS", "$.status", "PING status must be OK")
        _check_sha(msg["pack_manifest_sha256"], "$.pack_manifest_sha256", cfg, errors)
        cs = msg["calls_served"]
        if isinstance(cs, bool) or not isinstance(cs, int) or cs < 0:
            _err(errors, "BAD_COUNTER", "$.calls_served", "calls_served must be int >= 0")
    elif op == "SHUTDOWN":
        if msg["status"] != "BYE":
            _err(errors, "BAD_STATUS", "$.status", "SHUTDOWN status must be BYE")
        cs = msg["calls_served"]
        if isinstance(cs, bool) or not isinstance(cs, int) or cs < 0:
            _err(errors, "BAD_COUNTER", "$.calls_served", "calls_served must be int >= 0")
    elif op == "COMPUTE":
        st = msg["status"]
        if st not in ("OK", "ERROR"):
            _err(errors, "BAD_STATUS", "$.status", "COMPUTE status must be OK or ERROR")
        dm = msg["duration_ms"]
        if isinstance(dm, bool) or not isinstance(dm, int) or dm < 0:
            _err(errors, "BAD_COUNTER", "$.duration_ms", "duration_ms must be int >= 0")
        if st == "OK":
            if not isinstance(msg["result"], dict):
                _err(errors, "OK_WITHOUT_RESULT", "$.result", "OK response requires result object")
            if msg["error"] is not None:
                _err(errors, "OK_WITH_ERROR", "$.error", "OK response requires error null")
            pm = msg["pack_manifest"]
            if not isinstance(pm, list) or len(pm) < 1 or len(pm) > cfg["max_packs"]:
                _err(errors, "BAD_PACK_MANIFEST", "$.pack_manifest", "OK requires 1..max_packs PackRef array")
            else:
                for i, pr in enumerate(pm):
                    if _check_closed(pr, PACKREF_KEYS, f"$.pack_manifest[{i}]", errors):
                        if not isinstance(pr["pack_id"], str) or not pr["pack_id"]:
                            _err(errors, "BAD_PACK_REF", f"$.pack_manifest[{i}].pack_id", "Empty pack_id")
                        if not isinstance(pr["pack_version"], str) or not pr["pack_version"]:
                            _err(errors, "BAD_PACK_REF", f"$.pack_manifest[{i}].pack_version", "Empty pack_version")
        elif st == "ERROR":
            if msg["result"] is not None:
                _err(errors, "ERROR_WITH_RESULT", "$.result", "ERROR response requires result null")
            err_obj = msg["error"]
            if _check_closed(err_obj, ERROR_KEYS, "$.error", errors):
                if err_obj["code"] not in cfg["allowed_error_codes"]:
                    _err(errors, "BAD_ERROR_CODE", "$.error.code", f"Disallowed error code {err_obj['code']!r}")
                det = err_obj["detail"]
                if not isinstance(det, str) or not det or len(det) > cfg["max_error_detail_len"]:
                    _err(errors, "BAD_ERROR_DETAIL", "$.error.detail", "Invalid error detail string")
            if msg["pack_manifest"] is not None and not isinstance(msg["pack_manifest"], list):
                _err(errors, "BAD_TYPE", "$.pack_manifest", "pack_manifest must be null or array on ERROR")

    return len(errors) == 0, errors


def correlate_exchange(
    request_msg: dict[str, Any],
    response_msg: dict[str, Any],
    params: dict[str, Any] | None = None,
) -> tuple[bool, list[dict[str, str]]]:
    """Verify request and response match cleanly across the IPC channel."""
    cfg = PARAMS if params is None else params
    ok_req, err_req = validate_request(request_msg, cfg)
    if not ok_req:
        return False, err_req
    ok_resp, err_resp = validate_response(response_msg, cfg)
    if not ok_resp:
        return False, err_resp
    errors: list[dict[str, str]] = []
    if request_msg["request_id"] != response_msg["request_id"]:
        _err(errors, "REQUEST_ID_MISMATCH", "$.request_id", "Response request_id does not match request")
    if request_msg["op"] != response_msg["op"]:
        _err(errors, "OP_MISMATCH", "$.op", "Response op does not match request")
    return len(errors) == 0, errors


def should_recycle_worker(calls_served: int, params: dict[str, Any] | None = None) -> bool:
    """True when worker hit max_calls_per_worker limit per ADR-013."""
    cfg = PARAMS if params is None else params
    if isinstance(calls_served, bool) or not isinstance(calls_served, int) or calls_served < 0:
        raise ProtocolError("BAD_COUNTER", "$.calls_served", "calls_served must be int >= 0")
    return calls_served >= cfg["max_calls_per_worker"]


def encode_frame(msg: dict[str, Any], params: dict[str, Any] | None = None) -> bytes:
    """Encode message dict into 4-byte >I length-prefixed UTF-8 JSON frame."""
    cfg = PARAMS if params is None else params
    _check_depth_and_types(msg, "$", 1, cfg["max_json_depth"])
    data = json.dumps(msg, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    n = len(data)
    if n < 1 or n > cfg["max_frame_bytes"]:
        raise ProtocolError("OVERSIZE_FRAME", "$", f"Encoded frame size {n} out of bounds")
    return struct.pack(">I", n) + data


def decode_frame(frame_bytes: bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Decode one complete 4-byte >I frame buffer back to strict JSON object."""
    cfg = PARAMS if params is None else params
    hdr_len = cfg["header_bytes"]
    if not isinstance(frame_bytes, (bytes, bytearray)) or len(frame_bytes) < hdr_len:
        raise ProtocolError("TRUNCATED_FRAME", "$", "Buffer shorter than 4-byte header")
    (n,) = struct.unpack(">I", bytes(frame_bytes[:hdr_len]))
    if n == 0:
        raise ProtocolError("ZERO_LENGTH_FRAME", "$", "Frame length must be >= 1")
    if n > cfg["max_frame_bytes"]:
        raise ProtocolError("OVERSIZE_FRAME", "$", f"Frame length {n} exceeds max_frame_bytes")
    body = bytes(frame_bytes[hdr_len:])
    if len(body) < n:
        raise ProtocolError("TRUNCATED_FRAME", "$", f"Expected {n} payload bytes, got {len(body)}")
    if len(body) > n:
        raise ProtocolError("TRAILING_BYTES", "$", f"Unexpected {len(body) - n} trailing byte(s)")
    parsed = parse_strict_json(body, cfg)
    if not isinstance(parsed, dict):
        raise ProtocolError("BAD_TYPE", "$", "Frame JSON root must be object")
    return parsed


def read_exact(stream: BinaryIO, count: int, chunk_limit: int) -> bytes:
    """Accumulate exactly `count` bytes across short pipe reads, or return short bytes on EOF."""
    chunks: list[bytes] = []
    remaining = count
    while remaining > 0:
        step = min(remaining, chunk_limit)
        part = stream.read(step)
        if not part:
            break
        chunks.append(part)
        remaining -= len(part)
    return b"".join(chunks)


def read_frame(stream: BinaryIO, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Read one framed message from binary stream. Returns None on clean EOF; checks length BEFORE allocating payload."""
    cfg = PARAMS if params is None else params
    hdr_len = cfg["header_bytes"]
    chunk_limit = cfg["read_chunk_bytes"]
    hdr = read_exact(stream, hdr_len, hdr_len)
    if len(hdr) == 0:
        return None
    if len(hdr) < hdr_len:
        raise ProtocolError("TRUNCATED_FRAME", "$", f"Truncated frame header ({len(hdr)} bytes)")
    (n,) = struct.unpack(">I", hdr)
    if n == 0:
        raise ProtocolError("ZERO_LENGTH_FRAME", "$", "Frame length 0 not allowed")
    if n > cfg["max_frame_bytes"]:
        raise ProtocolError("OVERSIZE_FRAME", "$", f"Header declared {n} bytes > max_frame_bytes")
    payload = read_exact(stream, n, chunk_limit)
    if len(payload) < n:
        raise ProtocolError("TRUNCATED_FRAME", "$", f"Expected {n} payload bytes, got {len(payload)}")
    parsed = parse_strict_json(payload, cfg)
    if not isinstance(parsed, dict):
        raise ProtocolError("BAD_TYPE", "$", "Frame root must be JSON object")
    return parsed


def write_frame(stream: BinaryIO, msg: dict[str, Any], params: dict[str, Any] | None = None) -> None:
    """Encode and flush one framed message to binary stream."""
    raw = encode_frame(msg, params=params)
    stream.write(raw)
    stream.flush()


def serve_stream(
    in_stream: BinaryIO,
    out_stream: BinaryIO,
    compute_handler: Callable[[dict[str, Any]], dict[str, Any]],
    *,
    pack_manifest_sha256: str,
    pack_manifest: list[dict[str, str]],
    params: dict[str, Any] | None = None,
) -> int:
    """Process framed requests until clean EOF, SHUTDOWN, or wire protocol violation."""
    cfg = PARAMS if params is None else params
    calls = 0
    claims = {k: False for k in CLAIMS_KEYS}
    while True:
        try:
            req = read_frame(in_stream, cfg)
        except ProtocolError as exc:
            if exc.code in ("OVERSIZE_FRAME", "TRUNCATED_FRAME", "ZERO_LENGTH_FRAME"):
                return calls
            write_frame(
                out_stream,
                {
                    "protocol_version": cfg["protocol_version"],
                    "request_id": "invalid_frame_err",
                    "op": "COMPUTE",
                    "status": "ERROR",
                    "result": None,
                    "error": {"code": "ENGINE_CONTRACT_VIOLATION", "detail": exc.message[: cfg["max_error_detail_len"]]},
                    "pack_manifest": None,
                    "duration_ms": 0,
                    "claims": claims,
                },
                cfg,
            )
            continue
        if req is None:
            return calls

        ok_req, req_errs = validate_request(req, cfg)
        rid = req.get("request_id") if isinstance(req.get("request_id"), str) and RE_REQ_ID.fullmatch(req["request_id"]) else "invalid_req_id00"
        if not ok_req:
            write_frame(
                out_stream,
                {
                    "protocol_version": cfg["protocol_version"],
                    "request_id": rid[: cfg["max_request_id_len"]] if len(rid) >= cfg["min_request_id_len"] else "invalid_req_id00",
                    "op": "COMPUTE",
                    "status": "ERROR",
                    "result": None,
                    "error": {"code": "INPUT_REJECTED", "detail": req_errs[0]["message"][: cfg["max_error_detail_len"]]},
                    "pack_manifest": None,
                    "duration_ms": 0,
                    "claims": claims,
                },
                cfg,
            )
            continue

        op = req["op"]
        if op == "PING":
            write_frame(
                out_stream,
                {
                    "protocol_version": cfg["protocol_version"],
                    "request_id": req["request_id"],
                    "op": "PING",
                    "status": "OK",
                    "pack_manifest_sha256": pack_manifest_sha256,
                    "calls_served": calls,
                    "claims": claims,
                },
                cfg,
            )
        elif op == "SHUTDOWN":
            write_frame(
                out_stream,
                {
                    "protocol_version": cfg["protocol_version"],
                    "request_id": req["request_id"],
                    "op": "SHUTDOWN",
                    "status": "BYE",
                    "calls_served": calls,
                    "claims": claims,
                },
                cfg,
            )
            return calls
        elif op == "COMPUTE":
            calls += 1
            try:
                res = compute_handler(req)
                write_frame(
                    out_stream,
                    {
                        "protocol_version": cfg["protocol_version"],
                        "request_id": req["request_id"],
                        "op": "COMPUTE",
                        "status": "OK",
                        "result": res,
                        "error": None,
                        "pack_manifest": pack_manifest,
                        "duration_ms": 1,
                        "claims": claims,
                    },
                    cfg,
                )
            except ProtocolError as exc:
                code = exc.code if exc.code in cfg["allowed_error_codes"] else "ENGINE_ERROR"
                write_frame(
                    out_stream,
                    {
                        "protocol_version": cfg["protocol_version"],
                        "request_id": req["request_id"],
                        "op": "COMPUTE",
                        "status": "ERROR",
                        "result": None,
                        "error": {"code": code, "detail": exc.message[: cfg["max_error_detail_len"]]},
                        "pack_manifest": pack_manifest,
                        "duration_ms": 0,
                        "claims": claims,
                    },
                    cfg,
                )
            except Exception:
                write_frame(
                    out_stream,
                    {
                        "protocol_version": cfg["protocol_version"],
                        "request_id": req["request_id"],
                        "op": "COMPUTE",
                        "status": "ERROR",
                        "result": None,
                        "error": {"code": "ENGINE_ERROR", "detail": "Engine compute failed"},
                        "pack_manifest": None,
                        "duration_ms": 0,
                        "claims": claims,
                    },
                    cfg,
                )


def validate(doc: Any, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Validate an ENGINE_PROTOCOL_V1 wrapper {kind: REQUEST|RESPONSE, message: {...}}."""
    cfg = PARAMS if params is None else params
    errors: list[dict[str, str]] = []
    try:
        _check_depth_and_types(doc, "$", 1, cfg["max_json_depth"])
    except ProtocolError as exc:
        _err(errors, exc.code, exc.path, exc.message)
        return False, errors, {}

    if not _check_closed(doc, WRAPPER_KEYS, "$", errors):
        return False, errors, {}

    kind = doc["kind"]
    msg = doc["message"]
    if kind == "REQUEST":
        ok, sub_err = validate_request(msg, cfg)
    elif kind == "RESPONSE":
        ok, sub_err = validate_response(msg, cfg)
    else:
        _err(errors, "BAD_KIND", "$.kind", "kind must be REQUEST or RESPONSE")
        return False, errors, {}

    if not ok:
        return False, sub_err, {}
    return True, [], {"kind": kind, "op": msg["op"], "request_id": msg["request_id"]}


def validate_json(raw: str | bytes, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Parse strict JSON wrapper and validate ENGINE_PROTOCOL_V1 message."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except ProtocolError as exc:
        return False, [{"code": exc.code, "path": exc.path, "message": exc.message}], {}
    return validate(parsed, cfg)


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Standard 7-key validation envelope."""
    cfg = PARAMS if params is None else params
    ok, errors, summary = validate(doc, cfg)
    claims = {k: False for k in CLAIMS_KEYS}
    if not ok:
        return {
            "pack_id": cfg["contract_id"],
            "pack_version": cfg["contract_version"],
            "status": "INPUT_REJECTED",
            "results": {"valid": False, "error_count": len(errors), "errors": errors, "claims": claims},
            "workings": [{"step": "EP-VAL", "error_count": len(errors)}],
            "warnings": [],
            "scope_blocked": [],
        }
    return {
        "pack_id": cfg["contract_id"],
        "pack_version": cfg["contract_version"],
        "status": "CALCULATED_UNAPPROVED",
        "results": {"valid": True, "summary": summary, "claims": claims},
        "workings": [{"step": "EP-VAL", "summary": summary}],
        "warnings": [],
        "scope_blocked": [],
    }


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON and run ENGINE_PROTOCOL_V1 validation envelope."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except ProtocolError as exc:
        claims = {k: False for k in CLAIMS_KEYS}
        return {
            "pack_id": cfg["contract_id"],
            "pack_version": cfg["contract_version"],
            "status": "INPUT_REJECTED",
            "results": {
                "valid": False,
                "error_count": 1,
                "errors": [{"code": exc.code, "path": exc.path, "message": exc.message}],
                "claims": claims,
            },
            "workings": [{"step": "EP-PARSE", "error_code": exc.code}],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed, cfg)
