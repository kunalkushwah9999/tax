# DEV-03 - SETOFF_FY2526 M1 - HANDOFF (state at S2 delivery)

## Exact current state
- S1 ICI_PEER_CHECK: delivered (DEV-03_ICI_PEER_CHECK_M1_r2.zip), report only, 17 CANDIDATE requests.
- S2 SETOFF_FY2526: delivered here (DEV-03_SETOFF_FY2526_M1_r2.zip). 164/164 tests, 54/54 mutants killed, clean-room rerun green. Status DRAFT_UNAPPROVED.
- PRES_FY2526_M1: delivered earlier, awaiting lead review; not touched.
- S3 ASSEMBLER_FY2526, S4 golden runner, S5 TRADER_FY2526: not started. Nothing partial exists.
- Commands (repo root): `python3 -I rulepacks/SETOFF_FY2526/test_pack.py` and `python3 -I rulepacks/SETOFF_FY2526/check_mutations.py` and `python3 -I rulepacks/SETOFF_FY2526/contract_probe.py` (exit 2 = ICI examples not found yet).

## Interface the next slice (ASSEMBLER) needs
- Load through `rulepacks/SETOFF_FY2526/pack.json` -> `interface {entrypoint: reference_model.py, function: run, function_json: run_json}`.
- Request: `{"ici": <document>, "cg_loss_remaining": {"STCL","LTCL"}?, "options": {"order_reading": "NORMAL_RATE_FIRST"|"SPECIAL_RATE_FIRST"}?}`.
- Envelope: `pack_id, pack_version, status, results, workings, warnings, scope_blocked`. Stop the pipeline on status INPUT_REJECTED, INTERNAL_ERROR or SCOPE_BLOCKED; never show a saving when a side is not CALCULATED_UNAPPROVED.
- Message keys for the explanation builder: `setoff.warn.<CODE>`, `setoff.scope.BROUGHT_FORWARD_UNSUPPORTED`, `setoff.err.<CODE>`; parameter ids in `applied[].basis`; step ids `W-<REGIME>-<n>` in `workings_ref`.
- For both tax figures on an ORDER_DEPENDENT warning: run LIABILITY on `results.document` and on `workings.alternative_document` (or call SETOFF twice with `options.order_reading`).
- Do not pass `cg_loss_remaining` twice for the same document (PASS_THROUGH_REPEATED).

## NEEDS_FOUNDER_INPUT (other work continues meanwhile)
1. A zip of `rulepacks/_contracts/ICI_0_1/` plus `team/ADR-011_order-dependent-results.md`, `team/ADR-012_set-off-ownership.md`, `rulepacks/README.md`, `HANDOFF.md`, `README.md` at commit 21635dd (the build sandbox cannot reach GitHub).
2. The PRES_FY2526_M1 zip (style and interfaces; recheck PC-01, PC-09, PC-15).
3. A CA's answers to `rulepacks/SETOFF_FY2526/OPEN_QUESTIONS.md` (Q1 to Q5) when available; the product does not wait for them.

## Next 3 steps
1. With the ICI_0_1 folder in the repo: run `contract_probe.py`; align `POOL_SCHEMA` and `_read_document` in reference_model.py if it reports shape differences; re-base scenarios S01-S35 on V08 -> V09 and I13 (assumption A6); rerun tests and mutations; deliver r2.
2. S3 ASSEMBLER_FY2526: runner head packs -> SETOFF -> DEDVIA -> LIABILITY for both regimes, plugging packs in through pack.json; test doubles labelled REAL_PACK_PENDING with contract tests against the ICI examples; regime comparison that shows no saving when a side is SCOPE_BLOCKED, NOT_AVAILABLE or UNKNOWN (PC-05); warnings aggregation; first failing pack stops the run; explanation builder (en + hi catalogues marked DRAFT_TRANSLATION, Indian digit grouping helper, no string concatenation).
3. S4 golden runner over taxdesk/golden_cases_v0.json (read-only) writing contrib/DEV-03/GOLDEN_DELTAS.md, every delta classified; never fix a delta silently.
