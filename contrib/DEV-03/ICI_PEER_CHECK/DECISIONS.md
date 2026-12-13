# DEV-03 S1 - DECISIONS (taken without asking, per ADR-011)

| ID | Decision | Why | Reversible by |
|---|---|---|---|
| D-01 | Make the check against the COMMON RULES FACTS; mark every finding CANDIDATE | Repo unreachable from the sandbox (git: no network; web fetch: stale snapshot without rulepacks/) | HANDOFF step 1 (confirm against SPEC.md) |
| D-02 | PRES outputs = what a s.44AD/44ADA/44AE computation must emit, not the delivered code | PRES zip not attached; told not to rebuild or touch it | Attach the PRES zip, rerun PC-01, PC-09, PC-15 against it |
| D-03 | Zip is `DEV-03_ICI_PEER_CHECK_M1_r1.zip`; the main report is `contrib/DEV-03/ICI_PEER_CHECK.md` (as the ROLE block names it); supporting files live in `contrib/DEV-03/ICI_PEER_CHECK/` | COMMON RULES zip pattern assumes a pack folder; this slice has none | Lead renames |
| D-04 | MANIFEST line format: `<sha256>  <size>  <repo-relative path>`, sorted by path, MANIFEST itself excluded | ICI_0_1's exact format was not readable | One-line change in the packaging script and the verifier |
| D-05 | Vectors use logical inputs named by the FACTS dotted paths, not full ICI documents | Real document shape unknown; a guessed shape would give false precision | S2 scenarios use a full assumed shape (assumption A6) |
| D-06 | Legal constants used by vectors live in `params.json` with a 1961 and a 2025 citation and a reading level; none in code | HARD RULE 4 | n/a |
| D-07 | Method steps (e) property tests and (g) security/REST are not applicable to a report slice; (d) mutation check is applied to the checker itself | No pack, no interface | n/a |
| D-08 | Proposed rounding for statutory floors: CEILING to paise (PRODUCT_POLICY proposal, not law) | Rounding below a "not less than" floor is the unsafe direction | CA decision (PC-15) |
| D-09 | Until ICI defines one, DEV-03 packs return status `INPUT_REJECTED` with `results.error {code, path}` for bad input | The assembler needs a uniform stop signal (PC-12) | Replace by ICI's vocabulary |
| D-10 | Honest wording lint: the checker fails on unmeasured-capacity verbs, approval claims, Drive links, PAN/Aadhaar/e-mail/phone-like strings | HARD RULES 1-3, 8 | n/a |
