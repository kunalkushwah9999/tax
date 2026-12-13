# qa/ - DEV-09 (QA, performance, CI)

Status: DRAFT_UNAPPROVED. Nothing here approves a tax result.

## Before you unzip a delivery (founder, 1 command; on Windows write `py -3` instead of `python3`)
`python3 qa/verify_delivery.py DEV-0X_<PACK>_<M#>_r<N>.zip --notes notes.md`
Prints `VERDICT: ACCEPT | ACCEPT_WITH_FIXES | REJECT` and 5 lines of Hinglish. Do not unzip a REJECT. Paste `notes.md` into that developer's chat. `--no-exec` skips running the delivered tests (the verdict can then never be ACCEPT). Exit codes: 0, 1, 2, 3 = tool error.
For the whole repo (what CI does): `python3 qa/verify_delivery.py . --static-only`.

## Files
- `verify_delivery.py` + `vd_*.py` - the gate. `namespaces.json`, `waivers.json` - the gate's own rules (lead edits; read from here, never from a delivery).
- `check_mutations.py`, `mutation_results.json` - L2 mutation check of the gate itself. `tests/` - 170 tests (vectors, hostile input, properties, units).
- `TEST_PLAN.md` (levels L1-L10, severity, gates M0-M4), `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `PILOT_REPORT.md`, `defects/` (paste-ready notes), `build_zip.py` (makes DEV-09 zips).
- Run the self-tests: `python3 -I -B -m unittest discover -s qa/tests -p 'test*.py'`; mutation check: `python3 -I -B qa/check_mutations.py`.
