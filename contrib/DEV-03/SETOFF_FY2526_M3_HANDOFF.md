# DEV-03 - SETOFF_FY2526 M3 - HANDOFF (DRAFT_UNAPPROVED)

## 1. How to Run
```text
python3 -I -B -m unittest discover -s rulepacks/SETOFF_FY2526 -p 'test*.py'
python3 -I -B rulepacks/SETOFF_FY2526/test_pack.py --quiet
python3 -I -B rulepacks/SETOFF_FY2526/check_mutations.py
python3 -I -B rulepacks/SETOFF_FY2526/contract_probe.py
python3 -I -B rulepacks/SETOFF_FY2526/make_manifest.py --check
python3 -I -B integration/engine/pack_intake.py rulepacks/SETOFF_FY2526
```
Runtime entrypoints (`rulepacks/SETOFF_FY2526/reference_model.py`):
- `run(request, params=None) -> envelope`
- `run_json(raw, params=None) -> envelope`

## 2. How to Extend to Another Tax Year
1. Parameterize a new descriptor copying `rulepacks/SETOFF_FY2526/pack.json` updating `period` (`FY2026-27`), `assessed_under` (`IT_ACT_2025` once enacted forms apply), `HP_INTER_HEAD_ALLOWED`, `HP_INTER_HEAD_CAP`, `HP_LOSS_CF_ALLOWED`, and `CF_MAX_YEARS`, plus `sources.json` reading levels.
2. Add or switch to an explicit brought-forward register (M2/BFLA stage) only when `BROUGHT_FORWARD_UNSUPPORTED` gate is intentionally promoted.

## 3. Adapters & Pipeline Contract
- Accepts both real `ICI 0.1` (`ici_version == "0.1"`) and assumed A6 `0.1.0` documents inside `{"ici": <doc>, "cg_loss_remaining": {"STCL","LTCL"}?, "options": {"order_reading": ...}?}`.
- Both `results.document` and `workings.alternative_document` are emitted in matching `ICI 0.1` format when called with `ICI 0.1`.
- Per `ADR-012`, `SETOFF_FY2526` NEVER absorbs or alters `capital_gains.*` losses (`NEGATIVE_NOT_ALLOWED`); `cg_loss_remaining` is copied verbatim into `carry_forward_out`.

## 4. Known Traps & Invariants Fixed in M3 (`0.3.0`)
1. **Multi-bucket `CAPITAL_GAINS` absorption (`SO-01`):** Previously `_to_ici_0_1_block` overwrote `BUSINESS_LOSS_AGAINST_CAPITAL_GAINS` when multiple CG buckets absorbed the same loss. M3 accumulates `run_applied` sums across buckets before setting `applied_dict`.
2. **Duplicate buckets (`SO-02`):** Duplicate buckets inside `capital_gains.special` or `other_sources.special` now fail closed (`DUPLICATE_BUCKET`) instead of overwriting.
3. **`alternative_document` format (`SO-03`):** `workings.alternative_document` now converts cleanly back to `ICI 0.1` whenever `ORDER_DEPENDENT` fires on an `ICI 0.1` input.
4. **Pass-through validation (`SO-04`):** `_run_ici_0_1` now enforces `_plain` and non-negative `_money` checks across `credits`, `deductions`, `exempt_income_for_rate`, and `set_off`.
5. **Static lint invariants:** Zero integers `>= 1000` and zero money literals other than `"0.00"` inside `reference_model.py`; honest wording without capacity/approval overclaims.

## 5. Top 3 Review Items for Team Lead / CA
1. **Unverified statutory readings:** All citations in `pack.json` / `sources.json` remain `MEMORY_ONLY` / `NEEDS_VERIFICATION` (`HP_LOSS_CF_ALLOWED` under NEW regime `s.115BAC(2)`, `ABSORPTION_ORDER`, and `s.58(4)` winnings set-off bar).
2. **`ASSEMBLER` M3 wiring findings (`contrib/DEV-03/ASSEMBLER_FINDINGS.md`):** `ASSEMBLER` does not yet map `SETOFF` `ORDER_DEPENDENT` into `open_questions` (`CR_CONTRACT_INTERNAL`) and skips `DEDVIA` on `ICI 0.1` direct inputs.
3. **Manifest format note:** `make_manifest.py` now writes standard 2-column `<sha256>  <local_rel>` entries covering all `36` pack files (fixing `pack_intake.py` `3_MANIFEST_BOTH_WAYS` while keeping `PACK_MANIFEST_V1` happy).
