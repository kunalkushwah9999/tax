# ITRFORM_SELECT_FY2526 - GAPS

- **G-ITR-01 (H):** Bare CBDT Notification No. 45/2026 Gazette text and official AY2026-27 ITR JSON utility schemas have not been directly opened (`OFFICIAL_SUMMARY_READ` + `SECONDARY_SOURCE`; `RD-ITR-01` and `RD-ITR-02` sit at `NEEDS_VERIFICATION`).
- **G-ITR-02 (M):** Non-individual taxpayers (`HUF`, `FIRM`, `LLP`, `COMPANY`, `AOP`, `BOI`, `TRUST`) returning `ITR-4`/`ITR-5`/`ITR-6`/`ITR-7` fail closed (`UNSUPPORTED_TAXPAYER_TYPE`).
- **G-ITR-03 (M):** `s.115BBDA`/`s.89A`/clubbing of minor income (> Rs 1,500 minor exemption interaction) and revised/updated `ITR-U` (`s.139(8A)`) form selection are outside M1 scope (`s.139(8A)` applies on top of base ITR-1..7).
- **G-ITR-04 (L):** `RETURN_INPUT_V1` v1.0 carries boolean screening flags (`business_income`, `capital_gains`, `vda_income`) without `business_mode` or `ltcg_112a_amount`; `from_return_input` fails closed (`INFORMATION_REQUIRED_FOR_FORM_SELECTION`) when `business_income` or `capital_gains` is set without `context`.
