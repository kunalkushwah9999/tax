# DEV-03 - SETOFF_FY2526 M1 - REPORT (slice S2, round r2)

r2 change: lint pattern no longer contains the literal host name (founder's grep rule); one lint test renamed; the founder's sys.path line added at the top of test_pack.py. Model, parameters, scenarios and results are identical to r1.

Status: DRAFT_UNAPPROVED / CALCULATED_UNAPPROVED. Claim flags (approved, filing_ready, ca_reviewed, production_ready): all false.
Nothing here is CA-reviewed. Synthetic numbers only. Current-year losses only (BROUGHT_FORWARD_UNSUPPORTED).

## What was built (rulepacks/SETOFF_FY2526/)
DESIGN.md, SPEC.md, pack.json (legal parameters with 1961 + 2025 citations and reading levels, ADR-011 reading parameters, PRODUCT_POLICY limits),
sources.json, scenarios.json (35 hand-derived scenarios), reference_model.py, test_pack.py, check_mutations.py, contract_probe.py,
OPEN_QUESTIONS.md (5 questions, ADR-011 items with both numbers), DECISIONS.md (D-01..D-20), GAPS.md, examples/ (V08-like input, V09-like output, I13-like invalid), MANIFEST.sha256.
Rules implemented: house-property loss cap and regime permission (parameters), business loss never against salary, nothing against VDA/winnings income,
speculative loss carry-forward only, non-speculative loss against speculative profit first, capital loss pass-through, ADR-011 absorption order (ORDER_DEPENDENT +
alternative_total + alternative_document) and new-regime house-property carry-forward reading (HP_LOSS_CF_NEW_REGIME_READING).

## Basis and limits (read first)
The repo was unreadable from the build sandbox, so the ICI document shape is ASSUMED (A6) and V08 -> V09 / I13 were not used. `contract_probe.py` checks the assumption against the real examples
as soon as they are in the repo (it exits 2 and compares nothing while they are absent). All legal readings are MEMORY_ONLY or NEEDS_VERIFICATION.

## Real results (python3 -I, build sandbox, Python 3.12.3, 2026-12-12)
- Tests: 164 passed / 164: 35 scenarios (hand-derived before the code), 95 hostile-input, 13 seeded property tests (300 random documents each), 14 contract/behaviour, 7 parameter/lint/interface/manifest/speed.
- Hostile input covered: wrong types, NaN/Infinity/1e999, duplicate JSON keys, leading zeros, negative zero, one/three decimals, full-width and Arabic-indic digits, missing/extra fields, 10 MB input, 100000-deep nesting, cyclic Python object, non-UTF-8 bytes, 600 random mutations and 400 random byte strings (never a crash, never INTERNAL_ERROR).
- Property tests: never negative, conservation (no money lost or invented), cap and regime rule, forbidden targets, idempotence, key-order independence, DUAL = two SINGLE runs, regime isolation, alternative total equals primary total, flipping the option reproduces the alternative document, monotone, speculative loss never applied, and an independent max-flow oracle for total set-off and gross total income.
- Mutation check: 54 planted bugs (44 in reference_model.py, 10 in pack.json: off-by-one paise at the cap, swapped regime, float for money, flipped sign, dropped warnings, removed guards, wrong parameters), 54 killed, 0 survivors. One equivalent mutant was found in the first run and replaced (D-19).
- Static lint: no float or large integer literal and no money-like literal in the model code (no legal constant in code); no approval claim, Drive link, PAN-like or e-mail-like string, or unmeasured capacity wording in any file of the pack.
- MEASURED (build sandbox only, compute only, one thread; printed by the speed test): p95 well under 1 ms per DUAL run. NOT measured on the Oracle VM; nothing is claimed about users, concurrency or REST.
- Clean-room rerun from the final zip: see the chat reply (numbers identical to the above).
- Not applicable: security/REST tests (no interface, D-16).

## Fixed during STEP 3 (details in GAPS.md)
A float leaked through the pass-through taxpayer object (found by the fuzzer); scalar-JSON and cyclic/deep Python inputs; explicit nulls treated as absent; an unkillable mutant; shared-author risk addressed with an independent oracle.

## Top open gaps (full list in GAPS.md)
1. HIGH - document shape assumed (A6); run contract_probe.py first.
2. HIGH - legal readings unverified; OPEN_QUESTIONS.md Q1-Q5 need a CA.
3. MED - the default absorption order is not always the lower-tax one (E2); ASSEMBLER must show both, never auto-pick.

## Assumptions
A1-A6 in contrib/DEV-03/ICI_PEER_CHECK.md (net excludes speculative; capital loss via cg_loss_remaining; s.80 warning; alternative_document; INPUT_REJECTED; assumed shape).

## Decisions
D-01 to D-20 in rulepacks/SETOFF_FY2526/DECISIONS.md.
