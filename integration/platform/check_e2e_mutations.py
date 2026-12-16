"""Mutation tests for integration/platform/e2e_regression.py (>= 20 mutants)."""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import types

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
SRC_PATH = PLATFORM_DIR / "e2e_regression.py"

MUTANTS: list[tuple[str, str, str]] = [
    ("01_allow_raw_json_float", 'raise AssertionError(f"JSON float token forbidden in API response: {token!r}")', 'return 0'),
    ("02_skip_py_float_guard", '    if isinstance(node, float):', '    if False:'),
    ("03_skip_money_regex_check", '    return isinstance(val, str) and val.isascii() and RE_MONEY_SIGNED.fullmatch(val) is not None', '    return isinstance(val, str)'),
    ("04_allow_missing_assembler_pack", '    raise AssertionError("Missing ASSEMBLER_FY2526 summary pack in OpenAPI response")', '    return {}'),
    ("05_drop_hash_comparison_field", '        "comparison": asm_res["comparison"],', '        "comparison": {},'),
    ("06_allow_true_claim_flag", '    if not isinstance(top_claims, dict) or not top_claims or any(v is not False for v in top_claims.values()):', '    if False:'),
    ("07_allow_approved_status", 'ALLOWED_STATUSES = ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED")', 'ALLOWED_STATUSES = ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED", "APPROVED")'),
    ("08_skip_disclaimer_draft_check", '    if "DRAFT" not in disc.upper() and "NOT CA" not in disc.upper():', '    if False:'),
    ("09_skip_by_regime_money_check", '        for mf in money_fields:', '        for mf in ():'),
    ("10_skip_optional_money_check", '        for opt_mf in ("taxes_paid", "net_tax_payable", "refund_due"):', '        for opt_mf in ():'),
    ("11_skip_comparison_diff_check", '    if comp.get("difference_rupees") is not None and not is_money_2dec(comp.get("difference_rupees")):', '    if False:'),
    ("12_allow_empty_scope_blocked", '        if not sb_list:', '        if False:'),
    ("13_allow_empty_sb_code", '            if not isinstance(code, str) or not code or not isinstance(reason, str) or not reason:', '            if False:'),
    ("14_skip_if_match_428_check", '        if st_missing != 428:', '        if False:'),
    ("15_skip_if_match_stale_check", '        if st_stale not in (409, 412):', '        if False:'),
    ("16_skip_idempotency_replay", '        if st_rep not in (200, 201) or run_rep.get("id") != run_id:', '        if False:'),
    ("17_skip_idempotency_conflict", '        if st_conf not in (409, 422):', '        if False:'),
    ("18_skip_hash_stability_check", '        if hash2 != hash1:', '        if False:'),
    ("19_skip_direct_vs_stored_check", '    if direct != stored:\n        raise AssertionError(f"{cid}: direct vs stored mismatch ({direct} != {stored})")', '    if False:\n        raise AssertionError("")'),
    ("20_skip_anon_rate_limit_check", '    if st_rl != 429 or (rl_body or {}).get("code") != "RATE_LIMITED":', '    if False:'),
    ("21_drop_snapshot_label", '        "snapshot_label": "SNAPSHOT_NOT_EXPECTED_VALUE",', '        "snapshot_label": "EXPECTED_VALUE",'),
    ("22_fake_report_claim_true", '        "claims": {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False},', '        "claims": {"approved": not False, "filing_ready": False, "ca_reviewed": False, "production_ready": False},'),
]


def _make_sample_envelope(status: str = "CALCULATED_UNAPPROVED") -> dict:
    return {
        "status": status,
        "claims": {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False},
        "packs": [
            {
                "pack_id": "ASSEMBLER_FY2526",
                "results": {
                    "by_regime": {
                        "NEW": {
                            "gross_total_income": "1200000.00",
                            "chapter_via_deductions": "0.00",
                            "total_income_before_rounding": "1200000.00",
                            "total_income_rounded": "1200000.00",
                            "slab_tax": "60000.00",
                            "special_rate_tax": "0.00",
                            "rebate_87a": "60000.00",
                            "marginal_relief": "0.00",
                            "tax_after_rebate": "0.00",
                            "surcharge": "0.00",
                            "cess": "0.00",
                            "total_tax": "0.00",
                            "taxes_paid": "0.00",
                            "net_tax_payable": "0.00",
                            "refund_due": "0.00",
                        },
                        "OLD": None,
                    },
                    "comparison": {"disclaimer": "DRAFT calculation - NOT CA reviewed", "difference_rupees": "1000.00"},
                    "open_questions": [],
                },
                "scope_blocked": [{"code": "TEST_CODE", "reason": "Test reason"}] if status == "SCOPE_BLOCKED" else [],
            }
        ],
    }


def _must_fail(fn) -> None:
    try:
        fn()
    except AssertionError:
        return
    raise RuntimeError("Expected AssertionError did not fire")


def _run_probe(mod: types.ModuleType) -> None:
    # 1. Float rejection (raw JSON & Python float)
    _must_fail(lambda: mod.parse_json_no_floats(b'{"a": 1.5}'))
    _must_fail(lambda: mod.assert_no_python_floats({"x": [1.5]}))  # not money

    # 2. Money regex + missing assembler pack + hash comparison inclusion
    assert mod.is_money_2dec("100.00")
    assert not mod.is_money_2dec("100")
    assert not mod.is_money_2dec("100.0")
    _must_fail(lambda: mod.extract_asm_pack({"packs": []}))

    env_a = _make_sample_envelope()
    env_b = _make_sample_envelope()
    env_b["packs"][0]["results"]["comparison"]["cheaper_regime"] = "NEW"
    assert mod.canonical_result_sha256(env_a) != mod.canonical_result_sha256(env_b)

    # 3. Envelope invariant checks (positive + every hostile failure mode)
    st, _, _ = mod.verify_compute_response(env_a, label="ok")
    assert st == "CALCULATED_UNAPPROVED"

    bad_claim = _make_sample_envelope()
    bad_claim["claims"]["approved"] = True
    _must_fail(lambda: mod.verify_compute_response(bad_claim, label="c"))

    bad_status = _make_sample_envelope("APPROVED")
    _must_fail(lambda: mod.verify_compute_response(bad_status, label="s"))

    bad_disc = _make_sample_envelope()
    bad_disc["packs"][0]["results"]["comparison"]["disclaimer"] = "Final"
    _must_fail(lambda: mod.verify_compute_response(bad_disc, label="d"))

    bad_mf = _make_sample_envelope()
    bad_mf["packs"][0]["results"]["by_regime"]["NEW"]["slab_tax"] = "60000"
    _must_fail(lambda: mod.verify_compute_response(bad_mf, label="m1"))

    bad_opt = _make_sample_envelope()
    bad_opt["packs"][0]["results"]["by_regime"]["NEW"]["taxes_paid"] = "0"
    _must_fail(lambda: mod.verify_compute_response(bad_opt, label="m2"))

    bad_diff = _make_sample_envelope()
    bad_diff["packs"][0]["results"]["comparison"]["difference_rupees"] = "1000"
    _must_fail(lambda: mod.verify_compute_response(bad_diff, label="diff"))

    bad_sb_empty = _make_sample_envelope("SCOPE_BLOCKED")
    bad_sb_empty["packs"][0]["scope_blocked"] = []
    _must_fail(lambda: mod.verify_compute_response(bad_sb_empty, label="sb0"))

    bad_sb_item = _make_sample_envelope("SCOPE_BLOCKED")
    bad_sb_item["packs"][0]["scope_blocked"] = [{"code": "", "reason": ""}]
    _must_fail(lambda: mod.verify_compute_response(bad_sb_item, label="sb1"))

    # 4. Simulated full HTTP E2E flow with mocked http_json + small corpus
    orig_http = mod.http_json
    orig_load = mod._load_mod
    state = {"anon_calls": 0, "comp2_flip": False}

    def _mock_http_factory(mode: str):
        # mode controls exact failure injection to kill mutants 14..20
        calls = {"ret_seq": 0, "comp_n": 0}

        def _fake_http(host, port, method, path, *, body=None, token=None, headers=None):
            del host, port
            hdrs = headers or {}
            if path == "/api/v1/auth/register":
                return 201, {}, {"access_token": "tok_demo"}
            if path == "/api/v1/returns" and method == "POST":
                calls["ret_seq"] += 1
                calls["comp_n"] = 0
                return 201, {"ETag": '"v1"'}, {"id": f"ret_{calls['ret_seq']}"}
            if path.endswith("/income-inputs") and method == "GET":
                return 200, {"ETag": '"v1"'}, {"version": 1}
            if path.endswith("/income-inputs") and method == "PUT":
                im = hdrs.get("If-Match")
                if not im:
                    return (200 if mode == "no_428" else 428), {}, {}
                if im != '"v1"':
                    return (200 if mode == "no_412" else 409), {}, {}
                return 200, {"ETag": '"v2"'}, {"version": 2}
            if path == "/api/v1/compute" and method == "POST":
                if token is None:
                    state["anon_calls"] += 1
                    if state["anon_calls"] > 1:
                        return (200, {}, _make_sample_envelope()) if mode == "no_429" else (429, {}, {"code": "RATE_LIMITED"})
                return 200, {}, _make_sample_envelope()
            if path.endswith("/compute") and method == "POST":
                # Stored return compute
                if hdrs.get("Idempotency-Key", "").endswith("_beta"):
                    env = _make_sample_envelope("SCOPE_BLOCKED" if mode == "dir_sto_mismatch" else "CALCULATED_UNAPPROVED")
                    if mode == "hash_drift":
                        env["packs"][0]["results"]["by_regime"]["NEW"]["total_tax"] = "10.00"
                    return 201, {}, {"id": "run_2", "result": env}
                if body == {"include_workings": False}:
                    return (201, {}, {"id": "run_1"}) if mode == "no_conf" else (409, {}, {})
                if calls["comp_n"] >= 1:
                    return 201, {}, {"id": "run_other" if mode == "bad_replay" else "run_1", "result": _make_sample_envelope()}
                calls["comp_n"] += 1
                env = _make_sample_envelope("SCOPE_BLOCKED") if mode == "dir_sto_mismatch" else _make_sample_envelope()
                return 201, {}, {"id": "run_1", "result": env}
            if path.endswith("/results"):
                return 200, {}, {"items": [{"id": "run_1"}]}
            if "/results/" in path:
                return 200, {}, {"id": "run_1"}
            return 200, {}, {}

        return _fake_http

    fake_ri = types.SimpleNamespace(from_golden_case=lambda c: {"case": c["case_id"]})
    fake_cm = types.SimpleNamespace(map_itr_case_to_return_input=lambda c: {"case": c["case_id"]})
    fake_g_path = REPO_ROOT / "taxdesk" / "golden_cases_v0.json"

    import json
    orig_json_loads = mod.json.loads

    def _patched_loads(text, *a, **kw):
        obj = orig_json_loads(text, *a, **kw)
        if isinstance(obj, dict) and "cases" in obj:
            obj["cases"] = obj["cases"][:1]
        return obj

    try:
        mod._load_mod = lambda n, p: fake_ri if "ri" in n else fake_cm
        mod.json.loads = _patched_loads

        # Clean run passes
        state["anon_calls"] = 0
        mod.http_json = _mock_http_factory("ok")
        rep = mod.run_full_http_regression("127.0.0.1", 80, repo_root=REPO_ROOT)
        assert rep["snapshot_label"] == "SNAPSHOT_NOT_EXPECTED_VALUE"
        assert all(v is False for v in rep["claims"].values())

        # Every negative scenario must fail
        for bad_mode in ("no_428", "no_412", "bad_replay", "no_conf", "hash_drift", "dir_sto_mismatch", "no_429"):
            state["anon_calls"] = 0
            mod.http_json = _mock_http_factory(bad_mode)
            _must_fail(lambda: mod.run_full_http_regression("127.0.0.1", 80, repo_root=REPO_ROOT))
    finally:
        mod.http_json = orig_http
        mod._load_mod = orig_load
        mod.json.loads = orig_json_loads


def main() -> int:
    source = SRC_PATH.read_text(encoding="utf-8")
    planted = len(MUTANTS)
    killed = 0
    survived: list[str] = []

    for name, old, new in MUTANTS:
        assert old in source, f"Mutant target missing in source: {name}"
        mutated = source.replace(old, new, 1)
        mod = types.ModuleType(f"e2e_mutant_{name}")
        mod.__file__ = str(SRC_PATH)
        try:
            exec(compile(mutated, str(SRC_PATH), "exec"), mod.__dict__)
            _run_probe(mod)
            survived.append(name)
        except BaseException:
            killed += 1

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
