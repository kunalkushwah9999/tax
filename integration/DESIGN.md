# S1.0 Design (THINK) - `integration/scan_repo.py` and `integration/make_manifest.py`

Status: DRAFT_UNAPPROVED

## 1. Requirement Summary

Build the two S1.0 repository guardrails required before contract and engine code begins:
- `integration/scan_repo.py`: catches secret leaks, personal data, fake approval/overclaim/capacity statements, JSON/float violations, invalid reading levels or undated primary texts, CRLF/encoding/size defects, generated artifacts, and unsafe path names across changed files or target folders.
- `integration/make_manifest.py`: builds and strictly verifies `MANIFEST.sha256` files using raw binary SHA-256 digests (`"<sha256>  <rel_path>"`, LF-only).

Both tools run offline using Python 3.10+ standard library only, write nothing outside temporary test folders unless regenerating an explicit `MANIFEST.sha256`, and contain no unannotated floats or self-triggering strings.

## 2. Multi-Perspective Edge Cases (>= 12) & 5 Silent-Failure Modes

### Edge Cases
1. **Windows CRLF vs LF (`* -text`):** Files written in Windows text mode turn `10` bytes LF into `11` bytes CRLF, changing raw SHA-256 hashes silently if hashed in text mode. `make_manifest.py` must read `"rb"`, and `scan_repo.py` must flag `\r\n` in text files and manifests.
2. **Duplicate JSON keys:** Python's `json.loads()` overwrites duplicates silently (`{"a": 1, "a": 2}`). Custom `object_pairs_hook` must detect duplicate keys at any nesting depth.
3. **Hostile JSON depth / `NaN` / `Infinity`:** Deeply nested JSON triggers `RecursionError`, and Python's non-standard `parse_constant` parses `NaN`/`Infinity` unless blocked.
4. **Allowed placeholder PANs vs real PANs:** Section `8.3` and Rule `R4` allow four placeholder PANs in contracts/examples/tests (`qa/vd_scan.py` flags them). `scan_repo.py` allows only those four exact placeholders (assembled without literal regex self-hits) and flags all other matching PANs.
5. **Hex hashes vs secret hex/base64 blobs:** `MANIFEST.sha256`, git commit hashes, and SHA-256 fields legitimately contain 40-64 hex characters. Flagging every 64-hex string would break `pack.json` and `MANIFEST.sha256`; flagging `>= 40` hex / `>= 44` high-entropy base64 blobs outside `MANIFEST.sha256` and explicit hash/digest/commit keys prevents false comfort without breaking manifests.
6. **`: float` annotations & `# not money`:** Python AST annotations like `def measure(x: float)` carry `ast.Name("float")` even when no float literal is executed. AST check must inspect `FunctionDef`/`AsyncFunctionDef`/`AnnAssign` annotations as well as `float` constants and `float()` calls, checking the exact source line for `# not money` when permitted (e.g. timings/ratios).
7. **`PRIMARY_TEXT_READ` without `date read`:** In `sources.json`, an item marked `PRIMARY_TEXT_READ` without `date_read` / `date read` (or empty string) violates Rule `R9` and Section `8.3`.
8. **Case collisions across Windows/Linux:** Git/macOS/Windows silently collide when both `specs/Item.json` and `specs/item.json` exist in a tree; directory/git-file case-collision detection catches this regardless of host OS.
9. **Path length `> 200` and spaces / non-ASCII paths:** Checked on the POSIX path relative to scan root / repo root so deep Windows paths and shell quoting bugs fail before commit.
10. **Negated / rule-text wording (`MASTER_PROMPT.md`, linter tests):** Sentences like `"never say approved"` or test tuples checking banned phrases must not drown real overclaims; regex context + negated/quoted handling distinguishes rules from unnegated product claims (`R17`/`R3`).
11. **`@`-sign DoS in email scanning:** Linear-time reverse-slice local-part check with per-file cap (`MAX_AT_SIGNS`) matches `qa/vd_scan.py` and prevents quadratic regex stalls.
12. **Symlink escape in manifests & scans:** Symlinked files or directories inside a manifest folder could exfiltrate files outside the pack root; both `make_manifest.py` and `scan_repo.py` reject symlinks without following them (`lstat` / `os.walk(followlinks=False)` / `is_symlink()`).
13. **Manifest self-reference & CRLF:** A manifest listing `MANIFEST.sha256` itself or ending in `\r\n` must be rejected cleanly on `--check`.
14. **Empty folder vs missing folder:** Validating an empty directory in `make_manifest.py` creates an empty manifest (`0` bytes or wait: empty folder has no files -> `0` entries cleanly without crashing); missing `--dir` exits `2`.

### Five Ways S1.0 Could Be Silently Wrong
1. **Silent `origin/main` diff miss:** In default mode without arguments, if `git diff` omits untracked files (`??`), brand-new secrets or `.zip` files would pass `scan_repo.py` cleanly. Mitigation: combine committed branch diff (`origin/main...HEAD`), staged/unstaged diff (`HEAD`), and `git ls-files --others --exclude-standard` plus direct `--all` checks.
2. **Self-scanning contradiction:** If `scan_repo.py` writes raw placeholder PANs, token prefixes, `"TO" + "DO"`, or literal Drive web hosts verbatim in its own source, running `scan_repo.py` on `integration/` would fail on itself or force ignoring `scan_repo.py`. Mitigation: build sensitive regex pieces by concatenation and exclude scanner rule definitions cleanly so `integration/` scans cleanly with 0 findings.
3. **Silent CRLF bypass via `read_text()`:** Python's universal newlines (`Path.read_text()`) translates `\r\n` to `\n` silently! Reading `"rb"` raw bytes is mandatory for both CRLF detection and `MANIFEST.sha256` hashing.
4. **Silent `examples/invalid/` failure vs contract testing:** Note that malformed JSON (`duplicate keys`, non-UTF-8) must NOT be placed as broken files on disk under `examples/invalid/` (contract tests pass malformed strings in memory), whereas all committed JSON files stay valid UTF-8 with no duplicate keys.
5. **Silent exit-0 on scanner internal errors:** Unhandled syntax/IO errors or missing `MANIFEST.sha256` could return exit 0 if not trapped cleanly. Explicit exit codes (`0` clean, `1` finding/mismatch, `2` tool/CLI error) plus mutation tests verify non-zero exits on every failure path.

## 3. Options Considered

- **Option A — Re-use `qa/vd_scan.py` directly via `sys.path` import:**
  - *Pros:* Less code.
  - *Cons:* Couples `integration/` to `qa/` internals (`qa/` is protected/DEV-09 domain, misses 8.3 rules such as `URL_WITH_TOKEN`, placeholder PAN allowlist, `OFFICIAL_SUMMARY_READ`, `PRIMARY_TEXT_READ` `date read`, `: float` annotation checks, `TO`+`DO`/`FIX`+`ME`, `> 200`-char paths, hex/base64 blobs, git-changed-files mode).
- **Option B — Standalone clean `integration/scan_repo.py` & `integration/make_manifest.py` modelled on `qa/vd_scan.py`:**
  - *Pros:* Self-contained (`R18` safe), covers 100% of Section `8.3` + Section `9.3` manifest spec, no unannotated floats, tailored `--changed` default + explicit-path/--all modes, cleanly testable and mutable.
  - *Cons:* Slight overlap with `qa/vd_scan.py` patterns (acceptable because `qa/` is protected and `8.3` differs intentionally).
- **Decision (`D-INT-01`):** Chose Option B.

## 4. What Is NOT Done Here

- Does not modify `qa/` or `rulepacks/` or any pre-existing developer files.
- Does not scan `taxdesk/` or `legacy/` bytecode/jars by default unless explicitly targeted (`--all --include-sealed`).
- Hex/base64 secret heuristics inspect content patterns without a true cryptographic entropy oracle or network secret verification.
