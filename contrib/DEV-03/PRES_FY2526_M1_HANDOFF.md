# DEV-03 HANDOFF: PRES_FY2526 (M1)

1. **Contract Dependency (`ICI_0_1` & `ICI_0_1_1`):** `to_ici_part(..., version="0.1")` emits valid `ICI 0.1` `heads.business_profession`; passing `version="0.1.1"` attaches `flags: ["PRESUMPTIVE_44AD" | "PRESUMPTIVE_44ADA" | "PRESUMPTIVE_44AE"]` matching `ICI_0_1_1`. See `GAPS.md` (`G-PRES-01`..`G-PRES-05`).
2. **Upstream Context Required (`RETURN_INPUT_V1`):** `RETURN_INPUT_V1` omits presumptive `scheme`, cash/digital split, and `vehicles`, so `from_return_input()` fails closed with `UPSTREAM_PRESUMPTIVE_INPUT_MISSING` unless `pres_context` provides them.
3. **Rule 12 / Form 10-IEA Boundary:** `itr_form_hint` is informational only; final ITR selection belongs to `ITRFORM_SELECT_FY2526`. `OLD` / `DUAL` outputs include `FORM_10IEA_REQUIRED_INFO` warning.
4. **Open Readings Requiring CA Sign-off:** `RD-PRES-01` (`ROUND_HALF_UP` vs `CEILING_PAISE`) and `RD-PRES-02` (`EXACT_PROPORTIONAL_TONS` vs `CEIL_WHOLE_TON`) are tagged `NEEDS_VERIFICATION` with `claims.* = false`.
