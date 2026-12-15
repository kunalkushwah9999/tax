# RETURN_INPUT_V1 - Design (THINK Stage)

Status: DRAFT_UNAPPROVED

## 1. Requirement in Own Words

Provide the single validated JSON contract (`RETURN_INPUT_V1`) that enters the TaxDesk backend from UI wizards, stateless compute APIs, and the golden runner (`S3.5`). It must losslessly carry all 30 cases from `taxdesk/golden_cases_v0.json` (including missing/unknown blocks `G29`/`G30` and screening flags `G26`..`G28`), `HPOS_FY2526` (`house_properties` and `other_sources`), Stage A salary fields (`SALEXEMP`/`SALPERQ`), `DEDVIA_FY2526` detailed Chapter VI-A claims, agricultural rate-integration input, tax credits, and `R16` belated filing context, while remaining PII-free and deterministic.

## 2. Multi-Perspective Edge Cases (>= 12) & 5 Silent-Failure Modes

### Edge Cases (reviewed by Hostile Reviewer, CA, Taxpayer on Cheap Phone, Founder-Ops)
1. **Zero vs Missing (`G01` vs `G29`/`G30`):** A confirmed `"0.00"` must stay distinct from unknown `null`. Allowing `null` only when `fact_status[block] == "UNKNOWN"` stops missing inputs from silently turning into `"0.00"`.
2. **Belated return (`R16`):** Filing after statutory due date affects regime switching and loss carry-forward; `filing.return_type == "BELATED"` (or `filing_date > due_date`?) triggers explicit `BELATED_REGIME_CHOICE_NEEDS_CA` warning and prevents silent "old saves Rs X" advice downstream.
3. **Golden interest vs `HPOS` `other_sources` double-entry:** If UI/golden fills `interest.*` and `other_sources.interest_savings`/`interest_deposits` with conflicting numbers, downstream packs could double-count or diverge silently (`R-RI-09` requires exact equality when confirmed).
4. **Age boundary (`1966-04-01` vs `1966-04-02`, `1946-04-01` vs `1946-04-02`):** Preceding-day age rule in `ICI_0_1` (`G18`..`G21` in `golden_cases_v0.json`) must derive the identical `BELOW_60`/`SENIOR`/`SUPER_SENIOR` category from `dob` and `period_end`.
5. **Multiple employers (`G09`, `<= 50` entries) & duplicate IDs:** Two employers sharing `id: "EMPLOYER_1"` would overwrite each other in adapters; `DUPLICATE_EMPLOYER_ID` rejects collisions.
6. **House property invariants (`HPOS_FY2526`):** `unrealised_rent > rent_received_or_receivable`, positive rent on `SELF_OCCUPIED`/`DEEMED_LET_OUT`, non-zero vacancy on `DEEMED_LET_OUT`, `ownership_share_percent` `"0"` or `"100.1"`, or negative interest must fail loudly here before reaching `HPOS`.
7. **Money string hostility:** `"1.00\n"`, `" 1.00"`, `"-0.00"`, `"+1.00"`, `"1e3"`, `"0100.00"`, Unicode digits `"१००.००"`, `16`-digit integer part `"1000000000000000.00"`, floats `100.0`, booleans `True`. Regex `re.fullmatch` + ASCII check + strict `str` type check blocks all of them (`bool` rejected before `int`).
8. **Duplicate JSON keys, `NaN`/`Infinity`, BOM, bad UTF-8:** Checked in `validate_json()` with `object_pairs_hook`, `parse_constant`, `parse_float`, BOM `\ufeff` check, and iterative/bounded nesting check.
9. **Cyclic Python objects passed directly:** `validate()`/`compute()` on a self-referential dict (`d['x'] = d`) must not hit uncontrolled `RecursionError` (`seen_ids` cycle & node/depth guard raises `PackInputError`).
10. **Summary vs `chapter_via` deduction mismatch (`R-RI-10`):** Claiming `"80CCD_1B": "50000.00"` at summary level while putting `"0.00"` inside `chapter_via.claims["80CCD_1B"]` must be caught as `INCONSISTENT_DEDUCTION`.
11. **`dob` in future relative to period end or calendar invalid dates (`2025-02-29`):** Must fail with `BAD_DATE` / `DOB_AFTER_PERIOD_END`.
12. **Golden converter isolation (`from_golden_case`):** Never copies `expected`, `review`, `engineering_expectation`, or `approved_case_count` into `RETURN_INPUT_V1`; output preserves zero approval claims.

### Five Ways This Contract Could Be Silently Wrong
1. **`re.match` instead of `re.fullmatch`:** Accepts `"100.00\n"`, corrupting downstream logs/hashes (`app/GAPS.md` F1 lesson). Fix: `re.fullmatch`.
2. **Allowing unknown keys anywhere:** A client sending `"80ccd1b"` instead of `"80CCD_1B"` would silently drop a deduction. Fix: closed object keys on every block, employer item, house property, and `chapter_via` section.
3. **Treating `UNKNOWN` `fact_status` silently as `"0.00"`:** Turns unknown interest (`G29`) or missing deductions (`G30`) into fake zero tax. Fix: require `null` / warn `INCOMPLETE_FACTS` cleanly and distinguish `CONFIRMED` from `UNKNOWN`.
4. **Hardcoding `2026-03-31` or senior age thresholds in `.py`:** Violates `R8` when AY 2027-28 (`ITA_2025`) arrives. Fix: read from `return_input.schema.json` `x-parameters`.
5. **Unbounded Python recursion or JSON `parse_float` coercion:** Allows hostile payloads to crash the worker or inject binary floats. Fix: explicit max depth (`64`), node cap (`20,000`), and cycle guard.

## 3. Options Considered

- **Option A — Require callers (and golden cases) to send only flat starter fields (`salary`, 3 `interest` keys, 3 `deductions` keys), ignoring `HPOS`/`DEDVIA`/credits/filing:**
  - *Pros:* Tiny schema.
  - *Cons:* Breaks `S2` assembler, `HPOS`, `DEDVIA`, `R16` belated filing, and Stage A salary packs immediately (`OPEN_QUESTIONS` churn).
- **Option B — Unified closed Stage A schema holding all 30 golden fields, `HPOS` (`house_properties`, `other_sources`), optional `chapter_via` rich claims, optional employer salary breakdown, `credits`, `filing`, plus a deterministic `from_golden_case()` converter:**
  - *Pros:* Single contract from UI/API to `S2` assembler across all Stage A packs; all 30 golden cases validate cleanly via `from_golden_case()`.
  - *Cons:* Slightly larger schema; mitigated by modular section validators and defaulting empty/confirmed blocks cleanly in `from_golden_case()`.
- **Decision (`D-RI-01`):** Chose Option B.

## 4. What Is NOT Done Here

- Does not embed `taxdesk/golden_cases_v0.json` inside the contract validator (tests read it read-only and exercise `from_golden_case()`).
- Does not compute any salary/house-property/deduction/tax numbers.
- Capital gains lot-level / VDA / business profit-and-loss schedules beyond the `screening` flags and `unmodelled_income` marker are deferred to Stage B extensions (`R-RI` minor bump when `DEV-02`/`DEV-03` packs integrate).
