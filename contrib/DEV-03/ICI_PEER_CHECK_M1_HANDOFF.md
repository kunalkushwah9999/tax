# DEV-03 - ICI_PEER_CHECK M1 - HANDOFF (state at S1 delivery)

## Exact current state
- S1 is complete as a report slice: 17 CANDIDATE findings, 17 vectors, checker green, mutation self-check 15/15.
- PRES_FY2526_M1: delivered earlier, awaiting lead review; not touched, not rebuilt.
- S2 (SETOFF_FY2526), S3 (ASSEMBLER_FY2526), S4 (golden runner), S5 (TRADER_FY2526): see their own HANDOFF files if present; otherwise not started.
- Run the checker: `python3 -I contrib/DEV-03/ICI_PEER_CHECK/check_peer_vectors.py --mutate`

## NEEDS_FOUNDER_INPUT (continue other work meanwhile; nobody is blocked)
1. A zip of `rulepacks/_contracts/ICI_0_1/` (SPEC.md, pack.json, sources.json, scenarios.json, reference_model.py, test_pack.py, check_mutations.py, OPEN_QUESTIONS.md, MANIFEST.sha256, examples/) plus `team/ADR-011_order-dependent-results.md`, `team/ADR-012_set-off-ownership.md`, `rulepacks/README.md`, `HANDOFF.md`, `README.md` at commit 21635dd. The build sandbox cannot reach GitHub.
2. The PRES_FY2526_M1 zip (only for style, interfaces and to recheck PC-01, PC-09, PC-15).

## Next 3 steps for whoever continues
1. Confirm each PC-01..PC-17 against SPEC.md and mark CONFIRMED / ALREADY_COVERED / WRONG in ICI_PEER_CHECK.md; send the confirmed ones to the lead as ICI 0.2 requests.
2. Re-base the S2 scenarios on V08 -> V09 and I13: run `rulepacks/SETOFF_FY2526/contract_probe.py` (S2 zip) and align the document shape (assumption A6).
3. Continue S3 ASSEMBLER_FY2526 with test doubles labelled REAL_PACK_PENDING; keep every pack's workings; never show a saving when a side is SCOPE_BLOCKED, NOT_AVAILABLE or UNKNOWN (PC-05).
