# HANDOFF - DEV-07 slice S1 (threat model), revision r1

Status: DRAFT_UNAPPROVED. Written so that another account can continue if this one stops.

## Current state

- Slice S1 is finished as r1 and zipped as `DEV-07_THREAT_MODEL_S1_r1.zip`: `docs/security/THREAT_MODEL.md` (20 ranked threats, 6 watch items, 9 abuse cases, 35 controls, 82 tests), `DESIGN.md`, `GAPS.md`, `claims.json`, three tools, three test modules, `docgen.py` and the mutation check. Real counts are in `THREAT_MODEL_S1_REPORT.md`.
- The 5.5.0 source was NOT read (the sandbox has no network and the only reachable GitHub copy was a stale 3.0.0 page). Every EXISTS, PARTIAL and MISSING row names its evidence; no row is SOURCE_READ_5_5_0; the header says `source_verification: NOT_DONE`.
- All 82 tests in the catalogue are NOT_WRITTEN. All flags stay false: approved, security_reviewed, pentested, ca_reviewed, filing_ready, production_ready.
- Slices S2 (DPDP matrix), S3 (Oracle runbook and scripts) and S4 (secure config baseline) are not started.
- Nothing outside `docs/security/` and `contrib/DEV-07/` was touched. `taxdesk/` was not read or copied.

## NEEDS_FOUNDER_INPUT (none of these blocks S2 to S4)

1. From the repo root, after unzipping, run `python3 -I docs/security/tools/verify_source_claims.py --repo .` and paste the whole output into the next DEV-07 chat. It holds only file names, line numbers, matched lines and SHA-256 values; check it for anything private before pasting. It lets r2 turn NOT_READ rows into evidence.
2. If you have them: DEV-09's definition of levels L1-L10, and one line each on what DEV-06 and DEV-08 build. They replace two assumptions (D07-002, D07-003).
3. If you have it: the first three lines of `rulepacks/_contracts/ICI_0_1/MANIFEST.sha256`, so the manifest format can match (D07-008).

## Next 3 steps

1. Revision r2 of S1: apply the verifier output and the answers above; change evidence tags; flip `source_verification` when rows are really read; re-score threats whose likelihood changes; run `run_all.py` and `check_mutations.py`; regenerate the manifest with `make_manifest.py --write`.
2. Slice S2: `docs/privacy/DPDP_MATRIX.md`, reusing the threat ids (T07 erasure against backups, T05 breach clocks, T16 logs, T10 CA staff, T13 return data). Draft notice, consent texts (en and hi), retention schedule and breach playbook as DRAFT_FOR_LAWYER_REVIEW.
3. Slices S3 then S4: `ops/ORACLE_RUNBOOK.md` and scripts (dry-run by default; start with the F-1 and F-2 workarounds for T04, the restore drill for T07, alerts for T05 and T17), then `ops/SECURE_CONFIG_BASELINE.md` (headers and cookies for T11, Nginx limits for T17, the JDBC jar checksum for T19, the penetration-test scope list).

## Push commands (the founder pushes; this account cannot)

```
cd <your clone of the repo>
unzip -o ~/Downloads/DEV-07_THREAT_MODEL_S1_r1.zip -d .
python3 -I docs/security/tests/run_all.py
python3 -I docs/security/tools/make_manifest.py --root . --verify
git status --short
git add docs/security contrib/DEV-07
git commit -m "DEV-07 S1: threat model (DRAFT_UNAPPROVED)"
git push origin main
```

If `run_all.py` prints FAIL after unzipping into the full repo, send its last 20 lines to the next DEV-07 chat; do not push until it prints PASS.

## For DEV-09 (no workflow was added by DEV-07)

Run `python3 -I docs/security/tests/run_all.py` in CI: no network, standard library only. The test levels and owners in the threat model are assumptions until DEV-09 confirms them.
