# SALPERQ_FY2526 - Open Legal Questions for CA Review

- **OQ-PERQ-01: Effective date / applicability of updated meal (`200`) and gift (`15,000`) thresholds.**
  - Context: Web searches referenced higher thresholds under Income-tax Rules 2026 (associated with Income-tax Act 2025 / TY2026-27+). For FY2025-26 / AY2026-27, pack uses historical Rules 1962 values (`50.00/meal`, `5000.00` gift).
  - CA question: Confirm whether Rules 1962 thresholds govern FY2025-26 cleanly or any CBDT notification amended Rule 3(7)(iii)/(iv) for AY2026-27.

- **OQ-PERQ-02: Rule 3(7)(iii) free food/meal vouchers under s.115BAC(1A) NEW regime.**
  - Numbers (`V05`: `200` meals, cost `14000.00`, recovery `1000.00`): Under `meal_exemption_allowed_new=false` (primary), NEW taxable = `"13000.00"`; under alternative canteen reading (`OLD` Rs 50/meal retained), NEW taxable = `"3000.00"`. Pack marks `order_dependent: true` and emits `alternative_total`.
  - CA question: Clarify whether on-premises subsidized canteen food vs paid vouchers differs under s.115BAC(2) for AY2026-27.

- **OQ-PERQ-03: Rule 3(7)(iv) gift threshold `> 5,000` - Whole amount vs Excess taxable.**
  - Numbers (`V09`: `5000.01` non-cash gift): Strict literal Rule 3(7)(iv) reading (`gift_taxable_whole_above_threshold=true`) taxes whole `"5000.01"`; alternative excess-only reading taxes `"0.01"`. Both numbers emitted (`primary="5000.01"`, `alternative_total="0.01"`).

- **OQ-PERQ-04: Sequential attribution of s.17(2)(vii) Rs `7,50,000` ceiling across concurrent employers.**
  - Numbers (`V04`: E1 `5,00,000`, E2 `4,00,000`): Taxpayer taxable excess is `1,50,000.00` invariant of attribution, assigned here to `E2` (`150000.00`). Note employer TDS/Form 16 reporting normally checks per-employer first unless consolidated by taxpayer/employee declaration.
