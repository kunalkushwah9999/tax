# OPEN QUESTIONS - CG_FY2526

Status: **OPEN** (no CA has reviewed or answered; nothing here is approved).

## OQ-CG-01 (`RD-CG-01`) - Intra-Head Loss Set-Off Order Across Differently Taxed Buckets

**Question for the CA.** Under s.70(2) and s.70(3), statute permits STCL to set off against STCG and LTCG, and LTCL against LTCG, without mandating an inter-bucket priority order.
Example (`CG-15`): `LTCG_112_NO_INDEX = Rs 1,00,000.00` (12.5% from rupee 1), `LTCG_112A = Rs 1,00,000.00` (exempt up to Rs 1,25,000), and `LTCL = Rs 1,00,000.00` (from `LTCG_112_INDEXED_OPTION`).

- Default `ASSESSEE_BENEFICIAL`: `LTCL` absorbs `LTCG_112_NO_INDEX` -> `0.00`; `LTCG_112A` is absorbed by Rs 1,25,000 exemption -> **`net_taxable_total = Rs 0.00`**.
- Alternative `REVERSE_BUCKET_ORDER`: `LTCL` absorbs `LTCG_112A` -> `0.00`; `LTCG_112_NO_INDEX` remains **`net_taxable_total = Rs 1,00,000.00`**.

| Metric (`CG-15`) | Default (`ASSESSEE_BENEFICIAL`) | Alternative (`REVERSE_BUCKET_ORDER`) |
|---|---|---|
| `net_taxable_total` | **Rs 0.00** | **Rs 1,00,000.00** |

---

## OQ-CG-02 (`RD-CG-02`) - Does s.70 Loss Set-Off Happen Before or After the s.112A Rs 1,25,000 Exemption?

**Question for the CA.** Official ITR-2 Schedule CG / CYLA deducts current-year losses against gross `LTCG_112A` first, applying the Rs 1,25,000 exemption only to remaining 112A gain (`LOSS_BEFORE_112A_EXEMPTION`). An assessee-favourable reading applies the Rs 1,25,000 exemption first so losses are preserved for carry-forward (`EXEMPTION_112A_BEFORE_LOSS`).
Example (`CG-17`): `LTCG_112A = Rs 1,00,000.00`, `LTCL = Rs 1,00,000.00`.

| Metric (`CG-17`) | Default (`LOSS_BEFORE_112A_EXEMPTION`) | Alternative (`EXEMPTION_112A_BEFORE_LOSS`) |
|---|---|---|
| `net_taxable_total` | **Rs 0.00** | **Rs 0.00** |
| `carried_forward_loss.LTCL` | **Rs 0.00** | **Rs 1,00,000.00** |

Example 2 (`CG-18`): `LTCG_112A = Rs 2,00,000.00`, `LTCL = Rs 1,00,000.00`: default leaves `CF = Rs 0.00`, alternative preserves **`CF = Rs 25,000.00`**!

---

## OQ-CG-03 (`RD-CG-03`) - Acquisition STT Unspecified on Long-Term `LISTED_EQUITY`

**Question for the CA.** Under s.112A(1)(iii)(a), listed equity shares require STT paid on *both* acquisition and transfer (subject to Notification 60/2018). When an upstream schedule (such as `LOTMATCH`) supplies `stt_paid: true` without `stt_paid_on_acquisition`, should we classify under `LTCG_112A` (default `ASSUME_ELIGIBLE_112A`) or `LTCG_112_NO_INDEX` (`CONSERVATIVE_112_NO_INDEX`)?
Example (`CG-20`): `LTCG` on listed equity = `Rs 2,00,000.00`.

| Metric (`CG-20`) | Default (`ASSUME_ELIGIBLE_112A`) | Alternative (`CONSERVATIVE_112_NO_INDEX`) |
|---|---|---|
| `net_taxable_total` | **Rs 75,000.00** (`LTCG_112A`) | **Rs 2,00,000.00** (`LTCG_112_NO_INDEX`) |

---

## OQ-CG-04 (`RD-CG-04`) - Leap-Year Holding Boundary (`CALENDAR_MONTHS` vs `EXACT_DAYS_365_730`)

**Question for the CA.** Example (`CG-25`): `UNLISTED_SHARES` bought `2023-05-10`, sold `2025-05-10` (`731` days, 24 calendar months), gain `Rs 50,000.00`.
- Default `CALENDAR_MONTHS`: `SHORT` -> **`STCG_NORMAL = Rs 50,000.00`** (slab rates).
- Alternative `EXACT_DAYS_365_730`: `LONG` -> **`LTCG_112_NO_INDEX = Rs 50,000.00`** (12.5%).
