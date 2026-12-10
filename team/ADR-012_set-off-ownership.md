# ADR-012 — Who sets off what: the stages of the income pipeline

Date: 2026-12-09 (IST). Status: ACCEPTED by the Team Lead (answers DEV-04's question Q-001). Applies to HPOS, CG, PRES, TRADER, SETOFF, DEDVIA, LIABILITY and the ICI. Statute references are from memory and stay `NEEDS_VERIFICATION` until a primary text has been read.

## Context
The statute computes in stages: income head by head; set-off of current-year losses within a head and then between heads; brought-forward losses; gross total income; Chapter VI-A deductions; total income; tax. ICI 0.1.0 can carry signed heads (a negative value is a loss *before* inter-head set-off) and an audit record `set_off{applied, carry_forward_out}`, but nobody owned the step between "signed heads" and `LIABILITY_FY2526`.

## Decision
1. **Head packs** (SALEXEMP, HPOS, CG, PRES/TRADER, other sources) own every set-off whose two sides lie inside their own head: current-year items against each other and, from M2, brought-forward losses of that head. They hand over the head amount after those steps (signed only in the three ICI loss fields) and, separately, any loss that is left over and may be carried forward — in their own `results`, never inside ICI.
2. **Capital gains are one unit.** `CG_FY2526` performs ALL capital-loss handling — current-year and brought-forward — across its buckets (order per ADR-011), because the buckets have different rates and the order changes the tax. It hands over non-negative bucket amounts and `results.loss_remaining` (`STCL`, `LTCL`; non-negative two-decimal strings) for carry-forward. Capital losses never travel inside ICI and are never set off against other heads.
3. **`SETOFF_FY2526` (DEV-03)** owns every set-off BETWEEN heads (current-year inter-head set-off with its limits, unabsorbed depreciation), the regime rules for losses (for example whether a house-property loss may be set off or carried forward under the new regime — a sourced parameter, default per ADR-011), the carry-forward-out arithmetic, and the vocabulary of the names used in `set_off.applied` and `set_off.carry_forward_out`. It is a transformer: ICI document with signed heads → ICI document with non-negative heads plus `set_off.applied` and `set_off.carry_forward_out`. Its own input specification (not ICI) adds `losses_arising` (from CG and the head packs) and, from M2, the brought-forward register.
4. **`DEDVIA_FY2526`** works on the gross total income AFTER set-off. **`LIABILITY_FY2526`** consumes only post-set-off documents: a negative head returns `SCOPE_BLOCKED`, reason `SET_OFF_REQUIRED`.
5. **The order of the pipeline is the statutory order:** head packs → SETOFF → DEDVIA → LIABILITY. Who wires the packs together for a real return (the assembler) is decided in Sprint 2 (DEV-09's harness first, DEV-06's API later). Until then every pack is tested with hand-derived vectors at its own boundary.
6. **Phasing.** M1 handles the current year only. A pack that receives a brought-forward-loss fact it cannot yet handle returns `SCOPE_BLOCKED` with reason `BROUGHT_FORWARD_UNSUPPORTED`; it never ignores it. M2 adds brought-forward losses, each in the place defined above.
7. Where the statute is silent on an order or a reading (for example which income a business loss is set off against first), ADR-011 applies: a parameter, a stated default, warning `ORDER_DEPENDENT`, and a question for the CA.

## Consequences
- ICI 0.1.0 does not change. The vocabulary of set-off names is proposed by DEV-03 and frozen by DEV-04 in 0.1.1 or 0.2.
- DEV-01 (HPOS) emits the signed net per regime and does not decide set-off or lapse. DEV-02 (CG) owns all capital-loss logic and `loss_remaining`. DEV-03 (SETOFF) owns inter-head set-off and carry-forward-out. DEV-04 (LIABILITY) refuses negative heads.
- Reviewers check that no pack performs a step that this ADR gives to another pack.
