# VDA_FY2526 - DECISIONS

- **`D-VDA-01` (Transfer-level non-netting enforced atomically):** Negative transfer margins are floored at `0.00` per transfer before summation (`taxable_gain_i = max(0, consideration_i - cost_i)`), ensuring even opposite-direction trades of the same token never net.
- **`D-VDA-02` (Exclusions fail closed):** Non-INR currencies fail closed (`FOREIGN_CURRENCY_NOT_MODELLED`), and non-transfer VDA types (`MINING`, `STAKING`, `AIRDROP`, `GIFT_RECEIPT`, `HARD_FORK`) fail closed (`VDA_NON_TRANSFER_NOT_MODELLED`) rather than guessing `s.56(2)(x)` vs nil-cost treatment.
- **`D-VDA-03` (`VDA_115BBH` placed identically in `NEW`/`OLD` DUAL ICI):** Follows `ICI 0.1.1 PC-14` (`dual_invariant_special_buckets`).
- **`D-VDA-04` (No fake `ORDER_DEPENDENT` ambiguity):** Because `s.115BBH` statutory disallowance of expenses and losses is explicit in law (`OFFICIAL_SUMMARY_READ`), the pack does not emit spurious `ORDER_DEPENDENT` readings unless a buy-side fee question requires CA input (captured honestly in `OPEN_QUESTIONS.md`).
