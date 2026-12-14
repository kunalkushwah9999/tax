"""T-DDL-*: static lint of app/db/schema_mysql8.sql (no MySQL server was available: see GAPS G-02) and its agreement with OpenAPI."""
import importlib.util, pathlib, re, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)

SQL = C.read_text(C.APP / "db" / "schema_mysql8.sql")
VERIFY = C.read_text(C.APP / "db" / "verify_schema.sql")
DOC = C.spec()
GLOBAL = {"schema_migrations", "tenants", "users", "sessions"}
PARENT_ONLY = {"tenants", "users"}
RESERVED = {"key", "order", "group", "rank", "system", "read", "write", "usage", "condition", "range", "row", "rows", "grant", "index", "select",
            "table", "column", "primary", "references", "check", "default", "desc", "interval", "limit", "match", "option", "show", "signal",
            "values", "when", "where", "with", "window", "lead", "lag", "groups", "empty", "of", "over", "cube", "grouping", "lateral",
            "recursive", "return", "returns", "release", "rename", "replace", "repeat", "schema", "database", "rank"}
TABLE_RX = re.compile(r"CREATE TABLE (\w+) \(\n(.*?)\n\) (ENGINE=[^;]*);", re.S)
BANNED = {"APPROVED", "FILED", "VERIFIED", "FILING_READY", "CA_REVIEWED", "PRODUCTION_READY"}
HOT = [("tax_returns", ["tenant_id", "client_id", "id"]), ("tax_returns", ["tenant_id", "status", "id"]), ("tax_returns", ["tenant_id", "period_code", "id"]),
       ("clients", ["tenant_id", "display_name"]), ("clients", ["tenant_id", "status", "id"]), ("client_assignments", ["tenant_id", "user_id", "client_id"]),
       ("compute_runs", ["tenant_id", "return_id", "id"]), ("documents", ["tenant_id", "return_id", "id"]), ("documents", ["tenant_id", "client_id", "id"]),
       ("audit_events", ["tenant_id", "resource_type", "resource_id", "seq"]), ("audit_events", ["tenant_id", "actor_user_id", "seq"]),
       ("sessions", ["user_id", "absolute_expires_at"]), ("memberships", ["user_id", "tenant_id"]), ("idempotency_keys", ["expires_at"]),
       ("users", ["email_lc"]), ("data_requests", ["state", "run_after"]), ("consent_events", ["tenant_id", "user_id", "purpose", "id"])]


def cols_of(text):
    return [c.strip() for c in re.search(r"\(([^)]*)\)", text).group(1).split(",")]


def parse():
    tables = {}
    for m in TABLE_RX.finditer(SQL):
        t = {"name": m.group(1), "opts": m.group(3), "cols": {}, "order": [], "pk": None, "uniques": {}, "keys": {}, "fks": [], "checks": {}}
        for raw in m.group(2).split("\n"):
            line = re.sub(r"\s*--.*$", "", raw).strip().rstrip(",")
            if not line:
                continue
            if line.startswith("PRIMARY KEY"):
                t["pk"] = cols_of(line)
            elif line.startswith("UNIQUE KEY"):
                t["uniques"][re.match(r"UNIQUE KEY (\w+)", line).group(1)] = cols_of(line)
            elif line.startswith("KEY "):
                t["keys"][re.match(r"KEY (\w+)", line).group(1)] = cols_of(line)
            elif line.startswith("CONSTRAINT"):
                head = re.match(r"CONSTRAINT (\w+) (FOREIGN KEY|CHECK)", line)
                if head.group(2) == "FOREIGN KEY":
                    f = re.match(r"CONSTRAINT (\w+) FOREIGN KEY \(([^)]*)\) REFERENCES (\w+) \(([^)]*)\)(.*)", line)
                    t["fks"].append({"name": f.group(1), "cols": [c.strip() for c in f.group(2).split(",")], "ref": f.group(3),
                                     "ref_cols": [c.strip() for c in f.group(4).split(",")], "rest": f.group(5).strip()})
                else:
                    t["checks"][head.group(1)] = line
            else:
                name, rest = line.split(" ", 1)
                tm = re.match(r"(\w+)(?:\(([^)]*)\))?( UNSIGNED)?", rest)
                t["cols"][name] = {"type": tm.group(1).upper(), "arg": tm.group(2), "null": "NOT NULL" not in rest, "raw": rest}
                t["order"].append(name)
        tables[t["name"]] = t
    return tables


T = parse()


def enum_of(table, column):
    for line in T[table]["checks"].values():
        if re.search(r"CHECK \(%s IN|OR %s IN" % (column, column), line):
            return set(re.findall(r"'([^']*)'", re.search(r"%s IN \(([^)]*)\)" % column, line).group(1)))
    return None


def col_bytes(col):
    t, a, raw = col["type"], col["arg"], col["raw"]
    if t in ("BINARY", "VARBINARY"):
        return int(a)
    if t == "VARCHAR":
        return int(a) * (1 if "ascii" in raw else 4)
    return {"BIGINT": 8, "INT": 4, "SMALLINT": 2, "TINYINT": 1, "DATETIME": 8}[t]


def index_sets(t):
    yield "PRIMARY", t["pk"]
    for n, c in t["uniques"].items():
        yield n, c
    for n, c in t["keys"].items():
        yield n, c


class DdlTests(unittest.TestCase):
    def test_T_DDL_01_parse_options_and_names(self):
        self.assertEqual(16, len(T))
        self.assertEqual(16, SQL.count("CREATE TABLE "))
        for name, t in T.items():
            self.assertEqual("ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci", t["opts"], name)
            for ident in [name, *t["cols"], *t["keys"], *t["uniques"], *[f["name"] for f in t["fks"]], *t["checks"]]:
                self.assertRegex(ident, r"^[a-z][a-z0-9_]*$")
                self.assertLessEqual(len(ident), 64)
            for c in t["cols"]:
                self.assertNotIn(c, RESERVED, name + "." + c)
            self.assertNotIn(name, RESERVED, name)
            self.assertIsNotNone(t["pk"], name)

    def test_T_DDL_02_tenant_owned_tables_lead_with_tenant_id(self):
        for name, t in T.items():
            if name in GLOBAL:
                continue
            self.assertEqual("tenant_id", t["order"][0], name)
            self.assertEqual({"type": "BINARY", "arg": "16", "null": False}, {k: t["cols"]["tenant_id"][k] for k in ("type", "arg", "null")}, name)
            self.assertEqual("tenant_id", t["pk"][0], name)

    def test_T_DDL_03_foreign_keys_cannot_cross_tenants(self):
        for name, t in T.items():
            for fk in t["fks"]:
                parent = T[fk["ref"]]
                for c in fk["cols"]:
                    self.assertIn(c, t["cols"], fk["name"])
                for c in fk["ref_cols"]:
                    self.assertIn(c, parent["cols"], fk["name"])
                if fk["ref"] in PARENT_ONLY:
                    self.assertEqual(1, len(fk["cols"]), fk["name"])
                    self.assertEqual(["id"], fk["ref_cols"], fk["name"])
                else:
                    self.assertEqual("tenant_id", fk["cols"][0], fk["name"] + " must be composite and start with tenant_id")
                    self.assertEqual("tenant_id", fk["ref_cols"][0], fk["name"])
                    self.assertGreaterEqual(len(fk["cols"]), 2, fk["name"])
                    self.assertTrue(parent["pk"][:len(fk["ref_cols"])] == fk["ref_cols"] or any(u == fk["ref_cols"] for u in parent["uniques"].values()),
                                    fk["name"] + " must reference the parent's primary or unique key")
                if name not in GLOBAL or name == "sessions":
                    pass
            for c in t["cols"]:
                self.assertFalse(c in ("created_by", "updated_by", "assigned_by", "actor_user_id") and any(c in f["cols"] for f in t["fks"]), name + "." + c + " must stay pseudonymous (no FK)")

    def test_T_DDL_04_column_types(self):
        for name, t in T.items():
            for c, col in t["cols"].items():
                self.assertNotIn(col["type"], ("FLOAT", "DOUBLE", "REAL", "TIMESTAMP"), name + "." + c)
                if col["type"] == "DECIMAL":
                    self.assertTrue(col["arg"].endswith(",2"), name + "." + c)
                if c.endswith("_at") or c == "ts" or c.endswith("_until"):
                    self.assertEqual(("DATETIME", "3"), (col["type"], col["arg"]), name + "." + c)
                if (c == "id" or c.endswith("_id")) and c not in ("request_id", "resource_id"):
                    self.assertEqual(("BINARY", "16"), (col["type"], col["arg"]), name + "." + c)
                if c in ("token_hash", "sha256", "doc_sha256", "input_sha256", "checksum_sha256", "fingerprint", "audit_head", "prev_hash", "row_hash"):
                    self.assertEqual(("BINARY", "32"), (col["type"], col["arg"]), name + "." + c)
                if c.endswith("_enc"):
                    self.assertIn(col["type"], ("VARBINARY", "MEDIUMBLOB"), name + "." + c)

    def test_T_DDL_05_hot_query_indexes_exist(self):
        for table, cols in HOT:
            t = T[table]
            found = any(cs[:len(cols)] == cols for _, cs in index_sets(t))
            self.assertTrue(found, "%s has no index starting with %s" % (table, cols))
            for c in cols:
                self.assertIn(c, t["cols"], table + "." + c)
        for name, t in T.items():
            for n, cs in index_sets(t):
                for c in cs:
                    self.assertIn(c, t["cols"], name + "/" + n)

    def test_T_DDL_06_status_columns_have_checks_and_match_openapi(self):
        for name, t in T.items():
            for c in t["cols"]:
                if c in ("status", "kind", "state", "outcome", "action", "role", "purpose") and (name, c) != ("audit_events", "action"):
                    # audit_events.action is a free dotted event name (e.g. return.update) checked against a registry in the app, not an enum
                    self.assertIsNotNone(enum_of(name, c), name + "." + c + " lacks a CHECK")
        sch = DOC["components"]["schemas"]
        self.assertEqual(set(sch["ReturnStatus"]["enum"]), enum_of("tax_returns", "status"))
        self.assertEqual(set(sch["RunStatus"]["enum"]), enum_of("compute_runs", "status"))
        self.assertEqual(set(sch["DocumentStatus"]["enum"]), enum_of("documents", "status"))
        self.assertEqual(set(sch["ClientStatus"]["enum"]), enum_of("clients", "status"))
        self.assertEqual(set(sch["Firm"]["properties"]["status"]["enum"]), enum_of("tenants", "status"))
        self.assertEqual(set(sch["TenantStatus"]["properties"]["status"]["enum"]), enum_of("tenants", "status"))
        self.assertEqual(set(sch["RegimePref"]["enum"]), enum_of("tax_returns", "regime_pref"))
        self.assertEqual(set(sch["DataRequest"]["properties"]["kind"]["enum"]), enum_of("data_requests", "kind"))
        self.assertEqual(set(sch["DataRequest"]["properties"]["state"]["enum"]), enum_of("data_requests", "state"))
        self.assertEqual(set(sch["AuditEvent"]["properties"]["outcome"]["enum"]), enum_of("audit_events", "outcome"))
        self.assertEqual(set(sch["Purpose"]["enum"]), enum_of("consent_events", "purpose"))
        self.assertEqual(set(sch["Staff"]["properties"]["status"]["enum"]), enum_of("memberships", "status"))
        self.assertEqual(set(sch["Role"]["enum"]), enum_of("memberships", "role"))
        self.assertEqual(set(sch["Role"]["enum"]), enum_of("sessions", "role"))
        self.assertEqual(set(sch["TenantKind"]["enum"]), enum_of("tenants", "kind"))
        for name, t in T.items():
            for line in t["checks"].values():
                self.assertFalse(BANNED & set(re.findall(r"'([^']*)'", line)), line)

    def test_T_DDL_07_cascades_are_rare_and_deliberate(self):
        cascades = [(n, f["name"]) for n, t in T.items() for f in t["fks"] if "CASCADE" in f["rest"]]
        self.assertEqual([("client_assignments", "fk_assign_client")], cascades)
        self.assertNotIn("ON UPDATE", SQL)

    def test_T_DDL_08_immutable_tables_have_no_mutation_columns(self):
        for name in ("audit_events", "consent_events", "compute_runs"):
            for c in ("updated_at", "deleted_at", "version"):
                self.assertNotIn(c, T[name]["cols"], name + "." + c)
        self.assertTrue({"prev_hash", "row_hash", "seq"} <= set(T["audit_events"]["cols"]))
        self.assertEqual(["tenant_id", "seq"], T["audit_events"]["pk"])
        self.assertIn("SELECT, INSERT only", SQL.split("CREATE TABLE")[0].replace("(SELECT, INSERT only)", "SELECT, INSERT only"))

    def test_T_DDL_09_index_keys_fit_innodb_limit(self):
        for name, t in T.items():
            for n, cs in index_sets(t):
                total = sum(col_bytes(t["cols"][c]) for c in cs)
                self.assertLessEqual(total, 3072, "%s/%s is %d bytes" % (name, n, total))

    def test_T_DDL_10_verify_script_matches_the_schema(self):
        self.assertIn("%d AS tables_expected" % len(T), VERIFY)
        self.assertIn("UNTESTED_ON_MYSQL", VERIFY)
        for needle in ("InnoDB", "utf8mb4", "'float','double'", "ordinal_position", "referenced_table_name"):
            self.assertIn(needle, VERIFY)

    def test_T_DDL_11_header_is_honest(self):
        head = SQL.split("CREATE TABLE")[0]
        self.assertIn("DRAFT_UNAPPROVED", head)
        self.assertIn("UNTESTED_ON_MYSQL", head)
        self.assertIn("There are no money columns", head.replace("there are no money columns", "There are no money columns"))

    def test_T_DDL_12_tenant_data_tables_have_no_cross_tenant_unique_keys(self):
        for name, t in T.items():
            if name in GLOBAL:
                continue
            for n, cs in t["uniques"].items():
                self.assertEqual("tenant_id", cs[0], name + "/" + n + " would let one tenant block or probe another")


if __name__ == "__main__":
    unittest.main()
