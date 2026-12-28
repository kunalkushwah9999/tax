# LIABILITY_FY2526 M3 - HANDOFF (DRAFT_UNAPPROVED)

## 1. How to Run
From the repository root (or unpacked isolated zip directory):
```text
python3 -I -B -m unittest discover -s rulepacks/LIABILITY_FY2526 -p 'test*.py' -v
python3 -I -B rulepacks/LIABILITY_FY2526/check_mutations.py
python3 -I -B rulepacks/LIABILITY_FY2526/make_manifest.py --check
```
Note: `test_surcharge_integration.py` automatically runs 9 real cross-pack `SURCHARGE_FY2526` <-> `LIABILITY_FY2526` parity & pass-through cases inside the repo and skips cleanly with a visible message when unzipped in isolation without sibling packs.

## 2. How to Extend to Another Tax Year
1. Add parameter entries (slabs, special rates, surcharge bands/caps, 87A thresholds, cess) in `rules.json` or pass an alternate loaded parameter dict via `run(doc, params=new_params)`.
2. Update `sources.json` with accurate statutory citations and reading levels (`OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE`).
3. Do NOT hardcode slabs, rates, or year strings in `reference_impl.py` (`PackHygieneTests.test_no_legal_constant_is_hard_coded` enforces zero legal literals in code).

## 3. Section 8 Adapters & Engine Integration
- `from_return_input(return_input, heads_override=None, deductions_override=None) -> ICI 0.1 SINGLE dict`
- `to_ici_part(result, template_ici=None) -> dict`
- `run(doc, params=None, readings=None, surcharge_result=None)`: accepts optional `SURCHARGE_FY2526` output JSON (`surcharge_result` per single regime or `{regime: sur_env}`), computing `cess = 4% * (tax_after_rebate + surcharge)` once and settling credits (`tds`, `tcs`, `advance_tax`, `self_assessment_tax`) into `credits_total`, `net_tax_payable`, `refund_due`, and signed `net_payable_or_refund`. Interest u/s `234A/234B/234C/244A` is excluded (`COMPLIANCE_FY2526`).

## 4. Top 3 Things for Lead / CA Review
1. **Unmodified `ASSEMBLER_FY2526` wiring (`G-LIAB-02`):** M3 lifts `SURCHARGE_RANGE_NOT_IN_M1` (making `G25` compute `1123210.00` instead of blocking) and emits `ORDER_DEPENDENT` on `Q#3` (`G08`, `G09`, `1200200`). `ASSEMBLER` on `main` needs M3 wiring (`V-ASM-11` update + forwarding `liab_env["alternative_total"]` into `COMPUTE_RESULT_V1.open_questions`).
2. **Shortfall & `87A` special-rate orderings (`OPEN_QUESTIONS #15-#16`):** Verify `HIGHEST_TAX_RATE_FIRST` basic-exemption shortfall stacking and Finance Act 2025 `s.87A` special-rate exclusions.
3. **Reading levels & primary-text audit:** `R-LIAB-04` (`s.288A/288B`) is `VERIFIED_FROM_PRIMARY`; all new M3 parameters are honestly marked `OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE` (`NEEDS_VERIFICATION` on rules) awaiting CA sign-off.
