# DECISIONS - DEDVIA_FY2526 (S1)

Nobody was asked; every choice below was decided and recorded (COMMON RULES, ADR-011). "Where" says what to change if a
reviewer disagrees. Law-silent choices are the readings RD-01..RD-05 in `OPEN_QUESTIONS.md`.

| Id | Decision | Why | Alternative | Where |
|---|---|---|---|---|
| D-01 | ICI field paths other than the names in the founder brief are assumed; any mismatch is SCOPE_BLOCKED, never a guess at runtime. | `ICI_0_1/SPEC.md` was unreadable (repo copy predates `rulepacks/`). | read the real SPEC and edit the table | `Engine._body_fields`, `Engine.validate`, SPEC section 3 |
| D-02 | Pack-owned block `chapter_via.claims` / `chapter_via.context` carries the claims; heads come from the ICI body. | the brief gives no deduction fields; claims need flags (certificate, HRA ...) the ICI heads do not have | claims inside an existing ICI `deductions` block | SPEC section 3 |
| D-03 | Invalid input and unsupported scope share one status, `SCOPE_BLOCKED`, with coded `scope_blocked` entries and `results = null`. | only three statuses are allowed; no partial figure may reach LIABILITY | a fourth status such as `REJECTED` | `Engine.blocked` |
| D-04 | A DUAL document is blocked when any regime is blocked. | LIABILITY needs both regimes to compare | return the good regime only | `Engine._post_checks` |
| D-05 | Heads must already be netted: a negative `house_property.net`, `business_profession.net` or `speculative_net` is `SET_OFF_REQUIRED`. | ADR-012: SETOFF runs before DEDVIA; same rule as LIABILITY | net inside DEDVIA | `Engine._post_checks` |
| D-06 | Only resident individuals; residency / kind may be absent (INFO note, assumed) but if present must be `RESIDENT` / `INDIVIDUAL`. | sealed product scope | HUF and NRI in M2 | `Engine._post_checks` |
| D-07 | Capital-gain buckets are exactly the five named in the brief, all required; any other key is blocked. Slab-rate capital gains therefore cannot be expressed until the real ICI is read. | never silently drop income from the base | optional `STCG_SLAB` bucket | `Engine._body_fields`, DV-IN-04 |
| D-08 | Deduction base `B = max(0, GTI - special-rate income)`; winnings and the 111A / 112 / 112A buckets are always excluded, VDA by reading RD-01. | brief + secondary source; 115BBH not named | RD-01 `VDA_IN_BASE` | `legal_lists`, `parameters.reading.RD-01` |
| D-09 | `chapter_via_allowed = min(sum of line allowed, B)`; the reduction is not spread over lines. | law silent on allocation; keeps the I16 rule trivially true | pro-rata allocation | `regime_core` |
| D-10 | 80CCE shares its cap in the order 80C, 80CCC, 80CCD(1). | total is order independent; a fixed order keeps lines additive | reverse order | `apply_combined_cap`, OQ-09 |
| D-11 | `supportable` = allowed recomputed with only `proof = HAVE` claims; `UNKNOWN` counts as not supportable. | conservative against "deduction without proof" notices | treat UNKNOWN as supportable | `filter_claims` |
| D-12 | Defaults for RD-02 / RD-03 / RD-04 favour the taxpayer where the choice is the taxpayer's own (which donation or check-up goes where); RD-01 and RD-05 are conservative. | the pack never invents a rule; the alternative number is always shown | flip `default` in `pack.json` | `parameters.reading` |
| D-13 | Rounding mode `ROUND_DOWN` for every derived limit. | never allow more than the exact limit | `ROUND_HALF_UP` | `PP_ROUNDING_MODE` |
| D-14 | Claims are strict: unknown keys are blocked; optional money inside a claim defaults to 0.00, but eligibility flags are required once a claim object exists. | a typo must not drop a deduction; a missing flag must not become "eligible" | lenient claims | `_claims_schema` |
| D-15 | Donee PAN, party name / PAN, transaction reference and IFSC affect no amount; they are checked for presence and format and reported as counts, never echoed. | return form needs them; privacy | refuse the claim | `missing_details` |
| D-16 | Sections not modelled but claimed (above zero) in a regime that allows them are blocked; where the regime refuses them they appear as a zero line. | never silently ignored | ignore with a note | `unsupported_sections`, `regimes` |
| D-17 | Money limits are strings with exactly two decimals, at most 16 integer digits; JSON numbers are refused. | HARD RULE 5 | accept numbers | `_v_money` |
| D-18 | Input size cap 1 MiB, list cap 200, string cap 64, 25 reported errors. | hostile-input safety; PRODUCT_POLICY, not law | different caps | `product_policy` |
| D-19 | `MANIFEST.sha256` lines are `<sha256> <size> <path>` relative to the repo root; the file itself is not listed. | template unreadable | `sha256sum` format | `make_manifest.py` |
| D-20 | Tests load modules by explicit path, so they pass under `python3 -I`; no `sys.path` edit is needed. | COMMON RULES 7 | `sys.path.insert` | `test_pack.py` top |
