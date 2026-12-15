# SALEXEMP_FY2526 - Known Gaps (M2)

- **G-SAL-01 (H): Statutory citations use SECONDARY_SOURCE / MEMORY_ONLY, not PRIMARY_TEXT_READ.**
  - Why it matters: Search summaries were reviewed for s.10(5), s.10(10), s.10(10AA), s.10(10A), s.10(10C), s.115BAC(1A), while bare Act sections on `incometaxindia.gov.in` were not opened directly. All `ITA_2025` sections remain `UNMAPPED`.
  - Fix idea: Independent CA reviews statutory text of each section and populates verified citations + `ITA_2025` map for TY2026-27+.
- **G-SAL-02 (H): `RETURN_INPUT_V1` lacks M2 retirement and LTA schedule fields.**
  - Why it matters: Frozen `RETURN_INPUT_V1` only has scalar `lta_claimed` and `other_exemptions` without Rule 2B journey details, Gratuity POGA service years, Leave 10-month average, Commuted pension full value, or VRS Rule 2BA flag. `from_return_input()` safely marks non-zero scalar `lta_claimed`/`other_exemptions` as `has_unmodelled_exemptions_or_perquisites: true` (`SCOPE_BLOCKED`) instead of guessing.
  - Fix idea: Contract owner considers optional M2 sub-objects in `RETURN_INPUT` v1.1 (`V1` left untouched per R2/Section 8).
- **G-SAL-03 (M): Other Rule 2BB allowances and s.10(10B) retrenchment compensation remain unmodelled.**
  - Why it matters: House Rent / LTA / Gratuity / Leave Encashment / Commuted Pension / VRS cover core salaried filers, while allowances like helper/uniform/transport/border allowances and retrenchment require setting `has_unmodelled_exemptions_or_perquisites: true`.
  - Fix idea: Add Rule 2BB / s.10(10B) rules in M3 once sourced.
- **G-SAL-04 (M): Employer perquisite valuation lives in separate pack `SALPERQ_FY2526`.**
  - Why it matters: `SALEXEMP_FY2526` intentionally does not import or compute `s.17(2)` perquisites directly; integration engine wires `SALPERQ_FY2526` per-employer additions prior to `SALEXEMP_FY2526` (per Z2 contract boundary).
- **G-SAL-05 (L): Form 16 TAN/PAN fields omitted cleanly per R4 privacy/public-repo constraint.**
  - Why it matters: Caller identifies employers via synthetic `id` and optional `certificate_ref`. Real filing XML extraction maps TAN separately outside synthetic rule packs.
- **G-SAL-06 (L): Pre-1995 vs post-2023 leave encashment transition edge depends on user supplying accurate `prior_exempt_leave_encashment`.**
  - Why it matters: Pack trusts user-supplied prior exempt amount rather than inspecting prior-year assessments.
