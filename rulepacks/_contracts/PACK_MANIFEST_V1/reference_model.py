"""Reference validator, digest builder, and live disk verifier for PACK_MANIFEST_V1 (stdlib only)."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

PACK_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = PACK_DIR / "pack_manifest.schema.json"

RE_PACK_ID = re.compile(r"^[A-Z0-9_]{3,64}\Z")
RE_VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9._-]+)?\Z")
RE_CONTRACT_DIR = re.compile(r"^rulepacks/_contracts/[A-Za-z0-9_]+\Z")
RE_PACK_DIR = re.compile(r"^rulepacks/[A-Za-z0-9_]+\Z")
RE_MODULE = re.compile(r"^[A-Za-z0-9_]+\.py\Z")
RE_SHA256 = re.compile(r"^[0-9a-f]+\Z")
RE_MANIFEST_LINE = re.compile(r"^([0-9a-f]{64}) +(?:\d+ +)?(.+)\Z")

TOP_KEYS = (
    "manifest_version",
    "period",
    "assessment_year",
    "status",
    "claims",
    "contracts",
    "pipeline",
    "bundle_sha256",
)
CONTRACT_KEYS = ("pack_id", "pack_version", "relative_dir", "manifest_sha256", "status", "claims")
PIPELINE_KEYS = (
    "pack_id",
    "pack_version",
    "stage",
    "order_index",
    "period",
    "relative_dir",
    "entrypoint_module",
    "entrypoint_fn",
    "contract_version",
    "manifest_sha256",
    "entrypoint_sha256",
    "status",
    "claims",
)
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
EXCLUDED_DIRS = {"__pycache__", ".git", ".pytest_cache", ".mypy_cache"}
EXCLUDED_FILES = {"MANIFEST.sha256", ".DS_Store"}


class InputError(ValueError):
    """Raised when strict JSON parsing, canonicalization, or binding fails."""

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
    raise InputError("BAD_NUMBER", "$", f"Float literal not allowed: {token!r}")


def _reject_const(token: str) -> Any:
    raise InputError("BAD_NUMBER", "$", f"Non-finite constant not allowed: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise InputError("DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth_and_types(obj: Any, path: str, depth: int, max_depth: int) -> None:
    if depth > max_depth:
        raise InputError("BAD_JSON", path, f"Depth exceeds {max_depth}")
    if isinstance(obj, (bool, int, str)) or obj is None:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise InputError("BAD_JSON", path, "Keys must be strings")
            _check_depth_and_types(v, f"{path}.{k}", depth + 1, max_depth)
        return
    if isinstance(obj, list):
        for i, item in enumerate(obj):
            _check_depth_and_types(item, f"{path}[{i}]", depth + 1, max_depth)
        return
    raise InputError("BAD_TYPE", path, f"Unsupported value type {type(obj).__name__}")


def parse_strict_json(raw: str | bytes, params: dict[str, Any] | None = None) -> Any:
    """Parse strict UTF-8 JSON without BOM, floats, NaN, duplicates, or deep nesting."""
    cfg = PARAMS if params is None else params
    if isinstance(raw, bytes):
        if len(raw) > cfg["max_json_bytes"]:
            raise InputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise InputError("BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > cfg["max_json_bytes"]:
            raise InputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        text = raw
    else:
        raise InputError("BAD_TYPE", "$", "Expected JSON str or bytes")
    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except InputError:
        raise
    except json.JSONDecodeError as exc:
        raise InputError("BAD_JSON", "$", f"Malformed JSON: {exc.msg}") from exc
    _check_depth_and_types(parsed, "$", 1, cfg["max_json_depth"])
    return parsed


def _err(errors: list[dict[str, str]], code: str, path: str, message: str) -> None:
    errors.append({"code": code, "path": path, "message": message})


def _check_closed(
    node: Any,
    keys: tuple[str, ...],
    path: str,
    errors: list[dict[str, str]],
) -> bool:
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


def _check_claims(node: Any, path: str, errors: list[dict[str, str]]) -> None:
    if not _check_closed(node, CLAIMS_KEYS, path, errors):
        return
    for k in CLAIMS_KEYS:
        if node[k] is not False:
            _err(errors, "CLAIM_FLAG_MUST_BE_FALSE", f"{path}.{k}", f"{k} must be strictly false")


def _check_sha(val: Any, path: str, length: int, errors: list[dict[str, str]]) -> bool:
    if not isinstance(val, str) or len(val) != length or not RE_SHA256.fullmatch(val):
        _err(errors, "INVALID_SHA256", path, f"Expected {length}-char lowercase hex digest")
        return False
    return True


def _check_safe_rel(val: Any, pattern: re.Pattern[str], max_len: int, path: str, errors: list[dict[str, str]]) -> str | None:
    if not isinstance(val, str) or not val or len(val) > max_len:
        _err(errors, "INVALID_PATH", path, "Invalid path value")
        return None
    if ".." in val or "\\" in val or ":" in val or val.startswith("/") or "//" in val:
        _err(errors, "PATH_TRAVERSAL", path, f"Unsafe path {val!r}")
        return None
    if not pattern.fullmatch(val):
        _err(errors, "INVALID_PATH", path, f"Path {val!r} does not match allowed pattern")
        return None
    return val


def compute_bundle_sha256(doc: dict[str, Any]) -> str:
    """Compute canonical SHA-256 over manifest period, contracts, and pipeline."""
    payload = {
        "manifest_version": doc["manifest_version"],
        "period": doc["period"],
        "assessment_year": doc["assessment_year"],
        "contracts": doc["contracts"],
        "pipeline": doc["pipeline"],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate(doc: Any, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Validate an already-parsed PACK_MANIFEST_V1 object."""
    cfg = PARAMS if params is None else params
    errors: list[dict[str, str]] = []

    try:
        _check_depth_and_types(doc, "$", 1, cfg["max_json_depth"])
    except InputError as exc:
        _err(errors, exc.code, exc.path, exc.message)
        return False, errors, {}

    if not _check_closed(doc, TOP_KEYS, "$", errors):
        return False, errors, {}

    if doc["manifest_version"] != cfg["manifest_version"]:
        _err(errors, "BAD_VERSION", "$.manifest_version", "Invalid manifest_version")
    if doc["period"] != cfg["period"]:
        _err(errors, "BAD_PERIOD", "$.period", "Invalid period")
    if doc["assessment_year"] != cfg["assessment_year"]:
        _err(errors, "BAD_AY", "$.assessment_year", "Invalid assessment_year")
    if doc["status"] not in cfg["allowed_statuses"]:
        _err(errors, "BAD_STATUS", "$.status", "Invalid manifest status")
    _check_claims(doc["claims"], "$.claims", errors)
    sha_ok = _check_sha(doc["bundle_sha256"], "$.bundle_sha256", cfg["sha256_hex_length"], errors)

    seen_ids: set[str] = set()
    contracts = doc["contracts"]
    if not isinstance(contracts, list):
        _err(errors, "BAD_TYPE", "$.contracts", "contracts must be array")
    else:
        if len(contracts) < cfg["min_entries"] or len(contracts) > cfg["max_entries"]:
            _err(errors, "ARRAY_BOUNDS", "$.contracts", "contracts count out of bounds")
        for idx, item in enumerate(contracts):
            p = f"$.contracts[{idx}]"
            if not _check_closed(item, CONTRACT_KEYS, p, errors):
                continue
            pid = item["pack_id"]
            if not isinstance(pid, str) or not RE_PACK_ID.fullmatch(pid):
                _err(errors, "BAD_PACK_ID", f"{p}.pack_id", "Invalid pack_id")
            elif pid in seen_ids:
                _err(errors, "DUPLICATE_PACK_ID", f"{p}.pack_id", f"Duplicate pack_id {pid!r}")
            else:
                seen_ids.add(pid)
            if not isinstance(item["pack_version"], str) or not RE_VERSION.fullmatch(item["pack_version"]):
                _err(errors, "BAD_VERSION", f"{p}.pack_version", "Invalid pack_version")
            _check_safe_rel(item["relative_dir"], RE_CONTRACT_DIR, cfg["max_path_len"], f"{p}.relative_dir", errors)
            _check_sha(item["manifest_sha256"], f"{p}.manifest_sha256", cfg["sha256_hex_length"], errors)
            if item["status"] not in cfg["allowed_statuses"]:
                _err(errors, "BAD_STATUS", f"{p}.status", "Invalid status")
            _check_claims(item["claims"], f"{p}.claims", errors)

    pipeline = doc["pipeline"]
    stage_ranks: dict[str, int] = cfg["stage_ranks"]
    singletons = set(cfg["singleton_stages"])
    seen_singletons: set[str] = set()
    last_rank = -1
    seen_stages: list[str] = []

    if not isinstance(pipeline, list):
        _err(errors, "BAD_TYPE", "$.pipeline", "pipeline must be array")
    else:
        if len(pipeline) < cfg["min_entries"] or len(pipeline) > cfg["max_entries"]:
            _err(errors, "ARRAY_BOUNDS", "$.pipeline", "pipeline count out of bounds")
        for idx, item in enumerate(pipeline):
            p = f"$.pipeline[{idx}]"
            if not _check_closed(item, PIPELINE_KEYS, p, errors):
                continue
            pid = item["pack_id"]
            if not isinstance(pid, str) or not RE_PACK_ID.fullmatch(pid):
                _err(errors, "BAD_PACK_ID", f"{p}.pack_id", "Invalid pack_id")
            elif pid in seen_ids:
                _err(errors, "DUPLICATE_PACK_ID", f"{p}.pack_id", f"Duplicate pack_id {pid!r}")
            else:
                seen_ids.add(pid)
            if not isinstance(item["pack_version"], str) or not RE_VERSION.fullmatch(item["pack_version"]):
                _err(errors, "BAD_VERSION", f"{p}.pack_version", "Invalid pack_version")

            stage = item["stage"]
            if not isinstance(stage, str) or stage not in stage_ranks:
                _err(errors, "BAD_STAGE", f"{p}.stage", f"Unknown pipeline stage {stage!r}")
            else:
                rank = stage_ranks[stage]
                if rank < last_rank:
                    _err(
                        errors,
                        "ADR012_ORDER_VIOLATION",
                        f"{p}.stage",
                        f"Stage {stage} (rank {rank}) violates monotonic ADR-012 order after rank {last_rank}",
                    )
                last_rank = rank
                if stage in singletons:
                    if stage in seen_singletons:
                        _err(errors, "DUPLICATE_STAGE", f"{p}.stage", f"Duplicate singleton stage {stage}")
                    seen_singletons.add(stage)
                seen_stages.append(stage)

            oi = item["order_index"]
            if isinstance(oi, bool) or not isinstance(oi, int) or oi != idx:
                _err(errors, "BAD_ORDER_INDEX", f"{p}.order_index", f"Expected contiguous order_index {idx}")

            if item["period"] != doc["period"]:
                _err(errors, "PERIOD_MISMATCH", f"{p}.period", "Entry period must match manifest period")

            _check_safe_rel(item["relative_dir"], RE_PACK_DIR, cfg["max_path_len"], f"{p}.relative_dir", errors)
            _check_safe_rel(item["entrypoint_module"], RE_MODULE, cfg["max_path_len"], f"{p}.entrypoint_module", errors)
            if item["entrypoint_fn"] not in cfg["allowed_entrypoints"]:
                _err(errors, "BAD_ENTRYPOINT", f"{p}.entrypoint_fn", "Invalid entrypoint_fn")
            if item["contract_version"] not in cfg["allowed_contract_versions"]:
                _err(errors, "BAD_CONTRACT_VERSION", f"{p}.contract_version", "Invalid contract_version")
            _check_sha(item["manifest_sha256"], f"{p}.manifest_sha256", cfg["sha256_hex_length"], errors)
            _check_sha(item["entrypoint_sha256"], f"{p}.entrypoint_sha256", cfg["sha256_hex_length"], errors)
            if item["status"] not in cfg["allowed_statuses"]:
                _err(errors, "BAD_STATUS", f"{p}.status", "Invalid entry status")
            _check_claims(item["claims"], f"{p}.claims", errors)

    if len(errors) == 0 and sha_ok:
        expected_bundle = compute_bundle_sha256(doc)
        if doc["bundle_sha256"] != expected_bundle:
            _err(
                errors,
                "BUNDLE_SHA256_MISMATCH",
                "$.bundle_sha256",
                f"Expected {expected_bundle}, got {doc['bundle_sha256']}",
            )

    ok = len(errors) == 0
    summary = (
        {
            "period": doc["period"],
            "contracts_count": len(contracts),
            "pipeline_count": len(pipeline),
            "stages": seen_stages,
            "bundle_sha256": doc["bundle_sha256"],
        }
        if ok
        else {}
    )
    return ok, errors, summary


def validate_json(raw: str | bytes, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Parse strict JSON and validate PACK_MANIFEST_V1."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except InputError as exc:
        return False, [{"code": exc.code, "path": exc.path, "message": exc.message}], {}
    return validate(parsed, cfg)


def _sha256_file(path: Path, chunk_bytes: int) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_bytes)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _verify_pack_dir(
    entry: dict[str, Any],
    repo_root: Path,
    p_prefix: str,
    cfg: dict[str, Any],
    errors: list[dict[str, str]],
    *,
    is_pipeline: bool,
) -> None:
    chunk_bytes = cfg["read_chunk_bytes"]
    rel_dir = entry["relative_dir"]
    pack_dir = repo_root / rel_dir
    if not pack_dir.is_dir() or pack_dir.is_symlink():
        _err(errors, "MISSING_PACK_DIR", f"{p_prefix}.relative_dir", f"Missing or symlinked dir {rel_dir}")
        return

    manifest_path = pack_dir / "MANIFEST.sha256"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        _err(errors, "MISSING_MANIFEST", f"{p_prefix}.manifest_sha256", f"Missing MANIFEST.sha256 in {rel_dir}")
        return

    actual_manifest_sha = _sha256_file(manifest_path, chunk_bytes)
    if actual_manifest_sha != entry["manifest_sha256"]:
        _err(
            errors,
            "MANIFEST_SHA256_MISMATCH",
            f"{p_prefix}.manifest_sha256",
            f"MANIFEST.sha256 changed in {rel_dir}",
        )

    listed_local: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        m = RE_MANIFEST_LINE.fullmatch(line)
        if not m:
            _err(errors, "MALFORMED_MANIFEST", f"{p_prefix}.manifest_sha256", f"Malformed line in {rel_dir}/MANIFEST.sha256")
            continue
        exp_hex, raw_rel = m.group(1), m.group(2)
        if ".." in raw_rel or "\\" in raw_rel or raw_rel.startswith("/"):
            _err(errors, "PATH_TRAVERSAL", f"{p_prefix}.manifest_sha256", f"Unsafe manifest path {raw_rel!r}")
            continue
        if raw_rel.startswith("contrib/"):
            ext = repo_root / raw_rel
            if not ext.is_file() or ext.is_symlink():
                _err(errors, "MISSING_PINNED_FILE", f"{p_prefix}.manifest_sha256", f"Missing {raw_rel}")
            elif _sha256_file(ext, chunk_bytes) != exp_hex:
                _err(errors, "PINNED_FILE_HASH_MISMATCH", f"{p_prefix}.manifest_sha256", f"Hash mismatch for {raw_rel}")
            continue
        local_rel = raw_rel[len(rel_dir) + 1 :] if raw_rel.startswith(rel_dir + "/") else raw_rel
        listed_local[local_rel] = exp_hex

    disk_local: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(pack_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        cur = Path(dirpath)
        for name in sorted(filenames):
            if name in EXCLUDED_FILES or name.endswith(".pyc"):
                continue
            fp = cur / name
            if fp.is_symlink():
                _err(errors, "SYMLINK_FORBIDDEN", f"{p_prefix}.relative_dir", f"Symlink {fp.name} forbidden")
                continue
            disk_local.add(fp.relative_to(pack_dir).as_posix())

    for extra in sorted(disk_local - set(listed_local)):
        _err(errors, "UNPINNED_DISK_FILE", f"{p_prefix}.relative_dir", f"Unpinned file in {rel_dir}: {extra}")
    for missing in sorted(set(listed_local) - disk_local):
        _err(errors, "MISSING_PINNED_FILE", f"{p_prefix}.relative_dir", f"Missing pinned file in {rel_dir}: {missing}")
    for rel in sorted(disk_local & set(listed_local)):
        if _sha256_file(pack_dir / rel, chunk_bytes) != listed_local[rel]:
            _err(errors, "PINNED_FILE_HASH_MISMATCH", f"{p_prefix}.manifest_sha256", f"Tampered file {rel_dir}/{rel}")

    if is_pipeline:
        ep_path = pack_dir / entry["entrypoint_module"]
        if not ep_path.is_file() or ep_path.is_symlink():
            _err(errors, "MISSING_ENTRYPOINT", f"{p_prefix}.entrypoint_module", f"Missing {entry['entrypoint_module']}")
        elif _sha256_file(ep_path, chunk_bytes) != entry["entrypoint_sha256"]:
            _err(
                errors,
                "ENTRYPOINT_SHA256_MISMATCH",
                f"{p_prefix}.entrypoint_sha256",
                f"Entrypoint {entry['entrypoint_module']} hash mismatch",
            )

    pjson = pack_dir / "pack.json"
    if not pjson.is_file() or pjson.is_symlink():
        _err(errors, "MISSING_PACK_JSON", f"{p_prefix}.relative_dir", f"Missing pack.json in {rel_dir}")
    else:
        meta = parse_strict_json(pjson.read_bytes(), cfg)
        disk_id = meta.get("pack_id", meta.get("id"))
        disk_ver = meta.get("pack_version", meta.get("version"))
        if disk_id != entry["pack_id"]:
            _err(errors, "PACK_ID_DRIFT", f"{p_prefix}.pack_id", f"pack.json id {disk_id!r} != {entry['pack_id']!r}")
        if disk_ver != entry["pack_version"]:
            _err(
                errors,
                "PACK_VERSION_DRIFT",
                f"{p_prefix}.pack_version",
                f"pack.json version {disk_ver!r} != {entry['pack_version']!r}",
            )
        claims_obj = meta.get("claims", meta.get("claim_flags"))
        if not isinstance(claims_obj, dict) or any(v is not False for v in claims_obj.values()):
            _err(errors, "PACK_CLAIM_UNSAFE", f"{p_prefix}.claims", f"Non-false or missing claims in {rel_dir}/pack.json")


def verify_repo_bindings(
    doc: dict[str, Any],
    repo_root: str | Path,
    params: dict[str, Any] | None = None,
) -> tuple[bool, list[dict[str, str]]]:
    """Validate structural manifest AND physically verify all pinned files under repo_root."""
    cfg = PARAMS if params is None else params
    ok, errors, _ = validate(doc, cfg)
    if not ok:
        return False, errors

    root = Path(repo_root).resolve()
    bind_errors: list[dict[str, str]] = []
    for idx, entry in enumerate(doc["contracts"]):
        _verify_pack_dir(entry, root, f"$.contracts[{idx}]", cfg, bind_errors, is_pipeline=False)
    for idx, entry in enumerate(doc["pipeline"]):
        _verify_pack_dir(entry, root, f"$.pipeline[{idx}]", cfg, bind_errors, is_pipeline=True)
    return len(bind_errors) == 0, bind_errors


def build_entry_from_dir(
    repo_root: str | Path,
    relative_dir: str,
    *,
    stage: str | None = None,
    order_index: int | None = None,
    entrypoint_module: str | None = None,
    entrypoint_fn: str | None = None,
    contract_version: str = "0.1",
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Inspect a live contract/rulepack directory and return a pinned manifest entry."""
    cfg = PARAMS if params is None else params
    root = Path(repo_root).resolve()
    pack_dir = root / relative_dir
    meta = json.loads((pack_dir / "pack.json").read_text(encoding="utf-8"), parse_float=Decimal)
    pack_id = meta.get("pack_id", meta.get("id"))
    pack_ver = meta.get("pack_version", meta.get("version"))
    msha = _sha256_file(pack_dir / "MANIFEST.sha256", cfg["read_chunk_bytes"])
    claims = {k: False for k in CLAIMS_KEYS}
    if stage is None:
        return {
            "pack_id": pack_id,
            "pack_version": pack_ver,
            "relative_dir": relative_dir,
            "manifest_sha256": msha,
            "status": "DRAFT_UNAPPROVED",
            "claims": claims,
        }
    assert entrypoint_module is not None and entrypoint_fn is not None and order_index is not None
    epsha = _sha256_file(pack_dir / entrypoint_module, cfg["read_chunk_bytes"])
    return {
        "pack_id": pack_id,
        "pack_version": pack_ver,
        "stage": stage,
        "order_index": order_index,
        "period": cfg["period"],
        "relative_dir": relative_dir,
        "entrypoint_module": entrypoint_module,
        "entrypoint_fn": entrypoint_fn,
        "contract_version": contract_version,
        "manifest_sha256": msha,
        "entrypoint_sha256": epsha,
        "status": "DRAFT_UNAPPROVED",
        "claims": claims,
    }


def to_openapi_pack_manifest(doc: dict[str, Any], params: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Project PACK_MANIFEST_V1 pipeline entries to app/api/openapi.json PackRef[]."""
    ok, errors, _ = validate(doc, params=params)
    if not ok:
        raise InputError(errors[0]["code"], errors[0]["path"], errors[0]["message"])
    return [{"pack_id": item["pack_id"], "pack_version": item["pack_version"]} for item in doc["pipeline"]]


def to_compute_result_manifest(doc: dict[str, Any], params: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Project PACK_MANIFEST_V1 pipeline entries to COMPUTE_RESULT_V1 pack_manifest[]."""
    ok, errors, _ = validate(doc, params=params)
    if not ok:
        raise InputError(errors[0]["code"], errors[0]["path"], errors[0]["message"])
    return [
        {
            "pack_id": item["pack_id"],
            "pack_version": item["pack_version"],
            "manifest_sha256": item["manifest_sha256"],
        }
        for item in doc["pipeline"]
    ]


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
            "workings": [{"step": "PM-VAL", "error_count": len(errors)}],
            "warnings": [],
            "scope_blocked": [],
        }
    return {
        "pack_id": cfg["contract_id"],
        "pack_version": cfg["contract_version"],
        "status": "CALCULATED_UNAPPROVED",
        "results": {"valid": True, "summary": summary, "claims": claims},
        "workings": [{"step": "PM-VAL", "summary": summary}],
        "warnings": [],
        "scope_blocked": [],
    }


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON and run PACK_MANIFEST_V1 validation envelope."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except InputError as exc:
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
            "workings": [{"step": "PM-PARSE", "error_code": exc.code}],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed, cfg)
