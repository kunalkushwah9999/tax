# VDA_FY2526 - GAPS

- `G-VDA-01` (**H**): Bare-Act PDFs of `s.115BBH` and `s.194S` were not directly opened (`OFFICIAL_SUMMARY_READ` for `s.115BBH`, `SECONDARY_SOURCE` for `s.194S` and `ITA_2025` table citations). Needs CA review.
- `G-VDA-02` (**H**): `RETURN_INPUT_V1` v1.0 carries only `screening.vda_income: bool` without an itemized VDA exchange statement schema (`VDA_LEDGER_MISSING`).
- `G-VDA-03` (**M**): Foreign currency (`USD`/`USDT`/`EUR`) conversion (`Rule 115` TT buying rate) is excluded; caller must provide pre-converted INR figures.
- `G-VDA-04` (**M**): Non-transfer VDA acquisitions/events (`MINING`, `STAKING`, `AIRDROP`, `GIFT_RECEIPT`, `HARD_FORK`) are rejected (`VDA_NON_TRANSFER_NOT_MODELLED`).
- `G-VDA-05` (**M**): Whether buy-side brokerage/GST directly incurred to acquire a VDA forms part of `cost_of_acquisition` must be determined upstream before supplying `cost_of_acquisition` (`OQ-VDA-01`).
- `G-VDA-06` (**L**): `qa/namespaces.json` on `origin/main` predates `VDA_FY2526`.
