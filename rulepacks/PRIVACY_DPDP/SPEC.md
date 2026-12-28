# PRIVACY_DPDP - SPEC (WIP chunk 3 of Milestone M1)

Status: DRAFT_UNAPPROVED. Pack version 0.0.3. All claim flags in pack.json are false. Owner: DEV-07. Peer checker: DEV-08.

Clauses cited here come from the Act (India Code copy, read in full: PRIMARY_TEXT_READ), the Rules and the CERT-In directions (third-party copies, read in full: SECONDARY_SOURCE). Everything else is MEMORY_ONLY. Whether a clause applies to TaxDesk is NEEDS_VERIFICATION until a lawyer confirms. Synthetic data only.

## 1. What this chunk covers

- Inventory of every data item the running application touches, derived only from PROJECT-CONTEXT v1 (section 2 and the API list in section 6). Observations of what the sealed baseline's code does are kept in a separate annex (contrib/DEV-07/CODE_OBSERVATIONS_5_5_0.md) and are not merged here.
- Proposed purposes, a data-flow map, and a retention schedule skeleton in which every class is UNDECIDED.
- 26 open questions, each with two readings and a person who can settle it.
- Not in this chunk: lawful-basis table, notices (English and Hindi), data-principal request SOP, breach runbook, DPIA, vendor questionnaire, scenarios, mutation check. See section 9.

## 2. How the inventory was derived

Each item carries a `basis`: STATED_IN_CONTEXT (CONTEXT says it exists), INFERRED_FROM_API (CONTEXT lists a route or operation but not its fields), or NOT_IN_CONTEXT (CONTEXT is silent). Anything not fully stated is linked to an open question; nothing is guessed. The 5.5.0 application uses synthetic data only; the inventory describes what the same data would be if it were real.

Handling classes are project-defined, not legal categories: S1_LOW (no person-linked content), S2_PERSONAL (relates to a person, limited harm), S3_FINANCIAL (income, tax or identity-document data), S4_SECRET (credentials and keys). When the content of an item is unknown, it is given the higher plausible class.

## 3. Proposed purposes

| Id | Purpose | Status |
|---|---|---|
| P-AUTH | Authenticate users and keep accounts secure | PROPOSED |
| P-SESSION | Keep a signed-in or anonymous session and block cross-site request forgery | PROPOSED |
| P-ABUSE | Limit repeated failed attempts and other abuse | PROPOSED |
| P-PREP | Prepare the tax computation the case owner asked for | PROPOSED |
| P-SHARE | Share a case with a chosen preparer for a limited time, on the owner's consent | PROPOSED |
| P-SUPPORT | Handle support tickets | PROPOSED |
| P-QUOTE | Show price quotes (design and mock only in Sprint 1) | PROPOSED |
| P-ADMIN | Administer prices and service settings | PROPOSED |
| P-AUDIT | Keep an audit trail of security-relevant actions | PROPOSED |
| P-RELIABLE | Make requests safe to retry and keep stored records consistent | PROPOSED |
| P-PROTECT | Protect stored records (encryption keys, backups) | PROPOSED |
| P-ERASE | Carry out an owner's deletion request | PROPOSED |

All purposes are PROPOSED. The founder and a lawyer must confirm them before any notice is written.

## 4. Data inventory (31 items in the running application)

| Id | Item | Basis | Class | Purposes | Storage | Visible to | Retention | Open questions |
|---|---|---|---|---|---|---|---|---|
| DI-001 | Account alias (login name) | STATED_IN_CONTEXT | S2_PERSONAL | P-AUTH | PERSISTED_UNSPECIFIED | OWNER, NOT_STATED | RS-01 | OQ-019, OQ-021 |
| DI-002 | Role (CUSTOMER, PREPARER or ADMIN) | STATED_IN_CONTEXT | S2_PERSONAL | P-AUTH | PERSISTED_UNSPECIFIED | OWNER, NOT_STATED | RS-01 | OQ-019 |
| DI-003 | Password verifier (salted hash) | STATED_IN_CONTEXT | S4_SECRET | P-AUTH | PERSISTED_UNSPECIFIED | SERVER_ONLY | RS-02 | OQ-019 |
| DI-004 | Authenticator-app (TOTP) secret | STATED_IN_CONTEXT | S4_SECRET | P-AUTH | NOT_STATED | SERVER_ONLY | RS-02 | OQ-006, OQ-019 |
| DI-005 | Recovery codes (ten one-time codes) | STATED_IN_CONTEXT | S4_SECRET | P-AUTH | NOT_STATED | SERVER_ONLY | RS-02 | OQ-006, OQ-019 |
| DI-006 | Failed-proof counter and pause timestamp | STATED_IN_CONTEXT | S2_PERSONAL | P-ABUSE | PERSISTED_UNSPECIFIED | SERVER_ONLY | RS-04 | OQ-008, OQ-019 |
| DI-007 | Session identifier (cookie value) | STATED_IN_CONTEXT | S4_SECRET | P-SESSION | PROCESS_MEMORY | SERVER_ONLY | RS-03 | - |
| DI-008 | CSRF token | STATED_IN_CONTEXT | S2_PERSONAL | P-SESSION | NOT_STATED | SERVER_ONLY | RS-03 | OQ-019 |
| DI-009 | Anonymous bootstrap session | STATED_IN_CONTEXT | S1_LOW | P-SESSION | PROCESS_MEMORY | SERVER_ONLY | RS-03 | - |
| DI-010 | Client IP address (X-Real-IP behind a proxy) | STATED_IN_CONTEXT | S2_PERSONAL | P-ABUSE, P-SESSION | NOT_STATED | NOT_STATED | RS-12 | OQ-007, OQ-019 |
| DI-011 | Request-id idempotency receipt | STATED_IN_CONTEXT | S3_FINANCIAL | P-RELIABLE | NOT_STATED | SERVER_ONLY | RS-12 | OQ-020, OQ-019 |
| DI-012 | Case record envelope (case id, owner, revision, archive state) | STATED_IN_CONTEXT | S2_PERSONAL | P-PREP | ENCRYPTED_RECORD_STORAGE | OWNER, GRANTED_PREPARER | RS-05 | - |
| DI-013 | Case name (label) | STATED_IN_CONTEXT | S2_PERSONAL | P-PREP | ENCRYPTED_RECORD_STORAGE | OWNER, GRANTED_PREPARER | RS-05 | - |
| DI-014 | Taxpayer profile (PROFILE operation) | INFERRED_FROM_API | S3_FINANCIAL | P-PREP | ENCRYPTED_RECORD_STORAGE | OWNER, GRANTED_PREPARER | RS-05 | OQ-009 |
| DI-015 | Salary figures | STATED_IN_CONTEXT | S3_FINANCIAL | P-PREP | ENCRYPTED_RECORD_STORAGE | OWNER, GRANTED_PREPARER | RS-05 | - |
| DI-016 | Ordinary bank-interest figures | STATED_IN_CONTEXT | S3_FINANCIAL | P-PREP | ENCRYPTED_RECORD_STORAGE | OWNER, GRANTED_PREPARER | RS-05 | - |
| DI-017 | Proposal, confirmation and review state | STATED_IN_CONTEXT | S2_PERSONAL | P-PREP, P-SHARE | ENCRYPTED_RECORD_STORAGE | OWNER, GRANTED_PREPARER | RS-05 | - |
| DI-018 | Computed assessment result | STATED_IN_CONTEXT | S3_FINANCIAL | P-PREP | NOT_STATED | OWNER, GRANTED_PREPARER | RS-05 | OQ-019 |
| DI-019 | Document and source records (including ITR-1 JSON intake) | INFERRED_FROM_API | S3_FINANCIAL | P-PREP | ENCRYPTED_RECORD_STORAGE | OWNER, GRANTED_PREPARER | RS-05 | OQ-009 |
| DI-020 | ITR-form guide declarations (17 questions) | STATED_IN_CONTEXT | S3_FINANCIAL | P-PREP | NOT_STATED | OWNER | RS-05 | OQ-010, OQ-019 |
| DI-021 | Preparation export (JSON) | STATED_IN_CONTEXT | S3_FINANCIAL | P-PREP | NOT_STATED | OWNER, NOT_STATED | RS-05 | OQ-011, OQ-019 |
| DI-022 | Share grant (case, preparer, purpose, 1-30 day window) | STATED_IN_CONTEXT | S2_PERSONAL | P-SHARE | PERSISTED_UNSPECIFIED | OWNER, GRANTED_PREPARER | RS-06 | OQ-019 |
| DI-023 | Grant revocation record | STATED_IN_CONTEXT | S2_PERSONAL | P-SHARE | PERSISTED_UNSPECIFIED | OWNER, GRANTED_PREPARER | RS-06 | OQ-019 |
| DI-024 | Preparer note on a case | STATED_IN_CONTEXT | S3_FINANCIAL | P-SHARE | NOT_STATED | OWNER, GRANTED_PREPARER | RS-06 | OQ-011, OQ-019 |
| DI-025 | Preparer directory entry | INFERRED_FROM_API | S2_PERSONAL | P-SHARE | NOT_STATED | NOT_STATED | RS-01 | OQ-019 |
| DI-026 | Support ticket (text, status, updates) | STATED_IN_CONTEXT | S3_FINANCIAL | P-SUPPORT | NOT_STATED | OWNER, ADMIN | RS-07 | OQ-012, OQ-019 |
| DI-027 | Price list (admin-set prices) | STATED_IN_CONTEXT | S1_LOW | P-ADMIN | PERSISTED_UNSPECIFIED | ADMIN, NOT_STATED | RS-09 | OQ-019 |
| DI-028 | Price quote | INFERRED_FROM_API | S2_PERSONAL | P-QUOTE | NOT_STATED | OWNER, NOT_STATED | RS-09 | OQ-014, OQ-019 |
| DI-029 | Audit log entry | STATED_IN_CONTEXT | S2_PERSONAL | P-AUDIT | PERSISTED_UNSPECIFIED | NOT_STATED | RS-08 | OQ-003, OQ-019 |
| DI-030 | Record encryption key material | STATED_IN_CONTEXT | S4_SECRET | P-PROTECT | PERSISTED_UNSPECIFIED | SERVER_ONLY | RS-10 | OQ-013, OQ-019 |
| DI-031 | Backups or snapshots of stored records | NOT_IN_CONTEXT | S3_FINANCIAL | P-PROTECT | NOT_STATED | NOT_STATED | RS-11 | OQ-005, OQ-019 |

Storage words: PROCESS_MEMORY (lost on restart), ENCRYPTED_RECORD_STORAGE (CONTEXT s2), PERSISTED_UNSPECIFIED (CONTEXT says persisted but not where), NOT_STATED.

## 5. Planned items (not in 5.5.0)

| Id | Item | Planned by | Pack |
|---|---|---|---|
| PL-01 | Phone number (for OTP) | DEV-07 | IDENTITY_SPEC |
| PL-02 | E-mail address (for OTP and recovery) | DEV-07 | IDENTITY_SPEC |
| PL-03 | OTP codes, resend counters and attempt counters | DEV-07 | IDENTITY_SPEC |
| PL-04 | Device and session list entries (device label, last seen, address) | DEV-07 | IDENTITY_SPEC |
| PL-05 | Identity-proofing outcomes (PAN check result, DigiLocker consent reference) | DEV-07 | IDENTITY_SPEC |
| PL-06 | Consent records and privacy-notice versions | DEV-07 | PRIVACY_DPDP |
| PL-07 | Data-principal request and grievance records | DEV-07 | PRIVACY_DPDP |
| PL-08 | Breach register | DEV-07 | PRIVACY_DPDP |
| PL-09 | Source documents (salary slips, Form 16 equivalent, AIS, bank statements) | DEV-05 | to be named by DEV-05 |
| PL-10 | CA firm and staff records, firm-admin approvals, notices, practice workflow data | DEV-06 | to be named by DEV-06 |
| PL-11 | Payment provider references and fee records | DEV-08 | to be named by DEV-08 |
| PL-12 | Capital-gains working inputs (standalone module today) | DEV-01 to DEV-04 | to be named |
| PL-13 | Vendor and processor list | DEV-07 | PRIVACY_DPDP |

These arrive with later packs. They are listed so that the notices and the impact assessment are written for the product as it will be, not only as 5.5.0 is.

## 6. Data-flow map

| Flow | What happens | From | To | Items | Basis |
|---|---|---|---|---|---|
| F-01 | Visitor opens the app and receives an anonymous session and CSRF token | BROWSER | SERVER | DI-008, DI-009, DI-010 | STATED_IN_CONTEXT |
| F-02 | Register, sign in, sign out (alias, password proof, MFA proof) | BROWSER | SERVER | DI-001, DI-002, DI-003, DI-004, DI-005, DI-006, DI-007 | STATED_IN_CONTEXT |
| F-03 | Owner creates, lists, reads and edits a case | BROWSER | SERVER | DI-012, DI-013, DI-014, DI-015, DI-016, DI-017, DI-019, DI-020 | STATED_IN_CONTEXT |
| F-04 | Server writes case records to encrypted storage with revision binding | SERVER | RECORD_STORAGE | DI-012, DI-013, DI-014, DI-015, DI-016, DI-017, DI-019, DI-030 | STATED_IN_CONTEXT |
| F-05 | Case figures are assessed and a result is returned | SERVER | SERVER | DI-015, DI-016, DI-018 | INFERRED_FROM_API |
| F-06 | Owner grants a preparer access; preparer reads the case and adds notes; owner may revoke | BROWSER | SERVER | DI-022, DI-023, DI-024, DI-025 | STATED_IN_CONTEXT |
| F-07 | Owner downloads the preparation export | SERVER | BROWSER | DI-021 | STATED_IN_CONTEXT |
| F-08 | Owner deletes a case (confirm=DELETE) | BROWSER | SERVER | DI-012, DI-013, DI-014, DI-015, DI-016, DI-017, DI-019 | STATED_IN_CONTEXT |
| F-09 | Support tickets, price quotes and admin price changes | BROWSER | SERVER | DI-026, DI-027, DI-028 | STATED_IN_CONTEXT |
| F-10 | Server appends audit entries and serves the audit view | SERVER | AUDIT_LOG | DI-029 | STATED_IN_CONTEXT |
| F-11 | Reverse proxy passes the client address to the server | PROXY | SERVER | DI-010 | STATED_IN_CONTEXT |
| F-12 | Retried writes are answered from idempotency receipts | SERVER | SERVER | DI-011 | STATED_IN_CONTEXT |

All browser traffic is same-origin JSON over the routes in CONTEXT s6. Where TLS ends (at a proxy or at the server) is NOT_STATED and belongs to the hosting decision.

## 7. Retention schedule skeleton

| Class | Title | Items | What 5.5.0 does today (from CONTEXT) | Legal drivers read so far (source, reading) | Proposed retention | Decides | Open questions |
|---|---|---|---|---|---|---|---|
| RS-01 | ACCOUNT_IDENTITY | DI-001, DI-002, DI-025 | NOT_STATED: no retention rule in CONTEXT; whether an account can be deleted is not stated. | Act s.8(7) and s.12(3): erase when consent is withdrawn, when the purpose is no longer served, or on request, unless retention is necessary for the purpose or to comply with a law (S-dpdp-act-2023, PRIMARY_TEXT_READ); Rule 8(3): keep personal data, traffic data and logs of the processing for at least one year from the processing, for the Seventh Schedule purposes, then erase unless another law requires longer (S-dpdp-rules-2025, SECONDARY_SOURCE) | UNDECIDED | LAWYER | OQ-021, OQ-019, OQ-025 |
| RS-02 | CREDENTIALS | DI-003, DI-004, DI-005 | NOT_STATED: storage form of TOTP secret and recovery codes is not described. | none identified | UNDECIDED | LEAD | OQ-006, OQ-019 |
| RS-03 | SESSIONS | DI-007, DI-008, DI-009 | STATED: sessions live in memory for 30 minutes; anonymous ceiling 500, signed-in 1,000 (CONTEXT s2). | none identified | UNDECIDED | LEAD | OQ-019 |
| RS-04 | ABUSE_COUNTERS | DI-006 | STATED: failed-proof limit is persisted (CONTEXT s2). Duration and key (account or address) NOT_STATED. | none identified | UNDECIDED | LEAD | OQ-008, OQ-019 |
| RS-05 | CASE_DATA | DI-012, DI-013, DI-014, DI-015, DI-016, DI-017, DI-018, DI-019, DI-020, DI-021 | STATED: the owner can delete a case and can archive and restore it (CONTEXT s2, s6). NOT_STATED: whether deletion also reaches backups, audit entries and receipts. | Act s.8(7) and s.12(3): erase when consent is withdrawn, when the purpose is no longer served, or on request, unless retention is necessary for the purpose or to comply with a law (S-dpdp-act-2023, PRIMARY_TEXT_READ); Rule 8(3): keep personal data, traffic data and logs of the processing for at least one year from the processing, for the Seventh Schedule purposes, then erase unless another law requires longer (S-dpdp-rules-2025, SECONDARY_SOURCE); Tax-record duties said to apply to TaxDesk (CONTEXT s5: VERIFY) (S-ita-1961-record-duties, SECONDARY_SOURCE) | UNDECIDED | LAWYER | OQ-001, OQ-002, OQ-009, OQ-010, OQ-011, OQ-019, OQ-025 |
| RS-06 | CASE_SHARING | DI-022, DI-023, DI-024 | STATED: consent is purpose-limited for 1 to 30 days and can be revoked (CONTEXT s2, s6). NOT_STATED: fate of preparer notes after the grant ends. | Act s.6(10): the fiduciary must be able to prove that notice was given and consent obtained (S-dpdp-act-2023, PRIMARY_TEXT_READ) | UNDECIDED | LAWYER | OQ-011, OQ-019, OQ-023 |
| RS-07 | SUPPORT_TICKETS | DI-026 | NOT_STATED. | none identified | UNDECIDED | FOUNDER | OQ-012, OQ-019 |
| RS-08 | AUDIT_LOG | DI-029 | STATED: audit log exists and carries no amounts or messages (CONTEXT s2). Fields and readers NOT_STATED. | CERT-In direction (iv): enable logs of all ICT systems and keep them securely for a rolling 180 days within India; hand them over with an incident report or on order (S-certin-directions-2022, SECONDARY_SOURCE); Rule 6(1)(e): keep logs and personal data for one year to detect and investigate unauthorised access, unless another law requires otherwise (S-dpdp-rules-2025, SECONDARY_SOURCE); Rule 8(3): keep personal data, traffic data and logs of the processing for at least one year from the processing, for the Seventh Schedule purposes, then erase unless another law requires longer (S-dpdp-rules-2025, SECONDARY_SOURCE) | UNDECIDED | LAWYER | OQ-003, OQ-004, OQ-019, OQ-026 |
| RS-09 | QUOTES_AND_PRICES | DI-027, DI-028 | STATED: quotes only, nothing is charged (CONTEXT s2). | Our own invoices will carry record-keeping duties once real fees are charged (outside Sprint 1) (S-cgst-record-duties, MEMORY_ONLY) | UNDECIDED | FOUNDER | OQ-014, OQ-019 |
| RS-10 | KEY_MATERIAL | DI-030 | STATED: record keys sit in a record-key folder (CONTEXT s3). Rotation and destruction NOT_STATED. | Rule 6(1)(a) and (b): encryption, obfuscation, masking or tokens, and access control on the computer resources (S-dpdp-rules-2025, SECONDARY_SOURCE) | UNDECIDED | LEAD | OQ-013, OQ-019 |
| RS-11 | BACKUPS | DI-031 | NOT_STATED: CONTEXT does not say whether backups exist. | Rule 6(1)(d): measures for continued processing if data is lost or compromised, such as backups (S-dpdp-rules-2025, SECONDARY_SOURCE) | UNDECIDED | LEAD | OQ-005, OQ-019 |
| RS-12 | NETWORK_TRANSIENT | DI-010, DI-011 | NOT_STATED: whether addresses or receipts are stored is not described. | none identified | UNDECIDED | LEAD | OQ-007, OQ-020, OQ-019 |

Candidate drivers and each class's design intent are in retention_schedule.json. Design intent is a PROPOSAL for discussion. No retention period is proposed anywhere.

## 8. Where a CA or lawyer should look first

1. OQ-001, OQ-002 and OQ-025: what TaxDesk itself must keep (Rule 8(3) sets a one-year minimum for some data and logs), and how that fits with an owner's deletion request.
2. OQ-015: whether TaxDesk and a CA firm are separate decision-makers over a firm's client data.
3. OQ-005, OQ-009, OQ-019: facts about 5.5.0 that only the lead can supply. The annex records what the sealed baseline's code shows; every decision stays UNDECIDED for the Team Lead and the CA.

## 9. Still to do in M1

- Compare the Rules and the CERT-In directions with the official PDFs (to upgrade SECONDARY_SOURCE); read IT Act sections 43A and 72A and the SPDI Rules.
- Lawful-basis and purpose table; consent-notice and privacy-notice drafts in English and Hindi.
- Data-principal request SOP; breach runbook with a 6-hour clock checklist; DPIA template filled for TaxDesk; vendor risk questionnaire.
- scenarios.json, a reference model of the policies, mutation check (check_mutations.py, mutation_results.json).
