# TaxDesk Parameter Reading-Level Audit (`PARAM_LEVELS.md`)

Generated offline by `docs/ca_review/make_param_levels.py` (WP B00).
Independent CA sign-offs remain `0/30` golden and `0/12` ITR-form; status `DRAFT_UNAPPROVED`.

## Summary Histogram

| Reading level | Count |
|---|---|
| `PRIMARY_TEXT_READ` | 26 |
| `EXCERPT` | 0 |
| `SECONDARY_SOURCE` | 93 |
| `OFFICIAL_SUMMARY_READ` | 136 |
| `MEMORY_ONLY` | 76 |
| `NEEDS_VERIFICATION` | 38 |
| **TOTAL** | **369** |

## Parameter Detail

| Pack | Parameter ID | Reading Level | Citation / Source |
|---|---|---|---|
| `AGRI_FY2526` | `L_AGRI_TRIGGER` | `OFFICIAL_SUMMARY_READ` | Finance Act First Sched. |
| `AGRI_FY2526` | `L_BASIC_EXEMPTION_NEW` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) FA 2025 |
| `AGRI_FY2526` | `L_BASIC_EXEMPTION_OLD` | `OFFICIAL_SUMMARY_READ` | FA First Sched. Para A |
| `AGRI_FY2526` | `L_SLABS_NEW` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) FA 2025 |
| `AGRI_FY2526` | `L_SLABS_OLD` | `OFFICIAL_SUMMARY_READ` | FA First Sched. Para A |
| `AMT_FY2526` | `L_AMT_RATE` | `SECONDARY_SOURCE` | s.115JC(1) |
| `AMT_FY2526` | `L_AMT_THRESHOLD` | `SECONDARY_SOURCE` | s.115JEE(2) |
| `ARREARS_FY2526` | `L_FORM10E_REQUIRED` | `SECONDARY_SOURCE` | s.89 r/w Rule 21A |
| `BFCL_FY2526` | `L_BFCL_CARRY_FORWARD_YEARS` | `OFFICIAL_SUMMARY_READ` | s.74(2) |
| `BFCL_FY2526` | `L_BFCL_LTCL_TARGET_BUCKETS` | `OFFICIAL_SUMMARY_READ` | s.74(1)(b) |
| `BFCL_FY2526` | `L_BFCL_NO_SETOFF_BUCKETS` | `OFFICIAL_SUMMARY_READ` | s.115BBH(2) |
| `BFCL_FY2526` | `L_BFCL_REQUIRES_TIMELY_RETURN` | `OFFICIAL_SUMMARY_READ` | s.80 read with s.139(1) & s.139(3) |
| `BFCL_FY2526` | `L_BFCL_STCL_TARGET_BUCKETS` | `OFFICIAL_SUMMARY_READ` | s.74(1)(a) |
| `BFCL_FY2526` | `P_ALLOWED_RESIDENCIES` | `MEMORY_ONLY` | s.6 |
| `BFCL_FY2526` | `P_ALLOWED_TAXPAYER_TYPES` | `MEMORY_ONLY` | s.2(31) |
| `BFCL_FY2526` | `P_BUCKET_ORDERS` | `NEEDS_VERIFICATION` | s.74 / ss.111A, 112, 112A |
| `BFCL_FY2526` | `P_CURRENT_ASSESSMENT_YEAR` | `MEMORY_ONLY` | s.2(9) for PY FY2025-26 |
| `BFCL_FY2526` | `P_EXPECTED_ACT` | `MEMORY_ONLY` | Income-tax Act, 1961 |
| `BFCL_FY2526` | `P_EXPECTED_PERIOD` | `MEMORY_ONLY` | s.2(34) / AY 2026-27 |
| `BFCL_FY2526` | `P_MAX_ABS_AMOUNT` | `MEMORY_ONLY` | Product Policy |
| `BFCL_FY2526` | `P_MAX_DIGIT_CHARS` | `MEMORY_ONLY` | Product Policy |
| `BFCL_FY2526` | `P_MAX_INPUT_BYTES` | `MEMORY_ONLY` | Product Policy |
| `BFCL_FY2526` | `P_MAX_JSON_DEPTH` | `MEMORY_ONLY` | Product Policy |
| `BFCL_FY2526` | `P_MAX_LOTS` | `MEMORY_ONLY` | Product Policy |
| `BFCL_FY2526` | `P_MONEY_QUANTUM` | `MEMORY_ONLY` | Product Policy |
| `BFCL_FY2526` | `P_MONEY_ROUNDING` | `MEMORY_ONLY` | Product Policy |
| `BFCL_FY2526` | `RD-BFCL-01` | `MEMORY_ONLY` | s.80 / s.139(1) / s.139(4) / s.119(2)(b) |
| `BFCL_FY2526` | `RD-BFCL-02` | `NEEDS_VERIFICATION` | s.74(1) / ss.111A, 112, 112A |
| `BFCL_FY2526` | `RD-BFCL-03` | `NEEDS_VERIFICATION` | s.74(1)(a)-(b) |
| `BUSINESS_BP_FY2526` | `L_40A3_CASH_CAP` | `SECONDARY_SOURCE` | s.40A(3) |
| `BUSINESS_BP_FY2526` | `L_44AB_TURNOVER` | `OFFICIAL_SUMMARY_READ` | s.44AB(a) |
| `CG_EXEMPT_FY2526` | `L_54EC_MAX_CAP` | `OFFICIAL_SUMMARY_READ` | s.54EC(1) second proviso |
| `CG_EXEMPT_FY2526` | `L_54EC_WINDOW_MONTHS` | `OFFICIAL_SUMMARY_READ` | s.54EC(1) |
| `CG_EXEMPT_FY2526` | `L_54F_MAX_COST_CAP` | `OFFICIAL_SUMMARY_READ` | s.54F(1) proviso (Finance Act 2023) |
| `CG_EXEMPT_FY2526` | `L_54_MAX_COST_CAP` | `SECONDARY_SOURCE` | s.54(1) proviso (Finance Act 2023) |
| `CG_EXEMPT_FY2526` | `L_54_TWO_HOUSE_GAIN_CAP` | `SECONDARY_SOURCE` | s.54(1) first proviso |
| `CG_EXEMPT_FY2526` | `L_CONSTRUCT_AFTER_MONTHS` | `SECONDARY_SOURCE` | ss.54(1), 54F(1) |
| `CG_EXEMPT_FY2526` | `L_PURCHASE_AFTER_MONTHS` | `OFFICIAL_SUMMARY_READ` | ss.54(1), 54F(1), 54B(1) |
| `CG_EXEMPT_FY2526` | `L_PURCHASE_BEFORE_MONTHS` | `SECONDARY_SOURCE` | ss.54(1), 54F(1) |
| `CG_EXEMPT_FY2526` | `L_SECTION_ELIGIBLE_BUCKETS` | `OFFICIAL_SUMMARY_READ` | ss.54, 54F, 54EC, 54B |
| `CG_EXEMPT_FY2526` | `L_SUPPORTED_SECTIONS` | `OFFICIAL_SUMMARY_READ` | ss.54, 54F, 54EC, 54B |
| `CG_EXEMPT_FY2526` | `P_ALLOWED_RESIDENCIES` | `MEMORY_ONLY` | s.6 |
| `CG_EXEMPT_FY2526` | `P_ALLOWED_TAXPAYER_TYPES` | `MEMORY_ONLY` | s.2(31) |
| `CG_EXEMPT_FY2526` | `P_EXPECTED_ACT` | `MEMORY_ONLY` | Income-tax Act, 1961 |
| `CG_EXEMPT_FY2526` | `P_EXPECTED_PERIOD` | `MEMORY_ONLY` | s.2(34) |
| `CG_EXEMPT_FY2526` | `P_FY_END` | `NEEDS_VERIFICATION` | s.3 |
| `CG_EXEMPT_FY2526` | `P_FY_START` | `NEEDS_VERIFICATION` | s.3 |
| `CG_EXEMPT_FY2526` | `P_MAX_ABS_AMOUNT` | `MEMORY_ONLY` | Product Policy |
| `CG_EXEMPT_FY2526` | `P_MAX_CLAIMS` | `MEMORY_ONLY` | Product Policy |
| `CG_EXEMPT_FY2526` | `P_MAX_DIGIT_CHARS` | `MEMORY_ONLY` | Product Policy |
| `CG_EXEMPT_FY2526` | `P_MAX_INPUT_BYTES` | `MEMORY_ONLY` | Product Policy |
| `CG_EXEMPT_FY2526` | `P_MAX_JSON_DEPTH` | `MEMORY_ONLY` | Product Policy |
| `CG_EXEMPT_FY2526` | `P_MONEY_QUANTUM` | `MEMORY_ONLY` | Product Policy |
| `CG_EXEMPT_FY2526` | `P_MONEY_ROUNDING` | `MEMORY_ONLY` | Product Policy |
| `CG_EXEMPT_FY2526` | `RD-CGX-01` | `NEEDS_VERIFICATION` | ss.54(1), 54F(1) construction timing |
| `CG_EXEMPT_FY2526` | `RD-CGX-02` | `NEEDS_VERIFICATION` | s.54EC(1) aggregate Rs 50L cap allocation |
| `CG_FY2526` | `L_111A_ELIGIBLE_CLASSES` | `OFFICIAL_SUMMARY_READ` | s.111A(1) |
| `CG_FY2526` | `L_112A_ACQ_STT_REQUIRED_CLASSES` | `OFFICIAL_SUMMARY_READ` | s.112A(1)(iii)(a) read with Notification 60/2018 |
| `CG_FY2526` | `L_112A_ELIGIBLE_CLASSES` | `OFFICIAL_SUMMARY_READ` | s.112A(1) |
| `CG_FY2526` | `L_112A_EXEMPTION_LIMIT` | `OFFICIAL_SUMMARY_READ` | s.112A(2) proviso (Finance (No. 2) Act, 2024) |
| `CG_FY2526` | `L_DEEMED_SHORT_50AA_CLASSES` | `OFFICIAL_SUMMARY_READ` | s.50AA |
| `CG_FY2526` | `L_HOLDING_DAYS_THRESHOLD_ALT` | `NEEDS_VERIFICATION` | s.2(42A) day-count reading |
| `CG_FY2526` | `L_HOLDING_MONTHS_EQUITY_MF_UNITS` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso |
| `CG_FY2526` | `L_HOLDING_MONTHS_LISTED_EQUITY` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso (Finance (No. 2) Act, 2024) |
| `CG_FY2526` | `L_HOLDING_MONTHS_LISTED_OTHER_SECURITY` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso |
| `CG_FY2526` | `L_HOLDING_MONTHS_LISTED_UNITS` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso |
| `CG_FY2526` | `L_HOLDING_MONTHS_OTHER_ASSET` | `OFFICIAL_SUMMARY_READ` | s.2(42A) (Finance (No. 2) Act, 2024) |
| `CG_FY2526` | `L_HOLDING_MONTHS_OTHER_UNITS_24M` | `NEEDS_VERIFICATION` | s.2(42A) (Finance (No. 2) Act, 2024) |
| `CG_FY2526` | `L_HOLDING_MONTHS_SPECIFIED_MF_50AA` | `OFFICIAL_SUMMARY_READ` | s.50AA |
| `CG_FY2526` | `L_HOLDING_MONTHS_UNLISTED_SHARES` | `OFFICIAL_SUMMARY_READ` | s.2(42A) (Finance (No. 2) Act, 2024) |
| `CG_FY2526` | `L_LTCG_112A_RATE` | `OFFICIAL_SUMMARY_READ` | s.112A |
| `CG_FY2526` | `L_LTCG_112_INDEXED_OPTION_RATE` | `OFFICIAL_SUMMARY_READ` | s.112(1)(a) second proviso |
| `CG_FY2526` | `L_LTCG_112_NO_INDEX_RATE` | `OFFICIAL_SUMMARY_READ` | s.112 |
| `CG_FY2526` | `L_LTCL_ALLOWED_TARGET_BUCKETS` | `SECONDARY_SOURCE` | s.70(3) |
| `CG_FY2526` | `L_RATE_CUTOFF_DATE_2024` | `OFFICIAL_SUMMARY_READ` | Finance (No. 2) Act, 2024 effective date |
| `CG_FY2526` | `L_STCG_111A_RATE` | `OFFICIAL_SUMMARY_READ` | s.111A |
| `CG_FY2526` | `L_STCL_ALLOWED_TARGET_BUCKETS` | `SECONDARY_SOURCE` | s.70(2) |
| `CG_FY2526` | `RD-CG-01` | `NEEDS_VERIFICATION` | s.70(2), s.70(3) |
| `CG_FY2526` | `RD-CG-02` | `NEEDS_VERIFICATION` | s.70 read with s.112A(2) and ITR Schedule CG |
| `CG_FY2526` | `RD-CG-03` | `NEEDS_VERIFICATION` | s.112A(1)(iii)(a) |
| `CG_FY2526` | `RD-CG-04` | `NEEDS_VERIFICATION` | s.2(42A) |
| `CG_PROPERTY_FY2526` | `L_50C_TOLERANCE_PERCENT` | `SECONDARY_SOURCE` | s.50C(1) third proviso |
| `CG_PROPERTY_FY2526` | `L_BASE_DATE` | `OFFICIAL_SUMMARY_READ` | s.55(2)(b)(i) and proviso |
| `CG_PROPERTY_FY2526` | `L_BASE_FY` | `OFFICIAL_SUMMARY_READ` | s.48 Explanation (iii) read with s.55(2)(b) |
| `CG_PROPERTY_FY2526` | `L_CII_TABLE` | `OFFICIAL_SUMMARY_READ` | s.48 Explanation (v); CBDT Notification No. 70/2025 (FY2025-26 = 376) |
| `CG_PROPERTY_FY2526` | `L_HOLDING_DAYS_THRESHOLD_ALT` | `NEEDS_VERIFICATION` | s.2(42A) day-count reading |
| `CG_PROPERTY_FY2526` | `L_HOLDING_MONTHS_PROPERTY` | `OFFICIAL_SUMMARY_READ` | s.2(42A) (Finance (No. 2) Act, 2024) |
| `CG_PROPERTY_FY2526` | `L_PROPERTY_OPTION_CUTOFF_ACQ_DATE` | `SECONDARY_SOURCE` | s.112(1)(a) second proviso (Finance (No. 2) Act, 2024) |
| `CG_PROPERTY_FY2526` | `L_RATE_112_INDEXED` | `SECONDARY_SOURCE` | s.112(1)(a) second proviso |
| `CG_PROPERTY_FY2526` | `L_RATE_112_NO_INDEX` | `OFFICIAL_SUMMARY_READ` | s.112(1)(a) |
| `CG_PROPERTY_FY2526` | `RD-CGP-01` | `NEEDS_VERIFICATION` | s.112(1)(a) second proviso |
| `CG_PROPERTY_FY2526` | `RD-CGP-02` | `NEEDS_VERIFICATION` | s.112(1)(a) second proviso vs s.48 |
| `CG_PROPERTY_FY2526` | `RD-CGP-03` | `NEEDS_VERIFICATION` | s.2(42A) |
| `CHECKLIST_FY2526` | `P_ORDER` | `MEMORY_ONLY` | SRC_POLICY |
| `CLUBBING_FY2526` | `L_S10_32_PER_CHILD` | `SECONDARY_SOURCE` | s.10(32) |
| `COMPLIANCE_FY2526` | `L_234A_MONTHLY_RATE` | `OFFICIAL_SUMMARY_READ` | s.234A(1) |
| `COMPLIANCE_FY2526` | `L_234B_MONTHLY_RATE` | `OFFICIAL_SUMMARY_READ` | s.234B(1) |
| `COMPLIANCE_FY2526` | `L_234B_SAFE_THRESHOLD_RATIO` | `OFFICIAL_SUMMARY_READ` | s.234B(1) |
| `COMPLIANCE_FY2526` | `L_234C_MONTHLY_RATE` | `OFFICIAL_SUMMARY_READ` | s.234C(1) |
| `COMPLIANCE_FY2526` | `L_234C_SCHEDULE_PRESUMPTIVE` | `OFFICIAL_SUMMARY_READ` | s.211(1)(b) / s.44AD / s.44ADA |
| `COMPLIANCE_FY2526` | `L_234C_SCHEDULE_STANDARD` | `OFFICIAL_SUMMARY_READ` | s.211(1)(a) & s.234C(1) provisos |
| `COMPLIANCE_FY2526` | `L_234F_FEE_HIGH_AMOUNT` | `OFFICIAL_SUMMARY_READ` | s.234F |
| `COMPLIANCE_FY2526` | `L_234F_FEE_LOW_AMOUNT` | `OFFICIAL_SUMMARY_READ` | s.234F proviso |
| `COMPLIANCE_FY2526` | `L_234F_FEE_LOW_INCOME_LIMIT` | `OFFICIAL_SUMMARY_READ` | s.234F proviso |
| `COMPLIANCE_FY2526` | `L_244A_MIN_REFUND_RATIO` | `OFFICIAL_SUMMARY_READ` | s.244A(1)(a) proviso |
| `COMPLIANCE_FY2526` | `L_244A_MONTHLY_RATE` | `OFFICIAL_SUMMARY_READ` | s.244A(1)(a) |
| `COMPLIANCE_FY2526` | `L_ADVANCE_TAX_MIN_LIABILITY` | `OFFICIAL_SUMMARY_READ` | s.208 |
| `COMPLIANCE_FY2526` | `L_AY_START_DATE` | `OFFICIAL_SUMMARY_READ` | s.234B(1) / s.244A(1)(a) |
| `COMPLIANCE_FY2526` | `L_BASIC_EXEMPTION_BY_REGIME_AGE` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) / s.139(1) |
| `COMPLIANCE_FY2526` | `L_FY_END_DATE` | `OFFICIAL_SUMMARY_READ` | s.211 / s.234B |
| `COMPLIANCE_FY2526` | `L_RULE_119A_BASE_STEP` | `OFFICIAL_SUMMARY_READ` | Rule 119A(b) |
| `COMPLIANCE_FY2526` | `P_ALLOWED_REGIMES` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) / regular |
| `COMPLIANCE_FY2526` | `P_EXPECTED_ACT` | `OFFICIAL_SUMMARY_READ` | Income-tax Act, 1961 |
| `COMPLIANCE_FY2526` | `P_EXPECTED_PERIOD` | `OFFICIAL_SUMMARY_READ` | s.2(34) |
| `COMPLIANCE_FY2526` | `P_MAX_ABS_AMOUNT` | `OFFICIAL_SUMMARY_READ` | Product Policy |
| `COMPLIANCE_FY2526` | `P_MAX_DIGIT_CHARS` | `OFFICIAL_SUMMARY_READ` | Input guard |
| `COMPLIANCE_FY2526` | `P_MAX_INPUT_BYTES` | `OFFICIAL_SUMMARY_READ` | Input guard |
| `COMPLIANCE_FY2526` | `P_MAX_JSON_DEPTH` | `OFFICIAL_SUMMARY_READ` | Input guard |
| `COMPLIANCE_FY2526` | `P_MONEY_QUANTUM` | `OFFICIAL_SUMMARY_READ` | Product Policy |
| `COMPLIANCE_FY2526` | `RD-COMP-01` | `NEEDS_VERIFICATION` | s.234A(1) Explanation vs SC Prannoy Roy |
| `COMPLIANCE_FY2526` | `RD-COMP-02` | `NEEDS_VERIFICATION` | s.234F read with s.139(1) |
| `DOCCHK_FY2526` | `P_CHECK_MODE` | `MEMORY_ONLY` | SRC_POLICY |
| `DOCS_CANON_FY2526` | `P_STATUSES` | `MEMORY_ONLY` | SRC_POLICY |
| `ESOP_RSU_FY2526` | `L_112A_EXEMPT_THRESHOLD` | `SECONDARY_SOURCE` | s.112A(2)(a) |
| `ESOP_RSU_FY2526` | `L_ALLOW_INTRA_LOSS_SETOFF` | `SECONDARY_SOURCE` | s.70(2) / s.70(3) |
| `ESOP_RSU_FY2526` | `L_HOLDING_MONTHS_LISTED_INDIA` | `OFFICIAL_SUMMARY_READ` | s.2(42A) |
| `ESOP_RSU_FY2526` | `L_HOLDING_MONTHS_UNLISTED_OR_FOREIGN` | `OFFICIAL_SUMMARY_READ` | s.2(42A) (post Finance (No. 2) Act 2024) |
| `ESOP_RSU_FY2526` | `L_STARTUP_DEFERRAL_SUPPORTED` | `SECONDARY_SOURCE` | s.17(2)(vi) proviso / s.192(1C) / s.80-IAC |
| `ESOP_RSU_FY2526` | `P_ALLOWED_RESIDENCIES` | `MEMORY_ONLY` | s.6 |
| `ESOP_RSU_FY2526` | `P_ALLOWED_TAXPAYER_TYPES` | `MEMORY_ONLY` | s.17(2)(vi) / s.2(31) |
| `ESOP_RSU_FY2526` | `P_EXPECTED_ACT` | `MEMORY_ONLY` | Income-tax Act, 1961 |
| `ESOP_RSU_FY2526` | `P_EXPECTED_PERIOD` | `MEMORY_ONLY` | s.2(34) |
| `ESOP_RSU_FY2526` | `P_FY_END` | `NEEDS_VERIFICATION` | s.3 |
| `ESOP_RSU_FY2526` | `P_FY_START` | `NEEDS_VERIFICATION` | s.3 |
| `ESOP_RSU_FY2526` | `P_MAX_ABS_AMOUNT` | `MEMORY_ONLY` | Product Policy |
| `ESOP_RSU_FY2526` | `P_MAX_DIGIT_CHARS` | `MEMORY_ONLY` | Product Policy |
| `ESOP_RSU_FY2526` | `P_MAX_INPUT_BYTES` | `MEMORY_ONLY` | Product Policy |
| `ESOP_RSU_FY2526` | `P_MAX_JSON_DEPTH` | `MEMORY_ONLY` | Product Policy |
| `ESOP_RSU_FY2526` | `P_MAX_ROWS` | `MEMORY_ONLY` | Product Policy |
| `ESOP_RSU_FY2526` | `P_MONEY_QUANTUM` | `MEMORY_ONLY` | Product Policy |
| `ESOP_RSU_FY2526` | `P_MONEY_ROUNDING` | `MEMORY_ONLY` | Product Policy |
| `ESOP_RSU_FY2526` | `P_REQUIRED_CURRENCY` | `MEMORY_ONLY` | Rule 115 (external SBI TTBR conversion) |
| `ESOP_RSU_FY2526` | `RD-ESOP-01` | `NEEDS_VERIFICATION` | s.2(42A) / General Clauses Act s.3(35) |
| `ESOP_RSU_FY2526` | `RD-ESOP-02` | `NEEDS_VERIFICATION` | s.49(2AA) r.w. s.17(2)(vi) |
| `FOREIGN_FY2526` | `L_FORM67_MANDATORY` | `OFFICIAL_SUMMARY_READ` | Rule 128(8)-(9) |
| `FOREIGN_FY2526` | `L_NR_FTC_ALLOWED` | `OFFICIAL_SUMMARY_READ` | ss.90/91 r/w Rule 128(1) |
| `FOREIGN_FY2526` | `L_RULE128_CAP_MODE` | `OFFICIAL_SUMMARY_READ` | ss.90/91 r/w Rule 128 |
| `ITRFORM_SELECT_FY2526` | `parameters.L_44ADA_MAX_RECEIPTS_DIGITAL` | `OFFICIAL_SUMMARY_READ` | s.44ADA(1) Proviso |
| `ITRFORM_SELECT_FY2526` | `parameters.L_44ADA_MAX_RECEIPTS_STD` | `OFFICIAL_SUMMARY_READ` | s.44ADA(1) |
| `ITRFORM_SELECT_FY2526` | `parameters.L_44AD_MAX_TURNOVER_DIGITAL` | `OFFICIAL_SUMMARY_READ` | s.44AD Expl.(b) Proviso |
| `ITRFORM_SELECT_FY2526` | `parameters.L_44AD_MAX_TURNOVER_STD` | `OFFICIAL_SUMMARY_READ` | s.44AD Expl.(b) |
| `ITRFORM_SELECT_FY2526` | `parameters.L_44AE_MAX_CARRIAGES` | `OFFICIAL_SUMMARY_READ` | s.44AE(1) |
| `ITRFORM_SELECT_FY2526` | `parameters.L_ITR1_4_MAX_112A_LTCG` | `OFFICIAL_SUMMARY_READ` | Rule 12(1)(a)/(ca) Proviso & s.112A |
| `ITRFORM_SELECT_FY2526` | `parameters.L_ITR1_4_MAX_AGRO_INCOME` | `OFFICIAL_SUMMARY_READ` | Rule 12(1)(a)(iv), Rule 12(1)(ca) |
| `ITRFORM_SELECT_FY2526` | `parameters.L_ITR1_4_MAX_TOTAL_INCOME` | `OFFICIAL_SUMMARY_READ` | Rule 12(1)(a), Rule 12(1)(ca) |
| `ITRFORM_SELECT_FY2526` | `parameters.L_PRESUMPTIVE_MODES` | `OFFICIAL_SUMMARY_READ` | ss. 44AD, 44ADA, 44AE, Rule 12(1)(ca) |
| `ITRFORM_SELECT_FY2526` | `parameters.L_REGULAR_ONLY_BUSINESS_MODES` | `OFFICIAL_SUMMARY_READ` | ss. 28(v), 43(5), 44AD(6), Rule 12(1)(c) |
| `ITRFORM_SELECT_FY2526` | `parameters.L_SIMPLIFIED_ALLOWED_RESIDENCIES` | `OFFICIAL_SUMMARY_READ` | Rule 12(1)(a), Rule 12(1)(ca) |
| `ITRFORM_SELECT_FY2526` | `parameters.P_ALLOWED_REGIMES` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) & Regular Provisions |
| `ITRFORM_SELECT_FY2526` | `parameters.P_ALLOWED_RESIDENCIES` | `OFFICIAL_SUMMARY_READ` | s.6 |
| `ITRFORM_SELECT_FY2526` | `parameters.P_ALLOWED_TAXPAYER_TYPES` | `SECONDARY_SOURCE` | s.2(31) |
| `ITRFORM_SELECT_FY2526` | `parameters.P_EXPECTED_ACT` | `SECONDARY_SOURCE` | Income-tax Act, 1961 |
| `ITRFORM_SELECT_FY2526` | `parameters.P_EXPECTED_PERIOD` | `SECONDARY_SOURCE` | s.2(34) |
| `ITRFORM_SELECT_FY2526` | `parameters.P_MAX_ABS_AMOUNT` | `SECONDARY_SOURCE` | Product Policy |
| `ITRFORM_SELECT_FY2526` | `parameters.P_MAX_DIGIT_CHARS` | `SECONDARY_SOURCE` | Product Policy |
| `ITRFORM_SELECT_FY2526` | `parameters.P_MAX_INPUT_BYTES` | `SECONDARY_SOURCE` | Product Policy |
| `ITRFORM_SELECT_FY2526` | `parameters.P_MAX_JSON_DEPTH` | `SECONDARY_SOURCE` | Product Policy |
| `ITRFORM_SELECT_FY2526` | `parameters.P_MONEY_QUANTUM` | `SECONDARY_SOURCE` | Product Policy |
| `ITRFORM_SELECT_FY2526` | `parameters.RD-ITR-01` | `NEEDS_VERIFICATION` | Rule 12(1)(a)/(ca) as amended by CBDT Notif. No. 45/2026 dated 2026-03-30 |
| `ITRFORM_SELECT_FY2526` | `parameters.RD-ITR-02` | `NEEDS_VERIFICATION` | Rule 12(1)(a)/(ca) & s.194N TDS Schedule |
| `LOTMATCH_FY2526` | `L_ALLOWED_MATCHING_METHODS` | `SECONDARY_SOURCE` | s.45(2A); CBDT Circular No. 704 and Circular No. 768 |
| `LOTMATCH_FY2526` | `L_AVERAGE_COST_ALLOWED_CLASSES` | `SECONDARY_SOURCE` | s.45(2A); CBDT Circular No. 768 |
| `LOTMATCH_FY2526` | `L_DEFAULT_MATCHING_METHOD` | `SECONDARY_SOURCE` | s.45(2A); CBDT Circular No. 704 (1995) and Circular No. 768 (1998) |
| `LOTMATCH_FY2526` | `L_GRANDFATHERING_CUTOFF_ACQ_DATE` | `OFFICIAL_SUMMARY_READ` | s.55(2)(ac) (acquired before 1st day of February, 2018) |
| `LOTMATCH_FY2526` | `L_GRANDFATHERING_ELIGIBLE_CLASSES` | `OFFICIAL_SUMMARY_READ` | s.55(2)(ac) read with s.112A |
| `LOTMATCH_FY2526` | `L_GRANDFATHERING_REQUIRES_LONG_TERM` | `OFFICIAL_SUMMARY_READ` | s.55(2)(ac) |
| `LOTMATCH_FY2526` | `L_GRANDFATHERING_RULE` | `OFFICIAL_SUMMARY_READ` | s.55(2)(ac) |
| `LOTMATCH_FY2526` | `L_GRANDFATHERING_SALE_MIN_DATE` | `OFFICIAL_SUMMARY_READ` | s.112A(1) read with s.55(2)(ac) |
| `LOTMATCH_FY2526` | `L_HOLDING_DAYS_THRESHOLD_ALT` | `NEEDS_VERIFICATION` | s.2(42A) day-count interpretation (contrasted with calendar months) |
| `LOTMATCH_FY2526` | `L_HOLDING_MONTHS_EQUITY_MF_UNITS` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso |
| `LOTMATCH_FY2526` | `L_HOLDING_MONTHS_LISTED_EQUITY` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso (as amended by Finance (No. 2) Act, 2024) |
| `LOTMATCH_FY2526` | `L_HOLDING_MONTHS_LISTED_OTHER_SECURITY` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso (Finance (No. 2) Act, 2024) |
| `LOTMATCH_FY2526` | `L_HOLDING_MONTHS_LISTED_UNITS` | `OFFICIAL_SUMMARY_READ` | s.2(42A) first proviso (Finance (No. 2) Act, 2024) |
| `LOTMATCH_FY2526` | `L_HOLDING_MONTHS_OTHER_UNITS_24M` | `NEEDS_VERIFICATION` | s.2(42A) (Finance (No. 2) Act, 2024) |
| `LOTMATCH_FY2526` | `L_HOLDING_MONTHS_UNLISTED_SHARES` | `OFFICIAL_SUMMARY_READ` | s.2(42A) (Finance (No. 2) Act, 2024) |
| `LOTMATCH_FY2526` | `RD-LM-01` | `NEEDS_VERIFICATION` | s.2(42A) |
| `NOTICE_FY2526` | `P_URGENT_DAYS` | `MEMORY_ONLY` | SRC_POLICY |
| `OSRC_FY2526` | `L_115BBJ_RATE` | `OFFICIAL_SUMMARY_READ` | s.115BBJ / Rule 133 |
| `OSRC_FY2526` | `L_115BB_RATE` | `OFFICIAL_SUMMARY_READ` | s.115BB |
| `OSRC_FY2526` | `L_ENH_COMP_DED_RATE` | `SECONDARY_SOURCE` | s.56(2)(viii) r/w s.57(iv) |
| `OSRC_FY2526` | `L_FAMILY_PENSION_CAP` | `OFFICIAL_SUMMARY_READ` | s.57(iia) proviso |
| `OSRC_FY2526` | `L_FAMILY_PENSION_CAP_OLD` | `OFFICIAL_SUMMARY_READ` | s.57(iia) |
| `OSRC_FY2526` | `L_FAMILY_PENSION_FRAC_DEN` | `OFFICIAL_SUMMARY_READ` | s.57(iia) |
| `OSRC_FY2526` | `L_GIFT_EXEMPT_THRESHOLD` | `OFFICIAL_SUMMARY_READ` | s.56(2)(x)(a) |
| `PRES_FY2526` | `parameters.L_44ADA_MAX_RECEIPTS_DIGITAL` | `OFFICIAL_SUMMARY_READ` | s.44ADA(1) Proviso |
| `PRES_FY2526` | `parameters.L_44ADA_MAX_RECEIPTS_STD` | `OFFICIAL_SUMMARY_READ` | s.44ADA(1) |
| `PRES_FY2526` | `parameters.L_44ADA_RATE` | `OFFICIAL_SUMMARY_READ` | s.44ADA(1) |
| `PRES_FY2526` | `parameters.L_44AD_44ADA_RESIDENT_ONLY` | `OFFICIAL_SUMMARY_READ` | ss.44AD(6) / 44ADA(1) Expl. |
| `PRES_FY2526` | `parameters.L_44AD_CASH_RATE` | `OFFICIAL_SUMMARY_READ` | s.44AD(1) |
| `PRES_FY2526` | `parameters.L_44AD_DIGITAL_RATE` | `OFFICIAL_SUMMARY_READ` | s.44AD(1) Proviso |
| `PRES_FY2526` | `parameters.L_44AD_MAX_TURNOVER_DIGITAL` | `OFFICIAL_SUMMARY_READ` | s.44AD Expl.(b) Proviso |
| `PRES_FY2526` | `parameters.L_44AD_MAX_TURNOVER_STD` | `OFFICIAL_SUMMARY_READ` | s.44AD Expl.(b) |
| `PRES_FY2526` | `parameters.L_44AE_HEAVY_RATE_PER_TON_MONTH` | `OFFICIAL_SUMMARY_READ` | s.44AE(2)(i) |
| `PRES_FY2526` | `parameters.L_44AE_HEAVY_WEIGHT_THRESHOLD_TONS` | `OFFICIAL_SUMMARY_READ` | s.44AE Expl.(a) (>12,000 kg GVW) |
| `PRES_FY2526` | `parameters.L_44AE_LIGHT_RATE_PER_MONTH` | `OFFICIAL_SUMMARY_READ` | s.44AE(2)(ii) |
| `PRES_FY2526` | `parameters.L_44AE_MAX_CARRIAGES` | `OFFICIAL_SUMMARY_READ` | s.44AE(1) |
| `PRES_FY2526` | `parameters.L_CASH_SHARE_CEILING_RATE` | `OFFICIAL_SUMMARY_READ` | ss.44AD/44ADA Cash Proviso |
| `PRES_FY2526` | `parameters.L_ITR4_RESIDENCIES` | `OFFICIAL_SUMMARY_READ` | Rule 12(1)(ca) |
| `PRES_FY2526` | `parameters.P_ALLOWED_REGIMES` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) & regular provisions |
| `PRES_FY2526` | `parameters.P_ALLOWED_RESIDENCIES` | `OFFICIAL_SUMMARY_READ` | s.6 |
| `PRES_FY2526` | `parameters.P_ALLOWED_TAXPAYER_TYPES` | `SECONDARY_SOURCE` | s.2(31) |
| `PRES_FY2526` | `parameters.P_EXPECTED_ACT` | `SECONDARY_SOURCE` | Income-tax Act, 1961 |
| `PRES_FY2526` | `parameters.P_EXPECTED_PERIOD` | `SECONDARY_SOURCE` | s.2(34) |
| `PRES_FY2526` | `parameters.P_MAX_ABS_AMOUNT` | `SECONDARY_SOURCE` | Product Policy |
| `PRES_FY2526` | `parameters.P_MAX_DIGIT_CHARS` | `SECONDARY_SOURCE` | Product Policy |
| `PRES_FY2526` | `parameters.P_MAX_INPUT_BYTES` | `SECONDARY_SOURCE` | Product Policy |
| `PRES_FY2526` | `parameters.P_MAX_JSON_DEPTH` | `SECONDARY_SOURCE` | Product Policy |
| `PRES_FY2526` | `parameters.P_MONEY_QUANTUM` | `SECONDARY_SOURCE` | Product Policy |
| `PRES_FY2526` | `parameters.RD-PRES-01` | `NEEDS_VERIFICATION` | ss.44AD/44ADA/44AE 'sum not less than' |
| `PRES_FY2526` | `parameters.RD-PRES-02` | `NEEDS_VERIFICATION` | s.44AE(2)(i) fractional tonnage |
| `RECON_AIS_FY2526` | `P_TOLERANCE` | `MEMORY_ONLY` | SRC_POLICY |
| `RESIDENCY_FY2526` | `E_MAX_DAYS_4Y` | `MEMORY_ONLY` | 4 calendar years |
| `RESIDENCY_FY2526` | `E_MAX_DAYS_7Y` | `MEMORY_ONLY` | 7 calendar years |
| `RESIDENCY_FY2526` | `E_MAX_DAYS_FY` | `MEMORY_ONLY` | Calendar leap year |
| `RESIDENCY_FY2526` | `L_BASIC_DAYS_120` | `OFFICIAL_SUMMARY_READ` | s.6(1)(c) Expl. 1(b) |
| `RESIDENCY_FY2526` | `L_BASIC_DAYS_182` | `OFFICIAL_SUMMARY_READ` | s.6(1)(a) |
| `RESIDENCY_FY2526` | `L_BASIC_DAYS_60` | `OFFICIAL_SUMMARY_READ` | s.6(1)(c) |
| `RESIDENCY_FY2526` | `L_NON_FOREIGN_INCOME_THRESHOLD` | `OFFICIAL_SUMMARY_READ` | s.6(1)(c) Expl. 1(b), s.6(1A) |
| `RESIDENCY_FY2526` | `L_PRIOR_4Y_DAYS` | `OFFICIAL_SUMMARY_READ` | s.6(1)(c) |
| `RESIDENCY_FY2526` | `L_RNOR_MAX_7Y_DAYS` | `SECONDARY_SOURCE` | s.6(6)(a) |
| `RESIDENCY_FY2526` | `L_RNOR_MIN_NR_YEARS_OF_10` | `SECONDARY_SOURCE` | s.6(6)(a) |
| `SALEXEMP_FY2526` | `commuted_pension_allowed_new` | `SECONDARY_SOURCE` | s.10(10A) retained under s.115BAC(1A) |
| `SALEXEMP_FY2526` | `commuted_pension_allowed_old` | `SECONDARY_SOURCE` | s.10(10A) |
| `SALEXEMP_FY2526` | `commuted_pension_with_gratuity_den` | `SECONDARY_SOURCE` | s.10(10A)(ii)(a) 1/3 when in receipt of gratuity |
| `SALEXEMP_FY2526` | `commuted_pension_with_gratuity_num` | `SECONDARY_SOURCE` | s.10(10A)(ii)(a) 1/3 when in receipt of gratuity |
| `SALEXEMP_FY2526` | `commuted_pension_without_gratuity_den` | `SECONDARY_SOURCE` | s.10(10A)(ii)(b) 1/2 when not receiving gratuity |
| `SALEXEMP_FY2526` | `commuted_pension_without_gratuity_num` | `SECONDARY_SOURCE` | s.10(10A)(ii)(b) 1/2 when not receiving gratuity |
| `SALEXEMP_FY2526` | `fy_end_date` | `PRIMARY_TEXT_READ` | s.2(34) / previous year FY2025-26 end |
| `SALEXEMP_FY2526` | `fy_end_day` | `PRIMARY_TEXT_READ` | s.2(34) March 31 closing day |
| `SALEXEMP_FY2526` | `fy_end_month` | `PRIMARY_TEXT_READ` | s.2(34) March closing month |
| `SALEXEMP_FY2526` | `fy_start_date` | `PRIMARY_TEXT_READ` | s.2(34) / previous year FY2025-26 start |
| `SALEXEMP_FY2526` | `gratuity_allowed_new` | `SECONDARY_SOURCE` | s.10(10) retained under s.115BAC(1A) |
| `SALEXEMP_FY2526` | `gratuity_allowed_old` | `SECONDARY_SOURCE` | s.10(10) |
| `SALEXEMP_FY2526` | `gratuity_covered_denominator` | `SECONDARY_SOURCE` | s.10(10)(ii) 26-day month |
| `SALEXEMP_FY2526` | `gratuity_covered_numerator` | `SECONDARY_SOURCE` | s.10(10)(ii) 15 days salary per completed year |
| `SALEXEMP_FY2526` | `gratuity_covered_round_up_months` | `SECONDARY_SOURCE` | s.10(10)(ii) fraction strictly in excess of 6 months rounds up |
| `SALEXEMP_FY2526` | `gratuity_non_covered_denominator` | `SECONDARY_SOURCE` | s.10(10)(iii) 30-day month |
| `SALEXEMP_FY2526` | `gratuity_non_covered_numerator` | `SECONDARY_SOURCE` | s.10(10)(iii) half month salary per completed year |
| `SALEXEMP_FY2526` | `gratuity_statutory_ceiling` | `SECONDARY_SOURCE` | s.10(10)(ii)/(iii) Rs 20,00,000 lifetime ceiling |
| `SALEXEMP_FY2526` | `hra_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(1A)/(2)(i) |
| `SALEXEMP_FY2526` | `hra_allowed_old` | `MEMORY_ONLY` | s.10(13A) |
| `SALEXEMP_FY2526` | `hra_metro_ratio` | `MEMORY_ONLY` | Rule 2A |
| `SALEXEMP_FY2526` | `hra_non_metro_ratio` | `MEMORY_ONLY` | Rule 2A |
| `SALEXEMP_FY2526` | `hra_rent_floor_ratio` | `MEMORY_ONLY` | Rule 2A |
| `SALEXEMP_FY2526` | `leave_encashment_allowed_new` | `SECONDARY_SOURCE` | s.10(10AA) retained under s.115BAC(1A) |
| `SALEXEMP_FY2526` | `leave_encashment_allowed_old` | `SECONDARY_SOURCE` | s.10(10AA) |
| `SALEXEMP_FY2526` | `leave_encashment_ceiling` | `SECONDARY_SOURCE` | s.10(10AA)(ii) Rs 25,00,000 aggregate ceiling (CBDT Notification w.e.f. 2023-04-01) |
| `SALEXEMP_FY2526` | `leave_encashment_days_per_year` | `SECONDARY_SOURCE` | s.10(10AA)(ii) max 30 days earned leave per completed year |
| `SALEXEMP_FY2526` | `leave_encashment_months_cap` | `SECONDARY_SOURCE` | s.10(10AA)(ii) 10 months salary based on preceding 10 months average |
| `SALEXEMP_FY2526` | `lta_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(1A)/(2)(i) excludes s.10(5) |
| `SALEXEMP_FY2526` | `lta_allowed_old` | `SECONDARY_SOURCE` | s.10(5) |
| `SALEXEMP_FY2526` | `lta_max_journeys_per_block` | `SECONDARY_SOURCE` | Rule 2B(1) (two journeys in block of four calendar years) |
| `SALEXEMP_FY2526` | `max_employers` | `PRIMARY_TEXT_READ` | TaxDesk safety guard |
| `SALEXEMP_FY2526` | `max_id_len` | `PRIMARY_TEXT_READ` | TaxDesk safety guard |
| `SALEXEMP_FY2526` | `max_json_bytes` | `PRIMARY_TEXT_READ` | TaxDesk safety guard |
| `SALEXEMP_FY2526` | `max_json_depth` | `PRIMARY_TEXT_READ` | TaxDesk safety guard |
| `SALEXEMP_FY2526` | `max_money_chars` | `PRIMARY_TEXT_READ` | ICI_0_1 R-ICI-04 (max 15 int digits + .dd) |
| `SALEXEMP_FY2526` | `professional_tax_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(1A)/(2)(i) |
| `SALEXEMP_FY2526` | `professional_tax_allowed_old` | `MEMORY_ONLY` | s.16(iii) |
| `SALEXEMP_FY2526` | `professional_tax_cap` | `MEMORY_ONLY` | s.16(iii) r/w Art. 276(2) |
| `SALEXEMP_FY2526` | `regimes` | `PRIMARY_TEXT_READ` | s.115BAC(1A) and normal provisions |
| `SALEXEMP_FY2526` | `senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule Senior Citizen threshold |
| `SALEXEMP_FY2526` | `standard_deduction_new` | `MEMORY_ONLY` | s.16(ia) proviso (Finance (No. 2) Act 2024) |
| `SALEXEMP_FY2526` | `standard_deduction_old` | `MEMORY_ONLY` | s.16(ia) |
| `SALEXEMP_FY2526` | `super_senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule Super Senior threshold |
| `SALEXEMP_FY2526` | `supported_act` | `PRIMARY_TEXT_READ` | Income-tax Act, 1961 (FY2025-26) |
| `SALEXEMP_FY2526` | `supported_period` | `PRIMARY_TEXT_READ` | TaxDesk operational scope (golden_cases_v0) |
| `SALEXEMP_FY2526` | `vrs_allowed_new` | `SECONDARY_SOURCE` | s.10(10C) retained under s.115BAC(1A) |
| `SALEXEMP_FY2526` | `vrs_allowed_old` | `SECONDARY_SOURCE` | s.10(10C) |
| `SALEXEMP_FY2526` | `vrs_statutory_ceiling` | `SECONDARY_SOURCE` | s.10(10C) r/w Rule 2BA one-time Rs 5,00,000 limit |
| `SALPERQ_FY2526` | `fund_excess_threshold` | `SECONDARY_SOURCE` | s.17(2)(vii) aggregate RPF + NPS + superannuation ceiling |
| `SALPERQ_FY2526` | `fy_end_day` | `PRIMARY_TEXT_READ` | s.2(34) March 31 FY close |
| `SALPERQ_FY2526` | `fy_end_month` | `PRIMARY_TEXT_READ` | s.2(34) March FY close |
| `SALPERQ_FY2526` | `gift_exempt_threshold` | `SECONDARY_SOURCE` | Rule 3(7)(iv) Income-tax Rules 1962 aggregate annual limit |
| `SALPERQ_FY2526` | `gift_taxable_whole_above_threshold` | `SECONDARY_SOURCE` | Rule 3(7)(iv) proviso strict literal reading |
| `SALPERQ_FY2526` | `max_employers` | `PRIMARY_TEXT_READ` | Matches SALEXEMP_FY2526 employer array bound |
| `SALPERQ_FY2526` | `max_id_len` | `PRIMARY_TEXT_READ` | TaxDesk safety guard |
| `SALPERQ_FY2526` | `max_json_bytes` | `PRIMARY_TEXT_READ` | TaxDesk safety guard |
| `SALPERQ_FY2526` | `max_json_depth` | `PRIMARY_TEXT_READ` | TaxDesk safety guard |
| `SALPERQ_FY2526` | `max_money_chars` | `PRIMARY_TEXT_READ` | ICI_0_1 R-ICI-04 (max 15 int digits + .dd) |
| `SALPERQ_FY2526` | `meal_exempt_per_meal` | `SECONDARY_SOURCE` | Rule 3(7)(iii) Income-tax Rules 1962 Rs 50/meal |
| `SALPERQ_FY2526` | `meal_exemption_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(2)(i) / Rule 3(7)(iii) restriction |
| `SALPERQ_FY2526` | `regimes` | `PRIMARY_TEXT_READ` | s.115BAC(1A) and normal provisions |
| `SALPERQ_FY2526` | `senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule |
| `SALPERQ_FY2526` | `super_senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule |
| `SALPERQ_FY2526` | `supported_act` | `PRIMARY_TEXT_READ` | Income-tax Act, 1961 |
| `SALPERQ_FY2526` | `supported_period` | `PRIMARY_TEXT_READ` | TaxDesk scope (FY2025-26 / AY2026-27) |
| `SURCHARGE_FY2526` | `L_CAPPED_15_BUCKETS` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A provisos (111A, 112, 112A, dividend) |
| `SURCHARGE_FY2526` | `L_CAPPED_15_MAX_RATE` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A proviso |
| `SURCHARGE_FY2526` | `L_NEW_SURCHARGE_MAX_RATE` | `OFFICIAL_SUMMARY_READ` | Finance Act s.2 / First Schedule Proviso for s.115BAC |
| `SURCHARGE_FY2526` | `L_SPECIAL_FLAT_RATES` | `SECONDARY_SOURCE` | ss.111A, 112A, 112, 115BBH, 115BB |
| `SURCHARGE_FY2526` | `L_SURCHARGE_BANDS_BY_REGIME` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A / s.115BAC(1A) 25% cap |
| `SURCHARGE_FY2526` | `L_TOP_NORMAL_MARGINAL_RATE` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) >24L / Regular >10L |
| `SURCHARGE_FY2526` | `L_UNCAPPED_SPECIAL_BUCKETS` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A (no 15% cap on 115BBH/115BB) |
| `SURCHARGE_FY2526` | `P_ALLOWED_REGIMES` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) / regular |
| `SURCHARGE_FY2526` | `P_ALLOWED_RESIDENCIES` | `MEMORY_ONLY` | s.6 |
| `SURCHARGE_FY2526` | `P_ALLOWED_TAXPAYER_TYPES` | `MEMORY_ONLY` | s.2(31) |
| `SURCHARGE_FY2526` | `P_EXPECTED_ACT` | `MEMORY_ONLY` | Income-tax Act, 1961 |
| `SURCHARGE_FY2526` | `P_EXPECTED_PERIOD` | `MEMORY_ONLY` | s.2(34) |
| `SURCHARGE_FY2526` | `P_MAX_ABS_AMOUNT` | `MEMORY_ONLY` | Product Policy |
| `SURCHARGE_FY2526` | `P_MAX_DIGIT_CHARS` | `MEMORY_ONLY` | Product Policy |
| `SURCHARGE_FY2526` | `P_MAX_INPUT_BYTES` | `MEMORY_ONLY` | Product Policy |
| `SURCHARGE_FY2526` | `P_MAX_JSON_DEPTH` | `MEMORY_ONLY` | Product Policy |
| `SURCHARGE_FY2526` | `P_MONEY_QUANTUM` | `MEMORY_ONLY` | Product Policy |
| `SURCHARGE_FY2526` | `P_MONEY_ROUNDING` | `MEMORY_ONLY` | Product Policy |
| `SURCHARGE_FY2526` | `RD-SUR-01` | `NEEDS_VERIFICATION` | Finance Act First Schedule Paragraph A exclusion proviso |
| `SURCHARGE_FY2526` | `RD-SUR-02` | `NEEDS_VERIFICATION` | Marginal relief boundary tax inference when tax_at_thresholds omitted |
| `TRADER_FY2526` | `parameters.L_44AB_TURNOVER_DIGITAL` | `OFFICIAL_SUMMARY_READ` | s.44AB(a) Proviso (<=5% cash) |
| `TRADER_FY2526` | `parameters.L_44AB_TURNOVER_STD` | `OFFICIAL_SUMMARY_READ` | s.44AB(a) |
| `TRADER_FY2526` | `parameters.L_SPECULATIVE_SEPARATE` | `OFFICIAL_SUMMARY_READ` | ss.43(5), 43(5)(d), 73 |
| `TRADER_FY2526` | `parameters.P_ALLOWED_REGIMES` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) & regular provisions |
| `TRADER_FY2526` | `parameters.P_ALLOWED_RESIDENCIES` | `OFFICIAL_SUMMARY_READ` | s.6 |
| `TRADER_FY2526` | `parameters.P_ALLOWED_TAXPAYER_TYPES` | `SECONDARY_SOURCE` | s.2(31) |
| `TRADER_FY2526` | `parameters.P_EXPECTED_ACT` | `SECONDARY_SOURCE` | Income-tax Act, 1961 |
| `TRADER_FY2526` | `parameters.P_EXPECTED_PERIOD` | `SECONDARY_SOURCE` | s.2(34) |
| `TRADER_FY2526` | `parameters.P_MAX_ABS_AMOUNT` | `SECONDARY_SOURCE` | Product Policy |
| `TRADER_FY2526` | `parameters.P_MAX_DIGIT_CHARS` | `SECONDARY_SOURCE` | Product Policy |
| `TRADER_FY2526` | `parameters.P_MAX_INPUT_BYTES` | `SECONDARY_SOURCE` | Product Policy |
| `TRADER_FY2526` | `parameters.P_MAX_JSON_DEPTH` | `SECONDARY_SOURCE` | Product Policy |
| `TRADER_FY2526` | `parameters.P_MAX_TRADES_PER_BUCKET` | `SECONDARY_SOURCE` | Product Policy |
| `TRADER_FY2526` | `parameters.P_MONEY_QUANTUM` | `SECONDARY_SOURCE` | Product Policy |
| `TRADER_FY2526` | `parameters.RD-TRAD-01` | `NEEDS_VERIFICATION` | ICAI Guidance Note on Tax Audit u/s 44AB (Options Turnover) |
| `TRADER_FY2526` | `parameters.RD-TRAD-02` | `NEEDS_VERIFICATION` | ss.37, 43(5) Common Overhead Allocation |
| `VDA_FY2526` | `L_VDA_194S_THRESHOLD_OTHER` | `SECONDARY_SOURCE` | s.194S proviso |
| `VDA_FY2526` | `L_VDA_194S_THRESHOLD_SPECIFIED` | `SECONDARY_SOURCE` | s.194S proviso / Explanation |
| `VDA_FY2526` | `L_VDA_ALLOW_LOSS_CARRY_FORWARD` | `OFFICIAL_SUMMARY_READ` | s.115BBH(2)(b) |
| `VDA_FY2526` | `L_VDA_ALLOW_LOSS_SETOFF` | `OFFICIAL_SUMMARY_READ` | s.115BBH(2)(b) |
| `VDA_FY2526` | `L_VDA_ALLOW_OTHER_DEDUCTIONS` | `OFFICIAL_SUMMARY_READ` | s.115BBH(2)(a) |
| `VDA_FY2526` | `L_VDA_BUCKET` | `MEMORY_ONLY` | s.115BBH(1)(a) |
| `VDA_FY2526` | `L_VDA_RATE_115BBH` | `OFFICIAL_SUMMARY_READ` | s.115BBH(1)(a) |
| `VDA_FY2526` | `L_VDA_TDS_194S_RATE` | `SECONDARY_SOURCE` | s.194S(1) |
| `VDA_FY2526` | `P_ALLOWED_RESIDENCIES` | `MEMORY_ONLY` | s.6 |
| `VDA_FY2526` | `P_ALLOWED_TAXPAYER_TYPES` | `MEMORY_ONLY` | s.2(31) |
| `VDA_FY2526` | `P_BLOCKED_NON_TRANSFER_TYPES` | `MEMORY_ONLY` | s.56(2)(x) / s.115BBH scope boundary |
| `VDA_FY2526` | `P_EXPECTED_ACT` | `MEMORY_ONLY` | Income-tax Act, 1961 |
| `VDA_FY2526` | `P_EXPECTED_PERIOD` | `MEMORY_ONLY` | s.2(34) / PY 2025-26 |
| `VDA_FY2526` | `P_FY_END` | `NEEDS_VERIFICATION` | s.3 |
| `VDA_FY2526` | `P_FY_START` | `NEEDS_VERIFICATION` | s.3 |
| `VDA_FY2526` | `P_MAX_ABS_AMOUNT` | `MEMORY_ONLY` | Product Policy |
| `VDA_FY2526` | `P_MAX_DIGIT_CHARS` | `MEMORY_ONLY` | Product Policy |
| `VDA_FY2526` | `P_MAX_INPUT_BYTES` | `MEMORY_ONLY` | Product Policy |
| `VDA_FY2526` | `P_MAX_JSON_DEPTH` | `MEMORY_ONLY` | Product Policy |
| `VDA_FY2526` | `P_MAX_ROWS` | `MEMORY_ONLY` | Product Policy |
| `VDA_FY2526` | `P_MONEY_QUANTUM` | `MEMORY_ONLY` | Product Policy |
| `VDA_FY2526` | `P_MONEY_ROUNDING` | `MEMORY_ONLY` | Product Policy |
| `VDA_FY2526` | `P_REQUIRED_CURRENCY` | `MEMORY_ONLY` | Rule 115 (external FX conversion) |
| `WHATIF_FY2526` | `parameters.L_MAX_SCENARIOS` | `SECONDARY_SOURCE` | Product Operational Cap |
| `WHATIF_FY2526` | `parameters.L_TIMELY_OPT_OUT_STATUSES` | `OFFICIAL_SUMMARY_READ` | s.115BAC(6) due-date opt-out condition |
| `WHATIF_FY2526` | `parameters.P_ADVISORY_LABEL` | `SECONDARY_SOURCE` | Product Safety Label Policy |
| `WHATIF_FY2526` | `parameters.P_ALLOWED_TIMELINESS` | `OFFICIAL_SUMMARY_READ` | ss.139(1), 139(4), 139(5) |
| `WHATIF_FY2526` | `parameters.P_EXPECTED_ACT` | `SECONDARY_SOURCE` | Income-tax Act, 1961 |
| `WHATIF_FY2526` | `parameters.P_EXPECTED_PERIOD` | `SECONDARY_SOURCE` | s.2(34) |
| `WHATIF_FY2526` | `parameters.P_MAX_ABS_AMOUNT` | `SECONDARY_SOURCE` | Product Policy |
| `WHATIF_FY2526` | `parameters.P_MAX_DIGIT_CHARS` | `SECONDARY_SOURCE` | Product Policy |
| `WHATIF_FY2526` | `parameters.P_MAX_INPUT_BYTES` | `SECONDARY_SOURCE` | Product Policy |
| `WHATIF_FY2526` | `parameters.P_MAX_JSON_DEPTH` | `SECONDARY_SOURCE` | Product Policy |
| `WHATIF_FY2526` | `parameters.P_MONEY_QUANTUM` | `SECONDARY_SOURCE` | Product Policy |
| `WHATIF_FY2526` | `parameters.RD-WHAT-01` | `NEEDS_VERIFICATION` | Counterfactual Comparison Metric (Net vs Gross Tax) |
| `WHATIF_FY2526` | `parameters.RD-WHAT-02` | `NEEDS_VERIFICATION` | ss.115BAC(6), 139(5) Revised Return Regime Switch |
