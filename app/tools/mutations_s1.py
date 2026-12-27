"""Mutation check for slice S1 (COMMON RULES step 2d, adapted: the slice has design files and a Java store instead of a rule pack).
Each mutant is a deliberate bug planted into a COPY of app/ (contract, matrix, schema, parameters, capacity code, documents, stand-in pack, Java store).
The targeted test modules must fail on it ("killed"). Survivors are listed honestly. A mutant that does not apply or does not compile is INVALID, never counted as killed.
Usage: python3 -I app/tools/mutations_s1.py [--group spec|bench|java|all] [--only ID,ID] [--dry] [--out FILE]"""
import copy, json, pathlib, re, shutil, subprocess, sys, tempfile, time

sys.dont_write_bytecode = True
APP = pathlib.Path(__file__).resolve().parent.parent
ROOT = APP.parent
OAS = "app/api/openapi.json"
PRM = "app/api/permissions.json"
SQL = "app/db/schema_mysql8.sql"
PAR = "app/config/params.json"
CAPPY = "app/tools/capacity_model.py"
STORE = "app/src/main/java/com/taxplatform/app/store/"
BENCHDIR = "app/perf/engine_bench/"
SPEC_API = ["test_s1_openapi"]
SPEC_PRM = ["test_s1_permissions", "test_s1_openapi"]
SPEC_DDL = ["test_s1_ddl"]
SPEC_CAP = ["test_s1_capacity"]
SPEC_HYG = ["test_s1_hygiene", "test_s1_permissions", "test_s1_capacity"]

MUTANTS = []


def nav(d, keys):
    for k in keys:
        d = d[k]
    return d


def jm(mid, group, desc, file, fn, tests):
    MUTANTS.append({"id": mid, "group": group, "desc": desc, "kind": "json", "file": file, "fn": fn, "tests": tests})


def tm(mid, group, desc, file, edits, tests, every=False):
    MUTANTS.append({"id": mid, "group": group, "desc": desc, "kind": "text", "file": file, "edits": edits, "every": every, "tests": tests})


def put(path, value):
    def f(d):
        nav(d, path[:-1])[path[-1]] = value
    return f


def drop(path):
    def f(d):
        del nav(d, path[:-1])[path[-1]]
    return f


def custom(fn):
    return fn


# ----------------------------------------------------------------------------- OpenAPI (group spec)
S = ["components", "schemas"]
jm("O01", "spec", "protected op marked public (security: [])", OAS, put(["paths", "/api/v1/me", "get", "security"], []), SPEC_API)
jm("O02", "spec", "creating POST loses its idempotency requirement", OAS, put(["paths", "/api/v1/returns", "post", "x-idempotency"], "none"), SPEC_API)
jm("O03", "spec", "Money pattern allows 3 decimals", OAS, put(S + ["Money", "pattern"], r"^-?(0|[1-9][0-9]{0,12})\.[0-9]{2,3}$"), SPEC_API)
jm("O04", "spec", "a JSON number type sneaks in", OAS, put(S + ["ComputeResult", "properties", "duration_ms", "type"], "number"), SPEC_API)
jm("O05", "spec", "tenant_id accepted in a request body", OAS, put(S + ["ReturnCreate", "properties", "tenant_id"], {"type": "string"}), SPEC_API)
jm("O06", "spec", "request schema opened (mass assignment)", OAS, put(S + ["FirmCreate", "additionalProperties"], True), SPEC_API)
jm("O07", "spec", "401 removed from an authenticated list", OAS, drop(["paths", "/api/v1/returns", "get", "responses", "401"]), SPEC_API)
jm("O08", "spec", "cursor parameter removed from a list", OAS, lambda d: nav(d, ["paths", "/api/v1/clients", "get", "parameters"]).__setitem__(slice(None), [p for p in nav(d, ["paths", "/api/v1/clients", "get", "parameters"]) if p.get("$ref") != "#/components/parameters/Cursor"]), SPEC_API)
jm("O09", "spec", "APPROVED added to the return status enum", OAS, lambda d: nav(d, S + ["ReturnStatus", "enum"]).append("APPROVED"), SPEC_API + ["test_s1_ddl"])
jm("O10", "spec", "claims.approved may be true", OAS, put(S + ["Claims", "properties", "approved", "enum"], [True]), SPEC_API)
jm("O11", "spec", "duplicate operationId", OAS, put(["paths", "/api/v1/clients", "get", "operationId"], "listReturns"), SPEC_API)
jm("O12", "spec", "dangling $ref", OAS, put(["paths", "/api/v1/returns", "get", "responses", "200", "content", "application/json", "schema", "$ref"], "#/components/schemas/ReturnPag"), SPEC_API)
jm("O13", "spec", "a path leaves /api/v1", OAS, lambda d: d["paths"].__setitem__("/api/v2/clients", d["paths"].pop("/api/v1/clients")), SPEC_API)
jm("O14", "spec", "operation without x-permission", OAS, drop(["paths", "/api/v1/returns", "get", "x-permission"]), SPEC_API + ["test_s1_permissions"])
jm("O15", "spec", "pack_version no longer required in the envelope", OAS, lambda d: nav(d, S + ["Envelope", "required"]).remove("pack_version"), SPEC_API)
jm("O16", "spec", "PATCH loses If-Match", OAS, lambda d: nav(d, ["paths", "/api/v1/returns/{return_id}", "patch", "parameters"]).__setitem__(slice(None), [p for p in nav(d, ["paths", "/api/v1/returns/{return_id}", "patch", "parameters"]) if p.get("$ref") != "#/components/parameters/IfMatch"]), SPEC_API)
jm("O17", "spec", "GET loses its ETag header", OAS, drop(["paths", "/api/v1/returns/{return_id}", "get", "responses", "200", "headers"]), SPEC_API)
jm("O18", "spec", "413 removed from a body operation", OAS, drop(["paths", "/api/v1/clients", "post", "responses", "413"]), SPEC_API)
jm("O19", "spec", "OVERLOADED missing from the Problem.code enum", OAS, lambda d: nav(d, S + ["Problem", "properties", "code", "enum"]).remove("OVERLOADED"), SPEC_API)
jm("O20", "spec", "tenant_id query parameter appears", OAS, lambda d: nav(d, ["paths", "/api/v1/returns", "get", "parameters"]).append({"name": "tenant_id", "in": "query", "schema": {"type": "string"}}), SPEC_API)
jm("O21", "spec", "login password no longer write-only", OAS, drop(S + ["LoginRequest", "properties", "password", "writeOnly"]), SPEC_API)
jm("O22", "spec", "return id pattern accepts lower case", OAS, put(S + ["IdRet", "pattern"], "^ret_[0-7][0-9A-HJKMNP-TV-Za-z]{25}$"), SPEC_API)
jm("O23", "spec", "Idempotency-Key pattern differs from the Java store", OAS, put(["components", "parameters", "IdempotencyKey", "schema", "pattern"], "^[A-Za-z0-9_-]{8,64}$"), SPEC_API)
jm("O24", "spec", "page limit maximum raised to 1000", OAS, put(["components", "parameters", "Limit", "schema", "maximum"], 1000), SPEC_API)
jm("O25", "spec", "unpaginated list loses its justification", OAS, drop(["paths", "/api/v1/consents", "get", "x-unpaginated"]), SPEC_API)
jm("O26", "spec", "info claims approved: true", OAS, put(["info", "x-claims", "approved"], True), SPEC_API)
jm("O27", "spec", "absolute server URL", OAS, put(["servers"], [{"url": "https://example.invalid"}]), SPEC_API)
jm("O28", "spec", "Return no longer requires claims", OAS, lambda d: nav(d, S + ["Return", "required"]).remove("claims"), SPEC_API)

# ----------------------------------------------------------------------------- permission matrix
M_ = ["matrix"]
jm("P01", "spec", "STAFF may read every return of the tenant", PRM, put(M_ + ["returns:read"], "DTTTTD"), SPEC_PRM)
jm("P02", "spec", "PLATFORM_OPS gets global document access", PRM, put(M_ + ["documents:read"], "DTTTAG"), SPEC_PRM)
jm("P03", "spec", "a matrix row loses a role cell", PRM, put(M_ + ["returns:list"], "DTTTA"), SPEC_PRM)
jm("P04", "spec", "audit:write becomes reachable", PRM, put(M_ + ["audit:write"], "DTDDDD"), SPEC_PRM)
jm("P05", "spec", "ANON may create returns", PRM, put(M_ + ["returns:create"], "PTTTAD"), SPEC_PRM)
jm("P06", "spec", "STAFF lists every client", PRM, put(M_ + ["clients:list"], "DDTTTD"), SPEC_PRM)
jm("P07", "spec", "INDIVIDUAL may invite staff", PRM, put(M_ + ["staff:invite"], "DTTTDD"), SPEC_PRM)
jm("P08", "spec", "FIRM_ADMIN may rename the firm but OWNER may not", PRM, put(M_ + ["firm:update"], "DDDTDD"), SPEC_PRM)
jm("P09", "spec", "STAFF may change staff roles", PRM, put(M_ + ["staff:update"], "DDTTAD"), SPEC_PRM)
jm("P10", "spec", "constraint text removed for staff:update", PRM, drop(["constraints", "staff:update"]), SPEC_PRM)

# ----------------------------------------------------------------------------- DDL
tm("D01", "spec", "a table loses ENGINE=InnoDB", SQL, [(") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;\n\nCREATE TABLE tenants (", ") DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;\n\nCREATE TABLE tenants (")], SPEC_DDL)
tm("D02", "spec", "a size column becomes DOUBLE", SQL, [("size_bytes BIGINT UNSIGNED NULL,", "size_bytes DOUBLE NULL,")], SPEC_DDL)
tm("D03", "spec", "clients no longer starts with tenant_id", SQL, [("CREATE TABLE clients (\n  tenant_id BINARY(16) NOT NULL,\n  id BINARY(16) NOT NULL,", "CREATE TABLE clients (\n  id BINARY(16) NOT NULL,\n  tenant_id BINARY(16) NOT NULL,")], SPEC_DDL)
tm("D04", "spec", "documents foreign key becomes single-column", SQL, [("CONSTRAINT fk_docs_return FOREIGN KEY (tenant_id, return_id) REFERENCES tax_returns (tenant_id, id),", "CONSTRAINT fk_docs_return FOREIGN KEY (return_id) REFERENCES tax_returns (id),")], SPEC_DDL)
tm("D05", "spec", "hot index on returns by client dropped", SQL, [("  KEY ix_returns_client (tenant_id, client_id, id),\n", "")], SPEC_DDL)
tm("D06", "spec", "a table switches to latin1", SQL, [("'CANCELLED','FAILED'))\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4", "'CANCELLED','FAILED'))\n) ENGINE=InnoDB DEFAULT CHARSET=latin1")], SPEC_DDL)
tm("D07", "spec", "a FLOAT column appears", SQL, [("  audit_head BINARY(32) NOT NULL,\n", "  audit_head BINARY(32) NOT NULL,\n  score FLOAT NULL,\n")], SPEC_DDL)
tm("D08", "spec", "a table loses its primary key", SQL, [("  PRIMARY KEY (version)\n", "")], SPEC_DDL)
tm("D09", "spec", "return status CHECK accepts APPROVED", SQL, [("'CALCULATED_UNAPPROVED','SCOPE_BLOCKED')),\n  CONSTRAINT ck_returns_regime", "'CALCULATED_UNAPPROVED','SCOPE_BLOCKED','APPROVED')),\n  CONSTRAINT ck_returns_regime")], SPEC_DDL)
tm("D10", "spec", "cascade delete on income inputs", SQL, [("CONSTRAINT fk_inputs_return FOREIGN KEY (tenant_id, return_id) REFERENCES tax_returns (tenant_id, id)\n", "CONSTRAINT fk_inputs_return FOREIGN KEY (tenant_id, return_id) REFERENCES tax_returns (tenant_id, id) ON DELETE CASCADE\n")], SPEC_DDL)
tm("D11", "spec", "client PAN uniqueness spans tenants", SQL, [("UNIQUE KEY uq_clients_pan (tenant_id, pan_bidx),", "UNIQUE KEY uq_clients_pan (pan_bidx),")], SPEC_DDL)
tm("D12", "spec", "a timestamp column becomes TIMESTAMP", SQL, [("closed_at DATETIME(3) NULL,", "closed_at TIMESTAMP NULL,")], SPEC_DDL)
tm("D13", "spec", "audit_events gains an updated_at column", SQL, [("  row_hash BINARY(32) NOT NULL,\n  PRIMARY KEY (tenant_id, seq),", "  row_hash BINARY(32) NOT NULL,\n  updated_at DATETIME(3) NOT NULL,\n  PRIMARY KEY (tenant_id, seq),")], SPEC_DDL)
tm("D14", "spec", "verify script expects the wrong table count", "app/db/verify_schema.sql", [("16 AS tables_expected", "15 AS tables_expected")], SPEC_DDL)
tm("D15", "spec", "schema header stops saying UNTESTED_ON_MYSQL", SQL, [("-- STATUS: DRAFT_UNAPPROVED, UNTESTED_ON_MYSQL. No MySQL", "-- STATUS: DRAFT_UNAPPROVED. No MySQL")], SPEC_DDL)
tm("D16", "spec", "tenant kind CHECK loses PLATFORM", SQL, [("CHECK (kind IN ('INDIVIDUAL','FIRM','PLATFORM'))", "CHECK (kind IN ('INDIVIDUAL','FIRM'))")], SPEC_DDL)
tm("D17", "spec", "sessions role CHECK removed", SQL, [("REFERENCES memberships (tenant_id, user_id),\n  CONSTRAINT ck_sessions_role CHECK (role IN ('INDIVIDUAL','FIRM_OWNER','FIRM_ADMIN','STAFF','PLATFORM_OPS'))\n", "REFERENCES memberships (tenant_id, user_id)\n")], SPEC_DDL)
tm("D18", "spec", "audit id uniqueness spans tenants", SQL, [("UNIQUE KEY uq_audit_id (tenant_id, id),", "UNIQUE KEY uq_audit_id (id),")], SPEC_DDL)
tm("D19", "spec", "a reserved word used as a column name", SQL, [("  detail JSON NULL,", "  rank JSON NULL,")], SPEC_DDL)

# ----------------------------------------------------------------------------- capacity parameters and code
jm("C01", "spec", "JVM heap raised to 6 GiB", PAR, put(["capacity_assumptions", "memory_gib", "jvm_heap"], 6.0), SPEC_CAP)  # not money: GiB memory
jm("C02", "spec", "buffer pool raised to 8 GiB", PAR, put(["capacity_assumptions", "memory_gib", "mysql_buffer_pool"], 8.0), SPEC_CAP)  # not money: GiB memory
jm("C03", "spec", "two hash slots on two cores", PAR, lambda d: [e.__setitem__("value", 2) for e in d["product_policy"] if e["id"] == "auth.hash_concurrency"], SPEC_CAP)
jm("C04", "spec", "four compute slots on two cores", PAR, lambda d: [e.__setitem__("value", 4) for e in d["product_policy"] if e["id"] == "compute.max_concurrency"], SPEC_CAP)
jm("C05", "spec", "PBKDF2 iterations cut to 100,000", PAR, lambda d: [e.__setitem__("value", 100000) for e in d["product_policy"] if e["id"] == "auth.pbkdf2.iterations"], SPEC_CAP)
jm("C06", "spec", "DB pool of 39 on 40 connections", PAR, lambda d: [e.__setitem__("value", 39) for e in d["product_policy"] if e["id"] == "db.pool_size"], SPEC_CAP)
jm("C07", "spec", "compute queue grown to 64", PAR, lambda d: [e.__setitem__("value", 64) for e in d["product_policy"] if e["id"] == "compute.queue_max"], SPEC_CAP)
jm("C08", "spec", "target sessions raised to 300", PAR, put(["capacity_assumptions", "target_concurrent_sessions"], 300), SPEC_CAP)
jm("C09", "spec", "alternative retention grown to 30 years", PAR, lambda d: [e.__setitem__("alternative_value", 30) for e in d["legal_parameters"] if e["id"] == "retention.client_working_papers_years"], SPEC_CAP)
tm("C10", "spec", "closed-loop residence loses the max(S, ...) floor", CAPPY, [("return max(s, n * s / c)", "return n * s / c")], SPEC_CAP)
tm("C11", "spec", "GiB computed with 1000", CAPPY, [("/ 1024.0 / 1024.0", "/ 1000.0 / 1000.0")], SPEC_CAP)
tm("C12", "spec", "max_service_ms loses the N <= c branch", CAPPY, [("return t / tf if n <= c else t * c / (n * tf)", "return t * c / (n * tf)")], SPEC_CAP)
tm("C13", "spec", "PBKDF2 cost off by 10", CAPPY, [("/ 1000.0\n\n\ndef login_capacity_per_s", "/ 100.0\n\n\ndef login_capacity_per_s")], SPEC_CAP)
tm("C14", "spec", "login capacity off by 10", CAPPY, [("* 1000.0 / _num(cost_ms", "* 100.0 / _num(cost_ms")], SPEC_CAP)
tm("C15", "spec", "pool size rounds down", CAPPY, [("math.ceil(_num(rps", "math.floor(_num(rps")], SPEC_CAP)
tm("C16", "spec", "input validation accepts zero", CAPPY, [("if positive and x <= 0:", "if positive and x < 0:")], SPEC_CAP)

# ----------------------------------------------------------------------------- documents
tm("H01", "spec", "unmeasured capacity claim in DESIGN.md", "app/DESIGN.md", [("## 6. Where the details are", ("The platform supp" + "orts 100,000 users today.\n\n## 6. Where the details are"))], ["test_s1_hygiene"])
tm("H02", "spec", "a PAN-shaped string in a document", "app/OPEN_QUESTIONS.md", [("## Q2 (founder, product)", ("Contact ABCDE" + "1234F about this.\n\n## Q2 (founder, product)"))], ["test_s1_hygiene"])
tm("H03", "spec", "a Drive link in a document", "app/GAPS.md", [("# Gaps (Step 3", ("# Gaps see https://drive." + "goo" + "gle.com/drive/folders/x (Step 3"))], ["test_s1_hygiene"])
tm("H04", "spec", "DESIGN cites a test that does not exist", "app/DESIGN.md", [("T-OAS-13", "T-OAS-99")], ["test_s1_hygiene"])
tm("H05", "spec", "a document loses its status line", "app/docs/API_CONVENTIONS.md", [("Status: DRAFT_UNAPPROVED (slice S1, DEV-06).", "Status: DRAFT (slice S1, DEV-06).")], ["test_s1_hygiene"])
tm("H06", "spec", "matrix table in the doc drifts from the JSON", "app/docs/API_CONVENTIONS.md", [("| `returns:read` | D | T | T | T | A | D |", "| `returns:read` | D | T | T | T | T | D |")], ["test_s1_permissions"])
tm("H07", "spec", "capacity document quotes a stale size", "app/docs/CAPACITY_MODEL.md", [("61.23 GiB", "62.23 GiB")], SPEC_CAP, every=True)
tm("H08", "spec", "ADR quotes a number the benchmark file does not have", "app/docs/ADR-013_engine-hosting.md", [("127.6", "128.6")], ["test_s1_bench"], every=True)
tm("H09", "spec", "DESIGN.md grows past two pages", "app/DESIGN.md", [("## 6. Where the details are", ("filler " * 1600) + "\n\n## 6. Where the details are")], ["test_s1_hygiene"])
tm("H10", "spec", "an error code row is missing from the docs", "app/docs/API_CONVENTIONS.md", [("| `ENGINE_TIMEOUT` | 504 | yes |\n", "")], ["test_s1_hygiene"])
tm("H11", "spec", "PROVENANCE claims copies exist", "app/PROVENANCE.md", [("No file was copied", "Files were copied")], ["test_s1_hygiene"])
tm("H12", "spec", "a true claim flag in a document", "app/GAPS.md", [("# Gaps (Step 3", ('# {"filing_' + 'ready": true} Gaps (Step 3'))], ["test_s1_hygiene"])

# ----------------------------------------------------------------------------- stand-in pack and benchmark file (group bench)
RP = BENCHDIR + "ref_pack.py"
tm("B01", "bench", "money regex uses match instead of fullmatch", RP, [("MONEY_RE.fullmatch(s)", "MONEY_RE.match(s)")], ["test_s1_bench"])
tm("B02", "bench", "rounding to ten uses half-even", RP, [('quantize(Decimal("1"), rounding=ROUND_HALF_UP) * ROUND_TO', 'quantize(Decimal("1"), rounding="ROUND_HALF_EVEN") * ROUND_TO')], ["test_s1_bench"])
tm("B03", "bench", "cess percent changed", RP, [('CESS_PERCENT = Decimal("4")', 'CESS_PERCENT = Decimal("5")')], ["test_s1_bench"])
tm("B04", "bench", "standard deduction forgotten", RP, [('max(Decimal("0"), gross - std)', "max(Decimal(\"0\"), gross)")], ["test_s1_bench"])
tm("B05", "bench", "money regex allows leading zeros", RP, [("(0|[1-9][0-9]{0,12})", "[0-9]{1,13}")], ["test_s1_bench"])
tm("B06", "bench", "worker no longer converts exceptions into error frames", BENCHDIR + "worker.py", [("        except Exception:\n", "        except ZeroDivisionError:\n")], ["test_s1_bench"])
tm("B07", "bench", "Java port: cess percent changed", "app/src/main/java/com/taxplatform/app/bench/RefPack.java", [("CESS_PERCENT = BigDecimal.valueOf(4)", "CESS_PERCENT = BigDecimal.valueOf(5)")], ["test_s1_bench"])
tm("B08", "bench", "Java port: rounding to ten uses half-even", "app/src/main/java/com/taxplatform/app/bench/RefPack.java", [("x.divide(TEN).setScale(0, RoundingMode.HALF_UP)", "x.divide(TEN).setScale(0, RoundingMode.HALF_EVEN)")], ["test_s1_bench"])
jm("B09", "bench", "benchmark file claims to be representative", "app/perf/ENGINE_BENCH_2026-12-11.json", put(["representative"], True), ["test_s1_bench"])
jm("B10", "bench", "benchmark file hides errors", "app/perf/ENGINE_BENCH_2026-12-11.json", lambda d: d["runs"][0].__setitem__("errors", 3), ["test_s1_bench"])

# ----------------------------------------------------------------------------- Java store (group java)
TR, CU, ID, IP, AU, RT = (STORE + n + ".java" for n in ("TenantRepo", "Cursor", "Ids", "IdempotencyStore", "AuditLog", "Retention"))
JT = ["test_s1_store_java"]
tm("J01", "java", "get() searches every tenant and visible() forgets the tenant check", TR, [
    ("public Optional<Rec> get(Ctx ctx, String kind, String id) {\n        TenantData td = tenants.get(ctx.tenantId());",
     "public Optional<Rec> get(Ctx ctx, String kind, String id) {\n        TenantData td = tenants.values().stream().filter(t -> t.kinds.containsKey(kind) && t.kinds.get(kind).containsKey(id)).findFirst().orElse(null);"),
    ("if (r.deleted() || !r.tenantId().equals(ctx.tenantId())) return false;", "if (r.deleted()) return false;")], JT)
tm("J02", "java", "update ignores a stale If-Match", TR, [('if (ifMatch != old.version()) throw err(StoreException.Code.PRECONDITION_FAILED, "version");', ";")], JT)
tm("J03", "java", "update does not bump the version", TR, [("old.kind(), old.version() + 1, Map.copyOf(merged),", "old.kind(), old.version(), Map.copyOf(merged),")], JT)
tm("J04", "java", "lists oldest first", TR, [("for (Rec r : base.descendingMap().values()) {", "for (Rec r : base.values()) {")], JT)
tm("J05", "java", "page boundary repeats the last row", TR, [("m.headMap(after, false)", "m.headMap(after, true)")], JT)
tm("J06", "java", "STAFF sees unassigned clients", TR, [("yield cid != null && ctx.assignedClientIds().contains(cid);", "yield true;")], JT)
tm("J07", "java", "unknown roles see tenant data", TR, [("default -> false;", "default -> true;")], JT)
tm("J08", "java", "soft-deleted rows stay visible", TR, [("if (r.deleted() || !r.tenantId().equals(ctx.tenantId())) return false;", "if (!r.tenantId().equals(ctx.tenantId())) return false;")], JT)
tm("J09", "java", "cursor signature never checked", CU, [("if (!MessageDigest.isEqual(hmac(key, p), mac)) throw invalid();", ";")], JT)
tm("J10", "java", "cursor not bound to the tenant", CU, [("|| !parts[1].equals(tenant)", "")], JT)
tm("J11", "java", "cursor not bound to the route", CU, [("|| !parts[2].equals(route)", "")], JT)
tm("J12", "java", "cursor not bound to the filter", CU, [("|| !parts[3].equals(filterHash)", "")], JT)
tm("J13", "java", "mass-assignment guard removed", TR, [("RESERVED.contains(e.getKey()) || ", "")], JT)
tm("J14", "java", "purge wipes every tenant", TR, [("TenantData td = tenants.remove(tenantId);", "tenants.values().forEach(t -> t.kinds.clear());\n        TenantData td = tenants.remove(tenantId);")], JT)
tm("J15", "java", "PLATFORM_OPS may create records", TR, [('|| role.equals("STAFF");', '|| role.equals("STAFF") || role.equals("PLATFORM_OPS");')], JT)
tm("J16", "java", "limit 0 accepted", TR, [("if (lim < 1 || lim > MAX_LIMIT)", "if (lim < 0 || lim > MAX_LIMIT)")], JT)
tm("J17", "java", "STAFF may create under an unassigned client", TR, [('if (cid == null || !ctx.assignedClientIds().contains(cid)) throw err(StoreException.Code.NOT_FOUND, "client");', 'if (cid == null) throw err(StoreException.Code.NOT_FOUND, "client");')], JT)
tm("J18", "java", "idempotency ignores a different request body", IP, [("if (!MessageDigest.isEqual(e.fp(), fp)) return new Begin(State.MISMATCH, null);", "")], JT)
tm("J19", "java", "idempotency TTL off by one", IP, [("if (e != null && now >= e.expiresMs())", "if (e != null && now > e.expiresMs())")], JT)
tm("J20", "java", "5xx responses are stored", IP, [("status >= 500 || status == 408", "status == 408")], JT)
tm("J21", "java", "in-flight timeout off by one", IP, [("if (e != null && !e.done() && now >= e.inProgressUntilMs())", "if (e != null && !e.done() && now > e.inProgressUntilMs())")], JT)
tm("J22", "java", "idempotency scope forgets the tenant", IP, [('return tenant.length() + ":" + tenant + "|" + user.length()', 'return "" + user.length()')], JT)
tm("J23", "java", "audit chain: field boundaries not length-prefixed", AU, [("sb.append(p.length()).append(':').append(p).append(';');", "sb.append(p);")], JT)
tm("J24", "java", "audit verify ignores sequence gaps", AU, [('if (e.seq() != i + 1L) return new Verify(false, i + 1L, n, "SEQ_GAP");', "")], JT)
tm("J25", "java", "audit verify ignores the external anchor", AU, [('if (anchorHead != null && !anchorHead.equals(prev)) return new Verify(false, n + 1, n, "HEAD_MISMATCH");', "")], JT)
tm("J26", "java", "audit hash drops the previous hash", AU, [("String c = canon(prev, Long.toString(e.seq()),", 'String c = canon("", Long.toString(e.seq()),')], JT)
tm("J27", "java", "retention boundary flipped", RT, [("return !today.isBefore(earliestPurge(base, years));", "return today.isAfter(earliestPurge(base, years));")], JT)
tm("J28", "java", "retention one year short", RT, [("return base.plusYears(years);", "return base.plusYears(years - 1);")], JT)
tm("J29", "java", "retention accepts 0 years", RT, [("years < 1 || years > 50", "years < 0 || years > 50")], JT)
tm("J30", "java", "ids not monotonic inside one millisecond", ID, [("r = lastRand.add(BigInteger.ONE);", "r = random80();")], JT)
tm("J31", "java", "id validator accepts any first character", ID, [("return id.charAt(head.length()) <= '7';", "return true;")], JT)
tm("J32", "java", "id validator accepts letters outside the alphabet", ID, [("if (ALPHABET.indexOf(id.charAt(i)) < 0) return false;", "")], JT)


def apply_mutant(m, root):
    """Apply to root/<file>. Returns None or a reason string when the mutant is INVALID."""
    target = root / m["file"]
    if not target.is_file():
        return "target file missing: " + m["file"]
    if m["kind"] == "json":
        d = json.loads(target.read_text(encoding="utf-8"))
        before = copy.deepcopy(d)
        try:
            m["fn"](d)
        except (KeyError, IndexError, ValueError, TypeError) as e:
            return "json edit failed: %r" % e
        if d == before:
            return "json edit changed nothing"
        target.write_text(json.dumps(d, indent=1), encoding="utf-8")
        return None
    text = target.read_text(encoding="utf-8")
    for find, repl in m["edits"]:
        n = text.count(find)
        if n == 0 or (n > 1 and not m["every"]):
            return "text edit matched %d times: %r" % (n, find[:60])
        text = text.replace(find, repl)
    target.write_text(text, encoding="utf-8")
    return None


def make_tree():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="mut_"))
    shutil.copytree(APP, tmp / "app", ignore=shutil.ignore_patterns("__pycache__", "MUTATION_RESULTS.json", "MANIFEST.sha256"))
    (tmp / "contrib").mkdir()
    if (ROOT / "contrib" / "DEV-06").is_dir():
        shutil.copytree(ROOT / "contrib" / "DEV-06", tmp / "contrib" / "DEV-06")
    else:
        (tmp / "contrib" / "DEV-06").mkdir()
    return tmp


def run_tests(root, modules):
    r = subprocess.run([sys.executable, "-I", str(root / "app" / "tests" / "run_all.py"), "--only", ",".join(modules)], capture_output=True, text=True, timeout=280)
    m = re.search(r"RESULT passed=(\d+) failed=(\d+) errors=(\d+) skipped=(\d+)", r.stdout)
    first = re.search(r"^\s+(?:FAIL|ERROR) (T-[A-Z]+-\d+)", r.stdout, re.M)
    return (tuple(int(x) for x in m.groups()) if m else None), (first.group(1) if first else None), r.stdout


def main(argv):
    group = argv[argv.index("--group") + 1] if "--group" in argv else "all"
    out = pathlib.Path(argv[argv.index("--out") + 1]) if "--out" in argv else APP / "MUTATION_RESULTS.json"
    dry = "--dry" in argv
    only = set(argv[argv.index("--only") + 1].split(",")) if "--only" in argv else None
    chosen = [m for m in MUTANTS if group in ("all", m["group"]) and (only is None or m["id"] in only)]
    results = []
    baselines = {}
    t0 = time.time()
    for m in chosen:
        tmp = make_tree()
        try:
            why = apply_mutant(m, tmp)
            if why:
                results.append({"id": m["id"], "group": m["group"], "desc": m["desc"], "status": "INVALID", "detail": why})
                print("%-4s INVALID  %s" % (m["id"], why))
                continue
            if dry:
                print("%-4s applies" % m["id"])
                continue
            key = tuple(m["tests"])
            if key not in baselines:
                base_root = make_tree()
                counts, _, text = run_tests(base_root, m["tests"])
                shutil.rmtree(base_root, ignore_errors=True)
                if not counts or counts[1] or counts[2]:
                    print("BASELINE NOT GREEN for", key, "\n", text[-1500:])
                    return 2
                baselines[key] = counts
            counts, first, text = run_tests(tmp, m["tests"])
            if "COMPILE_FAILED" in text or counts is None:
                status, detail = "INVALID", "does not compile or run"
            elif counts[1] + counts[2] > 0:
                status, detail = "KILLED", first
            else:
                status, detail = "SURVIVED", ""
            results.append({"id": m["id"], "group": m["group"], "desc": m["desc"], "status": status, "detail": detail})
            print("%-4s %-8s %-44s %s" % (m["id"], status, m["desc"][:44], detail))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if dry:
        return 0
    merged = {}
    if out.is_file():
        for r in json.loads(out.read_text(encoding="utf-8"))["mutants"]:
            merged[r["id"]] = r
    for r in results:
        merged[r["id"]] = r
    rows = sorted(merged.values(), key=lambda r: r["id"])
    count = lambda s: sum(1 for r in rows if r["status"] == s)
    out.write_text(json.dumps({"note": "planted bugs in copies of app/; KILLED = a targeted test failed; SURVIVED are listed honestly; INVALID mutants are not counted",
                               "planted": len(rows) - count("INVALID"), "killed": count("KILLED"), "survived": count("SURVIVED"), "invalid": count("INVALID"),
                               "mutants": rows}, indent=1) + "\n", encoding="utf-8")
    print("this run: planted=%d killed=%d survived=%d invalid=%d seconds=%.0f" % (
        sum(1 for r in results if r["status"] != "INVALID"), sum(1 for r in results if r["status"] == "KILLED"),
        sum(1 for r in results if r["status"] == "SURVIVED"), sum(1 for r in results if r["status"] == "INVALID"), time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
