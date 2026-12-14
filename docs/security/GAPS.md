# GAPS - S1 threat model (DEV-07)

Written in STEP 3 by re-reading the whole slice three ways. Severity is for the *slice*: HIGH means the model cannot be relied on for that point until it is fixed. Status of everything here: DRAFT_UNAPPROVED.

Columns: id, gap or disadvantage, severity, fix or next step, who (and a test id where one proves it).

## As a hostile reviewer

| ID | Gap or disadvantage | Severity | Fix or next step | Who |
|---|---|---|---|---|
| G01 | The 5.5.0 source was not read. Every EXISTS, PARTIAL and MISSING row rests on the task text or the stale 3.0.0 README; every UNKNOWN row is a guess waiting for a read. | HIGH | Run `python3 -I docs/security/tools/verify_source_claims.py --repo .` at the repo root and give the output to the next DEV-07 session; r2 upgrades rows and flips `source_verification`. | FOUNDER, then DEV-07 (NEEDS_FOUNDER_INPUT) |
| G02 | No control has a written test: all 82 are NOT_WRITTEN. The model is a plan, not assurance, and the residual scores are conditional on tests that do not exist. | HIGH | Write the P0 tests first: SEC-T01-01, SEC-T02-02, SEC-T16-01, SEC-T07-02, SEC-T05-02. | DEV-06, DEV-09 (SEC-T01-01) |
| G03 | Likelihood and impact are one author's judgement, with no incident data. The ranking could be wrong, especially the 12-point group. | MEDIUM | A second reviewer re-scores; re-score again after the first penetration test and after the source read. | FOUNDER, lead |
| G04 | DEV-09's levels L1-L10 are assumed (decision D07-002). If the real meanings differ, the level column misleads. | MEDIUM | Replace the table in section 0.3 of the threat model; the `kind` column stays meaningful and the checker re-validates. | Lead, DEV-09 |
| G05 | DEV-06 and DEV-08 roles are assumed by layer (D07-003); some owners may be wrong. | MEDIUM | Edit the `owner` and `with` fields on the cards; the checker only needs one of the four names. | Lead |
| G06 | The checker proves structure only. A clean pass can create false comfort. | MEDIUM | README and section 9 say so; require a human read before anyone writes "reviewed". | Lead |
| G07 | One author finds the threats an author thinks of. Unknown unknowns remain (mobile app, WhatsApp share flows, future filing connection with e-filing credentials). | MEDIUM | Independent review; the penetration-test scope list comes in slice S4; never store e-filing passwords (T13, T19). | FOUNDER |
| G08 | `claims.json` uses grep-level patterns: they miss code in other files and can hit comments. | LOW | Treat hits as reading pointers; r2 replaces them with line-level evidence from a person. | DEV-07 |
| G09 | The manifest format is a guess (ICI_0_1's file was not read; D07-008). | LOW | Lead states the expected format; `make_manifest.py` is a small change. | Lead |
| G10 | OWASP ids and the NIST reference are from memory (MEMORY_ONLY). | LOW | Verify before quoting them outside the repo. | DEV-07 |
| G11 | The CERT-In and DPDP clocks are SECONDARY sources and the scope for a small body corporate is unclear. | MEDIUM | Lawyer review in slice S2 before the incident playbook (T05) is final; see the questions below. | FOUNDER (SEC-T05-01) |
| G12 | The Oracle idle-reclaim rule and the effect of Pay-As-You-Go are PROMPT_FACT only. | MEDIUM | Slice S3 checks Oracle's own documentation and states the date it was checked. | DEV-07 S3 (SEC-T17-02) |
| G13 | Six watch-list items have no cards and may be under-weighted. | LOW | Re-score after the source read; promote any that reach 10 or more. | DEV-07 |
| G14 | Scores assume real taxpayer data is stored. A synthetic-data pilot can postpone some P0 items. | LOW | Founder decides the pilot data rule and writes it into the pilot plan. | FOUNDER |

## As a CA

| ID | Gap or disadvantage | Severity | Fix or next step | Who |
|---|---|---|---|---|
| G15 | A firm, staff and client model (assignment, owner role, per-client access log) may not exist in 5.5.0, yet T01 and T10 depend on it. | HIGH | Design it before the CA beta (P2); do not onboard a firm earlier; the matrix test must cover it. | DEV-08 (SEC-T10-01) |
| G16 | Who is the data fiduciary and who the processor when a firm stores client data is not modelled here. | MEDIUM | Slice S2 gives both models and the contract consequences. | DEV-07 S2 |
| G17 | A CA who files on the portal with a client's own login is outside TaxDesk's control (T13): our controls end at export. | MEDIUM | Tell users plainly never to share e-filing credentials with the product; the client's own confirmation gates export (SEC-T13-04). | DEV-06 (SEC-T13-04) |
| G18 | CA staff download client files all day; a booby-trapped upload (T09) reaches their own computers. | MEDIUM | Allow-list uploads, serve as attachment, warn staff in the UI (SEC-T09-01). | DEV-08 (SEC-T09-01) |
| G19 | Export to Excel or CSV can carry formula cells that run on the CA's machine. | LOW | Neutralise leading formula characters on export (SEC-T09-03). | DEV-08 (SEC-T09-03) |

## As a taxpayer on a cheap phone

| ID | Gap or disadvantage | Severity | Fix or next step | Who |
|---|---|---|---|---|
| G20 | 2FA, recovery delays and step-up add friction; a person without a smartphone or with a lost SIM can be locked out. | MEDIUM | Offer authenticator app and e-mail routes, a clear recovery page in English and Hindi, and test with real users (not done). | DEV-08 (SEC-T03-02) |
| G21 | Shared devices and cached pages after logout are only on the watch list (W02). | MEDIUM | Send no-store on authenticated pages, add an idle timeout, show a clear log-out. | DEV-08 |
| G22 | The anti-phishing footer and banner text are specified but not written, and not in Hindi. | MEDIUM | Draft in slice S2 together with the consent texts (en and hi). | DEV-07 S2 (SEC-T08-03) |
| G23 | SMS OTP can fail (network, SIM swap); not everyone can use an authenticator app. | LOW | Keep e-mail recovery with a delay and notices; prefer app 2FA where possible (SEC-T12-04). | DEV-06 (SEC-T12-04) |

## Process gaps

| ID | Gap or disadvantage | Severity | Fix or next step | Who |
|---|---|---|---|---|
| G24 | No independent penetration test is planned or budgeted; independent security reviews are 0. | MEDIUM | Scope list in slice S4; budget a small test before the CA beta. | FOUNDER |
| G25 | Slices S3 and S4 deliver the scripts and baselines that T04, T06, T08 and T17 depend on; until then those mitigations exist only on paper. | MEDIUM | Deliver S3 and S4 next, each script with a dry-run test (SEC-T04-01). | DEV-07 S3 and S4 |

## Questions to put to a lawyer, a CA and a security tester

1. Lawyer: does the CERT-In 6-hour report and 180-day log rule apply to a small start-up as a body corporate, and what exactly must be reported? Is the 72-hour DPDP report to the Board due only after the core duties start (about May 2027)?
2. Lawyer: can the support policy "never reset 2FA on request" and a 24 to 72 hour recovery delay conflict with any duty to the user?
3. CA: what do firms do today when staff leave, and what access log would a firm owner actually use?
4. CA: is a "client's own confirmation before export" step acceptable in an assisted-filing workflow?
5. Security tester: which three attacks would you try first against a single Always Free VM running Nginx, a JDK-only Java server and MySQL?

## What was fixed in this pass

The first draft had no checker for the STRIDE matrix, the owner set or the test references; the tools now check them (see the report for counts). The summary table is generated instead of typed. Everything above was left because it needs the source, a second person or a later slice.
