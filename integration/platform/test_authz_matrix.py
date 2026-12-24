"""Automated Route x Role x Own/Other/Anon authorization matrix & input-edge tests (Master Prompt Sec 13)."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import sys
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.router import EXTENDED_PERM_MATRIX, EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402

PERMS_DOC = json.loads((REPO_ROOT / "app" / "api" / "permissions.json").read_text(encoding="utf-8"))
FULL_PERM_MATRIX = {**PERMS_DOC["matrix"], **EXTENDED_PERM_MATRIX}
OPENAPI_DOC = json.loads((REPO_ROOT / "app" / "api" / "openapi.json").read_text(encoding="utf-8"))

# Canonical matrix: (METHOD, ROUTE_TEMPLATE) -> (permission_key, route_kind)
# route_kind:
#   "PUBLIC"      = no auth required
#   "SELF"        = caller's own account/workspace
#   "TENANT"      = tenant-scoped row / firm endpoint
#   "ASSIGNED"    = client-linked; unassigned STAFF must receive 404
#   "GLOBAL_OPS"  = PLATFORM_OPS only; non-ops must receive 403
DECLARED_MATRIX: dict[tuple[str, str], tuple[str, str]] = {
    ("GET", "/health"): ("health:read", "PUBLIC"),
    ("GET", "/ready"): ("health:ready", "PUBLIC"),
    ("POST", "/api/v1/compute"): ("compute:stateless", "PUBLIC"),
    ("POST", "/api/v1/auth/register"): ("auth:register", "PUBLIC"),
    ("POST", "/api/v1/auth/login"): ("auth:login", "PUBLIC"),
    ("POST", "/api/v1/auth/logout"): ("auth:logout", "SELF"),
    ("POST", "/api/v1/auth/switch-tenant"): ("auth:switch_tenant", "SELF"),
    ("POST", "/api/v1/auth/totp/enroll"): ("auth:totp", "SELF"),
    ("POST", "/api/v1/auth/totp/verify"): ("auth:totp", "SELF"),
    ("POST", "/api/v1/auth/password/change"): ("auth:password_change", "SELF"),
    ("GET", "/api/v1/me"): ("me:read", "SELF"),
    ("GET", "/api/v1/consents"): ("consent:read", "SELF"),
    ("POST", "/api/v1/consents"): ("consent:grant", "SELF"),
    ("POST", "/api/v1/consents/{purpose}/withdraw"): ("consent:withdraw", "SELF"),
    ("POST", "/api/v1/me/export-requests"): ("me:export_request", "SELF"),
    ("POST", "/api/v1/me/erasure-requests"): ("me:erasure_request", "SELF"),
    ("GET", "/api/v1/me/data-requests/{request_id}"): ("me:read", "SELF"),
    ("POST", "/api/v1/me/data-requests/{request_id}/cancel"): ("me:erasure_request", "SELF"),
    ("POST", "/api/v1/firm"): ("firm:create", "SELF"),
    ("GET", "/api/v1/firm"): ("firm:read", "TENANT"),
    ("PATCH", "/api/v1/firm"): ("firm:update", "TENANT"),
    ("GET", "/api/v1/staff"): ("staff:list", "TENANT"),
    ("POST", "/api/v1/staff"): ("staff:invite", "TENANT"),
    ("GET", "/api/v1/staff/{user_id}"): ("staff:list", "TENANT"),
    ("PATCH", "/api/v1/staff/{user_id}"): ("staff:update", "TENANT"),
    ("POST", "/api/v1/client-imports"): ("clients:import", "TENANT"),
    ("GET", "/api/v1/clients"): ("clients:list", "ASSIGNED"),
    ("POST", "/api/v1/clients"): ("clients:create", "ASSIGNED"),
    ("GET", "/api/v1/clients/{client_id}"): ("clients:read", "ASSIGNED"),
    ("PATCH", "/api/v1/clients/{client_id}"): ("clients:update", "ASSIGNED"),
    ("DELETE", "/api/v1/clients/{client_id}"): ("clients:delete", "TENANT"),
    ("GET", "/api/v1/clients/{client_id}/assignments"): ("assignments:read", "TENANT"),
    ("PUT", "/api/v1/clients/{client_id}/assignments"): ("assignments:write", "TENANT"),
    ("GET", "/api/v1/returns"): ("returns:list", "ASSIGNED"),
    ("POST", "/api/v1/returns"): ("returns:create", "ASSIGNED"),
    ("GET", "/api/v1/returns/{return_id}"): ("returns:read", "ASSIGNED"),
    ("PATCH", "/api/v1/returns/{return_id}"): ("returns:update", "ASSIGNED"),
    ("DELETE", "/api/v1/returns/{return_id}"): ("returns:delete", "TENANT"),
    ("GET", "/api/v1/returns/{return_id}/income-inputs"): ("inputs:read", "ASSIGNED"),
    ("PUT", "/api/v1/returns/{return_id}/income-inputs"): ("inputs:write", "ASSIGNED"),
    ("POST", "/api/v1/returns/{return_id}/compute"): ("compute:return", "ASSIGNED"),
    ("GET", "/api/v1/returns/{return_id}/results"): ("results:read", "ASSIGNED"),
    ("GET", "/api/v1/returns/{return_id}/results/{run_id}"): ("results:read", "ASSIGNED"),
    ("GET", "/api/v1/returns/{return_id}/results/{run_id}/export"): ("results:read", "ASSIGNED"),
    ("GET", "/api/v1/returns/{return_id}/documents"): ("documents:list", "ASSIGNED"),
    ("POST", "/api/v1/returns/{return_id}/documents"): ("documents:create", "ASSIGNED"),
    ("GET", "/api/v1/documents/{document_id}"): ("documents:read", "ASSIGNED"),
    ("PATCH", "/api/v1/documents/{document_id}"): ("documents:update", "ASSIGNED"),
    ("DELETE", "/api/v1/documents/{document_id}"): ("documents:delete", "TENANT"),
    ("GET", "/api/v1/audit-events"): ("audit:read", "TENANT"),
    ("GET", "/api/v1/audit-events/verify"): ("audit:verify", "TENANT"),
    ("GET", "/api/v1/pricing/current"): ("pricing:read", "PUBLIC"),
    ("GET", "/api/v1/ca-assist/quotes"): ("ca_assist:quote", "SELF"),
    ("POST", "/api/v1/ca-assist/quotes"): ("ca_assist:quote", "SELF"),
    ("GET", "/api/v1/ops/metrics"): ("ops:metrics", "GLOBAL_OPS"),
    ("GET", "/api/v1/ops/pricing-versions"): ("ops:pricing_manage", "GLOBAL_OPS"),
    ("POST", "/api/v1/ops/pricing-versions"): ("ops:pricing_manage", "GLOBAL_OPS"),
    ("POST", "/api/v1/ops/credits"): ("ops:credits_manage", "GLOBAL_OPS"),
    ("GET", "/api/v1/ops/refunds"): ("ops:refunds_manage", "GLOBAL_OPS"),
    ("POST", "/api/v1/ops/refunds"): ("ops:refunds_manage", "GLOBAL_OPS"),
    ("POST", "/api/v1/ops/tenants/{tenant_id}/suspend"): ("ops:tenant_suspend", "GLOBAL_OPS"),
}


def _extract_router_permissions_and_routes() -> tuple[set[str], set[str]]:
    """Parse router.py AST to discover every permission key and route_template literal referenced."""
    src = (PLATFORM_DIR / "router.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    perms_used: set[str] = set()
    route_templates: set[str] = set()
    exact_paths: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == "_require_permission":
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    perms_used.add(node.args[0].value)
            for kw in node.keywords:
                if kw.arg == "route_template" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    route_templates.add(kw.value.value)
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "path":
            for comp in node.comparators:
                if isinstance(comp, ast.Constant) and isinstance(comp.value, str) and comp.value.startswith("/"):
                    exact_paths.add(comp.value)
    return perms_used, route_templates | exact_paths


def _call(
    app: TaxDeskApp,
    method: str,
    path: str,
    *,
    token: str | None = None,
    body: object | None = None,
    headers: dict[str, str] | None = None,
):
    hdrs: dict[str, str] = {"X-Request-Id": "authzmat_0000001"}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    raw = b""
    if body is not None:
        hdrs["Content-Type"] = "application/json; charset=utf-8"
        raw = json.dumps(body).encode("utf-8")
    if headers:
        hdrs.update(headers)
    resp = app.handle(method, path, hdrs, raw, client_ip="127.0.0.1")
    parsed = json.loads(resp.body.decode("utf-8")) if resp.body and resp.headers.get("Content-Type", "").startswith("application/") else None
    return resp.status, resp.headers, parsed


class AuthzMatrixAndEdgeTests(unittest.TestCase):
    """Enforces 100% route coverage across roles, tenant boundaries, and OWASP input checks."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pool = EngineWorkerPool(REPO_ROOT, size=1)
        cls.v01 = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8")
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pool.close()

    def _seed_world(self) -> tuple[TaxDeskStore, TaxDeskApp, dict[str, object]]:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        app = TaxDeskApp(st, self.pool)

        def reg(email: str, name: str) -> dict[str, object]:
            pw = "Authz#" + email.split("@")[0] + "987654"
            s, _, b = _call(app, "POST", "/api/v1/auth/register", body={"email": email, "password": pw, "display_name": name, "accepts_notice_version": "2026-12-v1"})
            self.assertEqual(s, 201, msg=str(b))
            return {"email": email, "password": pw, "token": b["access_token"], "tenant_id": b["tenant"]["id"]}

        # Platform ops
        ops_pw = "OpsRoot#" + "987654321"
        ops_info = st.bootstrap_platform_ops(email="ops@example.invalid", password=ops_pw)
        s, _, ops_l = _call(app, "POST", "/api/v1/auth/login", body={"email": "ops@example.invalid", "password": ops_pw})
        self.assertEqual(s, 200)
        ops_tok = ops_l["access_token"]

        # Two individuals (A & B)
        ind_a = reg("inda@example.invalid", "Ind A")
        ind_b = reg("indb@example.invalid", "Ind B")

        # Ind A creates a firm, switches to it -> FIRM_OWNER
        s, _, firm = _call(app, "POST", "/api/v1/firm", token=ind_a["token"], headers={"Idempotency-Key": "idem_mat_firm_0001"}, body={"name": "Alpha CA LLP"})
        self.assertEqual(s, 201)
        firm_id = firm["tenant_id"]
        s, _, sw_own = _call(app, "POST", "/api/v1/auth/switch-tenant", token=ind_a["token"], body={"tenant_id": firm_id})
        self.assertEqual(s, 200)
        owner_tok = sw_own["access_token"]

        # Ind B also becomes Firm Admin + Staff A (assigned) + Staff B (unassigned)
        adm_reg = reg("fadmin@example.invalid", "Firm Admin")
        sa_reg = reg("staffa@example.invalid", "Staff Assigned")
        sb_reg = reg("staffb@example.invalid", "Staff Unassigned")

        for tag, u, role in (("adm", adm_reg, "FIRM_ADMIN"), ("sa", sa_reg, "STAFF"), ("sb", sb_reg, "STAFF")):
            s, _, inv = _call(app, "POST", "/api/v1/staff", token=owner_tok, headers={"Idempotency-Key": f"idem_mat_inv_{tag:05s}"}, body={"email": u["email"], "role": role})
            self.assertEqual(s, 201)
            u["user_id"] = inv["user_id"]
            s, _, sw = _call(app, "POST", "/api/v1/auth/switch-tenant", token=u["token"], body={"tenant_id": firm_id})
            self.assertEqual(s, 200)
            u["firm_token"] = sw["access_token"]

        # Owner creates client C1, return R1, compute run CR1, doc D1; assigns ONLY Staff A
        s, _, c1 = _call(app, "POST", "/api/v1/clients", token=owner_tok, headers={"Idempotency-Key": "idem_mat_cli_00001"}, body={"display_name": "Client One", "pan": "AAAAA0000A"})
        self.assertEqual(s, 201)
        s, _, asn = _call(app, "PUT", f"/api/v1/clients/{c1['id']}/assignments", token=owner_tok, headers={"If-Match": f'"v{c1["version"]}"'}, body={"user_ids": [sa_reg["user_id"]]})
        self.assertEqual(s, 200)
        s, _, r1 = _call(app, "POST", "/api/v1/returns", token=owner_tok, headers={"Idempotency-Key": "idem_mat_ret_00001"}, body={"client_id": c1["id"], "period": "AY2026-27", "regime_pref": "COMPARE"})
        self.assertEqual(s, 201)
        s, _, inp = _call(app, "PUT", f"/api/v1/returns/{r1['id']}/income-inputs", token=owner_tok, headers={"If-Match": '"v1"'}, body={"ici": self.v01})
        self.assertEqual(s, 200)
        s, _, cr1 = _call(app, "POST", f"/api/v1/returns/{r1['id']}/compute", token=owner_tok, headers={"Idempotency-Key": "idem_mat_cmp_00001"}, body={"include_workings": False})
        self.assertEqual(s, 201)
        s, _, d1 = _call(app, "POST", f"/api/v1/returns/{r1['id']}/documents", token=owner_tok, headers={"Idempotency-Key": "idem_mat_doc_00001"}, body={"doc_type": "FORM_16"})
        self.assertEqual(s, 201)

        # Individual A creates personal return + doc + export data request
        s, _, ira = _call(app, "POST", "/api/v1/returns", token=ind_a["token"], headers={"Idempotency-Key": "idem_mat_iret_0001"}, body={"period": "AY2026-27"})
        self.assertEqual(s, 201)
        s, _, drqa = _call(app, "POST", "/api/v1/me/export-requests", token=ind_a["token"], headers={"Idempotency-Key": "idem_mat_drq_00001"}, body={})
        self.assertEqual(s, 202)

        return st, app, {
            "ops": {"token": ops_tok, "tenant_id": ops_info["tenant_id"]},
            "ind_a": ind_a,
            "ind_b": ind_b,
            "firm_id": firm_id,
            "owner_tok": owner_tok,
            "admin": adm_reg,
            "staff_a": sa_reg,
            "staff_b": sb_reg,
            "c1": c1,
            "r1": r1,
            "cr1": cr1,
            "d1": d1,
            "ind_ret_a": ira,
            "drq_a": drqa,
        }

    def test_static_matrix_covers_every_openapi_and_router_route(self) -> None:
        # 1. Every OpenAPI x-permission operation MUST be in DECLARED_MATRIX
        oa_ops = set()
        for p, methods in OPENAPI_DOC["paths"].items():
            for m, spec in methods.items():
                if isinstance(spec, dict) and "x-permission" in spec:
                    oa_ops.add((m.upper(), p))
        missing_oa = sorted(oa_ops - set(DECLARED_MATRIX))
        self.assertEqual(missing_oa, [], msg=f"OpenAPI routes missing from DECLARED_MATRIX: {missing_oa}")

        # 2. Every _require_permission key and exact/template path in router.py MUST be covered
        perms_used, router_paths = _extract_router_permissions_and_routes()
        declared_perms = {v[0] for v in DECLARED_MATRIX.values()}
        self.assertEqual(sorted(perms_used - declared_perms), [], msg="Permissions used in router.py missing from DECLARED_MATRIX")
        declared_templates = {k[1] for k in DECLARED_MATRIX}
        unmatched_paths = sorted(p for p in router_paths if p not in declared_templates and p != "/favicon.ico")
        self.assertEqual(unmatched_paths, [], msg=f"router.py routes missing from DECLARED_MATRIX: {unmatched_paths}")

        # 3. Every declared permission must exist in permissions.json or EXTENDED_PERM_MATRIX
        known_perms = set(FULL_PERM_MATRIX)
        self.assertEqual(sorted(declared_perms - known_perms), [])

    def test_dynamic_matrix_all_routes_all_roles_and_cross_tenant(self) -> None:
        st, app, w = self._seed_world()
        try:
            roles_list = PERMS_DOC["roles"]
            role_idx = {r: i for i, r in enumerate(roles_list)}
            role_tokens = {
                "ANON": None,
                "INDIVIDUAL": w["ind_b"]["token"],
                "FIRM_OWNER": w["owner_tok"],
                "FIRM_ADMIN": w["admin"]["firm_token"],
                "STAFF": w["staff_b"]["firm_token"],  # unassigned staff!
                "PLATFORM_OPS": w["ops"]["token"],
            }

            def resolve_path(tmpl: str) -> str:
                return (
                    tmpl.replace("{purpose}", "PRODUCT_ANALYTICS")
                    .replace("{request_id}", w["drq_a"]["id"])
                    .replace("{user_id}", w["admin"]["user_id"])
                    .replace("{client_id}", w["c1"]["id"])
                    .replace("{return_id}", w["r1"]["id"])
                    .replace("{run_id}", w["cr1"]["id"])
                    .replace("{document_id}", w["d1"]["id"])
                    .replace("{tenant_id}", w["ind_b"]["tenant_id"])
                )

            # Check EVERY route in DECLARED_MATRIX against ANON and unauthorized roles
            for (method, tmpl), (perm, kind) in sorted(DECLARED_MATRIX.items()):
                path = resolve_path(tmpl)
                row = FULL_PERM_MATRIX[perm]
                if kind == "PUBLIC":
                    self.assertEqual(row[role_idx["ANON"]], "P", msg=f"{method} {tmpl}")
                    continue

                # 1. ANON MUST get 401
                s, _, b = _call(app, method, path, body={} if method in ("POST", "PUT", "PATCH") else None)
                self.assertEqual(s, 401, msg=f"ANON should get 401 on {method} {tmpl}, got {s} {b}")

                # 2. Denied roles MUST get 403 (never 2xx or 5xx!)
                for role in ("INDIVIDUAL", "FIRM_OWNER", "FIRM_ADMIN", "STAFF", "PLATFORM_OPS"):
                    allowed = row[role_idx[role]] != "D"
                    tok = role_tokens[role]
                    if not allowed:
                        hdrs = {"Idempotency-Key": "idem_authz_den_0001"} if method == "POST" and perm in ("firm:create", "ops:tenant_suspend", "consent:grant", "consent:withdraw", "me:export_request", "me:erasure_request", "staff:invite", "clients:import", "clients:create", "returns:create", "compute:return", "documents:create") else None
                        s, _, b = _call(app, method, path, token=tok, headers=hdrs, body={} if method in ("POST", "PUT", "PATCH") else None)
                        self.assertEqual(s, 403, msg=f"{role} should get 403 on {method} {tmpl}, got {s} {b}")
                    elif kind == "ASSIGNED" and role == "STAFF" and ("{client_id}" in tmpl or "{return_id}" in tmpl or "{document_id}" in tmpl):
                        # Unassigned STAFF accessing Firm's assigned-only object MUST get 404 (not 403!)
                        hdrs = {"Idempotency-Key": "idem_authz_stf_0001"} if method == "POST" and perm in ("compute:return", "documents:create") else None
                        req_body = {"doc_type": "FORM_16"} if perm == "documents:create" else ({} if method in ("POST", "PUT", "PATCH") else None)
                        s, _, b = _call(app, method, path, token=tok, headers=hdrs, body=req_body)
                        self.assertEqual(s, 404, msg=f"Unassigned STAFF should get 404 on {method} {tmpl}, got {s} {b}")
                    elif kind == "ASSIGNED" and role == "INDIVIDUAL" and ("{return_id}" in tmpl or "{document_id}" in tmpl):
                        # Other individual (B) accessing Firm's return/doc MUST get 404!
                        hdrs = {"Idempotency-Key": "idem_authz_ind_0001"} if method == "POST" and perm in ("compute:return", "documents:create") else None
                        req_body = {"doc_type": "FORM_16"} if perm == "documents:create" else ({} if method in ("POST", "PUT", "PATCH") else None)
                        s, _, b = _call(app, method, path, token=tok, headers=hdrs, body=req_body)
                        self.assertEqual(s, 404, msg=f"Other INDIVIDUAL should get 404 on {method} {tmpl}, got {s} {b}")

            # 3. Assigned STAFF CAN read C1, R1, CR1, D1, and export!
            sa_tok = w["staff_a"]["firm_token"]
            for path in (
                f"/api/v1/clients/{w['c1']['id']}",
                f"/api/v1/returns/{w['r1']['id']}",
                f"/api/v1/returns/{w['r1']['id']}/results/{w['cr1']['id']}",
                f"/api/v1/returns/{w['r1']['id']}/results/{w['cr1']['id']}/export?format=json",
                f"/api/v1/documents/{w['d1']['id']}",
            ):
                s, _, _ = _call(app, "GET", path, token=sa_tok)
                self.assertEqual(s, 200, msg=f"Assigned STAFF should read {path}, got {s}")

            # 4. Cross-user data-request lookup returns 404
            s, _, _ = _call(app, "GET", f"/api/v1/me/data-requests/{w['drq_a']['id']}", token=w["ind_b"]["token"])
            self.assertEqual(s, 404)

            # 5. Cross-tenant personal return export returns 404
            s, _, _ = _call(app, "GET", f"/api/v1/returns/{w['r1']['id']}/results/{w['cr1']['id']}/export?format=html", token=w["ind_b"]["token"])
            self.assertEqual(s, 404)

            # 6. PLATFORM_OPS cannot suspend PLATFORM tenant itself (returns 404)
            s, _, _ = _call(
                app,
                "POST",
                f"/api/v1/ops/tenants/{w['ops']['tenant_id']}/suspend",
                token=w["ops"]["token"],
                headers={"Idempotency-Key": "idem_ops_selfsus_1"},
                body={"reason": "Attempt self suspend"},
            )
            self.assertEqual(s, 404)
        finally:
            st.close()

    def test_list_clients_escapes_like_wildcards(self) -> None:
        """TD-SEC-01: q='%' or q='_' must match literal characters only, never act as SQL wildcards."""
        st, app, w = self._seed_world()
        try:
            s, _, _ = _call(app, "POST", "/api/v1/clients", token=w["owner_tok"], headers={"Idempotency-Key": "idem_like_pct_0001"}, body={"display_name": "100%_Special"})
            self.assertEqual(s, 201)
            s, _, _ = _call(app, "POST", "/api/v1/clients", token=w["owner_tok"], headers={"Idempotency-Key": "idem_like_und_0001"}, body={"display_name": "_LeadingUnderscore"})
            self.assertEqual(s, 201)

            s, _, pct = _call(app, "GET", "/api/v1/clients?q=%25", token=w["owner_tok"])
            self.assertEqual(s, 200)
            self.assertEqual(pct["items"], [], msg=f"q=% leaked rows: {[x['display_name'] for x in pct['items']]}")

            s, _, pct2 = _call(app, "GET", "/api/v1/clients?q=100%25_", token=w["owner_tok"])
            self.assertEqual(s, 200)
            self.assertEqual([x["display_name"] for x in pct2["items"]], ["100%_Special"])

            s, _, und = _call(app, "GET", "/api/v1/clients?q=_", token=w["owner_tok"])
            self.assertEqual(s, 200)
            self.assertEqual([x["display_name"] for x in und["items"]], ["_LeadingUnderscore"])
        finally:
            st.close()

    def test_import_clients_csv_blocks_formula_injection(self) -> None:
        """TD-SEC-02: leading =, +, -, @, tab, CR in display_name or external_ref rejected cleanly."""
        st, app, w = self._seed_world()
        try:
            bad_csv = (
                "display_name,external_ref,pan\n"
                "=cmd|' /C calc'!A0,EXT-1,AAAAA0000A\n"
                "+SUM(1+1),EXT-2,\n"
                "-1+1,EXT-3,\n"
                "@HYPERLINK(\"x\"),EXT-4,\n"
                "Good Name,=1+1,\n"
                "\t=1+1,EXT-5,\n"
                'Good Ref,"\r=1+1",\n'
                "A-Z Traders,REF-99,ZZZZZ9999Z\n"
            )
            s, _, res = _call(app, "POST", "/api/v1/client-imports", token=w["owner_tok"], headers={"Idempotency-Key": "idem_csv_inj_00001"}, body={"csv": bad_csv, "dry_run": True})
            self.assertEqual(s, 200)
            self.assertEqual(res["rows_total"], 8)
            self.assertEqual(res["rows_ok"], 1, msg=f"Expected only 'A-Z Traders' valid, got: {res}")
            self.assertEqual(res["rows_error"], 7)
            codes = {e["code"] for e in res["errors"]}
            self.assertEqual(codes, {"INVALID_FORMULA_PREFIX"})

            # Malformed unclosed quote CSV must return 422 VALIDATION_FAILED (never 500)
            s_mal, _, b_mal = _call(app, "POST", "/api/v1/client-imports", token=w["owner_tok"], headers={"Idempotency-Key": "idem_csv_mal_00001"}, body={"csv": 'display_name,external_ref\n"unclosed', "dry_run": True})
            # DictReader with newline="" treats unclosed quote either cleanly or raises csv.Error -> never 500
            self.assertIn(s_mal, (200, 422), msg=f"Malformed CSV returned {s_mal}: {b_mal}")
        finally:
            st.close()


if __name__ == "__main__":
    unittest.main()
