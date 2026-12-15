# ICI 0.1.1 Gaps

## High
- **G-ICI11-01:** `ICI_0_1_1` preserves compatibility for `0.1.0` downstream consumers (`DEDVIA_FY2526`, `SETOFF_FY2526`, `HPOS_FY2526`, `LIABILITY_FY2526`) via fail-closed `downgrade_to_0_1()`, meaning non-zero `0.1.1`-only features (`loss_remaining`, `STCG_NORMAL`, `ONLINE_GAMES_115BBJ`, `business_profession.flags`) currently require updating downstream packs or fail with `LOSSY_DOWNGRADE` until `S2`/`S3` consume `0.1.1` natively.

## Medium
- **G-ICI11-02:** Multi-producer `business_profession.sources[]` (`PC-01`) and presumptive turnover fields (`PC-09`) are intentionally deferred to `ICI 0.2` (`OQ-ICI11-01`).
- **G-ICI11-03:** Statutory rules behind `BELATED` old-regime availability (`139(4)` + `115BAC(1A)`) and `115BBJ` no-set-off treatment remain `NEEDS_VERIFICATION` pending independent CA statute review.

## Low
- **G-ICI11-04:** `test_frozen_ici_0_1_repo_interop` tests live compatibility against sibling `rulepacks/_contracts/ICI_0_1/` when inside the repo and skips gracefully inside isolated mutation temp copies.
