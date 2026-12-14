"""T-PRM-*: the role/permission matrix (app/api/permissions.json) and its links to OpenAPI and the docs."""
import importlib.util, pathlib, re, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)

P = C.perms()
DOC = C.spec()
ROLES = P["roles"]
RANK = {"D": 0, "A": 1, "T": 2}


def cell(perm, role):
    return P["matrix"][perm][ROLES.index(role)]


class PermissionTests(unittest.TestCase):
    def test_T_PRM_01_structure(self):
        self.assertEqual(["ANON", "INDIVIDUAL", "FIRM_OWNER", "FIRM_ADMIN", "STAFF", "PLATFORM_OPS"], ROLES)
        self.assertEqual(set("DPSTAG"), set(P["scopes"]))
        self.assertEqual("DRAFT_UNAPPROVED", P["status"])
        for perm, row in P["matrix"].items():
            self.assertRegex(perm, r"^[a-z]+:[a-z_]+$")
            self.assertEqual(len(ROLES), len(row), perm)
            self.assertTrue(set(row) <= set(P["scopes"]), perm)
        for group, members in P["groups"].items():
            for m in members:
                self.assertIn(m, P["matrix"], group + ":" + m)

    def test_T_PRM_02_every_openapi_operation_and_no_dead_permission(self):
        used = {op["x-permission"] for _, _, op in C.operations(DOC)}
        self.assertEqual(set(P["groups"]["server_only"]), set(P["matrix"]) - used)
        for perm in P["groups"]["server_only"]:
            self.assertEqual("D" * len(ROLES), P["matrix"][perm], perm + " must be unreachable through the API")

    def test_T_PRM_03_public_means_public_for_every_role(self):
        for perm, row in P["matrix"].items():
            if "P" in row:
                self.assertEqual("P" * len(ROLES), row, perm)

    def test_T_PRM_04_staff_never_gets_tenant_wide_data(self):
        exceptions = {"firm:read"}
        for perm in P["groups"]["tenant_data"]:
            if perm in exceptions:
                continue
            self.assertIn(cell(perm, "STAFF"), "AD", perm)
        for perm in P["groups"]["client_linked"]:
            self.assertEqual("A", cell(perm, "STAFF"), perm)
        for perm in ("returns:delete", "documents:delete", "clients:delete", "clients:import", "assignments:write", "audit:read", "staff:update"):
            self.assertEqual("D", cell(perm, "STAFF"), perm)

    def test_T_PRM_05_platform_ops_cannot_touch_tenant_data(self):
        for perm in P["groups"]["tenant_data"]:
            self.assertEqual("D", cell(perm, "PLATFORM_OPS"), perm)
        for perm, row in P["matrix"].items():
            if perm.startswith("ops:"):
                self.assertEqual("DDDDDG", row, perm)
            else:
                self.assertNotEqual("G", cell(perm, "PLATFORM_OPS"), perm)
                self.assertNotIn("G", row, perm)
        self.assertEqual("D", cell("compute:return", "PLATFORM_OPS"))

    def test_T_PRM_06_firm_hierarchy_is_monotonic(self):
        for perm in P["groups"]["tenant_data"] + ["firm:create"]:
            o, a, s = (RANK.get(cell(perm, r), 0) for r in ("FIRM_OWNER", "FIRM_ADMIN", "STAFF"))
            self.assertGreaterEqual(o, a, perm)
            self.assertGreaterEqual(a, s, perm)

    def test_T_PRM_07_individual_and_firm_only_permissions(self):
        for perm in P["matrix"]:
            if perm.split(":")[0] in ("staff", "clients", "assignments") or perm in ("firm:read", "firm:update"):
                self.assertEqual("D", cell(perm, "INDIVIDUAL"), perm)
        self.assertEqual("S", cell("firm:create", "INDIVIDUAL"))
        for r in ("ANON", "FIRM_OWNER", "FIRM_ADMIN", "STAFF", "PLATFORM_OPS"):
            self.assertEqual("D", cell("firm:create", r), r)
        for perm in ("firm:update",):
            self.assertEqual("T", cell(perm, "FIRM_OWNER"))
            self.assertEqual("D", cell(perm, "FIRM_ADMIN"))

    def test_T_PRM_08_docs_table_matches_the_json(self):
        text = C.read_text(C.APP / "docs" / "API_CONVENTIONS.md")
        m = re.search(r"<!--MATRIX:BEGIN-->\n(.*?)\n<!--MATRIX:END-->", text, re.S)
        self.assertIsNotNone(m, "matrix markers missing in API_CONVENTIONS.md")
        rows = [ln for ln in m.group(1).splitlines()[2:] if ln.strip()]
        parsed = {}
        for ln in rows:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            parsed[cells[0].strip("`")] = "".join(cells[1:])
        self.assertEqual(P["matrix"], parsed, "run: python3 -I app/tools/render_matrix.py --write")

    def test_T_PRM_09_risky_permissions_carry_a_written_constraint(self):
        for perm in ("staff:update", "staff:invite", "clients:create", "returns:create", "firm:create", "ops:metrics", "ops:tenant_suspend"):
            self.assertGreater(len(P["constraints"].get(perm, "")), 20, perm)
        for perm in P["constraints"]:
            self.assertIn(perm, P["matrix"])


if __name__ == "__main__":
    unittest.main()
