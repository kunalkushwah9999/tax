"""Mutation harness for ENGINE_PROTOCOL_V1 reference_model.py (stdlib only)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str]] = [
    (
        "M01_allow_oversize_read_frame",
        'if n > cfg["max_frame_bytes"]:\n        raise ProtocolError("OVERSIZE_FRAME", "$", f"Header declared',
        'if False:\n        raise ProtocolError("OVERSIZE_FRAME", "$", f"Header declared',
    ),
    (
        "M02_allow_zero_length_frame",
        'if n == 0:\n        raise ProtocolError("ZERO_LENGTH_FRAME", "$", "Frame length 0',
        'if False:\n        raise ProtocolError("ZERO_LENGTH_FRAME", "$", "Frame length 0',
    ),
    (
        "M03_allow_truncated_header",
        'if len(hdr) < hdr_len:\n        raise ProtocolError("TRUNCATED_FRAME"',
        'if False:\n        raise ProtocolError("TRUNCATED_FRAME"',
    ),
    (
        "M04_allow_truncated_payload",
        'if len(payload) < n:\n        raise ProtocolError("TRUNCATED_FRAME"',
        'if False:\n        raise ProtocolError("TRUNCATED_FRAME"',
    ),
    (
        "M05_allow_decode_trailing_bytes",
        'if len(body) > n:\n        raise ProtocolError("TRAILING_BYTES"',
        'if False:\n        raise ProtocolError("TRAILING_BYTES"',
    ),
    (
        "M06_allow_request_id_mismatch_correlation",
        'if request_msg["request_id"] != response_msg["request_id"]:',
        "if False:",
    ),
    (
        "M07_allow_op_mismatch_correlation",
        'if request_msg["op"] != response_msg["op"]:',
        "if False:",
    ),
    (
        "M08_allow_bad_op",
        'if op not in cfg["allowed_ops"]:\n        _err(errors, "BAD_OP"',
        'if False:\n        _err(errors, "BAD_OP"',
    ),
    (
        "M09_allow_bad_protocol_version_req",
        'if msg["protocol_version"] != cfg["protocol_version"]:\n        _err(errors, "BAD_PROTOCOL_VERSION"',
        'if False:\n        _err(errors, "BAD_PROTOCOL_VERSION"',
    ),
    (
        "M10_allow_bad_request_id",
        'or not RE_REQ_ID.fullmatch(val)\n    ):',
        "or False\n    ):",
    ),
    (
        "M11_allow_claim_flag_true",
        'if node[k] is not False:\n            _err(errors, "CLAIM_FLAG_MUST_BE_FALSE"',
        'if False:\n            _err(errors, "CLAIM_FLAG_MUST_BE_FALSE"',
    ),
    (
        "M12_allow_ok_without_result",
        'if not isinstance(msg["result"], dict):\n                _err(errors, "OK_WITHOUT_RESULT"',
        'if False:\n                _err(errors, "OK_WITHOUT_RESULT"',
    ),
    (
        "M13_allow_ok_with_error",
        'if msg["error"] is not None:\n                _err(errors, "OK_WITH_ERROR"',
        'if False:\n                _err(errors, "OK_WITH_ERROR"',
    ),
    (
        "M14_allow_error_with_result",
        'if msg["result"] is not None:\n                _err(errors, "ERROR_WITH_RESULT"',
        'if False:\n                _err(errors, "ERROR_WITH_RESULT"',
    ),
    (
        "M15_allow_disallowed_error_code",
        'if err_obj["code"] not in cfg["allowed_error_codes"]:',
        "if False:",
    ),
    (
        "M16_allow_negative_duration",
        'if isinstance(dm, bool) or not isinstance(dm, int) or dm < 0:',
        "if False:",
    ),
    (
        "M17_allow_bool_calls_served",
        'cs = msg["calls_served"]\n        if isinstance(cs, bool) or not isinstance(cs, int) or cs < 0:',
        'cs = msg["calls_served"]\n        if not isinstance(cs, int) or cs < 0:',
    ),
    (
        "M18_allow_empty_pack_manifest_on_ok",
        'if not isinstance(pm, list) or len(pm) < 1 or len(pm) > cfg["max_packs"]:',
        "if False:",
    ),
    (
        "M19_break_recycle_boundary",
        'return calls_served >= cfg["max_calls_per_worker"]',
        'return calls_served > cfg["max_calls_per_worker"]',
    ),
    (
        "M20_allow_json_floats",
        'raise ProtocolError("BAD_NUMBER", "$", f"Float literal not allowed on wire: {token!r}")',
        "return Decimal(token)",
    ),
    (
        "M21_allow_duplicate_json_keys",
        'if k in out:\n            raise ProtocolError("DUPLICATE_KEY"',
        'if False:\n            raise ProtocolError("DUPLICATE_KEY"',
    ),
    (
        "M22_skip_json_depth_limit",
        'if depth > max_depth:\n        raise ProtocolError("BAD_JSON"',
        'if depth > max_depth + 100:\n        raise ProtocolError("BAD_JSON"',
    ),
    (
        "M23_allow_unknown_field",
        'if k not in allowed:\n            _err(errors, "UNKNOWN_FIELD"',
        'if False:\n            _err(errors, "UNKNOWN_FIELD"',
    ),
    (
        "M24_allow_ping_wrong_status",
        'if msg["status"] != "OK":\n            _err(errors, "BAD_STATUS", "$.status", "PING',
        'if False:\n            _err(errors, "BAD_STATUS", "$.status", "PING',
    ),
    (
        "M25_allow_non_dict_payload",
        'if not isinstance(msg["payload"], dict):',
        "if False:",
    ),
    (
        "M26_allow_bad_compute_period",
        'if msg["period"] != cfg["period"]:',
        "if False:",
    ),
]


def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="ep_mut_") as tmp:
        wdir = Path(tmp) / "ENGINE_PROTOCOL_V1"
        shutil.copytree(PACK_DIR, wdir)
        target = wdir / "reference_model.py"

        for name, old, new in MUTATIONS:
            if old not in src:
                print(f"MUTANT PATCH ERROR: {name} target not found", file=sys.stderr)
                return 2
            target.write_text(src.replace(old, new, 1), encoding="utf-8", newline="\n")
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(wdir), "-p", "test*.py", "--failfast"],
                cwd=str(wdir),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
            if proc.returncode != 0:
                killed += 1
            else:
                survivors.append(name)

    planted = len(MUTATIONS)
    if survivors:
        print(f"SURVIVING MUTANTS: {survivors}", file=sys.stderr)
    print(f"mutants planted: {planted}, killed: {killed}")
    return 0 if killed == planted else 1


if __name__ == "__main__":
    raise SystemExit(main())
