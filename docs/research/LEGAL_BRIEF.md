# WP F07 — Lawyer & Compliance Brief (`NOT LEGAL ADVICE`, `DRAFT_UNAPPROVED`)

This brief consolidates open legal/regulatory items for practicing legal counsel and CA review (`H-4`). It answers **no** legal question as fact.

| Urgency | Topic | Source Ref | Question for Counsel | Interim Control |
|---|---|---|---|---|
| P0 | DPDP Act 2023 & Rules 2025 | `rulepacks/PRIVACY_DPDP/OPEN_QUESTIONS.md`, `docs/security/G11` | Fiduciary vs processor role for CA firms & clients; breach clock; consent notices | Draft notices + zero trackers + `0` browser storage keys |
| P0 | Grievance Officer & Legal Docs | `SL1-12` | Replace `grievance-placeholder@example.invalid`; review Terms, Privacy, Retention | Marked `DRAFT_NOT_LAUNCHED` |
| P0 | Brand & Trademark | `H-15` | Clear IP India Class `9/35/36/42` (`ReduceTax` at `reducetax.in` collides with `ReduceTaxPe`; check `ShuddhKar` vs `LowTax`) | Held at `LowTax` pending decision |
| P1 | Draft-Only Disclaimers & Ads | `H1`, `E08` | Confirm allowed phrasing on non-CA-reviewed computation platform | All `claims.* = false`; DRAFT banner always shown |
| P1 | GST on SaaS Subscription | `WP C12` | Confirm SAC code, place of supply & GST rate | No live payments enabled (`FUTURE-06`) |
| P1 | CERT-In Directions (2022) | `CERTIN_DIRECTIONS_MAP.md` | Confirm incident reporting clocks & log retention window | Structured logs omit PII (`C17`/`D11`) |
| P2 | CBDT ERI Intermediary Rules | `FUTURE-08` | Requirements before adding electronic filing | Zero filing code enabled |
| P2 | Data Localization & Cross-Border | `C10` | Oracle Cloud India region pinning & backup custody | Local SQLite/loopback dev only |
