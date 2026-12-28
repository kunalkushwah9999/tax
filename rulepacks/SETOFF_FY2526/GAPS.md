# SETOFF_FY2526 - GAPS (STEP 3: re-read as hostile reviewer, CA, ordinary taxpayer on a cheap phone)

## Found and fixed during STEP 3 (all re-tested; see REPORT for the final numbers)

| ID | What was wrong | How it was found | Fix and guard |
|---|---|---|---|
| F-1 | A float placed in the pass-through `taxpayer` object was copied into the output document, breaking "no float anywhere" | Seeded fuzz test H82 | `_plain` guard for opaque content; tests H84, H85; mutant M15 |
| F-2 | A scalar JSON text such as `5` would have crashed the depth helper | Self-review of `run_json` | Guard returns cleanly; tests H03, H04 |
| F-3 | Direct Python callers could pass a cyclic or 5000-deep object | Hostile-reviewer pass | `_limits` (depth + node count, iterative); tests H86, H87, H88, H89; mutant M14 |
| F-4 | `taxpayer`, `set_off`, `options` set to null were silently treated as absent (but `cg_loss_remaining: null` was rejected) | Self-review for consistency | Strict handling; tests H93, H94, H95; mutants M53, M54 |
| F-5 | One mutant (format "g") could never be killed (equivalent to the original) | First mutation run: 51 of 52 | Replaced by an exponent-format mutant (D-19) |
| F-6 | Scenarios and code share one author, so a shared misreading would pass | Hostile-reviewer pass | Independent max-flow/min-cut oracle test (total set-off and GTI on 300 random documents, both readings) |
| F-7 | `_to_ici_0_1_block` overwrote `applied_dict[key]` when two sub-buckets under `CAPITAL_GAINS` absorbed loss | DEV-03 Step 0 diff audit (`AF-12`) | Accumulated per-`(loss, head)` sums in `_to_ici_0_1_block`; test `C12` + `S45`, mutant `M56` |
| F-8 | `_extract_ici_0_1_block` silently overwrote duplicate special-rate buckets in `ICI 0.1` | DEV-03 Step 0 diff audit | Added `DUPLICATE_BUCKET` rejection on `capital_gains.special` and `other_sources.special`; test `C13`, mutant `M55` |
| F-9 | `_run_ici_0_1` left `workings.alternative_document` in A6 format while converting `results.document` to `ICI 0.1` | DEV-03 Step 0 diff audit (`SE-4`) | Shared `_to_ici_doc` conversion applied to both `document` and `alternative_document`; test `C14`, mutant `M57` |
| F-10 | `_run_ici_0_1` passed through floats/negatives in `credits`, `deductions`, `exempt_income_for_rate`, and `set_off` | DEV-03 Step 0 diff audit (`SE-5/7/8`) | Enforced `_plain(doc, "ici")` and non-negative `_money` validation across all `ICI 0.1` pass-through subtrees; test `C15`, mutant `M58` |

## Still open

| ID | Sev | Gap | Seen as | Next step |
|---|---|---|---|---|
| G-01 | HIGH | The ICI document shape is ASSUMED (A6). The real ICI 0.1.0 may use other key names, carry extra fields, or spell `period`/`act` differently; this pack rejects anything it does not recognise (fail closed). | Hostile reviewer | HANDOFF step 1: run `contract_probe.py` once `rulepacks/_contracts/ICI_0_1/examples` exists; align `POOL_SCHEMA` / `_read_document`; then re-base scenarios on V08 -> V09 and I13. |
| G-02 | HIGH | Every legal reading is MEMORY_ONLY or NEEDS_VERIFICATION; no 2025-Act citation exists; Q1 to Q5 in OPEN_QUESTIONS.md are unanswered by a CA. | CA | CA reviews OPEN_QUESTIONS.md; parameters change in pack.json only. |
| G-03 | MED | The default absorption order is not always the lower-tax one (OPEN_QUESTIONS E2: alternative saves 5,000). | CA, taxpayer | ASSEMBLER (S3) runs LIABILITY on both documents and shows both; never auto-picks without CA confirmation. |
| G-04 | MED | No filing context in ICI 0.1.0: carry-forward validity is only a warning (PC-04). Belated AY2026-27 returns are open until 31 Dec 2026. | Taxpayer | ICI request PC-04; until then S3 must show the warning in plain words for every business/capital loss. |
| G-05 | MED | Losses that must not be treated as ordinary (s.35AD specified business, race horses) and other-sources losses have no marker/representation (PC-16, PC-17). A 35AD loss would be set off like an ordinary business loss (overstated set-off). | CA | Until ICI has markers, head packs must return SCOPE_BLOCKED for such cases; ASSEMBLER must not feed them here. |
| G-06 | MED | Brought-forward losses give SCOPE_BLOCKED with no numbers (Milestone-1 by design). Taxpayers with old losses get no answer. | Taxpayer | Milestone 2: BFLA-style set-off with s.80 conditions. |
| G-07 | MED | Later-year use of carry-forward entries, and the mapping of `applied` / `carry_forward_out` to ITR loss schedules (current-year adjustment, carry-forward), are not done. | CA | S3/S4. |
| G-08 | LOW | `alternative_document` reuses the primary step ids; the alternative's own detail is only in `alternative_total.heads`. | Hostile reviewer | Add alternative step ids if the explanation builder needs them. |
| G-09 | LOW | Up to six warning kinds per regime can appear; the explanation catalogues (en + hi, DRAFT_TRANSLATION) do not exist yet (message keys do). | Taxpayer on a cheap phone | S3: show WARN first, collapse INFO; one plain sentence each. |
| G-10 | LOW | Speed is measured only in the build sandbox (p95 printed by the tests). Nothing is known about the Oracle VM, concurrency or REST. NOT_MEASURED. | Founder-ops | Measure on the VM when the assembler has an interface. |
| G-11 | LOW | One author wrote scenarios, code and tests. Mitigated by the independent oracle and 54 mutants, not removed. | Hostile reviewer | Lead hand-checks S09, S15, S31 (derivations in DESIGN.md section 3 and OPEN_QUESTIONS.md). |
| G-12 | LOW | `load_params` returns a cached shared dict; a caller that mutates it changes later runs. | Hostile reviewer | Callers copy before changing (the tests do). |
| G-13 | LOW | The pack trusts head packs to net multiple properties/sources and to place VDA and winnings in their own pools; ICI 0.1.0 gives no way to cross-check. | CA | ICI requests PC-01, PC-07, PC-08. |

Rerun after any fix: `python3 -I rulepacks/SETOFF_FY2526/test_pack.py` and `python3 -I rulepacks/SETOFF_FY2526/check_mutations.py`.
