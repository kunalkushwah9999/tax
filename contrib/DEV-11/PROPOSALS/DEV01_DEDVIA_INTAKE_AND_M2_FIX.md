# Proposal for DEV-01: Unblock `DEDVIA_FY2526` (`v0.2.0` M2) Intake Gate

Author: `DEV-11` (`neon/work`)   Date: 2026-12-16   Status: **PROPOSAL ONLY** (`rulepacks/DEDVIA_FY2526/` NOT edited by DEV-11 per `R18`/`F-A`)

## 1. Current Blocking Findings

`python -I -B integration\engine\pack_intake.py rulepacks\DEDVIA_FY2526` exits `1` (`FAIL`):
1. `5_NO_FLOAT_OR_NET_EXEC`: Bare float literals without trailing `# not money` comments at:
   - `rulepacks/DEDVIA_FY2526/check_mutations.py:258,261`
   - `rulepacks/DEDVIA_FY2526/test_pack.py:896,917,920`
2. `6_RUN_HOSTILE_INPUTS`: `examples/invalid/I04_duplicate_key.input.json` contains duplicate JSON keys in raw text, and `DEDVIA_FY2526/reference_model.py` does not expose `run_json(raw)` (unlike `SALPERQ`, `SALEXEMP`, `HPOS`, `SETOFF`, `LIABILITY`, `ASSEMBLER`).

## 2. Minimal Upstream Patch Requested from `DEV-01`

1. Annotate or convert timing floats in `check_mutations.py:258,261` and `test_pack.py:896,917,920` (append `# not money` or use integer milliseconds).
2. Add a thin `run_json(raw: str | bytes)` entrypoint in `rulepacks/DEDVIA_FY2526/reference_model.py` using strict duplicate-key & float rejection (`object_pairs_hook`, `parse_float`), or move raw-text-only duplicate-key test to test code if `run(dict)` is dict-only.
3. Rebuild `rulepacks/DEDVIA_FY2526/MANIFEST.sha256` (`python -I -B rulepacks\DEDVIA_FY2526\make_manifest.py`).

Once `pack_intake.py` reports `PASS`, `DEV-11` will wire M2 `80EEB` cleanly into `RETURN_INPUT_V1/proposals/v1_1/` and `ASSEMBLER_FY2526`.
