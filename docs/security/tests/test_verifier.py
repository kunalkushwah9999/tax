"""test_verifier.py - tests for verify_source_claims.py (DEV-07 S1).

Every fixture is a small synthetic tree written to a temporary folder; no real TaxDesk file is
read or copied.  The tool under test is found through TM_TOOLS_DIR when set, else ../tools.
"""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SEC = os.path.dirname(HERE)
TOOLS = os.environ.get("TM_TOOLS_DIR") or os.path.join(SEC, "tools")
TOOL_PATH = os.path.join(TOOLS, "verify_source_claims.py")
CLAIMS = os.path.join(SEC, "claims.json")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ver = _load("verify_source_claims_under_test", TOOL_PATH)

GOOD_TREE = {
    "src/AccountSecurity.java": 'class A {\n  SecretKeyFactory f = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256");\n  int failedAttempts;\n}\n',
    "src/RecordCrypto.java": 'class R {\n Cipher c = Cipher.getInstance("AES/GCM/NoPadding");\n SecureRandom r = new SecureRandom();\n}\n',
    "src/Totp.java": 'class T {\n boolean ok = MessageDigest.isEqual(a, b);\n long lastUsedStep;\n}\n',
    "src/RequestLimiter.java": 'class L {\n String ip = req.getHeader("X-Forwarded-For");\n map.removeIf(e -> e.expired());\n}\n',
    "src/FramedBackup.java": 'class F { String m = "AES/GCM/NoPadding"; }\n',
    "src/Server.java": ('class S {\n h.add("Content-Security-Policy", x);\n h.add("X-Content-Type-Options", "nosniff");\n'
                        ' h.add("Strict-Transport-Security", y);\n h.add("Referrer-Policy", z);\n'
                        ' cookie = "a=b; HttpOnly; Secure; SameSite=Lax";\n PreparedStatement ps = c.prepareStatement(q);\n'
                        ' audit(user);\n}\n'),
    "ui/app.js": "el.textContent = name;\n",
}

GOOD_VERDICTS = {  # worked out by hand from GOOD_TREE and the patterns in claims.json
    "CL-01": "PATTERN_FOUND", "CL-02": "PATTERN_FOUND", "CL-03": "PATTERN_FOUND", "CL-04": "PATTERN_FOUND",
    "CL-05": "PATTERN_FOUND", "CL-06": "PATTERN_FOUND", "CL-07": "REVIEW_NEEDED", "CL-08": "PATTERN_FOUND",
    "CL-09": "PATTERN_FOUND", "CL-10": "PATTERN_FOUND", "CL-11": "PATTERN_FOUND", "CL-12": "PATTERN_FOUND",
    "CL-13": "NO_REVIEW_HITS", "CL-14": "NO_REVIEW_HITS", "CL-15": "NO_REVIEW_HITS",
    "CL-17": "NO_REVIEW_HITS", "CL-18": "NO_REVIEW_HITS", "CL-19": "PATTERN_FOUND",
}

BAD_TREE = {
    "src/AccountSecurity.java": 'class A { MessageDigest d = MessageDigest.getInstance("MD5"); }\n',
    "src/RecordCrypto.java": 'class R { Cipher c = Cipher.getInstance("AES"); Random r = new Random(1); }\n',
    "src/Server.java": 'class S { st.executeQuery("select * from t where a=" + x); e.printStackTrace(); }\n',
}


def write_tree(root, files, folder="taxdesk"):
    for rel, content in files.items():
        p = os.path.join(root, folder, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb" if isinstance(content, bytes) else "w") as f:
            f.write(content)


def claim(cid="CL-01", control="C02", file="Thing.java", must=None, mustnot=None, review=None, ext=None,
          statement="synthetic claim"):
    c = {"id": cid, "control": control, "file": file, "statement": statement,
         "must_match": must or [], "must_not_match": mustnot or [], "review_if_match": review or []}
    if ext is not None:
        c["ext"] = ext
    return c


def write_claims(d, claims, name="claims.json"):
    p = os.path.join(d, name)
    with open(p, "w") as f:
        json.dump({"claims": claims}, f)
    return p


def verdicts(results):
    return dict((r["id"], r["verdict"]) for r in results)


class Env(object):
    """A temporary repo with a taxdesk/ folder."""

    def __init__(self, files, claims, **kw):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write_tree(self.root, files)
        self.claims_path = write_claims(self.root, claims) if claims is not None else None
        self.kw = kw

    def run(self):
        return ver.run(self.root, self.claims_path, **self.kw)

    def close(self):
        self.tmp.cleanup()


def one(files, claims, **kw):
    env = Env(files, claims, **kw)
    try:
        results, notes = env.run()
        return results, notes
    finally:
        env.close()


def snapshot(root):
    snap = {}
    for dp, dn, fn in os.walk(root):
        for n in fn:
            p = os.path.join(dp, n)
            st = os.stat(p)
            with open(p, "rb") as f:
                snap[os.path.relpath(p, root)] = (hashlib.sha256(f.read()).hexdigest(), st.st_mtime_ns)
        for n in dn:
            snap[os.path.relpath(os.path.join(dp, n), root) + "/"] = None
    return snap


class A00Smoke(unittest.TestCase):
    """Fast checks that run first."""

    def test_found_and_not_found(self):
        r, _ = one({"src/Thing.java": "needle\n"}, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")
        r, _ = one({"src/Thing.java": "other\n"}, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_NOT_FOUND")

    def test_real_claims_on_the_good_tree(self):
        r, _ = one(GOOD_TREE, json.load(open(CLAIMS))["claims"])
        self.assertEqual(verdicts(r), GOOD_VERDICTS)


# --------------------------------------------------------------------------- verdicts

class Verdicts(unittest.TestCase):
    def test_found(self):
        r, _ = one({"src/Thing.java": "x\nSecureRandom r;\n"}, [claim(must=["SecureRandom"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")
        self.assertEqual(r[0]["evidence"][0]["line"], 2)
        self.assertEqual(r[0]["evidence"][0]["path"], "src/Thing.java")

    def test_not_found_lists_the_missing_pattern(self):
        r, _ = one({"src/Thing.java": "nothing here\n"}, [claim(must=["SecureRandom"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_NOT_FOUND")
        self.assertEqual(r[0]["missing"], ["SecureRandom"])

    def test_every_must_pattern_is_needed(self):
        r, _ = one({"src/Thing.java": "alpha\n"}, [claim(must=["alpha", "beta"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_NOT_FOUND")
        self.assertEqual(r[0]["missing"], ["beta"])
        r, _ = one({"src/Thing.java": "alpha\nbeta\n"}, [claim(must=["alpha", "beta"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")

    def test_forbidden_beats_found(self):
        r, _ = one({"src/Thing.java": "good\nbad\n"}, [claim(must=["good"], mustnot=["bad"])])
        self.assertEqual(r[0]["verdict"], "FORBIDDEN_FOUND")
        kinds = [e["kind"] for e in r[0]["evidence"]]
        self.assertIn("FORBIDDEN", kinds)
        self.assertIn("FOUND", kinds)

    def test_file_not_found(self):
        r, _ = one({"src/Other.java": "x\n"}, [claim(must=["x"])])
        self.assertEqual(r[0]["verdict"], "FILE_NOT_FOUND")

    def test_review_hit_reports_the_line_number(self):
        r, _ = one({"src/Thing.java": "a\nb\nreq.getHeader(\"X-Forwarded-For\");\n"},
                   [claim(review=["(?i)x-forwarded-for"])])
        self.assertEqual(r[0]["verdict"], "REVIEW_NEEDED")
        self.assertEqual(r[0]["evidence"][0]["line"], 3)
        self.assertEqual(r[0]["evidence"][0]["kind"], "REVIEW")

    def test_review_only_claim_without_hits(self):
        r, _ = one({"src/Thing.java": "clean\n"}, [claim(review=["dangerous"])])
        self.assertEqual(r[0]["verdict"], "NO_REVIEW_HITS")

    def test_review_does_not_hide_a_missing_pattern(self):
        r, _ = one({"src/Thing.java": "review-me\n"}, [claim(must=["absent"], review=["review-me"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_NOT_FOUND")

    def test_wildcard_searches_all_files_with_the_extension(self):
        files = {"a/One.java": "nothing\n", "b/Two.java": "needle\n", "b/Three.txt": "needle\nneedle\n"}
        r, _ = one(files, [claim(file="*", must=["needle"], ext=[".java"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")
        self.assertEqual([e["path"] for e in r[0]["evidence"]], ["b/Two.java"])
        self.assertEqual([f["path"] for f in r[0]["files_read"]], ["a/One.java", "b/Two.java"])

    def test_same_file_name_in_two_folders_is_read_in_path_order(self):
        files = {"z/Thing.java": "needle\n", "a/Thing.java": "needle\n"}
        r, _ = one(files, [claim(must=["needle"])])
        self.assertEqual([e["path"] for e in r[0]["evidence"]], ["a/Thing.java", "z/Thing.java"])

    def test_test_folders_are_skipped_by_default_and_read_on_request(self):
        files = {"tests/Thing.java": "needle\n"}
        r, _ = one(files, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "FILE_NOT_FOUND")
        r, _ = one(files, [claim(must=["needle"])], include_tests=True)
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")

    def test_build_and_vcs_folders_are_skipped(self):
        files = {"node_modules/Thing.java": "needle\n", ".git/Thing.java": "needle\n", "target/Thing.java": "needle\n"}
        r, _ = one(files, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "FILE_NOT_FOUND")

    def test_evidence_is_bounded(self):
        r, _ = one({"src/Thing.java": "needle\n" * 100}, [claim(must=["needle"])])
        self.assertEqual(len([e for e in r[0]["evidence"] if e["kind"] == "FOUND"]), 5)

    def test_long_lines_are_cut_not_crashed_on(self):
        long_line = "x" * 3000 + "needle\n"
        r, _ = one({"src/Thing.java": long_line + "needle at the start\n"}, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")
        self.assertEqual(r[0]["evidence"][0]["line"], 2)
        r, _ = one({"src/Thing.java": long_line}, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_NOT_FOUND")

    def test_evidence_text_is_trimmed(self):
        r, _ = one({"src/Thing.java": "needle" + "y" * 500 + "\n"}, [claim(must=["needle"])])
        self.assertLessEqual(len(r[0]["evidence"][0]["text"]), 160)

    def test_non_utf8_bytes_do_not_crash(self):
        r, _ = one({"src/Thing.java": b"\xff\xfe needle \xfa\n"}, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")

    def test_binary_file_is_skipped(self):
        r, _ = one({"src/Thing.java": b"needle\x00\x01\x02"}, [claim(must=["needle"])])
        self.assertEqual(r[0]["verdict"], "FILE_NOT_FOUND")
        self.assertEqual(r[0]["skipped"][0]["why"], "BINARY")

    def test_file_size_boundary(self):
        old = ver.MAX_FILE_BYTES
        ver.MAX_FILE_BYTES = 100
        try:
            for size, want in ((99, "PATTERN_FOUND"), (100, "PATTERN_FOUND"), (101, "FILE_NOT_FOUND")):
                body = ("needle\n" + "a" * 200)[:size].encode()
                r, _ = one({"src/Thing.java": body}, [claim(must=["needle"])])
                self.assertEqual(r[0]["verdict"], want, "size %d" % size)
                if size == 101:
                    self.assertEqual(r[0]["skipped"][0]["why"], "TOO_BIG")
        finally:
            ver.MAX_FILE_BYTES = old

    def test_too_many_files_is_an_input_error(self):
        old = ver.MAX_FILES_TOTAL
        ver.MAX_FILES_TOTAL = 5
        try:
            files = dict(("src/F%d.java" % n, "x\n") for n in range(6))
            with self.assertRaises(ver.ClaimError):
                one(files, [claim(file="*", must=["x"])])
        finally:
            ver.MAX_FILES_TOTAL = old

    def test_results_follow_path_order_not_walk_order(self):
        files = {"b.java": "needle\n", "a/x.java": "needle\n"}
        r, _ = one(files, [claim(file="*", must=["needle"], ext=[".java"])])
        self.assertEqual([e["path"] for e in r[0]["evidence"]], ["a/x.java", "b.java"])

    def test_upper_case_extension_is_matched(self):
        r, _ = one({"X.JAVA": "needle\n"}, [claim(file="*", must=["needle"], ext=[".java"])])
        self.assertEqual(r[0]["verdict"], "PATTERN_FOUND")

    def test_per_claim_file_cap(self):
        old = ver.MAX_FILES_PER_CLAIM
        ver.MAX_FILES_PER_CLAIM = 2
        try:
            files = dict(("f%d.java" % n, "needle\n") for n in range(5))
            r, _ = one(files, [claim(file="*", must=["needle"], ext=[".java"])])
            self.assertEqual(len(r[0]["files_read"]), 2)
        finally:
            ver.MAX_FILES_PER_CLAIM = old

    def test_per_claim_file_cap_for_named_files(self):
        old = ver.MAX_FILES_PER_CLAIM
        ver.MAX_FILES_PER_CLAIM = 2
        try:
            files = dict(("d%d/Thing.java" % n, "needle\n") for n in range(5))
            r, _ = one(files, [claim(must=["needle"])])
            self.assertEqual(len(r[0]["files_read"]), 2)
        finally:
            ver.MAX_FILES_PER_CLAIM = old

    def test_read_text_refuses_a_symlink_even_when_called_directly(self):
        with tempfile.TemporaryDirectory() as d:
            real = os.path.join(d, "real.txt")
            with open(real, "w") as f:
                f.write("needle\n")
            link = os.path.join(d, "link.txt")
            os.symlink(real, link)
            self.assertEqual(ver.read_text(real)[3], "OK")
            self.assertEqual(ver.read_text(link)[3], "UNREADABLE")
            self.assertEqual(ver.read_text(os.path.join(d, "missing.txt"))[3], "UNREADABLE")

    def test_sha256_matches_the_file(self):
        body = "needle\nsecond line\n"
        r, _ = one({"src/Thing.java": body}, [claim(must=["needle"])])
        got = r[0]["files_read"][0]
        self.assertEqual(got["sha256"], hashlib.sha256(body.encode()).hexdigest())
        self.assertEqual(got["bytes"], len(body.encode()))

    def test_symlinked_file_is_not_followed(self):
        with tempfile.TemporaryDirectory() as outside:
            secret = os.path.join(outside, "Thing.java")
            with open(secret, "w") as f:
                f.write("needle\n")
            env = Env({"src/Other.java": "x\n"}, [claim(must=["needle"])])
            try:
                os.symlink(secret, os.path.join(env.root, "taxdesk", "src", "Thing.java"))
                results, notes = env.run()
                self.assertEqual(results[0]["verdict"], "FILE_NOT_FOUND")
                self.assertEqual(results[0]["skipped"], [])  # never even opened
                self.assertTrue(any("symlink" in n for n in notes))
            finally:
                env.close()

    def test_symlink_inside_the_tree_is_not_indexed_either(self):
        env = Env({"src/Real.java": "needle\n"}, [claim(file="Thing.java", must=["needle"])])
        try:
            os.symlink("Real.java", os.path.join(env.root, "taxdesk", "src", "Thing.java"))  # stays inside the tree
            results, notes = env.run()
            self.assertEqual(results[0]["verdict"], "FILE_NOT_FOUND")
            self.assertEqual(results[0]["skipped"], [])
            self.assertEqual(results[0]["files_read"], [])
            self.assertTrue(any("skipped symlink" in n for n in notes))
        finally:
            env.close()

    def test_symlinked_directory_is_not_followed(self):
        with tempfile.TemporaryDirectory() as outside:
            with open(os.path.join(outside, "Thing.java"), "w") as f:
                f.write("needle\n")
            env = Env({"src/Other.java": "x\n"}, [claim(file="*", must=["needle"], ext=[".java"])])
            try:
                os.symlink(outside, os.path.join(env.root, "taxdesk", "linked"))
                results, notes = env.run()
                # Other.java is read and has no needle; the linked folder is never entered
                self.assertEqual(results[0]["verdict"], "PATTERN_NOT_FOUND")
                self.assertEqual([f["path"] for f in results[0]["files_read"]], ["src/Other.java"])
                self.assertTrue(any("symlinked directory" in n for n in notes))
            finally:
                env.close()

    def test_run_never_modifies_the_tree(self):
        env = Env(GOOD_TREE, json.load(open(CLAIMS))["claims"])
        try:
            before = snapshot(env.root)
            env.run()
            env.run()
            after = snapshot(env.root)
            self.assertEqual(before, after)
        finally:
            env.close()

    def test_results_are_deterministic(self):
        env = Env(GOOD_TREE, json.load(open(CLAIMS))["claims"])
        try:
            self.assertEqual(env.run(), env.run())
        finally:
            env.close()

    def test_pathological_line_is_fast(self):
        body = ("a" * 1999 + "\n") * 200
        t0 = time.time()
        r, _ = one({"src/Thing.java": body}, [claim(file="*", must=["(?i)(failed|attempt)"], ext=[".java"])])
        self.assertLess(time.time() - t0, 3)
        self.assertEqual(r[0]["verdict"], "PATTERN_NOT_FOUND")


# --------------------------------------------------------------------------- the real claims file

class RealClaims(unittest.TestCase):
    def setUp(self):
        self.claims = json.load(open(CLAIMS, encoding="utf-8"))["claims"]

    def test_real_claims_file_validates(self):
        out = ver.load_claims(CLAIMS)
        self.assertEqual(len(out), len(self.claims))
        self.assertEqual(len(set(c["id"] for c in out)), len(out))

    def test_verdicts_on_the_good_synthetic_tree(self):
        r, _ = one(GOOD_TREE, self.claims)
        self.assertEqual(verdicts(r), GOOD_VERDICTS)

    def test_bad_synthetic_tree_is_flagged(self):
        r, _ = one(BAD_TREE, self.claims)
        v = verdicts(r)
        self.assertEqual(v["CL-01"], "FORBIDDEN_FOUND")
        self.assertEqual(v["CL-03"], "FORBIDDEN_FOUND")
        self.assertEqual(v["CL-04"], "FORBIDDEN_FOUND")
        self.assertEqual(v["CL-12"], "FORBIDDEN_FOUND")
        self.assertEqual(v["CL-13"], "REVIEW_NEEDED")
        self.assertEqual(v["CL-05"], "FILE_NOT_FOUND")
        self.assertEqual(v["CL-07"], "FILE_NOT_FOUND")
        self.assertEqual(v["CL-10"], "PATTERN_NOT_FOUND")

    def test_empty_tree_gives_file_not_found_for_named_files(self):
        r, _ = one({"README.txt": "nothing\n"}, self.claims)
        v = verdicts(r)
        for cid in ("CL-01", "CL-03", "CL-05", "CL-07", "CL-09"):
            self.assertEqual(v[cid], "FILE_NOT_FOUND", cid)

    def test_every_claim_names_a_plain_file_and_has_a_pattern(self):
        for c in self.claims:
            self.assertRegex(c["file"], r"^(\*|[A-Za-z0-9_.-]+)$")
            self.assertTrue(c["must_match"] or c["must_not_match"] or c["review_if_match"], c["id"])


# --------------------------------------------------------------------------- claims validation

BAD_CLAIMS = {
    "bad_id": [claim(cid="CL-1", must=["x"])],
    "bad_control": [claim(control="X02", must=["x"])],
    "path_in_file_name": [claim(file="../x", must=["x"])],
    "path_separator_in_file_name": [claim(file="a/b.java", must=["x"])],
    "dot_dot_file_name": [claim(file="..", must=["x"])],
    "no_patterns": [claim()],
    "nested_quantifier": [claim(must=["(a+)+$"])],
    "nested_star": [claim(must=["(.*)*x"])],
    "does_not_compile": [claim(must=["(unclosed"])],
    "pattern_too_long": [claim(must=["a" * 301])],
    "pattern_not_text": [claim(must=[123])],
    "empty_pattern": [claim(must=[""])],
    "pattern_list_not_a_list": [dict(claim(), must_match="x")],
    "duplicate_ids": [claim(must=["x"]), claim(must=["y"])],
    "extension_with_slash": [claim(file="*", must=["x"], ext=[".java/x"])],
    "extension_without_dot": [claim(file="*", must=["x"], ext=["java"])],
    "empty_statement": [claim(must=["x"], statement=" ")],
    "claim_not_an_object": ["text"],
    "empty_extension_list": [claim(file="*", must=["x"], ext=[])],
}


class ClaimValidation(unittest.TestCase):
    pass


def _mk_bad(claims):
    def fn(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_claims(d, claims)
            with self.assertRaises(ver.ClaimError):
                ver.load_claims(p)
    return fn


for _name, _claims in BAD_CLAIMS.items():
    setattr(ClaimValidation, "test_rejects_" + _name, _mk_bad(_claims))


def _too_many_claims(self):
    claims = [claim(cid="CL-%02d" % (n % 100), must=["x"]) for n in range(201)]
    with self.assertRaisesRegex(ver.ClaimError, "more than 200 claims"):
        ver.validate_claims({"claims": claims})
    claims = [claim(cid="CL-%02d" % (n % 100), must=["x"]) for n in range(200)]
    with self.assertRaisesRegex(ver.ClaimError, "duplicate claim id"):  # 200 is under the cap
        ver.validate_claims({"claims": claims})


ClaimValidation.test_rejects_more_than_200_claims = _too_many_claims


def _limits(self):
    ok = ver.validate_claims({"claims": [dict(claim(must=["a" * 300]))]})   # a pattern of exactly 300
    self.assertEqual(len(ok), 1)
    with self.assertRaises(ver.ClaimError):
        ver.validate_claims({"claims": [claim(must=["a" * 301])]})
    with tempfile.TemporaryDirectory() as d:
        base = '{"claims": [], "pad": "%s"}'
        fixed = len(base % "")
        for size, ok_expected in ((1000000, True), (1000001, False)):
            p = os.path.join(d, "c%d.json" % size)
            with open(p, "w") as f:
                f.write(base % ("x" * (size - fixed)))
            self.assertEqual(os.path.getsize(p), size)
            if ok_expected:
                self.assertEqual(ver.load_claims(p), [])
            else:
                with self.assertRaises(ver.ClaimError):
                    ver.load_claims(p)


ClaimValidation.test_limits_at_the_boundary = _limits





def _file_level(self):
    with tempfile.TemporaryDirectory() as d:
        cases = {
            "dup_keys.json": '{"claims": [], "claims": []}',
            "nan.json": '{"claims": [], "n": NaN}',
            "inf.json": '{"claims": [], "n": Infinity}',
            "huge.json": '{"claims": [], "n": 1e999}',
            "not_json.json": "claims: yes",
            "not_object.json": "[1, 2, 3]",
            "no_claims_key.json": '{"other": []}',
            "leading_zero.json": '{"claims": [], "n": 01}',
        }
        for name, body in cases.items():
            p = os.path.join(d, name)
            with open(p, "w") as f:
                f.write(body)
            with self.assertRaises(ver.ClaimError, msg=name):
                ver.load_claims(p)
        with self.assertRaises(ver.ClaimError):
            ver.load_claims(os.path.join(d, "missing.json"))
        big = os.path.join(d, "big.json")
        with open(big, "w") as f:
            f.write('{"claims": [], "pad": "' + "x" * 1100000 + '"}')
        with self.assertRaises(ver.ClaimError):
            ver.load_claims(big)
        with open(os.path.join(d, "bad_utf8.json"), "wb") as f:
            f.write(b'{"claims": [], "x": "\xff"}')
        with self.assertRaises(ver.ClaimError):
            ver.load_claims(os.path.join(d, "bad_utf8.json"))


ClaimValidation.test_rejects_hostile_claims_files = _file_level


# --------------------------------------------------------------------------- command line

def run_cli(args, timeout=120):
    return subprocess.run([sys.executable, "-I", "-B", TOOL_PATH] + args, capture_output=True, text=True,
                          timeout=timeout)


class CommandLine(unittest.TestCase):
    def test_exit_zero_when_everything_is_found(self):
        env = Env({"src/Thing.java": "needle\n"}, [claim(must=["needle"])])
        try:
            r = run_cli(["--repo", env.root, "--claims", env.claims_path])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("PATTERN_FOUND", r.stdout)
            self.assertIn("not proof", r.stdout)
        finally:
            env.close()

    def test_exit_one_when_something_needs_reading(self):
        env = Env({"src/Thing.java": "x\n"}, [claim(must=["needle"])])
        try:
            r = run_cli(["--repo", env.root, "--claims", env.claims_path])
            self.assertEqual(r.returncode, 1)
            self.assertIn("PATTERN_NOT_FOUND", r.stdout)
        finally:
            env.close()

    def test_exit_two_without_a_source_folder(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_claims(d, [claim(must=["x"])])
            r = run_cli(["--repo", d, "--claims", p])
            self.assertEqual(r.returncode, 2)
            self.assertIn("VS-E-INPUT", r.stdout)

    def test_exit_two_for_a_bad_claims_file(self):
        env = Env({"src/Thing.java": "x\n"}, [claim(must=["(a+)+$"])])
        try:
            r = run_cli(["--repo", env.root, "--claims", env.claims_path])
            self.assertEqual(r.returncode, 2)
            self.assertIn("ReDoS", r.stdout)
        finally:
            env.close()

    def test_json_output_has_hashes(self):
        env = Env({"src/Thing.java": "needle\n"}, [claim(must=["needle"])])
        try:
            r = run_cli(["--repo", env.root, "--claims", env.claims_path, "--json"])
            obj = json.loads(r.stdout)
            self.assertEqual(obj["results"][0]["verdict"], "PATTERN_FOUND")
            self.assertEqual(len(obj["results"][0]["files_read"][0]["sha256"]), 64)
        finally:
            env.close()

    def test_real_claims_on_the_good_tree_via_the_command_line(self):
        env = Env(GOOD_TREE, None)
        try:
            r = run_cli(["--repo", env.root, "--claims", CLAIMS, "--json"])
            self.assertEqual(r.returncode, 1)  # CL-07 needs a human read
            got = dict((x["id"], x["verdict"]) for x in json.loads(r.stdout)["results"])
            self.assertEqual(got, GOOD_VERDICTS)
        finally:
            env.close()

    def test_default_claims_file_is_the_one_shipped_next_to_the_tools(self):
        env = Env(GOOD_TREE, None)
        try:
            r = run_cli(["--repo", env.root])
            self.assertEqual(r.returncode, 1)
            self.assertIn("CL-01", r.stdout)
        finally:
            env.close()

    def test_root_option_and_include_tests(self):
        with tempfile.TemporaryDirectory() as d:
            write_tree(d, {"tests/Thing.java": "needle\n"}, folder="srcdir")
            p = write_claims(d, [claim(must=["needle"])])
            r = run_cli(["--repo", d, "--root", "srcdir", "--claims", p])
            self.assertEqual(r.returncode, 1)
            r = run_cli(["--repo", d, "--root", "srcdir", "--claims", p, "--include-tests"])
            self.assertEqual(r.returncode, 0)

    def test_repo_path_may_be_a_symlink(self):
        env = Env({"src/Thing.java": "needle\n"}, [claim(must=["needle"])])
        try:
            with tempfile.TemporaryDirectory() as d:
                link = os.path.join(d, "repo_link")
                os.symlink(env.root, link)
                r = run_cli(["--repo", link, "--claims", env.claims_path])
                self.assertEqual(r.returncode, 0, r.stdout)
        finally:
            env.close()

    def test_output_is_deterministic(self):
        env = Env(GOOD_TREE, None)
        try:
            a = run_cli(["--repo", env.root])
            b = run_cli(["--repo", env.root])
            self.assertEqual((a.returncode, a.stdout), (b.returncode, b.stdout))
        finally:
            env.close()

    def test_usage_error_exit_two(self):
        self.assertEqual(run_cli([]).returncode, 2)


if __name__ == "__main__":
    unittest.main()
