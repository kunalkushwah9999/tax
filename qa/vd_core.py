"""Findings, code catalogue, verdict, waivers and redaction for verify_delivery. Stdlib only."""
from __future__ import annotations

import datetime
import fnmatch
from dataclasses import dataclass

ACCEPT, ACCEPT_WITH_FIXES, REJECT = "ACCEPT", "ACCEPT_WITH_FIXES", "REJECT"
S1, S2, S3, S4 = "S1", "S2", "S3", "S4"
SEVERITIES = (S1, S2, S3, S4)

# code -> (severity, waivable, what is wrong, how to fix)
CODES: dict[str, tuple[str, bool, str, str]] = {
    # archive safety
    "ARCHIVE_UNREADABLE": (S1, False, "the zip (or an entry) cannot be read", "rebuild the zip with a standard tool, no encryption, deflate only"),
    "ARCHIVE_TOO_LARGE": (S1, False, "the zip file itself is over the size limit", "ship only source and small test data"),
    "ZIP_EMPTY": (S1, False, "the zip holds no files", "rebuild the delivery"),
    "ZIP_TOO_MANY_FILES": (S1, False, "more entries than the limit", "ship only your own files"),
    "ZIP_TOO_BIG": (S1, False, "unpacked size is over the limit", "generate big test inputs at run time"),
    "ZIP_ABSOLUTE_PATH": (S1, False, "entry has an absolute path", "use paths relative to the repo root"),
    "ZIP_PATH_TRAVERSAL": (S1, False, "entry path contains '..'", "use paths relative to the repo root"),
    "ZIP_BAD_NAME": (S1, False, "entry name is unsafe (backslash, control or non-ASCII character, Windows-special form)", "use plain ASCII file names with forward slashes"),
    "ZIP_SYMLINK": (S1, False, "entry is a symbolic link", "ship real files only"),
    "ZIP_SPECIAL_FILE": (S1, False, "entry is a device, pipe or socket", "ship regular files only"),
    "ZIP_ENCRYPTED": (S1, False, "entry is password protected", "do not encrypt deliveries"),
    "ZIP_DUPLICATE_ENTRY": (S1, False, "two entries land on the same file (names compare without case)", "keep one file per path"),
    "ZIP_NESTED_ARCHIVE": (S1, False, "an archive inside the delivery", "unpack it; ship plain files"),
    "ZIP_EXECUTABLE": (S1, False, "compiled executable or library inside the delivery", "ship source, never binaries"),
    "ZIP_COMPILED_ARTIFACT": (S1, False, "compiled code (__pycache__, .pyc, .class) can differ from the source", "delete caches before zipping"),
    "ZIP_GIT_DIR": (S1, False, "git metadata inside the delivery", "never ship .git"),
    "ZIP_WRAPPER_FOLDER": (S1, False, "everything sits inside one extra folder", "zip from the repo root so paths start with rulepacks/, contrib/ ..."),
    "ZIP_HIGH_RATIO": (S3, True, "very high compression ratio", "check the file is real data"),
    # hand-over
    "NAME_CONVENTION": (S3, True, "zip name is not DEV-0X_<PACK>_<M#>_r<N>[_PARTIAL].zip", "rename the zip"),
    "DEV_UNKNOWN": (S1, False, "cannot tell which developer sent this", "name the zip DEV-0X_... or pass --dev"),
    "DEV_MISMATCH": (S2, True, "--dev differs from the developer in the zip name", "check who sent it"),
    "REPORT_MISSING": (S2, True, "no contrib/DEV-0X/<PACK>_<M#>_REPORT.md", "add the report"),
    "HANDOFF_MISSING": (S2, True, "no contrib/DEV-0X/<PACK>_<M#>_HANDOFF.md", "add the handoff"),
    "LEGACY_ENVELOPE": (S3, True, "MANIFEST.sha256 / REPORT.md at the zip root (old format); they collide between developers", "do not copy them into the repo; put the report in contrib/DEV-0X/"),
    # namespace and seal
    "NS_TAXDESK": (S1, False, "touches the sealed taxdesk/ folder", "never ship taxdesk files"),
    "NS_OUTSIDE": (S1, True, "file outside the developer's namespace", "move it into your own folder or ask the lead for a waiver"),
    "NS_UNREGISTERED": (S3, True, "developer has no namespace in qa/namespaces.json", "lead registers the namespace"),
    "TAXDESK_CHANGED": (S1, False, "taxdesk/ differs from the sealed 5.5.0 tree", "restore taxdesk/ from git"),
    "TAXDESK_MISSING": (S1, False, "taxdesk/ is missing", "restore taxdesk/ from git"),
    # manifest
    "MANIFEST_MISSING": (S1, False, "no MANIFEST.sha256 in the delivery", "add MANIFEST.sha256 (sha256, size, path)"),
    "MANIFEST_PARSE": (S1, False, "manifest line cannot be read", "one '<sha256> [size] <path>' per line"),
    "MANIFEST_BAD_PATH": (S1, False, "manifest path is absolute or uses '..'", "use pack-relative or repo-relative paths"),
    "MANIFEST_HASH_MISMATCH": (S1, False, "file does not match its sha256", "recompute the manifest after the last edit"),
    "MANIFEST_SIZE_MISMATCH": (S1, False, "file does not match its size", "recompute the manifest after the last edit"),
    "MANIFEST_ENTRY_MISSING": (S1, False, "listed file is not there", "ship the file or remove the line"),
    "MANIFEST_UNLISTED": (S1, True, "file is not listed in any manifest", "add it to the manifest"),
    # json and python
    "JSON_DUPLICATE_KEY": (S1, True, "same key twice in one JSON object", "keep one value"),
    "JSON_NONFINITE": (S1, True, "NaN / Infinity in JSON", "use strings or reject the value"),
    "JSON_INVALID": (S2, True, "file is not valid JSON", "fix the syntax"),
    "MONEY_FLOAT": (S2, True, "money or rate written as a JSON float", "write money as \"1234.00\" strings"),
    "MONEY_INT": (S3, True, "money written as a bare JSON integer", "write money as \"1234.00\" strings"),
    "PY_SYNTAX": (S1, True, "Python file does not parse", "fix the syntax"),
    "PY_FLOAT": (S2, True, "float literal or float() call", "use decimal.Decimal from strings"),
    "PY_LEGAL_LITERAL": (S3, True, "number in pack code looks like a legal constant (heuristic)", "move it to a parameter file with citation and reading level"),
    "PY_JSON_FLOAT_PARSE": (S4, True, "json.load without parse_float=Decimal", "pass parse_float=Decimal"),
    "PY_NETWORK_IMPORT": (S3, True, "network module in pack code", "rule packs must be offline"),
    "PY_DYNAMIC_EXEC": (S2, True, "eval / exec / os.system in pack code", "remove dynamic execution"),
    "NON_STDLIB_IMPORT": (S2, True, "import that is not standard library or a local module", "standard library only"),
    "READING_LEVEL": (S2, True, "reading level outside the allowed five", "PRIMARY_TEXT_READ | EXCERPT | SECONDARY_SOURCE | MEMORY_ONLY | NEEDS_VERIFICATION"),
    "ENVELOPE_KEYS": (S2, True, "result envelope is missing keys", "pack_id, pack_version, status, results, workings, warnings, scope_blocked"),
    "NOT_UTF8": (S3, True, "text file is not UTF-8", "save as UTF-8"),
    "BINARY_FILE": (S3, True, "binary file: content checks are limited", "prefer text formats"),
    "SCAN_LIMIT": (S3, True, "scan stopped early on a hostile-looking file", "check the file by hand"),
    # claims
    "CLAIM_TRUE": (S1, False, "a claim flag is set to true", "every claim flag stays false"),
    "CLAIM_STATUS": (S1, False, "status outside DRAFT_UNAPPROVED / CALCULATED_UNAPPROVED / SCOPE_BLOCKED", "use the allowed status words"),
    "OVERCLAIM": (S1, True, "public wording claims approval or accuracy we do not have", "remove the claim"),
    "OVERCLAIM_SOFT": (S3, True, "wording like filing-ready / production-ready without a clear 'not'", "reword it"),
    "SCALE_CLAIM": (S2, True, "capacity claim without a measurement", "write TARGET / NOT_MEASURED, or give hardware, date and method"),
    # secrets and personal data
    "TROJAN_SOURCE": (S1, False, "bidirectional control character: the code can read differently from what it does", "remove the character"),
    "HIDDEN_CHARACTER": (S3, True, "invisible zero-width character", "remove it"),
    "SENSITIVE_FILE": (S1, True, "file name of a credential, key or environment file", "do not commit it; use a placeholder file such as .env.example"),
    "SECRET_PRIVATE_KEY": (S1, False, "private key block", "remove it and treat the key as leaked"),
    "SECRET_TOKEN": (S1, False, "access token or key", "remove it and revoke the token"),
    "SECRET_JWT": (S2, True, "JSON web token", "generate test tokens at run time"),
    "SECRET_ASSIGNMENT": (S3, True, "password or key written in a file (heuristic)", "read it from the environment"),
    "PII_PAN": (S1, True, "structurally valid PAN", "use an impossible PAN such as ABCDE1234F"),
    "PII_AADHAAR": (S1, True, "12-digit number with a valid Aadhaar check digit", "use a number that fails the check digit"),
    "PII_EMAIL": (S1, True, "e-mail address on a real domain", "use example.com or .test"),
    "PII_PHONE": (S1, True, "Indian phone number", "remove it"),
    "PII_PHONE_MAYBE": (S3, True, "10 digits that look like a mobile number (heuristic)", "confirm it is not a phone number"),
    "DRIVE_LINK": (S1, True, "Google Drive / Docs link in a public repo", "remove the link"),
    "DRIVE_REFERENCE": (S4, True, "reference to a Drive path (no link); Drive is no longer used", "point to a repo file instead"),
    # execution
    "TESTS_FAILED": (S1, False, "tests fail on a clean copy", "make the tests pass from a fresh unzip"),
    "TESTS_TIMEOUT": (S1, False, "tests did not finish in time", "make tests finish; no waiting or network"),
    "TESTS_NONE": (S2, True, "code without any test that runs", "add unittest tests named test*.py"),
    "TESTS_MODIFIED_FILES": (S2, True, "tests changed or created files in the delivery", "write only to a temporary folder"),
    "TESTS_PASSED": (S4, True, "tests passed", "-"),
    "MUTATION_MISSING": (S2, True, "rule pack without check_mutations.py", "add the mutation check"),
    "MUTATION_FAILED": (S2, True, "mutation check failed or defects survived", "add tests that kill the survivors or explain them"),
    "MUTATION_CLAIM_INFLATED": (S1, False, "delivered mutation result claims more than a rerun shows", "regenerate mutation_results.json from a real run"),
    "MUTATION_STALE": (S2, True, "mutation result was produced from different files", "rerun the mutation check after the last edit"),
    "MUTATION_TOO_FEW": (S3, True, "fewer than 25 planted defects", "plant at least 25"),
    "MUTATION_UNPARSED": (S3, True, "cannot read planted/killed numbers", "write mutants_planted and mutants_killed to the JSON given as argv[1]"),
    "PACK_META_MISSING": (S2, True, "rule pack folder without pack.json", "add pack.json with status and claims"),
    "EXEC_SKIPPED": (S2, False, "tests were not run", "run without --no-exec before accepting"),
    "EXEC_BLOCKED": (S4, True, "code not run because the archive is unsafe", "fix the archive first"),
    # repo and config
    "REPO_ARCHIVE": (S3, True, "zip file committed to the repo (unreviewed content in a public place)", "delete it from the repo after review"),
    "REPO_DUPLICATE_ARCHIVE": (S4, True, "two committed zips are identical", "delete one"),
    "REPO_SYMLINK": (S2, True, "symbolic link in the repo", "replace it with a real file"),
    "CONFIG_CHANGED": (S3, False, "delivery changes qa/namespaces.json or qa/waivers.json (the gate's own rules)", "the lead must read the diff before merging"),
    "WAIVER_INVALID": (S3, False, "waiver ignored", "a waiver needs code, path, reason, approved_by and a narrow path"),
}


# code -> (what the delivery should look like, a command the developer can run in their own sandbox)
HOWTO: dict[str, tuple[str, str]] = {
    "DRIVE_LINK": ("no Google Drive or Docs link anywhere in the delivery (the repo is public)", "grep -rnE \"(drive|docs)\\.google\\.com\" rulepacks contrib"),
    "DRIVE_REFERENCE": ("no pointer to a Drive path (Drive is no longer used)", "grep -rn \"drive:\" rulepacks contrib"),
    "TROJAN_SOURCE": ("no bidirectional control characters in any file", "grep -rnP \"[\\x{202A}-\\x{202E}\\x{2066}-\\x{2069}]\" rulepacks contrib"),
    "READING_LEVEL": ("every reading level is one of PRIMARY_TEXT_READ, EXCERPT, SECONDARY_SOURCE, MEMORY_ONLY, NEEDS_VERIFICATION", "grep -rnE \"reading\" rulepacks/*/sources.json | head"),
    "MONEY_FLOAT": ("money and rates are strings with two decimals, never JSON numbers with a decimal point", "grep -rnE \"[0-9]+\\.[0-9]+[,} ]\" rulepacks --include=*.json | head"),
    "PY_FLOAT": ("no float literal and no float() in rule code; Decimal built from strings", "grep -nE \"float\\(|[0-9]\\.[0-9]\" rulepacks/*/*.py | head"),
    "PY_LEGAL_LITERAL": ("no legal rate, limit or date written in code; each is a cited parameter", "grep -nE \"Decimal\\(|[0-9]{4,}\" rulepacks/*/*.py | head"),
    "REPORT_MISSING": ("contrib/DEV-0X/<PACK>_<M#>_REPORT.md exists in the zip", "unzip -l <your zip> | grep REPORT"),
    "HANDOFF_MISSING": ("contrib/DEV-0X/<PACK>_<M#>_HANDOFF.md exists in the zip", "unzip -l <your zip> | grep HANDOFF"),
    "LEGACY_ENVELOPE": ("the zip holds only your namespace plus contrib/DEV-0X/; no MANIFEST.sha256 or REPORT.md at its root", "unzip -l <your zip> | head -20"),
    "NAME_CONVENTION": ("zip name is DEV-0X_<PACK>_<M#>_r<N>[_PARTIAL].zip, nothing else", "ls DEV-*.zip"),
    "MANIFEST_HASH_MISMATCH": ("every manifest line matches its file", "sha256sum <file>   # compare with the manifest line"),
    "MANIFEST_UNLISTED": ("every file in the zip is listed in a manifest", "unzip -Z1 <your zip> | sort > <tmpdir>/a; cut -d' ' -f3- MANIFEST.sha256 | sort > <tmpdir>/b; diff <tmpdir>/a <tmpdir>/b"),
    "MUTATION_MISSING": ("rule pack has check_mutations.py planting at least 25 defects", "ls rulepacks/<PACK>/check_mutations.py"),
    "MUTATION_UNPARSED": ("check_mutations.py prints 'planted N, killed K' and writes the numbers to the JSON path it is given", "python3 -I rulepacks/<PACK>/check_mutations.py <tmpdir>/m.json; cat <tmpdir>/m.json | head"),
    "TESTS_FAILED": ("the suite passes from a fresh unzip", "python3 -I -B -m unittest discover -s rulepacks/<PACK> -p 'test*.py'"),
    "NS_OUTSIDE": ("every path is inside your namespace (qa/namespaces.json)", "unzip -Z1 <your zip> | grep -v -E '^(rulepacks/<YOUR PACKS>|contrib/DEV-0X)/'"),
    "OVERCLAIM_SOFT": ("no 'filing-ready' / 'production-ready' unless it is clearly negated or a list of banned words", "grep -rniE \"filing.ready|production.ready\" rulepacks contrib"),
    "NON_STDLIB_IMPORT": ("only the standard library or local modules are imported", "grep -rnE \"^(import|from) \" rulepacks contrib --include=*.py | sort | uniq"),
}


@dataclass
class Finding:
    code: str
    path: str = ""
    detail: str = ""
    line: int | None = None
    severity: str = ""
    context: str = ""  # source line, used only for waiver matching; never printed
    waived: bool = False
    waiver_reason: str = ""

    def to_dict(self) -> dict:
        row = {"code": self.code, "severity": self.severity, "path": self.path, "line": self.line,
               "problem": CODES[self.code][2], "detail": self.detail, "fix": CODES[self.code][3]}
        if self.waived:
            row.update(waived=True, waiver_reason=self.waiver_reason)
        return row


def printable(text: str) -> str:
    """Escape control and non-ASCII characters so a hostile name cannot disturb a log or a terminal."""
    if text.isascii() and text.isprintable():
        return text
    return text.encode("unicode_escape").decode("ascii")


class Findings(list):
    def add(self, code: str, path: str = "", detail: str = "", line: int | None = None,
            severity: str | None = None, context: str = "") -> Finding:
        finding = Finding(code=code, path=printable(path), detail=printable(detail), line=line,
                          severity=severity or CODES[code][0], context=context)
        self.append(finding)
        return finding

    def active(self) -> list:
        return [f for f in self if not f.waived]

    def count(self) -> dict:
        totals = {severity: 0 for severity in SEVERITIES}
        for finding in self.active():
            totals[finding.severity] += 1
        return totals


def verdict_of(findings: Findings) -> str:
    totals = findings.count()
    if totals[S1]:
        return REJECT
    if totals[S2] or totals[S3]:
        return ACCEPT_WITH_FIXES
    return ACCEPT


def waiver_problem(waiver: object, today: datetime.date) -> str:
    """Return why a waiver entry is unusable, or '' when it is usable."""
    if not isinstance(waiver, dict):
        return "not an object"
    for key in ("code", "path", "reason", "approved_by"):
        if not isinstance(waiver.get(key), str) or not waiver[key].strip():
            return f"missing '{key}'"
    if waiver["code"] not in CODES:
        return f"unknown code {waiver['code']}"
    if not CODES[waiver["code"]][1]:
        return f"{waiver['code']} can never be waived"
    if not waiver["path"].strip("*/"):
        return "path is too broad"
    if len(waiver["reason"].strip()) < 10:
        return "reason is too short"
    expires = waiver.get("expires")
    if expires is not None:
        try:
            if datetime.date.fromisoformat(str(expires)) < today:
                return f"expired on {expires}"
        except ValueError:
            return "expires is not YYYY-MM-DD"
    return ""


def apply_waivers(findings: Findings, waivers: list, today: datetime.date | None = None) -> None:
    today = today or datetime.date.today()
    usable = []
    for index, waiver in enumerate(waivers):
        problem = waiver_problem(waiver, today)
        if problem:
            findings.add("WAIVER_INVALID", "qa/waivers.json", f"waiver #{index + 1}: {problem}")
        else:
            usable.append(waiver)
    for finding in findings:
        for waiver in usable:
            if finding.code != waiver["code"] or not fnmatch.fnmatchcase(finding.path, waiver["path"]):
                continue
            needle = waiver.get("line_contains")
            if needle and needle not in finding.context:
                continue
            finding.waived = True
            finding.waiver_reason = f"{waiver['reason']} (approved by {waiver['approved_by']})"
            break


def mask(value: str) -> str:
    """Show enough of a secret to find it, never enough to use it."""
    return f"{value[:2]}...({len(value)} chars)"
