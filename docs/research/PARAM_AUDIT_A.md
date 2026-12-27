# WP F02 — Parameter Audit A: Core Packs

Generated offline from live `params/FY2025-26.json` files by `docs/research/make_param_audits.py`.
Status: `DRAFT_UNAPPROVED` | Independent CA sign-offs: `0/30` golden & `0/12` ITR | Bare Gazette PDFs `NOT_RUN`.

| Pack | Param ID | Reading Level | Citation (1961) | Value (truncated) |
|---|---|---|---|---|
| `SALEXEMP_FY2526` | `commuted_pension_allowed_new` | `SECONDARY_SOURCE` | s.10(10A) retained under s.115BAC(1A) | `true` |
| `SALEXEMP_FY2526` | `commuted_pension_allowed_old` | `SECONDARY_SOURCE` | s.10(10A) | `true` |
| `SALEXEMP_FY2526` | `commuted_pension_with_gratuity_den` | `SECONDARY_SOURCE` | s.10(10A)(ii)(a) 1/3 when in receipt of gratuity | `3` |
| `SALEXEMP_FY2526` | `commuted_pension_with_gratuity_num` | `SECONDARY_SOURCE` | s.10(10A)(ii)(a) 1/3 when in receipt of gratuity | `1` |
| `SALEXEMP_FY2526` | `commuted_pension_without_gratuity_den` | `SECONDARY_SOURCE` | s.10(10A)(ii)(b) 1/2 when not receiving gratuity | `2` |
| `SALEXEMP_FY2526` | `commuted_pension_without_gratuity_num` | `SECONDARY_SOURCE` | s.10(10A)(ii)(b) 1/2 when not receiving gratuity | `1` |
| `SALEXEMP_FY2526` | `fy_end_date` | `PRIMARY_TEXT_READ` | s.2(34) / previous year FY2025-26 end | `"2026-03-31"` |
| `SALEXEMP_FY2526` | `fy_end_day` | `PRIMARY_TEXT_READ` | s.2(34) March 31 closing day | `31` |
| `SALEXEMP_FY2526` | `fy_end_month` | `PRIMARY_TEXT_READ` | s.2(34) March closing month | `3` |
| `SALEXEMP_FY2526` | `fy_start_date` | `PRIMARY_TEXT_READ` | s.2(34) / previous year FY2025-26 start | `"2025-04-01"` |
| `SALEXEMP_FY2526` | `gratuity_allowed_new` | `SECONDARY_SOURCE` | s.10(10) retained under s.115BAC(1A) | `true` |
| `SALEXEMP_FY2526` | `gratuity_allowed_old` | `SECONDARY_SOURCE` | s.10(10) | `true` |
| `SALEXEMP_FY2526` | `gratuity_covered_denominator` | `SECONDARY_SOURCE` | s.10(10)(ii) 26-day month | `26` |
| `SALEXEMP_FY2526` | `gratuity_covered_numerator` | `SECONDARY_SOURCE` | s.10(10)(ii) 15 days salary per completed year | `15` |
| `SALEXEMP_FY2526` | `gratuity_covered_round_up_months` | `SECONDARY_SOURCE` | s.10(10)(ii) fraction strictly in excess of 6 months rounds up | `6` |
| `SALEXEMP_FY2526` | `gratuity_non_covered_denominator` | `SECONDARY_SOURCE` | s.10(10)(iii) 30-day month | `30` |
| `SALEXEMP_FY2526` | `gratuity_non_covered_numerator` | `SECONDARY_SOURCE` | s.10(10)(iii) half month salary per completed year | `15` |
| `SALEXEMP_FY2526` | `gratuity_statutory_ceiling` | `SECONDARY_SOURCE` | s.10(10)(ii)/(iii) Rs 20,00,000 lifetime ceiling | `"2000000.00"` |
| `SALEXEMP_FY2526` | `hra_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(1A)/(2)(i) | `false` |
| `SALEXEMP_FY2526` | `hra_allowed_old` | `MEMORY_ONLY` | s.10(13A) | `true` |
| `SALEXEMP_FY2526` | `hra_metro_ratio` | `MEMORY_ONLY` | Rule 2A | `"0.50"` |
| `SALEXEMP_FY2526` | `hra_non_metro_ratio` | `MEMORY_ONLY` | Rule 2A | `"0.40"` |
| `SALEXEMP_FY2526` | `hra_rent_floor_ratio` | `MEMORY_ONLY` | Rule 2A | `"0.10"` |
| `SALEXEMP_FY2526` | `leave_encashment_allowed_new` | `SECONDARY_SOURCE` | s.10(10AA) retained under s.115BAC(1A) | `true` |
| `SALEXEMP_FY2526` | `leave_encashment_allowed_old` | `SECONDARY_SOURCE` | s.10(10AA) | `true` |
| `SALEXEMP_FY2526` | `leave_encashment_ceiling` | `SECONDARY_SOURCE` | s.10(10AA)(ii) Rs 25,00,000 aggregate ceiling (CBDT Notification w.e.f. 2023-04-01) | `"2500000.00"` |
| `SALEXEMP_FY2526` | `leave_encashment_days_per_year` | `SECONDARY_SOURCE` | s.10(10AA)(ii) max 30 days earned leave per completed year | `30` |
| `SALEXEMP_FY2526` | `leave_encashment_months_cap` | `SECONDARY_SOURCE` | s.10(10AA)(ii) 10 months salary based on preceding 10 months average | `10` |
| `SALEXEMP_FY2526` | `lta_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(1A)/(2)(i) excludes s.10(5) | `false` |
| `SALEXEMP_FY2526` | `lta_allowed_old` | `SECONDARY_SOURCE` | s.10(5) | `true` |
| `SALEXEMP_FY2526` | `lta_max_journeys_per_block` | `SECONDARY_SOURCE` | Rule 2B(1) (two journeys in block of four calendar years) | `2` |
| `SALEXEMP_FY2526` | `max_employers` | `PRIMARY_TEXT_READ` | TaxDesk safety guard | `20` |
| `SALEXEMP_FY2526` | `max_id_len` | `PRIMARY_TEXT_READ` | TaxDesk safety guard | `64` |
| `SALEXEMP_FY2526` | `max_json_bytes` | `PRIMARY_TEXT_READ` | TaxDesk safety guard | `524288` |
| `SALEXEMP_FY2526` | `max_json_depth` | `PRIMARY_TEXT_READ` | TaxDesk safety guard | `16` |
| `SALEXEMP_FY2526` | `max_money_chars` | `PRIMARY_TEXT_READ` | ICI_0_1 R-ICI-04 (max 15 int digits + .dd) | `18` |
| `SALEXEMP_FY2526` | `professional_tax_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(1A)/(2)(i) | `false` |
| `SALEXEMP_FY2526` | `professional_tax_allowed_old` | `MEMORY_ONLY` | s.16(iii) | `true` |
| `SALEXEMP_FY2526` | `professional_tax_cap` | `MEMORY_ONLY` | s.16(iii) r/w Art. 276(2) | `"2500.00"` |
| `SALEXEMP_FY2526` | `regimes` | `PRIMARY_TEXT_READ` | s.115BAC(1A) and normal provisions | `["NEW", "OLD"]` |
| `SALEXEMP_FY2526` | `senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule Senior Citizen threshold | `60` |
| `SALEXEMP_FY2526` | `standard_deduction_new` | `MEMORY_ONLY` | s.16(ia) proviso (Finance (No. 2) Act 2024) | `"75000.00"` |
| `SALEXEMP_FY2526` | `standard_deduction_old` | `MEMORY_ONLY` | s.16(ia) | `"50000.00"` |
| `SALEXEMP_FY2526` | `super_senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule Super Senior threshold | `80` |
| `SALEXEMP_FY2526` | `supported_act` | `PRIMARY_TEXT_READ` | Income-tax Act, 1961 (FY2025-26) | `"ITA_1961"` |
| `SALEXEMP_FY2526` | `supported_period` | `PRIMARY_TEXT_READ` | TaxDesk operational scope (golden_cases_v0) | `"FY2025-26"` |
| `SALEXEMP_FY2526` | `vrs_allowed_new` | `SECONDARY_SOURCE` | s.10(10C) retained under s.115BAC(1A) | `true` |
| `SALEXEMP_FY2526` | `vrs_allowed_old` | `SECONDARY_SOURCE` | s.10(10C) | `true` |
| `SALEXEMP_FY2526` | `vrs_statutory_ceiling` | `SECONDARY_SOURCE` | s.10(10C) r/w Rule 2BA one-time Rs 5,00,000 limit | `"500000.00"` |
| `SALPERQ_FY2526` | `fund_excess_threshold` | `SECONDARY_SOURCE` | s.17(2)(vii) aggregate RPF + NPS + superannuation ceiling | `"750000.00"` |
| `SALPERQ_FY2526` | `fy_end_day` | `PRIMARY_TEXT_READ` | s.2(34) March 31 FY close | `31` |
| `SALPERQ_FY2526` | `fy_end_month` | `PRIMARY_TEXT_READ` | s.2(34) March FY close | `3` |
| `SALPERQ_FY2526` | `gift_exempt_threshold` | `SECONDARY_SOURCE` | Rule 3(7)(iv) Income-tax Rules 1962 aggregate annual limit | `"5000.00"` |
| `SALPERQ_FY2526` | `gift_taxable_whole_above_threshold` | `SECONDARY_SOURCE` | Rule 3(7)(iv) proviso strict literal reading | `true` |
| `SALPERQ_FY2526` | `max_employers` | `PRIMARY_TEXT_READ` | Matches SALEXEMP_FY2526 employer array bound | `20` |
| `SALPERQ_FY2526` | `max_id_len` | `PRIMARY_TEXT_READ` | TaxDesk safety guard | `64` |
| `SALPERQ_FY2526` | `max_json_bytes` | `PRIMARY_TEXT_READ` | TaxDesk safety guard | `524288` |
| `SALPERQ_FY2526` | `max_json_depth` | `PRIMARY_TEXT_READ` | TaxDesk safety guard | `16` |
| `SALPERQ_FY2526` | `max_money_chars` | `PRIMARY_TEXT_READ` | ICI_0_1 R-ICI-04 (max 15 int digits + .dd) | `18` |
| `SALPERQ_FY2526` | `meal_exempt_per_meal` | `SECONDARY_SOURCE` | Rule 3(7)(iii) Income-tax Rules 1962 Rs 50/meal | `"50.00"` |
| `SALPERQ_FY2526` | `meal_exemption_allowed_new` | `SECONDARY_SOURCE` | s.115BAC(2)(i) / Rule 3(7)(iii) restriction | `false` |
| `SALPERQ_FY2526` | `regimes` | `PRIMARY_TEXT_READ` | s.115BAC(1A) and normal provisions | `["NEW", "OLD"]` |
| `SALPERQ_FY2526` | `senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule | `60` |
| `SALPERQ_FY2526` | `super_senior_age_threshold` | `PRIMARY_TEXT_READ` | ICI_0_1 / First Schedule | `80` |
| `SALPERQ_FY2526` | `supported_act` | `PRIMARY_TEXT_READ` | Income-tax Act, 1961 | `"ITA_1961"` |
| `SALPERQ_FY2526` | `supported_period` | `PRIMARY_TEXT_READ` | TaxDesk scope (FY2025-26 / AY2026-27) | `"FY2025-26"` |
| `SURCHARGE_FY2526` | `L_CAPPED_15_BUCKETS` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A provisos (111A, 112, 112A, dividend) | `["STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_IN` |
| `SURCHARGE_FY2526` | `L_CAPPED_15_MAX_RATE` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A proviso | `"0.15"` |
| `SURCHARGE_FY2526` | `L_NEW_SURCHARGE_MAX_RATE` | `OFFICIAL_SUMMARY_READ` | Finance Act s.2 / First Schedule Proviso for s.115BAC | `"0.25"` |
| `SURCHARGE_FY2526` | `L_SPECIAL_FLAT_RATES` | `SECONDARY_SOURCE` | ss.111A, 112A, 112, 115BBH, 115BB | `{"STCG_111A": "0.20", "LTCG_112A": "0.125", "LTCG_112_NO_IND` |
| `SURCHARGE_FY2526` | `L_SURCHARGE_BANDS_BY_REGIME` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A / s.115BAC(1A) 25% cap | `{"OLD": [{"lower": "0.00", "upper": "5000000.00", "rate": "0` |
| `SURCHARGE_FY2526` | `L_TOP_NORMAL_MARGINAL_RATE` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) >24L / Regular >10L | `"0.30"` |
| `SURCHARGE_FY2526` | `L_UNCAPPED_SPECIAL_BUCKETS` | `OFFICIAL_SUMMARY_READ` | Finance Act First Schedule Paragraph A (no 15% cap on 115BBH/115BB) | `["VDA_115BBH", "WINNINGS_115BB"]` |
| `SURCHARGE_FY2526` | `P_ALLOWED_REGIMES` | `OFFICIAL_SUMMARY_READ` | s.115BAC(1A) / regular | `["NEW", "OLD"]` |
| `SURCHARGE_FY2526` | `P_ALLOWED_RESIDENCIES` | `MEMORY_ONLY` | s.6 | `["ROR", "RNOR", "NON_RESIDENT"]` |
| `SURCHARGE_FY2526` | `P_ALLOWED_TAXPAYER_TYPES` | `MEMORY_ONLY` | s.2(31) | `["INDIVIDUAL"]` |
| `SURCHARGE_FY2526` | `P_EXPECTED_ACT` | `MEMORY_ONLY` | Income-tax Act, 1961 | `"ITA_1961"` |
| `SURCHARGE_FY2526` | `P_EXPECTED_PERIOD` | `MEMORY_ONLY` | s.2(34) | `"FY2025-26"` |
| `SURCHARGE_FY2526` | `P_MAX_ABS_AMOUNT` | `MEMORY_ONLY` | Product Policy | `"9999999999999.99"` |
| `SURCHARGE_FY2526` | `P_MAX_DIGIT_CHARS` | `MEMORY_ONLY` | Product Policy | `64` |
| `SURCHARGE_FY2526` | `P_MAX_INPUT_BYTES` | `MEMORY_ONLY` | Product Policy | `1048576` |
| `SURCHARGE_FY2526` | `P_MAX_JSON_DEPTH` | `MEMORY_ONLY` | Product Policy | `16` |
| `SURCHARGE_FY2526` | `P_MONEY_QUANTUM` | `MEMORY_ONLY` | Product Policy | `"0.01"` |
| `SURCHARGE_FY2526` | `P_MONEY_ROUNDING` | `MEMORY_ONLY` | Product Policy | `"ROUND_HALF_UP"` |
| `SURCHARGE_FY2526` | `RD-SUR-01` | `NEEDS_VERIFICATION` | Finance Act First Schedule Paragraph A exclusion proviso | `"ESTIMATE_CAPPED_INCOME_FROM_TAX"` |
| `SURCHARGE_FY2526` | `RD-SUR-02` | `NEEDS_VERIFICATION` | Marginal relief boundary tax inference when tax_at_thresholds omitted | `"NORMAL_ON_TOP"` |

Total audited entries: **86**
