# Gaps - S1.0 Integration Tools (`integration/`)

Status: DRAFT_UNAPPROVED
Reviewed as: hostile reviewer, CA, ordinary taxpayer, founder running solo on Windows.

| ID | Sev | Seen by | Gap | Next step |
|---|---|---|---|---|
| `G-INT-01` | M | Founder on Windows | `os.symlink` tests cannot create live OS symlinks inside an unprivileged Windows shell (`[WinError 1314]`), so live symlink checks rely on mocked `lstat` paths on unprivileged Windows hosts. | Run the full suite on CI/Linux or Developer-Mode Windows where real OS symlinks are created. |
| `G-INT-02` | M (MITIGATED U5) | Hostile reviewer | `scan_repo.py` narrowed `HEX_BLOB_RE` / `BASE64_BLOB_RE` hash context to same-line / SRI-specific patterns and extended `ASSIGNMENT_RE` (`6`+ chars, `signing_key`/`master_key`/`encryption_key`/`passphrase`/`auth_token`) + `Bearer`/`Basic` tokens in `U5`; pure generic random `< 40`-char unlabelled strings remain heuristic. | Keep hash context keywords narrow and add custom key prefixes if new external services are ever adopted. |
| `G-INT-03` | L | Hostile reviewer | Overclaim and capacity detection relies on bounded context windows around negation tokens (`not`, `never`, `target`, `0 of N`), which assumes standard English prose phrasing; Hindi or Unicode overclaims are not covered. | Expand multilingual wording checks before localization releases (`S6`). |
| `G-INT-04` | L | Founder-ops | Default git-diff mode depends on `git` and `--base origin/main`; in an isolated tarball/zip without `.git`, callers fall back cleanly to `--all` directory walking. | Document both modes cleanly in `RUNBOOK_FOUNDER.md` (`S8`). |
| `G-INT-05` | L | Reviewer | `check_mutations.py` kills mutants in temporary directory copies without printing per-mutant timing telemetry or testing CLI flags beyond exit status and JSON/path integration. | Add targeted CLI flag mutants if more subcommands are introduced in `S2`/`S3.5`. |
| `G-INT-06` | M | Relay R11 (WP A00) | `app/tests` (`181` tests) fails `1` check (`test_T_HYG_03_tree_is_inside_the_namespace_and_clean`, `test_s1_hygiene.py:60`) because it asserts repo root equals `{"app", "contrib"}` (isolated DEV-06 drop-zip layout). `integration/run_all_tests.py` lists it honestly as `SKIPPED_NOT_RUN` (never counted as PASS). Also `app/tools/mutations_s1.py` writes inside `app/` and returns `0` regardless of survivors, so it is outside `check*mutations*.py` discovery. | Update `app/tests/test_s1_hygiene.py` and `app/tools/mutations_s1.py` in a future lane C / E WP (outside WP A00 paths). |
