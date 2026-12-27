# OPEN_QUESTIONS - PRIVACY_DPDP (WIP chunk 3 of M1)

A reviewer should read OQ-001, OQ-002, OQ-025 and OQ-015 first. Law-related candidates carry their reading level (Act: PRIMARY_TEXT_READ; Rules and CERT-In directions: SECONDARY_SOURCE; the rest MEMORY_ONLY) and stay NEEDS_VERIFICATION until a lawyer confirms.

## OQ-001
- Applies to: RS-05
- Unsure of: What record-keeping duty, if any, falls on TaxDesk itself as a software intermediary (as opposed to the taxpayer or a CA)?
- Reading A: Duties sit with the taxpayer and the CA; TaxDesk may erase on request.
- Reading B: TaxDesk must keep prepared-return records for a statutory period.
- This pack uses: Neither: retention for CASE_DATA stays UNDECIDED and no number is written.
- Who can settle it: lawyer or CA (S-ita-1961-record-duties)

## OQ-002
- Applies to: RS-05
- Unsure of: How should erasure on the owner's request be reconciled with any duty found under OQ-001?
- Reading A: Erase everything at once.
- Reading B: Erase identifying fields but keep a minimal de-identified computation record for the required period.
- This pack uses: Neither. The only fact used is that 5.5.0 has owner deletion (CONTEXT s2). Update 2026-12-09: Rule 8(3) of the DPDP Rules adds a one-year minimum for some data and logs; see OQ-025.
- Who can settle it: lawyer

## OQ-003
- Applies to: DI-029, RS-08
- Unsure of: Which fields does an audit entry hold (actor alias, address, object id, time) and who may read GET /api/audit?
- Reading A: Entries hold the alias and object id only.
- Reading B: Entries also hold the client address.
- This pack uses: Neither; the inventory marks fields NOT_STATED.
- Who can settle it: lead (5.5.0 schema)

## OQ-004
- Applies to: RS-08
- Unsure of: Is there a mandated minimum period for keeping security or system logs, and how does it sit with erasure?
- Reading A: A fixed minimum exists and logs must be kept for it.
- Reading B: No minimum applies to TaxDesk.
- This pack uses: Neither; no period is used. Candidates are MEMORY_ONLY. Update 2026-12-10: Rules 6(1)(e) and 8(3) set one year in stated circumstances and CERT-In direction (iv) sets a rolling 180 days of ICT-system logs in India (all SECONDARY_SOURCE); see OQ-025 and OQ-026.
- Who can settle it: official text, then lawyer

## OQ-005
- Applies to: DI-031, RS-11
- Unsure of: Does 5.5.0 make backups or snapshots, and can a deleted user be restored from them?
- Reading A: No backups exist.
- Reading B: Backups exist and may hold erased users.
- This pack uses: Inventory lists backups as NOT_IN_CONTEXT.
- Who can settle it: lead

## OQ-006
- Applies to: DI-004, DI-005
- Unsure of: How are the TOTP secret and the ten recovery codes stored (hashed, encrypted or plain)?
- Reading A: Recovery codes hashed; TOTP secret encrypted.
- Reading B: Either is plain.
- This pack uses: Neither; both marked NOT_STATED.
- Who can settle it: lead (5.5.0 code)

## OQ-007
- Applies to: DI-010
- Unsure of: Is the client address (X-Real-IP) written to any log, counter or record, or used only in memory?
- Reading A: Memory only.
- Reading B: Stored for lockout or audit.
- This pack uses: Neither; marked NOT_STATED.
- Who can settle it: lead

## OQ-008
- Applies to: DI-006
- Unsure of: How long is the failed-proof counter kept and is it keyed by account, by address, or both?
- Reading A: By account, reset after the pause.
- Reading B: By address as well, kept longer.
- This pack uses: Neither; marked NOT_STATED.
- Who can settle it: lead

## OQ-009
- Applies to: DI-014, DI-019
- Unsure of: Which fields do the PROFILE, DOCUMENT and SOURCE_* operations and the ITR-1 JSON intake store (identity number, date of birth, address, bank details)?
- Reading A: Only the figures needed for salary and interest.
- Reading B: Identity and bank fields from the JSON are kept too.
- This pack uses: Items are classed at the higher level (S3_FINANCIAL) until known.
- Who can settle it: lead

## OQ-010
- Applies to: DI-020
- Unsure of: Are the 17 ITR-form guide answers stored with the case or only evaluated in the request?
- Reading A: Only evaluated.
- Reading B: Stored with the case.
- This pack uses: Neither; marked NOT_STATED.
- Who can settle it: lead

## OQ-011
- Applies to: DI-021, DI-024
- Unsure of: After a grant ends or the owner deletes the case, what happens to preparer notes and to exports already downloaded?
- Reading A: Notes are deleted with the case; downloaded exports are outside our control.
- Reading B: Notes stay for the preparer's own workflow.
- This pack uses: Neither; the schedule only says access ends at expiry or revocation (PROPOSAL).
- Who can settle it: lead and founder

## OQ-012
- Applies to: DI-026
- Unsure of: Support tickets are free text: what is the retention, and may the ticket owner erase one?
- Reading A: Short fixed retention, owner may erase.
- Reading B: Kept long for service history.
- This pack uses: Neither; no number written.
- Who can settle it: founder

## OQ-013
- Applies to: DI-030
- Unsure of: How are record keys rotated and destroyed, and can destroying a key serve as erasure?
- Reading A: Keys are per user and can be destroyed.
- Reading B: One shared key; no per-user destruction.
- This pack uses: Neither; marked NOT_STATED.
- Who can settle it: lead

## OQ-014
- Applies to: DI-028, RS-09
- Unsure of: When real fees are charged, which invoice and tax records must be kept, and for how long?
- Reading A: Standard commercial record-keeping applies.
- Reading B: Additional rules apply to this service.
- This pack uses: Out of Sprint 1 scope; no number written.
- Who can settle it: CA or lawyer, later

## OQ-015
- Applies to: WHOLE PACK
- Unsure of: Is TaxDesk the decision-maker for customers' data and a service provider for CA firms' clients, or something else? Could it be classed as a large-volume or significant handler?
- Reading A: Decision-maker for individuals; service provider for CA firms.
- Reading B: Joint or separate decision-makers with the firm.
- This pack uses: Neither; the pack avoids role labels until a lawyer answers.
- Who can settle it: lawyer

## OQ-016
- Applies to: WHOLE PACK
- Unsure of: The official DPDP Act and Rules text has not been read in this chunk. Which obligations apply from which date?
- Reading A: All obligations apply from the Rules' first commencement.
- Reading B: Obligations phase in over time.
- This pack uses: No clause or date is cited; reading is MEMORY_ONLY. Update 2026-12-10: the Act was read in full (India Code copy, PRIMARY_TEXT_READ); the Rules and the CERT-In directions were read in full in third-party copies (SECONDARY_SOURCE); IT Act sections 43A and 72A and the SPDI Rules are still unread.
- Who can settle it: DEV-07, next session (primary text)

## OQ-017
- Applies to: WHOLE PACK
- Unsure of: Will the product allow taxpayers under 18 (for example a minor with income)?
- Reading A: Block under-18 sign-up in Sprint 1.
- Reading B: Allow with a guardian flow.
- This pack uses: Neither; decision for the founder and lawyer.
- Who can settle it: founder and lawyer

## OQ-018
- Applies to: WHOLE PACK
- Unsure of: Which hosting region will be used, and will any provider outside India touch personal data?
- Reading A: India only.
- Reading B: Some provider or backup outside India.
- This pack uses: Neither; decision pending (M3 buy list).
- Who can settle it: founder

## OQ-019
- Applies to: ALL ITEMS marked NOT_STATED
- Unsure of: For each inventory item: which storage profile holds it, what protects it at rest, and who can read it? CONTEXT s2 lists three storage profiles but gives no per-item placement.
- Reading A: All persisted items sit in the encrypted record storage.
- Reading B: Some items sit outside it (plain tables or logs).
- This pack uses: Items are marked NOT_STATED rather than guessed.
- Who can settle it: lead (a table from the 5.5.0 schema would settle this)

## OQ-020
- Applies to: DI-011
- Unsure of: Does an idempotency receipt store the response body (which could contain case figures) or only the request id?
- Reading A: Only the id and a status.
- Reading B: The whole response.
- This pack uses: Item classed S3_FINANCIAL until known.
- Who can settle it: lead

## OQ-021
- Applies to: DI-001, RS-01
- Unsure of: Is there an account-deletion path, and what happens to audit entries and grants that name the alias?
- Reading A: Account can be deleted; audit entries keep a non-reversible reference.
- Reading B: No account deletion exists yet.
- This pack uses: Neither; marked NOT_STATED.
- Who can settle it: lead and lawyer

## OQ-022
- Applies to: WHOLE PACK
- Unsure of: Has the Government notified any startup exemption under section 17(3) of the Act (relief from sections 5, 8(3), 8(7), 10 and 11), and would a TaxDesk company qualify?
- Reading A: A notification exists and TaxDesk qualifies.
- Reading B: None exists, or TaxDesk does not qualify.
- This pack uses: Neither; the Rules text read contains no such exemption and no separate notification was searched for.
- Who can settle it: lawyer

## OQ-023
- Applies to: RS-06 (all purposes)
- Unsure of: For each purpose, is the lawful basis consent (section 6) or voluntary provision for a specified purpose (section 7(a))?
- Reading A: Consent for every purpose, with a notice and a clear affirmative act each time.
- Reading B: Section 7(a) for purposes the person starts, such as preparing their own computation; consent for the rest.
- This pack uses: Neither; the lawful-basis table is the next deliverable and will show both readings per purpose.
- Who can settle it: lawyer

## OQ-024
- Applies to: WHOLE PACK
- Unsure of: Until the eighteen-month date, which rules bind TaxDesk's security and privacy duties: IT Act section 43A and the SPDI Rules, and the CERT-In directions (6-hour incident reports, 180-day logs, a point of contact)?
- Reading A: Those rules apply now and until section 44(2) of the Act starts.
- Reading B: They are already superseded in practice.
- This pack uses: Neither. IT Act 43A and the SPDI Rules are not read (MEMORY_ONLY); the CERT-In directions are read in a third-party copy (SECONDARY_SOURCE).
- Who can settle it: lawyer; DEV-07 to read the remaining texts

## OQ-025
- Applies to: RS-01, RS-05
- Unsure of: Rule 8(3) of the DPDP Rules says a fiduciary keeps personal data, traffic data and logs of processing for at least one year from the processing, for the Seventh Schedule purposes, then erases unless another law requires more. Does this reach TaxDesk's case data and logs, and how does it fit with an owner's deletion of a case and with any account-erasure path (the annex records what 5.5.0 does today)?
- Reading A: It applies to every fiduciary: erasure of the data and logs it covers must wait a year.
- Reading B: It applies only where a Seventh Schedule purpose needs the data (State information requests), so ordinary erasure continues.
- This pack uses: Neither; classes stay UNDECIDED.
- Who can settle it: lawyer

## OQ-026
- Applies to: RS-08
- Unsure of: Rule 6(1)(e) (one year) and CERT-In direction (iv) (a rolling 180 days, kept in India) both ask for logs to be kept. Which of TaxDesk's logs (application audit list, server and proxy logs) must be time-based and for how long, and may a user's erasure remove their rows from them?
- Reading A: Every log is kept for the longer period and is outside user erasure.
- Reading B: Only security logs of the hosting layer are caught; the application audit list is a business record.
- This pack uses: Neither; the annex records what the 5.5.0 audit list does today.
- Who can settle it: lead and lawyer
