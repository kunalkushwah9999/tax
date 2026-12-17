# DEV-03 HANDOFF: TRADER_FY2526 (M1)

1. **Contract Output (`ICI_0_1` & `ICI_0_1_1`):** `to_ici_part` emits signed `business_profession.net` and signed `business_profession.speculative_net` cleanly validated against real `ICI_0_1` (never aggregated across F&O and intraday equity, satisfying `ICI_0_1_1 PC-02` and `ADR-012`).
2. **Upstream Set-off Delegation:** Losses (`business_net < 0` or `speculative_net < 0`) emit `SETOFF_FORWARD_REQUIRED` and must be routed through `SETOFF_FY2526`.
3. **Informational Limits:** `tax_audit_44ab_required`, `POTENTIAL_44AB_E_TRIGGER`, and `itr_form_hint = "ITR-3"` are unapproved computation hints; final ITR selection belongs to `ITRFORM_SELECT_FY2526`.
4. **Open Readings Requiring CA Sign-off:** `RD-TRAD-01` (option sale premium turnover) and `RD-TRAD-02` (common overhead allocation) remain `NEEDS_VERIFICATION`.
