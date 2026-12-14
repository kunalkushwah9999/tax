"""T-OAS-*: structural and policy checks of app/api/openapi.json (stdlib only; no official validator was available offline, see GAPS G-03)."""
import importlib.util, pathlib, re, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)

DOC = C.spec()
PERMS = C.perms()
PARAMS = C.params()
OPS = list(C.operations(DOC))
ID_SCHEMAS = {"IdUsr": "usr", "IdTen": "ten", "IdCli": "cli", "IdRet": "ret", "IdDoc": "doc", "IdRun": "run", "IdDrq": "drq"}
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
BANNED_ENUM_VALUES = {"APPROVED", "FILED", "FILING_READY", "CA_REVIEWED", "VERIFIED", "PRODUCTION_READY", "CA_APPROVED"}
FORBIDDEN_REQUEST_PROPS = {"tenant_id", "id", "version", "created_at", "updated_at", "created_by", "claims", "approved", "filing_ready",
                           "ca_reviewed", "production_ready", "password_hash", "token_hash", "owner_id", "assigned_by"}
ENVELOPE_KEYS = {"pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked"}


def ref_name(ref):
    return ref.rsplit("/", 1)[-1]


def op_params(op):
    return [C.deref(DOC, p) for p in op.get("parameters", [])]


def param_names(op):
    return {p["name"] for p in op_params(op)}


def body_schema(op):
    rb = op.get("requestBody")
    return rb["content"]["application/json"]["schema"] if rb else None


class OpenApiTests(unittest.TestCase):
    def test_T_OAS_01_strict_load_and_status(self):
        self.assertEqual("3.0.3", DOC["openapi"])
        self.assertEqual("DRAFT_UNAPPROVED", DOC["info"]["x-status"])
        self.assertEqual({"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False}, DOC["info"]["x-claims"])
        self.assertEqual([{"url": "/"}], DOC["servers"])
        self.assertGreaterEqual(len(OPS), 50)

    def test_T_OAS_02_every_ref_resolves(self):
        n = 0
        for node in C.walk(DOC):
            if isinstance(node, dict) and "$ref" in node:
                self.assertTrue(node["$ref"].startswith("#/components/"), node["$ref"])
                C.resolve(DOC, node["$ref"])
                n += 1
        self.assertGreater(n, 300)

    def test_T_OAS_03_operations_unique_and_paths(self):
        ids = [op["operationId"] for _, _, op in OPS]
        self.assertEqual(len(ids), len(set(ids)), "duplicate operationId")
        for i in ids:
            self.assertRegex(i, r"^[a-z][A-Za-z0-9]+$")
        for path, method, op in OPS:
            self.assertTrue(path in ("/health", "/ready") or path.startswith("/api/v1/"), path)
            declared = {p["name"] for p in op_params(op) if p["in"] == "path"}
            self.assertEqual(set(re.findall(r"\{(\w+)\}", path)), declared, path + " " + method)

    def test_T_OAS_04_permission_and_security_agree_with_matrix(self):
        roles = PERMS["roles"]
        for path, method, op in OPS:
            perm = op.get("x-permission")
            self.assertIn(perm, PERMS["matrix"], op["operationId"])
            anon = PERMS["matrix"][perm][roles.index("ANON")]
            if anon == "P":
                self.assertEqual([], op.get("security"), op["operationId"] + " must declare security: []")
            else:
                self.assertNotIn("security", op, op["operationId"] + " must inherit bearer security")
        self.assertEqual([{"bearerAuth": []}], DOC["security"])
        self.assertEqual({"type": "http", "scheme": "bearer"}, {k: DOC["components"]["securitySchemes"]["bearerAuth"][k] for k in ("type", "scheme")})

    def test_T_OAS_05_idempotency_and_if_match_rules(self):
        by_path = {}
        for path, method, op in OPS:
            by_path.setdefault(path, {})[method] = op
        for path, method, op in OPS:
            names = param_names(op)
            codes = set(op["responses"])
            if method == "post":
                self.assertIn(op.get("x-idempotency"), ("required", "none"), op["operationId"])
                if op["x-idempotency"] == "required":
                    self.assertIn("Idempotency-Key", names, op["operationId"])
                    self.assertTrue({"409", "422"} <= codes, op["operationId"] + " needs 409/422")
                else:
                    self.assertNotIn("Idempotency-Key", names, op["operationId"])
            else:
                self.assertNotIn("Idempotency-Key", names, op["operationId"])
            if method in ("patch", "put", "delete"):
                self.assertIn("If-Match", names, op["operationId"])
                self.assertTrue({"412", "428"} <= codes, op["operationId"])
                get = by_path[path].get("get")
                self.assertIsNotNone(get, path + " has If-Match protected methods but no GET")
                self.assertIn("ETag", get["responses"]["200"].get("headers", {}), path + " GET must return ETag")
            else:
                self.assertNotIn("If-Match", names, op["operationId"])

    def test_T_OAS_06_list_operations_paginate(self):
        for path, method, op in OPS:
            if method != "get":
                continue
            names = param_names(op)
            ok = op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
            target = C.resolve(DOC, ok)
            has_items = isinstance(target.get("properties", {}).get("items"), dict)
            if ref_name(ok).endswith("Page"):
                self.assertTrue({"limit", "cursor"} <= names, op["operationId"])
                self.assertEqual({"items", "next_cursor"}, set(target["required"]), ref_name(ok))
            elif has_items:
                self.assertTrue(op.get("x-unpaginated"), op["operationId"] + " returns a list without paging")
            else:
                self.assertFalse({"limit", "cursor"} & names, op["operationId"])
        limit = C.resolve(DOC, "#/components/parameters/Limit")["schema"]
        self.assertEqual(PARAMS_VALUE("pagination.max_limit"), limit["maximum"])
        self.assertEqual(PARAMS_VALUE("pagination.default_limit"), limit["default"])

    def test_T_OAS_07_error_responses_cover_every_failure_class(self):
        for path, method, op in OPS:
            codes = set(op["responses"])
            name = op["operationId"]
            self.assertTrue({"429", "500"} <= codes, name)
            if op.get("security") != []:
                self.assertTrue({"401", "403"} <= codes, name + " authenticated op needs 401/403")
            if "requestBody" in op:
                self.assertTrue({"400", "413", "415", "422"} <= codes, name + " body op needs 400/413/415/422")
            if "{" in path:
                self.assertIn("404", codes, name)
            for code, resp in op["responses"].items():
                if int(code) >= 400:
                    self.assertEqual("#/components/responses/E" + code, resp["$ref"], name + " " + code)
        for key, resp in DOC["components"]["responses"].items():
            self.assertTrue(key.startswith("E"))
            schema = resp["content"]["application/problem+json"]["schema"]
            self.assertEqual("#/components/schemas/Problem", schema["$ref"])
        for k in ("E429", "E503"):
            self.assertIn("Retry-After", DOC["components"]["responses"][k]["headers"])

    def test_T_OAS_08_no_json_numbers_for_money_and_money_pattern(self):
        for node in C.walk(DOC):
            if isinstance(node, dict) and node.get("type") == "number":
                self.fail("type number found: money and rates are strings, counters are integers")
        money = DOC["components"]["schemas"]["Money"]
        self.assertEqual("string", money["type"])
        self.assertEqual(r"^-?(0|[1-9][0-9]{0,12})\.[0-9]{2}$", money["pattern"])
        for name, schema in DOC["components"]["schemas"].items():
            for prop, sub in schema.get("properties", {}).items():
                if re.search(r"amount|income|tax|salary|price|total", prop) and prop not in ("total", "rows_total", "requests_total", "tenants_total", "errors_5xx_total"):
                    self.assertEqual("#/components/schemas/Money", sub.get("$ref"), name + "." + prop)

    def test_T_OAS_09_request_bodies_are_closed_and_free_of_server_fields(self):
        seen = set()
        for path, method, op in OPS:
            bs = body_schema(op)
            if not bs:
                continue
            root = C.deref(DOC, bs)
            self.assertIs(False, root.get("additionalProperties"), op["operationId"] + " body must be closed")
            names = C.schema_property_names(DOC, bs)
            ref = ref_name(bs["$ref"])
            seen.add(ref)
            forbidden = FORBIDDEN_REQUEST_PROPS - ({"tenant_id"} if ref == "SwitchTenantRequest" else set())
            self.assertFalse(names & forbidden, ref + " leaks server-owned fields " + str(names & forbidden))
            if ref in ("ReturnCreate", "ReturnUpdate"):
                self.assertNotIn("status", names, ref + ": return status is server-managed")
        for schema_name in seen:
            for node in C.walk(DOC["components"]["schemas"][schema_name]):
                if isinstance(node, dict) and node.get("type") == "object" and "properties" in node and not node.get("x-opaque"):
                    self.assertIs(False, node.get("additionalProperties"), schema_name + " has an open nested object")

    def test_T_OAS_10_envelope_claims_and_status_enums(self):
        sch = DOC["components"]["schemas"]
        env = sch["Envelope"]
        self.assertEqual(ENVELOPE_KEYS, set(env["required"]))
        self.assertEqual(ENVELOPE_KEYS, set(env["properties"]))
        self.assertIs(False, env["additionalProperties"])
        claims = sch["Claims"]
        self.assertEqual({"approved", "filing_ready", "ca_reviewed", "production_ready"}, set(claims["required"]))
        for k, v in claims["properties"].items():
            self.assertEqual([False], v["enum"], k)
        for owner in ("Return", "ComputeResult"):
            self.assertEqual("#/components/schemas/Claims", sch[owner]["properties"]["claims"]["$ref"])
            self.assertIn("claims", sch[owner]["required"])
        self.assertEqual(["DRAFT_UNAPPROVED", "CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"], sch["ReturnStatus"]["enum"])
        self.assertEqual(["CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"], sch["RunStatus"]["enum"])
        for node in C.walk(DOC):
            if isinstance(node, dict) and "enum" in node:
                self.assertFalse(BANNED_ENUM_VALUES & {str(x).upper() for x in node["enum"]}, node["enum"])

    def test_T_OAS_11_error_catalogue_matches_problem_enum_and_responses(self):
        cat = DOC["x-error-catalogue"]
        codes = [c["code"] for c in cat]
        self.assertEqual(len(codes), len(set(codes)))
        enum = DOC["components"]["schemas"]["Problem"]["properties"]["code"]["enum"]
        self.assertEqual(set(codes), set(enum))
        self.assertEqual(len(codes), len(enum), "duplicate in Problem.code enum")
        for c in cat:
            desc = DOC["components"]["responses"]["E%d" % c["status"]]["description"]
            self.assertIn(c["code"], desc, c["code"] + " not described under E%d" % c["status"])
            self.assertIsInstance(c["retryable"], bool)

    def test_T_OAS_12_money_and_id_patterns_behave(self):
        money = re.compile(DOC["components"]["schemas"]["Money"]["pattern"])
        for ok in ("0.00", "1234.00", "-1.00", "9999999999999.00", "-0.00"):
            self.assertTrue(money.fullmatch(ok), ok)
        for bad in ("1234.5", "01.00", "1e5", "NaN", "Infinity", "10000000000000.00", "1234.000", " 1.00", "1.00 ", "", ".50", "+1.00", "1,000.00"):
            self.assertFalse(money.fullmatch(bad), bad)
        self.assertTrue(money.match("1.00\n"), "documents why full-match semantics are mandatory: Python re.match with $ accepts a trailing newline")
        self.assertFalse(money.fullmatch("1.00\n"))
        for name, prefix in ID_SCHEMAS.items():
            rx = re.compile(DOC["components"]["schemas"][name]["pattern"])
            good = prefix + "_" + "7" + ALPHABET[1:26]
            self.assertTrue(rx.fullmatch(good), good)
            for bad in (good.replace(prefix, "xxx", 1), good.lower(), prefix + "_8" + good[6:], good[:-1], good + "0", prefix + "_" + "7" + "I" + good[7:], good + "\n"):
                self.assertFalse(rx.fullmatch(bad), bad)

    def test_T_OAS_13_tenant_never_comes_from_url_or_header(self):
        for path, method, op in OPS:
            for p in op_params(op):
                if p["name"] == "tenant_id":
                    self.assertEqual("suspendTenant", op["operationId"], "only the ops endpoint may take a tenant id from the URL")
                self.assertFalse(p["name"].lower().startswith("x-tenant"), p["name"])
                if p["in"] == "query":
                    self.assertNotIn(p["name"].lower(), ("token", "access_token", "api_key", "apikey", "password", "tenant_id"), p["name"])
        for path in DOC["paths"]:
            if path != "/api/v1/ops/tenants/{tenant_id}/suspend":
                self.assertNotIn("{tenant_id}", path)

    def test_T_OAS_14_limits_agree_with_params_and_java_store(self):
        self.assertEqual(PARAMS_VALUE("pagination.default_limit"), 25)
        idem = C.resolve(DOC, "#/components/parameters/IdempotencyKey")
        java = C.read_text(C.APP / "src/main/java/com/taxplatform/app/store/IdempotencyStore.java")
        java_rx = re.search(r'Pattern\.compile\("([^"]+)"\)', java).group(1)
        self.assertEqual(java_rx, idem["schema"]["pattern"], "Idempotency-Key pattern differs between OpenAPI and Java")
        self.assertTrue(idem["required"])
        csv_max = DOC["components"]["schemas"]["ClientImport"]["properties"]["csv"]["maxLength"]
        self.assertLessEqual(csv_max, PARAMS_VALUE("http.max_body_bytes.client_import_csv"))
        self.assertLessEqual(PARAMS_VALUE("http.max_body_bytes.anonymous_compute"), PARAMS_VALUE("http.max_body_bytes.json"))
        self.assertEqual(DOC["components"]["schemas"]["ConsentList"]["properties"]["items"]["maxItems"], len(DOC["components"]["schemas"]["Purpose"]["enum"]))

    def test_T_OAS_15_responses_never_expose_secrets(self):
        for name, schema in DOC["components"]["schemas"].items():
            if name in ("RegisterRequest", "LoginRequest", "PasswordChangeRequest", "ClientCreate", "ClientUpdate"):
                continue
            props = set(schema.get("properties", {}))
            self.assertFalse(props & {"password", "password_hash", "token_hash", "totp_secret", "pan", "dek", "wrapped_dek"}, name)
        for name in ("RegisterRequest", "LoginRequest", "PasswordChangeRequest"):
            for k, v in DOC["components"]["schemas"][name]["properties"].items():
                if "password" in k:
                    self.assertTrue(v.get("writeOnly"), name + "." + k)
        self.assertTrue(DOC["components"]["schemas"]["ClientCreate"]["properties"]["pan"].get("writeOnly"))


def PARAMS_VALUE(pid):
    for e in PARAMS["product_policy"]:
        if e["id"] == pid:
            return e["value"]
    raise KeyError(pid)


if __name__ == "__main__":
    unittest.main()
