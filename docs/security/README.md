# docs/security - TaxDesk security documents (DEV-07)

Status: DRAFT_UNAPPROVED. Nothing here is a security review, a penetration test or a compliance claim.

## What is in this folder (slice S1)

| File | Purpose |
|---|---|
| `THREAT_MODEL.md` | STRIDE threat model: data flow, assets, control inventory (what exists or is missing, with an evidence tag), top 20 threats with mitigations, owners, residual risk and a test id each, 82 tests in a catalogue |
| `DESIGN.md` | STEP 1: who is hurt today, options with advantages, disadvantages and fixes, the choice |
| `GAPS.md` | STEP 3: every gap I still see, with severity and the next step |
| `claims.json` | Grep-level patterns that point a reader at the lines of the 5.5.0 source that matter for each control |
| `MANIFEST.sha256` | sha256 and size of every file in the zip (except itself) |
| `tools/check_threat_model.py` | Structure checker for `THREAT_MODEL.md` (counts, scores, ranking, owners, test ids, no overclaiming, no personal data) |
| `tools/verify_source_claims.py` | Read-only evidence report from the real `taxdesk/` source using `claims.json` |
| `tools/make_manifest.py` | Writes or verifies `MANIFEST.sha256` |
| `tests/` | `run_all.py`, three test modules, `docgen.py` (synthetic documents) and `check_mutations.py` |

## How to run (from the repo root, Python 3, standard library only)

```
python3 -I docs/security/tests/run_all.py
python3 -I docs/security/tests/check_mutations.py
python3 -I docs/security/tools/check_threat_model.py --doc docs/security/THREAT_MODEL.md
python3 -I docs/security/tools/verify_source_claims.py --repo .
python3 -I docs/security/tools/make_manifest.py --root . --verify
```

- `run_all.py` prints real counts and fails on any failure or skip.
- `check_mutations.py` plants known defects in the tools and in the document and reports which ones the checks caught, including survivors.
- `check_threat_model.py --write-summary` regenerates the summary table; edit the cards, then run it, then run the check.
- `verify_source_claims.py` never writes, never follows symlinks and never uses the network. A match means "read this line", not "this control works".

## Honest limits

- The checker checks **structure only**. A clean run does not make a threat judgement true.
- In revision r1 the 5.5.0 source was **not read** (see section 0.1 of the threat model). Rows are tagged `PROMPT_FACT`, `STALE_README_3_0_0` or `NOT_READ`.
- Every test in the catalogue is `NOT_WRITTEN`. Capacity figures are TARGET values and NOT_MEASURED.
- DEV-09's level map and the DEV-06 and DEV-08 owner assignments are assumptions the lead can correct in one place each.
