# HANDOFF - DEV-01, S1 DEDVIA_FY2526 M1 r1

Written so another account can continue if this one stops. Status: **DRAFT_UNAPPROVED**. All claim flags false.

## Exact current state

* S1 `DEDVIA_FY2526` M1: built, tested, delivered as `DEV-01_DEDVIA_FY2526_M1_r1.zip`. Gates run: 211 / 211 tests in a clean-room
  unpack under `python3 -I`; 101 / 101 mutations killed; manifest verified; grep for drive links, absolute paths and
  Windows user paths finds nothing; no `__pycache__`, no nested zip, no symlink, nothing from `taxdesk/`.
* S2 `SALEXEMP_FY2526`: **not started** (not even STEP 1). S3 cross-checks: not started.
* `HPOS_FY2526_M1`: delivered in an earlier chat, awaits lead review, not touched here.
* Nothing is pushed; the founder unzips into the repo root and pushes.

## NEEDS_FOUNDER_INPUT (files only the founder can give; work continues without them)

1. `rulepacks/_contracts/ICI_0_1/` - `SPEC.md`, `pack.json`, `sources.json`, `scenarios.json`, `examples/` (especially invalid
   example I16), `MANIFEST.sha256`, `OPEN_QUESTIONS.md`. My fetch of the public repo returned a copy without `rulepacks/`.
2. `team/ADR-011_order-dependent-results.md`, `team/ADR-012_set-off-ownership.md`, `rulepacks/README.md`.
3. Confirmation of the manifest line format (I used `<sha256> <size> <path>`).

What changes when (1) arrives: edit `Engine._body_fields` and `Engine.validate` in `reference_model.py` (they hold every assumed
path; `SPEC.md` section 3 marks them `*`), update the document builders at the top of `scenarios_src.py`, run
`python3 -I scenarios_src.py`, `python3 -I make_examples.py`, `python3 -I test_pack.py`; expected numbers do not change.

## How to run (from `rulepacks/DEDVIA_FY2526/`)

`python3 -I test_pack.py` (add `-f` to stop at the first failure) | `python3 -I check_mutations.py` | `python3 -I make_manifest.py` after the last edit.
A mutation run needs a few seconds per 30 mutations; `--check` only verifies that every patch applies once.

## Next 3 steps

1. **Reconcile with the real ICI_0_1** (after the founder supplies the files): fix the assumed paths, re-verify the I16 rule
   (`chapter_via_allowed <=` sum of section amounts after per-section caps; here it is `min(sum, deduction_base)`), ship r2
   only if something changed.
2. **Lead review of r1**: answer or reject the five readings in `OPEN_QUESTIONS.md` (one `default` line each in `pack.json`), have a
   second person re-derive about 20% of the vectors, and read `GAPS.md` section B1-B2.
3. **Start S2 `SALEXEMP_FY2526`** with STEP 1 (`DESIGN.md`): standard deduction per regime, professional tax, entertainment
   allowance, HRA (metro list and percentages as versioned period parameters, NEEDS_VERIFICATION for tax year 2026-27, landlord-PAN
   threshold as a parameter), LTA blocks, gratuity and leave-encashment caps; commuted pension, VRS, retrenchment and perquisites
   as `SCOPE_BLOCKED`. Reuse the engine style (parameters in JSON, step ledger, strict schema, mutation harness). Then S3: one shared
   vectors file for both packs, a small integration test (DEDVIA consuming SALEXEMP output through ICI) and
   `contrib/DEV-01/DEDVIA_ICI_MAPPING.md`.

## Facts the next person must not lose

* Money is a two-decimal string, Decimal only; no numeric literal other than 0 and 1 may enter `reference_model.py` (a test enforces it).
* A DUAL document is blocked when either regime is blocked; heads must be netted first (`SET_OFF_REQUIRED`).
* `supportable` counts only claims with `proof = HAVE`; per-line `supportable` of the 80C / 80CCC / 80CCD(1) trio can exceed per-line `allowed` (shared cap, cosmetic).
* Performance is NOT_MEASURED for the target VM; only a sandbox figure exists (REPORT section 3).
