# Capital Gains, FIFO Tradebook & Grandfathering Audit (Phase 24)

**Module:** `autoca/backend/importers.py` (`parse_broker_pnl_csv`), `autoca/cpp_engine/tax_engine.cpp`, `autoca/backend/py_verifier_v2.py`.  
**Endpoint:** `POST /api/v2/import/broker-csv`

## Test Evidence (`audit_tax_domains_p24.py` — 200 Cases)

- **Run 1:** `165/200` passed, `35` failed (`BUG-P24-06`: negative `buy_value`/`sell_value`/`qty`/`fmv_2018_total` accepted silently in realized P&L mode, missing `buy_date`/`sell_date` and reversed dates produced zero warnings).
- **Run 3 (post-fix):** **`200/200` passed (`0` failed)**, `p50=1.820 ms`, `p95=2.723 ms`.

| Sub-Slice | Cases | Checks Verified |
| --- | ---: | --- |
| Calendar-month & leap-day holding boundaries | 50 | Listed equity: `2024-02-28 -> 2025-02-28` STCG (`111A`), `2025-03-01` LTCG (`112A`); leap day `2024-02-29 -> 2025-02-28` STCG, `2025-03-01` LTCG; non-equity (`GOLD`): `24` calendar months (`2023-05-10 -> 2025-05-10` STCG, `2025-05-11` LTCG); `DEBT_MF` -> `s.50AA` slab; `CRYPTO` -> `VDA 115BBH`; same-day equity -> `s.43(5)` speculative; `FNO` -> business |
| `s.55(2)(ac)` 31-Jan-2018 grandfathering | 60 | Independent oracle `max(buy_cost, min(FMV_2018, sale_price))` verified across all price orderings for `buy_date = 2018-01-31`, and ignored for `buy_date = 2018-02-01` |
| Raw BUY/SELL FIFO tradebook matching | 45 | Multi-lot FIFO consuming grandfathered 2017 lot (LTCG `112A`) before 2025 lot (STCG `111A`) |
| Adversarial & boundary cases | 45 | Negative `buy_value`, `sell_value`, `quantity`, `fmv_2018_total` rejected (`422`); missing `buy_date`/`sell_date` & reversed dates emit explicit warnings; unmatched SELL emits warning without fabricating zero cost; F&O ICAI turnover verified (`abs(-20k) + abs(+15k) = ₹35,000.00`, net `-₹5,000.00`) |

## Remaining Domain Gaps

- Corporate actions (bonus issues, stock splits, rights, demerger cost apportionment u/s `49(2C)`/`49(2D)`), wash/ESOP perquisite-to-cost tracking, and Schedule FA foreign equity FX conversion (`TTBR`) require external broker/issuer data and CA review.
- `tax_engine.cpp` supports `54`/`54EC`/`54F` exemption caps and pre-23-Jul-2024 immovable property `CII=376` indexation vs `12.5%` no-index comparator (`test_verifier_dual_engine.py` verified, pending CA sign-off).
- Promoter share buyback additional tax under Finance Act 2026 (`TY2026-27`) is NOT modeled.
