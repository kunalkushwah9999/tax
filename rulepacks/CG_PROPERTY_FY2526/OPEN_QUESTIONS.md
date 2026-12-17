# OPEN QUESTIONS - CG_PROPERTY_FY2526

Status: **OPEN** (no CA has reviewed or answered; nothing here is approved).

## OQ-CGP-01 (`RD-CGP-01`) - Pre-23-July-2024 Property Option Output Choice

**Question for the CA.** Under Finance (No. 2) Act, 2024 (second proviso to s.112(1)(a)), a resident individual transferring `LAND_BUILDING` acquired before `2024-07-23` pays the lower of 12.5% without indexation (`LTCG_112_NO_INDEX`) or 20% with indexation (`LTCG_112_INDEXED_OPTION`).
Example (`PV-10`): Sale Rs `1,00,00,000.00`, bought `2010-06-01` (CII `167`) for Rs `30,00,000.00`, sold `2025-07-01` (CII `376`).
- Option A (`NO_INDEX_12_5`): gain = Rs `70,00,000.00`, tax @ 12.5% = Rs `8,75,000.00`.
- Option B (`INDEXED_20`): indexed cost = `30,00,000 * 376 / 167 = Rs 67,54,491.02`, gain = Rs `32,45,508.98`, tax @ 20% = Rs `6,49,101.80`.
- Default (`LOWER_TAX_AUTO`): selects `LTCG_112_INDEXED_OPTION` (`Rs 32,45,508.98`), emitting `ORDER_DEPENDENT` and `alternative_total = "7000000.00"`.

## OQ-CGP-02 (`RD-CGP-02`) - Proviso When Unindexed Gain > 0 But Indexed Gain < 0

**Question for the CA.** Example (`PV-15`): Sale Rs `50,00,000.00`, bought `2015-05-01` (CII `254`) for Rs `40,00,000.00`, sold `2025-07-01` (CII `376`): unindexed gain = `+Rs 10,00,000.00` (tax Rs `1,25,000.00`), indexed cost = `40,00,000 * 376 / 254 = Rs 59,21,259.84`, raw indexed gain = `-Rs 9,21,259.84` (tax `0.00`).
- Default (`FLOORED_ZERO_TAX_CAP`): emits `LTCG_112_INDEXED_OPTION = "0.00"`, `carried_forward_loss.LTCL = "0.00"`.
- Alternative (`ALLOW_INDEXED_LOSS`): emits `carried_forward_loss.LTCL = "921259.84"`.

## OQ-CGP-03 (`RD-CGP-03`) - Leap-Year 24-Month vs 730-Day Boundary

**Question for the CA.** Example (`PV-18`): `2023-05-10 -> 2025-05-10` is `731` days (> 730) yet 24 calendar months. Default `CALENDAR_MONTHS` treats as `SHORT`; alternative `EXACT_DAYS_730` treats as `LONG`.
