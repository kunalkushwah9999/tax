# OPEN_QUESTIONS - ICI_0_1

Numbered; each gives the rule id, what is unsure, the two readings, which one the code uses, and who could settle it. None of these is settled; nothing here is a legal conclusion.

**1. R-ICI-09 - who performs inter-head set-off and carry-forward (sections 70-72 and following)?**
Unsure: the task of `LIABILITY_FY2526` does not list set-off, the skeleton has `set_off{applied, carry_forward_out}`, and a salaried old-regime taxpayer with a self-occupied house loan is the commonest case.
Readings: (A) producers deliver heads *after* set-off, non-negative, and some pack performs set-off before ICI is built; (B) producers deliver signed heads *before* set-off and the liability side performs it.
Code uses: both are representable. Negative loss fields mean "before set-off" and give a `SET_OFF_PENDING` warning; consumers without set-off return `SCOPE_BLOCKED`; negative plus non-empty `applied` is an error.
Settles: Team Lead (ADR). Filed as QUESTION DEV-04_Q-001.

**2. R-ICI-07 - the rule that a person attains an age on the day preceding the birthday.**
Unsure: the golden cases G19-G22 assume it; the legal authority was not read this session. Source `S-AGE-ATTAINMENT` is `SECONDARY_SOURCE`; parameter status `NEEDS_VERIFICATION`.
Readings: (A) preceding day (code); (B) on the birthday itself - this would move a person born on 1 April out of the senior/super-senior category for the year in which they turn 60/80 on 1 April.
Settles: a CA or an official page.

**3. R-ICI-07 - the thresholds 60 and 80 and the words "at any time during the previous year".**
Unsure: taken from memory (`S-AGE-DEFINITIONS`, `MEMORY_ONLY`); section numbers deliberately not cited. Code uses 60 and 80 read from the schema parameters. Settles: official page / CA.

**4. R-ICI-07 - a 29 February birthday in a non-leap year.**
Readings: anniversary on 28 February or on 1 March. Code uses 1 March. This cannot change the category at the 31 March test (both dates fall before it) so it has no effect on FY-end categories. Settles: Team Lead; low priority.

**5. R-ICI-08 - where does virtual-digital-asset income go?**
`VDA_115BBH` is accepted under `capital_gains.special` only. If a taxpayer's VDA income is business income, ICI 0.1 has no place for a special-rate business bucket. Readings: (A) producers classify it as capital gains; (B) add `business_profession.special` in 0.2. Code uses (A). Settles: Team Lead with DEV-02 and DEV-03.

**6. R-ICI-10 - the allowed new-regime Chapter VI-A sections.**
The list `80CCD_2, 80CCH_2, 80JJAA` is from memory (`S-115BAC-NEW-REGIME-DEDUCTIONS`, `MEMORY_ONLY`), status `NEEDS_VERIFICATION`. It only drives a warning, never a number. Settles: official page / CA.

**7. R-ICI-10 - meaning of `chapter_via_allowed` against `by_section`.**
Readings: (A) equal to the sum; (B) at most the sum, because an overall limit may apply. Code uses (B): equal is silent, lower warns, higher is an error. Settles: Team Lead with DEV-01 (deductions owner).

**8. R-ICI-05 - signs of capital-gain and other-source amounts.**
Code requires non-negative amounts, i.e. gains after intra-head set-off. If DEV-02 needs to hand over a bucket loss, a new key is needed. Settles: DEV-02 through QUESTIONS.

**9. R-ICI-06 - ITA_2025 shape.**
The 2025 Act shape (tax year) is accepted structurally so that packs can be re-targeted, but no Sprint 1 pack uses it and the legal mapping is `UNMAPPED`. Settles: Team Lead (Sprint 2).
