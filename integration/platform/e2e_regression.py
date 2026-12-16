"""End-to-end HTTP regression runner for all 30 golden cases and 12 ITR-form cases (T1)."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import http.client
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any

PLATFORM_DIR = Path(__file__).resolve().parent
INT_DIR = PLATFORM_DIR.parent
REPO_ROOT = INT_DIR.parent

RE_MONEY_SIGNED = re.compile(r"^-?(?:0|[1-9][0-9]*)\.[0-9]{2}$")
ALLOWED_STATUSES = ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED")


def _load_mod(name: str, path: Path) -> Any:
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _reject_float(token: str) -> Any:
    raise AssertionError(f"JSON float token forbidden in API response: {token!r}")


def parse_json_no_floats(raw: bytes | str) -> Any:
    """Strictly parse HTTP JSON body rejecting any raw float token."""
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    return json.loads(text, parse_float=_reject_float)


def is_money_2dec(val: Any) -> bool:
    """True only for ASCII signed or unsigned 2-decimal rupee strings."""
    return isinstance(val, str) and val.isascii() and RE_MONEY_SIGNED.fullmatch(val) is not None


def assert_no_python_floats(node: Any, path: str = "$") -> None:
    if isinstance(node, float):
        raise AssertionError(f"Python float forbidden at {path}: {node!r}")
    if isinstance(node, dict):
        for k, v in node.items():
            assert_no_python_floats(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            assert_no_python_floats(v, f"{path}[{i}]")


def extract_asm_pack(compute_envelope: dict[str, Any]) -> dict[str, Any]:
    packs = compute_envelope.get("packs") or []
    for p in reversed(packs):
        if isinstance(p, dict) and p.get("pack_id") == "ASSEMBLER_FY2526":
            return p
    raise AssertionError("Missing ASSEMBLER_FY2526 summary pack in OpenAPI response")


def canonical_result_sha256(compute_envelope: dict[str, Any]) -> str:
    """Stable hash of deterministic tax/scope results excluding ephemeral run_id and timings."""
    asm = extract_asm_pack(compute_envelope)
    asm_res = asm["results"]
    stable_view = {
        "status": compute_envelope["status"],
        "claims": compute_envelope["claims"],
        "by_regime": asm_res["by_regime"],
        "comparison": asm_res["comparison"],
        "open_questions": asm_res["open_questions"],
        "scope_blocked": asm["scope_blocked"],
    }
    encoded = json.dumps(stable_view, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def verify_compute_response(
    compute_envelope: dict[str, Any],
    *,
    label: str,
) -> tuple[str, str, list[str]]:
    """Assert claims=false, DRAFT label, 2-decimal money strings, zero floats, and reason codes."""
    assert_no_python_floats(compute_envelope, label)
    top_claims = compute_envelope.get("claims")
    if not isinstance(top_claims, dict) or not top_claims or any(v is not False for v in top_claims.values()):
        raise AssertionError(f"{label}: top-level claims must all be False, got {top_claims!r}")

    status = compute_envelope.get("status")
    if status not in ALLOWED_STATUSES:
        raise AssertionError(f"{label}: unexpected status {status!r}")

    asm = extract_asm_pack(compute_envelope)
    asm_res = asm.get("results") or {}
    comp = asm_res.get("comparison") or {}
    disc = str(comp.get("disclaimer", ""))
    if "DRAFT" not in disc.upper() and "NOT CA" not in disc.upper():
        raise AssertionError(f"{label}: comparison.disclaimer missing DRAFT/non-CA notice: {disc!r}")

    by_reg = asm_res.get("by_regime") or {}
    money_fields = (
        "gross_total_income",
        "chapter_via_deductions",
        "total_income_before_rounding",
        "total_income_rounded",
        "slab_tax",
        "special_rate_tax",
        "rebate_87a",
        "marginal_relief",
        "tax_after_rebate",
        "surcharge",
        "cess",
        "total_tax",
    )
    for reg_key in ("NEW", "OLD"):
        rb = by_reg.get(reg_key)
        if rb is None:
            continue
        for mf in money_fields:
            if not is_money_2dec(rb.get(mf)):
                raise AssertionError(f"{label}.{reg_key}.{mf}: non-2dec money {rb.get(mf)!r}")
        for opt_mf in ("taxes_paid", "net_tax_payable", "refund_due"):
            if rb.get(opt_mf) is not None and not is_money_2dec(rb.get(opt_mf)):
                raise AssertionError(f"{label}.{reg_key}.{opt_mf}: non-2dec money {rb.get(opt_mf)!r}")

    if comp.get("difference_rupees") is not None and not is_money_2dec(comp.get("difference_rupees")):
        raise AssertionError(f"{label}.comparison.difference_rupees invalid: {comp['difference_rupees']!r}")

    sb_list = asm.get("scope_blocked") or []
    sb_codes: list[str] = []
    if status == "SCOPE_BLOCKED":
        if not sb_list:
            raise AssertionError(f"{label}: SCOPE_BLOCKED without reason codes")
        for item in sb_list:
            code = item.get("code")
            reason = item.get("reason")
            if not isinstance(code, str) or not code or not isinstance(reason, str) or not reason:
                raise AssertionError(f"{label}: malformed scope_blocked item {item!r}")
            sb_codes.append(code)

    return status, canonical_result_sha256(compute_envelope), sb_codes


def http_json(
    host: str,
    port: int,
    method: str,
    path: str,
    *,
    body: Any = None,
    token: str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], Any]:
    hdrs: dict[str, str] = {"Accept": "application/json"}
    if token is not None:
        hdrs["Authorization"] = f"Bearer {token}"
    if headers:
        hdrs.update(headers)
    raw_body = b""
    if body is not None:
        raw_body = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json; charset=utf-8")

    conn = http.client.HTTPConnection(host, port, timeout=15)
    try:
        conn.request(method, path, body=raw_body if method in ("POST", "PUT", "PATCH") else None, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        resp_hdrs = {k: v for k, v in resp.getheaders()}
        parsed = parse_json_no_floats(raw) if raw else None
        return resp.status, resp_hdrs, parsed
    finally:
        conn.close()


def _register_user(host: str, port: int, email: str, password: str, name: str) -> str:
    st, _, reg = http_json(
        host,
        port,
        "POST",
        "/api/v1/auth/register",
        body={
            "email": email,
            "password": password,
            "display_name": name,
            "accepts_notice_version": "2026-12-v1",
        },
    )
    if st != 201 or not isinstance(reg, dict) or "access_token" not in reg:
        raise AssertionError(f"Register failed for {email}: status={st}, body={reg}")
    return str(reg["access_token"])


def _stored_return_cycle(
    host: str,
    port: int,
    token: str,
    *,
    case_id: str,
    ri_doc: dict[str, Any],
    verify_edge_controls: bool = False,
) -> tuple[str, str, list[str]]:
    st, h_cr, ret = http_json(
        host,
        port,
        "POST",
        "/api/v1/returns",
        token=token,
        headers={"Idempotency-Key": f"idem_t1_ret_create_{case_id}"},
        body={"period": "AY2026-27", "regime_pref": "COMPARE", "label": f"E2E {case_id}"},
    )
    if st != 201 or not isinstance(ret, dict):
        raise AssertionError(f"{case_id}: create return failed {st} {ret}")
    ret_id = str(ret["id"])
    etag_v1 = h_cr.get("ETag") or '"v1"'

    st_g, h_g, _ = http_json(host, port, "GET", f"/api/v1/returns/{ret_id}/income-inputs", token=token)
    if st_g != 200:
        raise AssertionError(f"{case_id}: get income-inputs failed {st_g}")
    etag_inp = h_g.get("ETag") or etag_v1

    if verify_edge_controls:
        st_missing, _, _ = http_json(
            host,
            port,
            "PUT",
            f"/api/v1/returns/{ret_id}/income-inputs",
            token=token,
            body={"ici": ri_doc},
        )
        if st_missing != 428:
            raise AssertionError(f"{case_id}: missing If-Match expected 428, got {st_missing}")
        st_stale, _, _ = http_json(
            host,
            port,
            "PUT",
            f"/api/v1/returns/{ret_id}/income-inputs",
            token=token,
            headers={"If-Match": '"v999"'},
            body={"ici": ri_doc},
        )
        if st_stale not in (409, 412):
            raise AssertionError(f"{case_id}: stale If-Match expected 409/412, got {st_stale}")

    st_p, _, put_r = http_json(
        host,
        port,
        "PUT",
        f"/api/v1/returns/{ret_id}/income-inputs",
        token=token,
        headers={"If-Match": etag_inp},
        body={"ici": ri_doc},
    )
    if st_p != 200 or put_r.get("version") != 2:
        raise AssertionError(f"{case_id}: put income-inputs failed {st_p} {put_r}")

    idem_key = f"idem_t1_comp_{case_id}_alpha"
    st_c1, _, run1 = http_json(
        host,
        port,
        "POST",
        f"/api/v1/returns/{ret_id}/compute",
        token=token,
        headers={"Idempotency-Key": idem_key},
        body={"include_workings": True},
    )
    if st_c1 != 201 or not isinstance(run1, dict):
        raise AssertionError(f"{case_id}: compute 1 failed {st_c1} {run1}")
    run_id = str(run1["id"])
    env1 = run1["result"]
    if not isinstance(env1, dict):
        raise AssertionError(f"{case_id}: missing result envelope")
    if any(v is not False for v in env1["claims"].values()):
        raise AssertionError(f"{case_id}: stored run claims must be False")
    status1, hash1, codes1 = verify_compute_response(env1, label=f"stored:{case_id}")

    st_ls, _, lst = http_json(host, port, "GET", f"/api/v1/returns/{ret_id}/results", token=token)
    if st_ls != 200 or not lst.get("items") or lst["items"][0]["id"] != run_id:
        raise AssertionError(f"{case_id}: results list mismatch {st_ls} {lst}")

    st_one, _, one = http_json(host, port, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}", token=token)
    if st_one != 200 or one.get("id") != run_id:
        raise AssertionError(f"{case_id}: get result failed {st_one} {one}")

    if verify_edge_controls:
        st_rep, _, run_rep = http_json(
            host,
            port,
            "POST",
            f"/api/v1/returns/{ret_id}/compute",
            token=token,
            headers={"Idempotency-Key": idem_key},
            body={"include_workings": True},
        )
        if st_rep not in (200, 201) or run_rep.get("id") != run_id:
            raise AssertionError(f"{case_id}: idempotency replay failed {st_rep} {run_rep}")

        st_conf, _, _ = http_json(
            host,
            port,
            "POST",
            f"/api/v1/returns/{ret_id}/compute",
            token=token,
            headers={"Idempotency-Key": idem_key},
            body={"include_workings": False},
        )
        if st_conf not in (409, 422):
            raise AssertionError(f"{case_id}: idempotency conflict expected 409/422, got {st_conf}")

        st_c2, _, run2 = http_json(
            host,
            port,
            "POST",
            f"/api/v1/returns/{ret_id}/compute",
            token=token,
            headers={"Idempotency-Key": f"idem_t1_comp_{case_id}_beta"},
            body={"include_workings": True},
        )
        if st_c2 != 201:
            raise AssertionError(f"{case_id}: second compute run failed {st_c2}")
        _, hash2, _ = verify_compute_response(run2["result"], label=f"stored2:{case_id}")
        if hash2 != hash1:
            raise AssertionError(f"{case_id}: hash unstable across runs ({hash1} != {hash2})")

    return status1, hash1, codes1


def _assert_direct_matches_stored(
    cid: str,
    direct: tuple[str, str, list[str]],
    stored: tuple[str, str, list[str]],
) -> None:
    if direct != stored:
        raise AssertionError(f"{cid}: direct vs stored mismatch ({direct} != {stored})")


def run_full_http_regression(host: str, port: int, *, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Execute all 30 golden and 12 ITR cases over live TCP HTTP (direct + stored-return flows)."""
    ri_mod = _load_mod("e2e_ri_v1", repo_root / "rulepacks" / "_contracts" / "RETURN_INPUT_V1" / "reference_model.py")
    cm_mod = _load_mod("e2e_cov_mat", repo_root / "integration" / "engine" / "coverage_matrix.py")

    golden_raw = json.loads((repo_root / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"), parse_float=Decimal)
    itr_raw = json.loads((repo_root / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").read_text(encoding="utf-8"), parse_float=Decimal)

    tok_golden = _register_user(host, port, "e2e_golden@example.invalid", "CorrectHorse#9001", "Golden E2E")
    tok_itr = _register_user(host, port, "e2e_itr@example.invalid", "CorrectHorse#9002", "ITR E2E")

    golden_results: list[dict[str, Any]] = []
    for idx, gcase in enumerate(golden_raw["cases"]):
        cid = gcase["case_id"]
        ri_doc = ri_mod.from_golden_case(gcase)

        # Direct stateless anonymous POST /api/v1/compute (30 cases fit 30/min anonymous limit)
        st1, _, env1 = http_json(host, port, "POST", "/api/v1/compute", body={"ici": ri_doc, "include_workings": True})
        if st1 != 200:
            raise AssertionError(f"direct {cid}: expected 200, got {st1} {env1}")
        s_dir, h_dir, codes_dir = verify_compute_response(env1, label=f"direct:{cid}")

        # Determinism check across repeat compute + stored-return flow
        s_sto, h_sto, codes_sto = _stored_return_cycle(
            host,
            port,
            tok_golden,
            case_id=cid,
            ri_doc=ri_doc,
            verify_edge_controls=(idx in (0, 8, 24, 29)),
        )
        _assert_direct_matches_stored(cid, (s_dir, h_dir, codes_dir), (s_sto, h_sto, codes_sto))

        golden_results.append({"case_id": cid, "status": s_dir, "hash": h_dir, "scope_blocked": codes_dir})

    # Verify anonymous rate-limit fires after 30 anonymous calls while authenticated continues cleanly
    st_rl, _, rl_body = http_json(
        host,
        port,
        "POST",
        "/api/v1/compute",
        body={"ici": ri_mod.from_golden_case(golden_raw["cases"][0]), "include_workings": False},
    )
    if st_rl != 429 or (rl_body or {}).get("code") != "RATE_LIMITED":
        raise AssertionError(f"Expected 429 RATE_LIMITED on 31st anon compute, got {st_rl} {rl_body}")

    itr_results: list[dict[str, Any]] = []
    for idx, fcase in enumerate(itr_raw["cases"]):
        cid = fcase["case_id"]
        ri_doc = cm_mod.map_itr_case_to_return_input(fcase)

        st1, _, env1 = http_json(
            host,
            port,
            "POST",
            "/api/v1/compute",
            token=tok_itr,
            body={"ici": ri_doc, "include_workings": True},
        )
        if st1 != 200:
            raise AssertionError(f"direct {cid}: expected 200, got {st1} {env1}")
        s_dir, h_dir, codes_dir = verify_compute_response(env1, label=f"direct:{cid}")

        s_sto, h_sto, codes_sto = _stored_return_cycle(
            host,
            port,
            tok_itr,
            case_id=cid,
            ri_doc=ri_doc,
            verify_edge_controls=(idx in (0, 1, 4, 11)),
        )
        _assert_direct_matches_stored(cid, (s_dir, h_dir, codes_dir), (s_sto, h_sto, codes_sto))

        itr_results.append({"case_id": cid, "status": s_dir, "hash": h_dir, "scope_blocked": codes_sto})

    return {
        "schema_version": "e2e-regression-v1",
        "status": "DRAFT_UNAPPROVED",
        "snapshot_label": "SNAPSHOT_NOT_EXPECTED_VALUE",
        "approved_golden_cases": int(golden_raw["approved_case_count"]),
        "approved_itr_cases": int(itr_raw["approved_case_count"]),
        "golden_count": len(golden_results),
        "itr_count": len(itr_results),
        "golden_calculated_unapproved": sum(1 for r in golden_results if r["status"] == "CALCULATED_UNAPPROVED"),
        "golden_scope_blocked": sum(1 for r in golden_results if r["status"] == "SCOPE_BLOCKED"),
        "itr_calculated_unapproved": sum(1 for r in itr_results if r["status"] == "CALCULATED_UNAPPROVED"),
        "itr_scope_blocked": sum(1 for r in itr_results if r["status"] == "SCOPE_BLOCKED"),
        "claims": {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False},
        "golden": golden_results,
        "itr": itr_results,
    }
