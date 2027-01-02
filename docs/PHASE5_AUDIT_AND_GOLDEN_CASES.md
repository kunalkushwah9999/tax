# Phase 5: Read-Only Tax & Security Audit + 30 Golden Test Cases

> **Scope note:** Read-only report per Phase 5 instructions — **none of the findings below were modified in this PR**. Every finding was reproduced directly against `autoca/cpp_engine/tax_engine` (after Phases 1–4) or verified directly in source code. Expected tax values for the 30 golden test cases are intentionally left for verification against the **official Income-tax Department (ITD) tax calculator / e-Filing utility** rather than copied from our engine.

---

## Part A: Verified Findings (Reproduced Against Post-Phase-4 Code)

### 1. Set-off & Carry-Forward of Losses

| # | File & Line | Input (FY2025-26) | Wrong Output | Correct Output / Behavior | Legal Source |
|---|---|---|---|---|---|
| F1 | `autoca/cpp_engine/tax_engine.cpp:1406-1418`, `autoca/backend/py_verifier_v2.py:488-496` | `OLD`, `house_properties=[{SELF_OCCUPIED, interest_paid="200000.00"}]`, `capital_gains={ltcg_112a="525000.00"}` | `hp_taxable="0.00"`, `hp_cf_out="200000.00"`, `cg_ltcg_112a_taxable="400000.00"`, `total_tax="19500.00"` | ₹2,00,000 HP loss sets off against ₹4,00,000 taxable LTCG u/s 112A (excess over ₹1.25L): `hp_cf_out="0.00"`, `cg_ltcg_112a_taxable="200000.00"`, `total_tax="0.00"` (after ₹2.5L basic exemption shift) | s.71(2) & s.71(3A), Income-tax Act, 1961 |
| F2 | `autoca/cpp_engine/tax_engine.cpp:1425-1431`, `autoca/backend/py_verifier_v2.py:498-503` | `NEW`, `business={regular_net_profit="-300000.00", speculative_net_profit="500000.00"}` | `biz_cf_out="300000.00"`, `gross_total_income="500000.00"` | Non-speculative business loss offsets speculative business profit: `biz_cf_out="0.00"`, `gross_total_income="200000.00"` (note: reverse is barred u/s 73) | s.71(1) / s.70(1), Income-tax Act, 1961 |
| F10 | `autoca/cpp_engine/tax_engine.cpp:1419` | `OLD`, `house_properties=[{LET_OUT, annual_rent="500000.00"}]`, `business={regular_net_profit="-200000.00"}` | Reporting field `hp_taxable="350000.00"` while `gross_total_income="150000.00"` | `hp_taxable` is assigned before `biz_loss_cy` (s.71) and `bf_hp` (s.71B) absorb `h_hp_pos`; tax math uses `gti`, but breakdown field is misleading | s.71(2) / s.71B reporting consistency |
| F1b | `autoca/cpp_engine/tax_engine.cpp:1456` | `NEW`, `brought_forward_losses={hp_loss="150000.00"}` | `bf_hp` silently dropped from `hp_cf_out` with no warning | Emit explicit warning that brought-forward HP loss cannot be set off / lapses under s.115BAC(2) | s.115BAC(2)(ii)(b) |

*(Note: In our test of `capital_gains={ltcg_112a="300000.00", stcg_normal="-200000.00"}`, `tax_engine` already returned `ITR-2` (`cg_ltcg_112a_raw="125000.00"`), so no ITR-1 misclassification occurred in that specific case; still recommend auditing `only_small_112a` against pre-set-off LTCG 112A & s.54F exemption flags so future cases never downgrade ITR-2/3 to ITR-1/4.)*

### 2. Surcharge Marginal Relief & 15% Cap Allocation

| # | File & Line | Input / Trigger | Wrong / Divergent Behavior | Correct Behavior | Legal Source |
|---|---|---|---|---|---|
| F11a | `autoca/cpp_engine/tax_engine.cpp:1774-1827`, `autoca/backend/py_verifier_v2.py` (surcharge MR block) | High income crossing multiple surcharge bands (e.g., > ₹1Cr/₹2Cr/₹5Cr with mixed dividends / 111A / 112A / VDA) | Checks only the single highest `crossed_thr` instead of `min` over all crossed thresholds (compare `rulepacks/LIABILITY_FY2526/reference_impl.py:308-340`) | Evaluate marginal-relief ceiling at every crossed threshold (and enhanced-rate thresholds when uncapped income crosses ₹2Cr/₹5Cr alongside capped CG/dividends) and take the minimum | First Schedule, Finance Act 2025 |
| F11b | `autoca/cpp_engine/tax_engine.cpp:1763-1765`, `py_verifier_v2.py` (div_share) | Normal income + dividends > ₹50L with Chapter VI-A deductions | Allocates `div_tax` using average slab rate (`normal_tax_after_rebate * div_share / ti_normal`) and reduces non-dividend income first; `spec_tax_at_k` scales special-rate tax proportionally instead of peeling highest-rate special slice first | Confirm exact allocation order (marginal/pro-rata) against official ITD utility (`NEEDS_VERIFICATION`) | First Schedule proviso, Finance Act 2025 |

### 3. Interest u/s 234A / 234B / 234C & 244A

| # | File & Line | Input | Wrong Output | Correct Output / Behavior | Legal Source |
|---|---|---|---|---|---|
| F6 | `autoca/cpp_engine/tax_engine.cpp:1929-1953` | `TY2026-27`, `NEW`, `filing_date="2027-01-02"`, `gross_salary="2000000.00"` (zero TDS/adv tax) | `interest_234b="0.00"`, **`interest_234c="9712.00"`** (includes Q4 due `2027-03-15`!) | Only evaluate s.234C installments whose statutory due date has passed as of `filing_date` (on `2027-01-02`, Q4 `2027-03-15` is NOT due yet) | s.234C(1), Income-tax Act, 1961 |
| F7 | `autoca/cpp_engine/tax_engine.cpp:1896` | `FY2025-26`, `NEW`, `return_type="BELATED"`, `filing_date="2026-07-15"`, `due_date="2026-07-31"`, `gross_salary="2000000.00"` | **`interest_234a="1924.00"`**, `fee_234f="5000.00"` | Zero s.234A interest (and zero s.234F fee) when `filing_date <= due_date`, regardless of `return_type` label (warn on mismatch instead) | s.234A(1) & s.234F |
| F8 | `autoca/cpp_engine/tax_engine.cpp:1929-1934` | `FY2025-26`, `NEW`, `filing_date="2026-07-15"`, `gross_salary="2000000.00"` + `ada_gross_receipts="200000.00"` (zero TDS/adv) | **`interest_234c="2145.00"`** (vs **`"9712.00"`** for salary-only!) | Adding ₹2L of 44ADA grants single-installment `15 Mar` immunity to the entire ₹20L salary; s.234C single-installment proviso applies to presumptive income only (or requires separate allocation) | Proviso to s.234C(1) |
| F12 | `autoca/cpp_engine/tax_engine.cpp:1967` | Belated return with refund filed after `age_ref_year-09-30` | `max128(1, months_delay(...))` still awards minimum 1 month of s.244A interest | If `filing_date >= ref_end`, interest period should be 0 months (or accept explicit `processing_date` instead of hardcoded `Sep 30`) | s.244A(1)(a) |
| F12b | `autoca/cpp_engine/tax_engine.cpp:1931` | Taxpayer with `vda_115bbh` or `dividends` and zero Q1-Q3 advance tax | Excludes `111A/112A/112/115BB/115BBJ` unconditionally (even if realized in Q1) and does NOT exclude dividends | Proviso to s.234C(1) covers unanticipated CG, dividends, and winnings only if tax is paid in remaining installments; VDA omission is `NEEDS_VERIFICATION` | First proviso to s.234C(1) |

### 4. Deductions: s.80D / s.80DD / s.80U

| # | File & Line | Input (FY2025-26, OLD) | Wrong Output | Correct Output | Legal Source |
|---|---|---|---|---|---|
| F3 | `autoca/cpp_engine/tax_engine.cpp:1490,1573,1610,1617`, `autoca/backend/py_verifier_v2.py:604,615-619` | `gross_salary="1550000.00"`, `80U="75000.00"` (normal disability), `80DD="125000.00"` (dependent with severe disability) | `severe_disability=false` → **`150000.00`**; `severe_disability=true` → **`250000.00`** | **`200000.00`** (split into independent flags `80U_severe` and `80DD_severe`) | s.80U & s.80DD |
| F13 | `autoca/cpp_engine/tax_engine.cpp:1596-1598`, `autoca/backend/py_verifier_v2.py:609-610` | `80D="25000.00"` (self), `80D_parents="15000.00"` (parents cap ₹25k), `80D_preventive="5000.00"` | `d_self` capped at `25000.00`; preventive ₹5,000 lost instead of utilizing parents' remaining ₹10,000 headroom | Aggregate ₹5,000 preventive check-up cap spans self/family + parents (`d_par` can absorb unused preventive balance within parents' cap) | s.80D(2)(d) |

### 5. Section 80GG When HRA Is Received

| # | File & Line | Input (FY2025-26, OLD) | Wrong Output | Correct Output | Legal Source |
|---|---|---|---|---|---|
| F4 | `autoca/cpp_engine/tax_engine.cpp:1653`, `autoca/backend/py_verifier_v2.py` (`80GG` check) | `gross_salary="1250000.00"`, `basic_plus_da="600000.00"`, `hra_received="120000.00"`, `rent_paid="0.00"`, `80GG_rent_paid="240000.00"` | `hra_exempt="0.00"`, **`80GG="60000.00"`** | **`80GG="0.00"`** (check `total_hra_received == 0`, not `total_hra_ex == 0`) | s.80GG opening condition (any receipt of HRA bars s.80GG) |

### 6. ITR Form Selection

| # | File & Line | Input | Wrong Output | Correct Output | Legal Source |
|---|---|---|---|---|---|
| F9 | `autoca/cpp_engine/tax_engine.cpp:1981,2004` | `business={fno_turnover="5000000.00", fno_net_profit="0.00"}` | **`ITR-1 (Sahaj)`** | **`ITR-3`** (break-even F&O / regular business still carries business turnover / non-presumptive reporting) | CBDT ITR-1/ITR-3 applicability instructions |
| F9b | `autoca/cpp_engine/tax_engine.cpp:1986-1988` | Pre-set-off LTCG u/s 112A > ₹1.25L reduced to ≤ ₹1.25L by s.54/54F or brought-forward losses | Risk of downgrading to `ITR-1` / `ITR-4` if `cg_ltcg_112a_raw <= 125000` and `cf_out == 0` | Check pre-set-off / pre-exemption LTCG 112A and whether any brought-forward loss was claimed | CBDT Notif 45/2026 / ITR-1 & ITR-4 instructions |

### 7. Tenant Authorization & Security Follow-ups

| # | File & Line | Finding | Risk & Fix | Source / Standard |
|---|---|---|---|---|
| F14 | `autoca/backend/kms_envelope.py:17-58` | `KMS1:` DEK wrapper still uses homemade HMAC-SHA256 keystream (`_etm_wrap`/`_etm_unwrap`), while Phase 4 migrated `store_v3.py` (`ETM1:` → `GCM1:`) | Replace with `AESGCM` (`KMS2:`) keeping `KMS1:` backward-decrypt | OWASP Cryptographic Storage |
| F15 | `autoca/backend/server.py:1807,1888` | Unauthenticated `/api/v2/losses/` and `/api/v2/returns/` routes share a single `ten_local_demo` workspace across anonymous callers | Acceptable strictly for local single-user preview; **disable or isolate per-session before public multi-user launch** | OWASP API1:2023 (BOLA) |
| F16 | `autoca/backend/store_v3.py` (`clients`, `saved_returns`, `ca_tasks`, `loss_ledger_entries`, `billing_orders`, `idempotency_keys`, `audit_events`, `jobs`) | All queries include `WHERE tenant_id = ?` and composite `PRIMARY KEY (tenant_id, id)` | **No cross-tenant leak found** in static review of `store_v3.py` | Verified clean (note: re-verify when migrating SQLite → Postgres RLS in prod) |

---

## Part B: 30 Golden Test Cases (Derive Expected Values from Official ITD Calculator)

All 30 cases below have **expected values intentionally blank (`TBD_ITD`)** — populate them by running each case through the official Income-tax Department tax calculator / e-Filing utility for AY 2026-27 (FY 2025-26) and TY 2026-27 once utility is live.

| ID | Period | Regime | Age / Res | Key Inputs | Legal / Edge Case Verified | Official ITD `total_tax` |
|---|---|---|---|---|---|---|
| G01 | FY2025-26 | NEW | 35 / ROR | Gross salary ₹12,75,000 | Exact ₹12L s.87A boundary (after ₹75k std ded) | `TBD_ITD` |
| G02 | FY2025-26 | NEW | 35 / ROR | Gross salary ₹12,75,010 | s.87A marginal relief ₹10 over ₹12L (s.288A rounding check) | `TBD_ITD` |
| G03 | FY2025-26 | NEW | 35 / ROR | Gross salary ₹12,85,000 | s.87A marginal relief ₹10,000 over ₹12L (pre-cess vs post-cess) | `TBD_ITD` |
| G04 | FY2025-26 | NEW | 35 / ROR | Gross salary ₹13,45,000 | s.87A marginal relief exhaustion crossover (~₹12.70L taxable) | `TBD_ITD` |
| G05 | FY2025-26 | NEW | 35 / ROR | Salary ₹11,75,000 + STCG 111A ₹5,00,000 | Total income > ₹12L denies s.87A completely (Bug 1a) | `TBD_ITD` |
| G06 | FY2025-26 | NEW | 35 / ROR | Salary ₹12,25,000 + STCG 111A ₹60,000 | s.87A MR when normal ≤ ₹12L < TI with special-rate CG (`NEEDS_VERIFICATION`) | `TBD_ITD` |
| G07 | FY2025-26 | NEW | 35 / ROR | Salary ₹10,75,000 + STCG 111A ₹2,00,000 | TI exactly ₹12L: normal rebated, STCG 111A taxed @ 20% | `TBD_ITD` |
| G08 | FY2025-26 | OLD | 35 / ROR | Salary ₹3,50,000 + STCG 111A ₹1,50,000 | Old-regime s.87A against STCG 111A (Bug 2) | `TBD_ITD` |
| G09 | FY2025-26 | OLD | 35 / ROR | Salary ₹3,50,000 + LTCG 112 (no-index) ₹1,50,000 | Old-regime s.87A against LTCG 112 (Bug 2) | `TBD_ITD` |
| G10 | FY2025-26 | OLD | 35 / ROR | Salary ₹3,00,000 + LTCG 112A ₹2,25,000 | s.112A(6) bars s.87A on LTCG 112A even when TI ≤ ₹5L | `TBD_ITD` |
| G11 | FY2025-26 | OLD | 35 / ROR | Salary ₹3,00,000 + VDA 115BBH ₹1,50,000 | Old-regime s.87A vs VDA (`NEEDS_VERIFICATION`, R-LIAB-17) | `TBD_ITD` |
| G12 | FY2025-26 | OLD | 35 / ROR | Salary ₹5,50,010 | Old-regime ₹5L cliff (no marginal relief) | `TBD_ITD` |
| G13 | FY2025-26 | NEW | 35 / NR | Salary ₹12,75,000 | Non-resident denied s.87A rebate | `TBD_ITD` |
| G14 | FY2025-26 | NEW | 35 / NR | LTCG 112A ₹5,25,000 (zero normal income) | NR denied unused basic exemption shift against 112A | `TBD_ITD` |
| G15 | FY2025-26 | OLD | 65 / ROR | FD interest ₹8,00,000 + savings ₹45,000 + 80TTB | Senior citizen slab (₹3L) + s.80TTB ₹50k + no 234B/C | `TBD_ITD` |
| G16 | FY2025-26 | OLD | 82 / ROR | FD interest ₹12,00,000 + 80C ₹1.5L + 80D ₹50k | Super-senior ₹5L basic exemption | `TBD_ITD` |
| G17 | FY2025-26 | OLD | 35 / ROR | Salary ₹15,50,000 + cash 80G ₹2,00,000 | s.80G(5D) total cash disallowance (Bug 3) | `TBD_ITD` |
| G18 | FY2025-26 | OLD | 35 / ROR | Salary ₹15,50,000 + 80G list (₹2k cash, ₹2,001 cash, ₹50k UPI) | s.80G(5D) per-donation boundary | `TBD_ITD` |
| G19 | FY2025-26 | OLD | 35 / ROR | Salary ₹15,50,000 + 80U ₹75k (normal) + 80DD ₹1.25L (severe) | Independent 80U vs 80DD severity flags (F3) | `TBD_ITD` |
| G20 | FY2025-26 | OLD | 35 / ROR | Salary ₹12,50,000 + HRA ₹1.2L (rent ₹0) + 80GG ₹2.4L | s.80GG barred when any HRA received (F4) | `TBD_ITD` |
| G21 | FY2025-26 | NEW | 35 / ROR | Salary ₹12,85,000 + STCG 111A ₹38,00,000 | Surcharge MR `reb_at_k` must be 0 at K=₹50L (Bug 1b) | `TBD_ITD` |
| G22 | FY2025-26 | NEW | 35 / ROR | Salary ₹50,85,000 | Surcharge 10% MR right above ₹50L | `TBD_ITD` |
| G23 | FY2025-26 | NEW | 35 / ROR | Salary ₹1,80,75,000 + LTCG 112A ₹1,01,25,000 | 15% surcharge cap proviso when TI > ₹2Cr | `TBD_ITD` |
| G24 | FY2025-26 | BOTH | 35 / ROR | Salary ₹6,00,75,000 | 25% (NEW) vs 37% (OLD) surcharge top bracket | `TBD_ITD` |
| G25 | FY2025-26 | NEW | 35 / ROR | Salary ₹2,40,75,000 + Dividends ₹30,00,000 | Surcharge 15% cap on dividends + multi-threshold MR (F11) | `TBD_ITD` |
| G26 | FY2025-26 | OLD | 35 / ROR | SOP interest ₹2L + LTCG 112A ₹5,25,000 | HP loss inter-head set-off vs 112A excess u/s 71(3A) (F1) | `TBD_ITD` |
| G27 | FY2025-26 | NEW | 35 / ROR | Regular biz loss ₹3L + Speculative profit ₹5L | Non-spec biz loss vs speculative profit u/s 71(1) (F2) | `TBD_ITD` |
| G28 | FY2025-26 | OLD | 35 / ROR | Salary ₹12L + Agricultural income ₹2,50,000 | Agricultural partial integration (rate-purpose stacking) | `TBD_ITD` |
| G29 | FY2025-26 | NEW | 35 / ROR | Pre-2024 property bought 2010 (₹50L), sold ₹1.2Cr | Grandfathered s.112 (12.5% no-index vs 20% CII=376) | `TBD_ITD` |
| G30 | TY2026-27 | OLD | 35 / ROR | Bengaluru HRA (basic ₹10L, HRA ₹6L, rent ₹7L) + Pre-2024 property sold ₹1.2Cr (bought 2010 ₹50L) | TY2026-27 8-city HRA 50% (Bengaluru) + CII=384 (Notif 85/2026) | `TBD_ITD` |
