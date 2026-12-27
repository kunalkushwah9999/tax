# S1.0 Specification - Integration Hygiene & Manifest Tools

Status: DRAFT_UNAPPROVED
Scope: `integration/scan_repo.py`, `integration/make_manifest.py`, `integration/run_all_tests.py`, `integration/run_all_mutations.py`

## 1. `integration/make_manifest.py`

Writes and verifies deterministic SHA-256 manifests (`MANIFEST.sha256`) over raw file bytes (`"rb"`).

- **CLI interface:**
  - `python -I integration\make_manifest.py [--dir PATH] [--check] [--json]`
  - Default `--dir`: current working directory (`.`). Also accepts an optional positional `path` (`--dir` overrides if set).
- **Manifest format (`9.3`):**
  - Exact line format: `"<64 lowercase hex sha256>  <posix_relative_path>\n"` (two spaces separator, LF line ending only, UTF-8).
  - Scope: all regular non-symlink files inside target directory recursively, sorted lexicographically by POSIX relative path (`a/b.json` before `a/c.py`), **excluding**:
    - `MANIFEST.sha256` itself
    - `__pycache__` directories and `*.pyc` / `*.pyo` bytecode files
    - `.git` if target is repo root
- **Validation invariants (`--check`):**
  - Rejects missing or empty-escape paths: `..`, leading `/`, backslash `\`, Windows drive prefixes (`C:`), NUL bytes, whitespace-only names, or symlinks (`is_symlink()`).
  - Rejects duplicate paths, unsorted paths, malformed lines, wrong digest length (`!= 64` lowercase hex), non-UTF-8 / CRLF manifest files (CRLF rejected or flagged explicitly? Flag CRLF in manifest!).
  - Verifies exact file equality: missing listed file -> FAIL; SHA-256 mismatch -> FAIL; extra regular unlisted file present in folder -> FAIL; symlink inside folder -> FAIL.
- **Exit codes:** `0` on clean write or clean `--check`, `1` on verification failure / manifest drift, `2` on invalid usage or missing folder.

## 2. `integration/scan_repo.py`

Pre-commit self-scan implementing Master Prompt Section `8.3` (modelled on `qa/vd_scan.py`). Stdlib-only Python 3.10+, zero unannotated floats.

- **CLI interface:**
  - `python -I integration\scan_repo.py [PATHS ...] [--all] [--base REF] [--json]`
  - **Default mode (no `PATHS`, no `--all`):** inside a git repository, scans all files added, modified, or untracked relative to `--base` (default `origin/main`, plus working tree changes & untracked files, excluding `.git/`). Outside a git repository (or with `--all`), walks target root skipping `.git/`.
  - **Explicit `PATHS`:** scans all specified files and directories recursively (skipping `.git/`).
  - Note: in default git-diff mode inside this repo, pre-existing untouched `taxdesk/`, `legacy/`, `incoming-zips/` are not touched anyway; if explicit `--all` is passed on repo root, `--include-sealed` is optional so `taxdesk/`/`.jar` and `incoming-zips/` archives are separated cleanly unless `--include-sealed` is requested.
- **Required checks (Section `8.3`):**
  1. **Links & URLs:** Google Drive / Docs hosts (`drive`/`docs` + `.google.com`) and `drive:` refs; `http(s)://...` URLs with auth/token parameters (`token=`, `access_token=`, `key=`, `api_key=`, `sig=`, `signature=`, `X-Amz-Signature=`, `auth=`) or `user:pass@` credentials.
  2. **Secrets & blobs:** PEM private-key blocks, AWS/GitHub/Google/Slack/Stripe/AI/npm key patterns, JWTs, sensitive assignments (`password`/`secret`/`api_key`/`token` excluding placeholders), long hex (`>= 40` hex chars) or base64-like (`>= 44` chars) blobs outside `MANIFEST.sha256` and explicit hash/commit/digest metadata contexts.
  3. **Absolute host/sandbox paths:** drive-letter user/workspace/temp paths and POSIX `/Users/<name>/`, `/home/<name>/`, hardcoded temp paths outside `tempfile`-building code or explicit negations.
  4. **Synthetic-only PII:** non-reserved emails (allowing `example.com`, `example.org`, `example.net`, `*.invalid`, `*.example`, `*.test`, `*.localhost`), 10-digit Indian mobile patterns (`+91...`, `[6-9]\d{9}`), PAN patterns **other than** the four official placeholder PANs, Verhoeff-valid 12-digit Aadhaar patterns.
  5. **Claim flags & status:** claim keys set true (e.g. `approved`, `filing_ready`, `ca_reviewed`, `production_ready`, `independent_ca_approved`, `official_utility_verified`, `public_release_authorized`, `measured_scale_claim`, `performance_measured`, `scale_measured`) and banned status words (`APPROVED`, `CA_APPROVED`, `FILING_READY`, etc.).
  6. **JSON hygiene:** duplicate object keys, non-finite literals (`NaN`, `Infinity`, `-Infinity`), invalid JSON syntax, `MONEY_FLOAT`, `MONEY_INT` on large integer money fields (`>= 1000`).
  7. **File hygiene:** invalid UTF-8, CRLF (`\r\n`) line endings, files over `1 MiB` (`1048576` bytes), binary/generated files and folders (`.zip`, `.class`, `.jar`, `.pyc`, `.pyo`, `.exe`, `.dll`, `.so`, `__pycache__`, `node_modules`), symlinks.
  8. **Python AST rules:** `float(` calls, float literals, and `: float` type annotations without `# not money` on the same line (strict across non-test code; non-test `json.load`/`json.loads` in pack code without `parse_float`), non-stdlib / forbidden network or dynamic-exec calls (`eval`, `exec`, `subprocess`, `socket`, `requests`, etc.) in `rulepacks/` runtime code.
  9. **Wording & annotations:** unnegated overclaim wording (`R17`) and capacity claims (`R3`) outside forbidden-phrase definitions; `TO`+`DO` and `FIX`+`ME` markers outside scanner/rule tables.
  10. **Reading levels & sources:** every `reading` / `reading_level` identifier must belong to the 6 allowed Section `R9` values (`PRIMARY_TEXT_READ`, `EXCERPT`, `SECONDARY_SOURCE`, `OFFICIAL_SUMMARY_READ`, `MEMORY_ONLY`, `NEEDS_VERIFICATION`); in `sources.json`, `PRIMARY_TEXT_READ` entries MUST carry a non-empty `date_read` / `date read` string.
  11. **Path hygiene:** spaces in filenames/dirs, non-ASCII characters in paths, case-insensitive path collisions (`Foo.py` vs `foo.py`), and repo-relative paths `> 200` characters.
- **Exit codes:** `0` if zero active findings, `1` if any active findings reported, `2` on invalid usage/input error.

## 3. `integration/run_all_tests.py`

Dynamic offline verification runner covering every discoverable test directory outside sealed/excluded roots (`taxdesk/`, `legacy/`, `incoming-zips/`, `.git/`), running one isolated subprocess per suite (`-I -B`, zero pack imports, `shell=False`).

- **CLI:** `python3 -I -B integration/run_all_tests.py [--root PATH] [--list] [--only TEXT]`
- **Discovered suites:**
  - All `rulepacks/_contracts/**` and `rulepacks/*_FY2526` folders containing `test*.py` (including `ICI_0_1` and `proposals/v1_1`).
  - All other monorepo folders containing `test*.py` (`integration/*`, `docs/ca_review`, `docs/security/tests`, `ops/*`, `qa/tests`, `team`, `web/tests`, `autoca/tests`).
  - `web/node_tests` (`node --test` when `node` exists, else `SKIPPED_NOT_RUN`) and `web/check_mutations`.
  - `autoca/cpp_build` (`make -C autoca/cpp_engine` or direct `g++` fallback when `g++` exists, else `SKIPPED_NOT_RUN`), `autoca/tests` (depends on `autoca/cpp_build`), and `autoca/manifest` (`autoca/make_manifest.py --check`).
  - `services/*/suite.json` (`command` list, optional `cwd`, optional `requires` tools; missing tool -> `SKIPPED_NOT_RUN`; malformed schema -> `FAIL`).
- **Honesty rules:**
  - `SKIPPED_NOT_RUN` is tracked and printed separately and is never counted as `PASSED`.
  - Known standalone drop-zip incompatibility (`app/tests`, `G-INT-06`) is declared explicitly in `KNOWN_STANDALONE_SKIP_DIRS`.
  - Exits non-zero if any directory with `test*.py` is uncovered, any suite exits non-zero (even if stdout says `OK`), or a `unittest` suite exits `0` with `Ran 0 tests`.

## 4. `integration/run_all_mutations.py`

Nightly runner executing every `check*mutations*.py` script outside `taxdesk/`, `legacy/`, and `incoming-zips/` (discovered via `git ls-files`, with filesystem walk fallback).

- **CLI:** `python3 -I -B integration/run_all_mutations.py [--root PATH] [--list] [--only TEXT] [--jobs N] [--timeout S] [--json PATH]`
- **Output parsing & exit codes:**
  - Detects baseline failures (`BASELINE FAIL/FAILED/NOT GREEN`), standard H14 lines (`mutants planted: N, killed: K`), documented equivalents (`EQUIVALENT (documented):`, `EQUIVALENT MUTANTS (...): [...]`, `survived_equivalent=E`, `documented equivalent: N`), JSON reports (`autoca/tests/check_mutations_autoca.py`), and legacy `PRES`/`TRADER`/`WHATIF`/`SETOFF`/`docs/security` formats.
  - Exits `0` only if every matched script exits `0`, baseline did not fail, output parsed cleanly, `invalid == 0`, and unexplained survivors `== 0`.

## 5. `WP A02` Scanner Rules (`CONTRACT_POLICY`, `JSON_DUPLICATE_KEY`, `DEPENDENCY_NOT_ALLOWLISTED`)

- `CONTRACT_POLICY` is NOT a seventh legal reading level (`D-INT-08`); accepted strictly under `rulepacks/` for non-statutory `TEAM_CONTRACT*` sources or `params/*.json` entries with `kind` in `{"CONTRACT_POLICY", "PRODUCT_POLICY"}`.
- `JSON_DUPLICATE_KEY` is suppressed strictly for `rulepacks/**/examples/invalid/*duplicate_key*.json` and `*duplicate_json_key*.json` (`D-INT-09`).
- `DEPENDENCY_NOT_ALLOWLISTED` reads `integration/dependency_policy.json` (`{"allow": {"python": [...], "node": [...], "rust": [...], "go": [...], "java": [...]}}`) when present and is silent when absent (`D-INT-10`).
- `integration/prepush.py` invokes `integration/scan_repo.py --all`.
