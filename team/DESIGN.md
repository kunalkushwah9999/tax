# DESIGN - Team Governance Docs & Patch Verification (`team/`)

## 1. Architecture

- `DOC_HYGIENE.patch` is generated deterministically as unified diff (`-p0`) matching exact committed UTF-8 lines of `README.md`, `HANDOFF.md`, `team/README.md`, and `INTEGRATION_LOG.md`.
- `verify_team_docs.py` provides:
  1. Offline pure-Python unified diff parser & dry-run applier (`apply_unified_diff_in_memory`) verifying exact target line matching, hunk line counts, zero patch rejects, and strict verification that patched target docs contain zero `Drive` / `nine developer` leftovers and assert current `11`-developer process without claiming CA approvals or unmeasured user capacity.
  2. `ADR-014_stack-decision.md` verifier checking required architectural sections (Stage A stack, deferred Java/MySQL, consequences, single process / SQLite write lock / horizontal scale risks, concrete numeric revisit triggers, `Owner: Founder`, zero approval/capacity overclaims).

## 2. Ten Ways This Unit Can Be Silently Wrong (and Catching Tests)

1. **Patch hunk line-count or context mismatch (`patch -p0` fails):** Caught by `test_patch_dry_run_succeeds_with_gnu_patch_if_available_and_stdlib_applier`.
2. **Residual `"Google Drive"` or `"nine developers"` surviving in one of the 4 files:** Caught by `test_patched_outputs_contain_zero_stale_drive_or_nine_dev_phrases`.
3. **Accidental edit of root files (`README.md`, `HANDOFF.md`, `INTEGRATION_LOG.md`) inside zip:** Caught by namespace enforcement check and non-editing invariant.
4. **Mixed CRLF line endings inside unified diff breaking POSIX `patch`:** Caught by `test_all_z3_files_have_zero_cr_bytes`.
5. **ADR-014 missing any mandatory risk (`single process`, `SQLite write lock`, `horizontal`) or owner (`Founder`):** Caught by `test_adr014_contains_all_required_sections_risks_triggers_and_owner`.
6. **ADR-014 missing measurable revisit triggers or writing unmeasured capacity claims:** Caught by `test_adr014_triggers_and_no_capacity_or_approval_claims`.
7. **Corrupted hunk header `@@ -a,b +c,d @@` silently skipped by naive parser:** Caught by `test_patch_parser_rejects_corrupted_hunk_or_mismatch`.
8. **Missing one of the 4 target files inside patch:** Caught by `test_patch_covers_all_four_required_files`.
9. **Patched text dropping `neon/work`, `11` developers, or `0/30` CA unapproved honesty:** Caught by `test_patched_outputs_preserve_process_and_honesty_invariants`.
10. **Manifest drift on `team/` added files or collision with pre-existing `team/` baseline files:** Caught by `team/make_manifest.py --check`.
