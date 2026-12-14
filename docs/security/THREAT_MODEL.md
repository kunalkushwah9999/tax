# TaxDesk threat model (STRIDE) - slice S1, DEV-07

<!-- TM:HEADER:BEGIN -->
doc_id: TM-S1
doc_version: 0.1.0-r1
status: DRAFT_UNAPPROVED
scope: TaxDesk 5.5.0 (sealed, read-only) on ONE Oracle Always Free VM (a TARGET, NOT_MEASURED)
source_verification: NOT_DONE
test_status_policy: ALL_NOT_WRITTEN
expected_threats: 20
flags: approved=false, security_reviewed=false, pentested=false, ca_reviewed=false, filing_ready=false, production_ready=false
<!-- TM:HEADER:END -->

Status: **DRAFT_UNAPPROVED**. There is no independent security review, no penetration test and no CA review behind this file. It does not say TaxDesk is secure. It says what can go wrong, how likely and how bad it is, who must fix it, and which test would prove the fix. Every test in section 7 is `NOT_WRITTEN`: nothing here has been verified.

## 0. Read this first

### 0.1 What was and was not read (honest source status)

- **Read:** the task text (COMMON RULES and the DEV-07 role block); the repo root page as a *stale stored copy dated 2026-11-04* (product at 3.0.0, folder layout older than `taxdesk/`, `rulepacks/`, `team/`); two official income-tax portal help pages on bank-account validation (search excerpts); law-firm and government summaries of the CERT-In directions (search excerpts).
- **NOT read:** every file under `taxdesk/` (AccountSecurity, RecordCrypto, Totp, RequestLimiter, FramedBackup, Server), `README.md` and `HANDOFF.md` at commit 21635dd, `team/ADR-011`, `team/ADR-012`, `rulepacks/`. Reason: the sandbox has no network (`git clone` failed with "could not resolve host"), the web fetch returned only the stale root page, tree pages are closed to bots, a blob page hit a rate limit, and raw URLs are refused unless already seen.
- **Consequence:** the "what EXISTS vs what is MISSING" column is built from three weaker sources, tagged on every row. No row is `SOURCE_READ_5_5_0`. To upgrade rows, run from the repo root: `python3 -I docs/security/tools/verify_source_claims.py --repo .` and give the output to the next DEV-07 session (section 9).

| Evidence tag | Meaning |
|---|---|
| PROMPT_FACT | Stated in the task text by the lead or founder (for example: the class names, known issues F-1 and F-2, the target deployment). |
| STALE_README_3_0_0 | Stated in the public README as rendered on the repo root page, product version 3.0.0 (2 November 2026). Older than the sealed 5.5.0, so it can be out of date. |
| SOURCE_READ_5_5_0 | A person or tool read the 5.5.0 source and found it. Unused in r1. |
| NOT_READ | Nobody has looked. The status for such a row can only be UNKNOWN. |

Legal and external facts use the repo reading levels instead: PRIMARY_TEXT_READ, EXCERPT, SECONDARY_SOURCE, MEMORY_ONLY, NEEDS_VERIFICATION. OWASP ids are quoted from memory (MEMORY_ONLY).

### 0.2 How risk is scored

Horizon: 12 months after real taxpayers' data is first stored. Likelihood and impact are the author's judgement, not measurements. **Score = L x I.** "Current" means the controls that are evidenced today (tagged rows only) and nothing planned. "Residual" is what the author expects *if every listed mitigation is built and its test passes*; it is a plan, not a status.

| L | Likelihood | Rough meaning (judgement) |
|---|---|---|
| 1 | Rare | needs a chain of rare flaws or luck; under 5% in the horizon |
| 2 | Unlikely | about 5-15% |
| 3 | Possible | about 15-40% |
| 4 | Likely | about 40-75% |
| 5 | Almost certain | over 75%; assume it will happen |

| I | Impact | Meaning |
|---|---|---|
| 1 | Negligible | no personal data; at most one user inconvenienced |
| 2 | Minor | a few users; reversible; no regulator clock starts |
| 3 | Moderate | one person's PAN, income or bank data exposed or wrong, or about a day of outage |
| 4 | Major | 100 or more people exposed, or money lost by users, or a multi-day outage in filing season; probably reportable |
| 5 | Severe | mass exposure of PAN with income or bank data, or unrecoverable data loss; founder liability; the product loses trust |

Bands: **CRITICAL 20-25, HIGH 15-19, MEDIUM 10-14, LOW 1-9.** Ranking key: score (high first), then impact (high first), then lower T-number. Threats with score 15 or more must be `when=P0` or `P1`; score 20 or more must be `P0`.

`when`: **P0** = before any real taxpayer data is stored; **P1** = before public launch; **P2** = before CA beta; **P3** = before scale.

### 0.3 Owners (assumed) and test levels (assumed)

Owners are DEV-06, DEV-08, DEV-09 or FOUNDER. The task text does not describe DEV-06 and DEV-08, so they are assigned by layer (decision D07-003): **DEV-06 = server, API, accounts, storage; DEV-08 = UI, CA workbench, document intake; DEV-09 = tests, CI, GitHub workflows; FOUNDER = operations, accounts, process.** Correct the owner of a threat by editing its card; the checker only requires one of the four names. FOUNDER-owned controls are delivered as documents and scripts by DEV-07 in slices S2-S4.

The task text refers to "DEV-09's levels L1-L10" but does not define them. The map below is an ASSUMPTION (decision D07-002, NEEDS_VERIFICATION); each test also carries a `kind`, which stays meaningful if the numbers change.

<!-- TM:LEVELS:BEGIN -->
| L1 | unit tests and hand-derived vectors |
| L2 | reference implementation or golden comparison |
| L3 | seeded property tests |
| L4 | hostile-input tests (wrong types, huge, malformed, duplicate keys) |
| L5 | mutation check |
| L6 | API and REST contract, authorization and tenant isolation |
| L7 | security tests (injection, rate limit, headers, config scans) |
| L8 | integration and infrastructure (real MySQL, Nginx, the VM, scripts) |
| L9 | browser, end-to-end, mobile and accessibility |
| L10 | drills and independent checks (restore drill, tabletop, load test, penetration test) |
<!-- TM:LEVELS:END -->

### 0.4 Executive summary

**Top risks in plain words**

1. Someone reads another taxpayer's or another CA firm's return (T01), or logs in as a CA with a stolen password and gets a whole client book (T02). One CA account is worth hundreds of taxpayers.
2. A solo founder under deadline pressure weakens a control to get a deploy through (T04: the known issues F-1 and F-2 are exactly that trap), or a breach runs for weeks because nothing alerts and nobody has a plan (T05).
3. One free VM and one key: losing the record key or the VM without a tested restore ends the product (T07, T17). Oracle may also reclaim an idle Always Free instance (T17).
4. Tax season is phishing season: a look-alike domain or a fake support chat will be tried (T08, T03).

**Do these first (cheap, high value; each has a test id in its card)**

1. Make 2FA mandatory for CA-firm roles and ADMIN; key the request limiter on the trusted client address only (T02).
2. Generate the route x role authorization matrix test and make CI fail when a route has no row (T01, T10).
3. Write the one-page incident playbook and the support rule "support never resets 2FA, e-mail or phone on request" (T03, T05).
4. Keep three copies of the record key (VM at mode 600, offline sealed copy, password manager), never next to the backups, and run the first restore drill (T07).
5. Redact PAN, 12-digit numbers, bank-like numbers, e-mails and tokens from every log; add the canary test (T16).
6. Open only the web ports (and SSH) in the network security list, bind MySQL and the app to loopback, run the service as a non-root user (T06).
7. Publish SPF, DKIM and DMARC with `p=reject` and register the obvious look-alike domains (T08).
8. Upgrade to Pay-As-You-Go before launch, with a budget alert (T17; the reclaim rule itself is NEEDS_VERIFICATION in slice S3).
9. Hardware-key or passkey 2FA on GitHub, the OCI console, the registrar, the mailbox and the payment dashboard (T19).
10. Write the exact, scripted workarounds for F-1 and F-2 so nobody improvises with chmod 777 or a disabled gate (T04, slice S3).

**Legal clocks that raise impact** (not legal advice; the DPDP matrix is slice S2)

| Clock | Source | Reading level |
|---|---|---|
| Report listed cyber incidents to CERT-In within 6 hours of noticing; keep ICT logs for a rolling 180 days inside India | CERT-In directions of 28 April 2022 under section 70B(6) of the IT Act, in force from 27 June 2022 | SECONDARY_SOURCE and EXCERPT (PIB release and law-firm summaries); NEEDS_VERIFICATION of scope for a small body corporate |
| DPDP breach intimation (72 h detailed report to the Board) and core duties about 18 months after the Nov 2025 Rules (about May 2027) | task text | PROMPT_FACT, SECONDARY_SOURCE, NEEDS_VERIFICATION (slice S2) |
| Only a bank account validated on the e-filing portal can receive an income-tax refund | official portal help, "My Bank Account" | EXCERPT |

## 1. System, assets, actors

### 1.1 Data flow and trust boundaries

```
 Taxpayer browser --\                    TB2              TB3 (loopback)
 CA staff browser ---+-TLS-> OCI edge --> Nginx :443 -----> Java API (Server)
 Payment gateway ---/  TB1 (security list)  (TLS, limits)     |    |     |      \
 (webhook POST)                                                |    |     |       +--> Python worker (optional ITR JSON check)
                                                               |    |     +----------> E-mail / SMS provider (outbound API)   TB5
                                                               |    +----------------> Document store (path and format NOT_READ)
                                                               +---------------------> MySQL 8 (records encrypted by RecordCrypto)  TB4
 Founder: SSH key + OCI console ----------------------------------------------------> the VM (root of everything)                TB6
 Backups: FramedBackup / dump -> encrypt -> OCI Object Storage (20 GB)                                                        TB7
 GitHub (public repo) -> build -> JAR and jars -> VM                                                                           TB8
 Registrar / DNS / mail DNS (also the look-alike domains)                                                                      TB9
 People: support channel (e-mail, WhatsApp), CA-firm office, founder's laptop                                                  TB10
```

TB1 internet to OCI edge; TB2 edge to Nginx; TB3 Nginx to the Java process (forwarded headers cross here); TB4 the Java process to MySQL, the document store and the worker (same host, different privileges); TB5 the Java process to third parties (payment, e-mail, SMS); TB6 the admin plane to the VM; TB7 the VM to off-box backups; TB8 repository and build to the VM; TB9 DNS and registrar to everything; TB10 people to the system.

<!-- TM:ELEMENTS:BEGIN -->
| E01 | Taxpayer browser or phone | untrusted client; may be shared, cheap, infected |
| E02 | CA staff or firm-owner browser | semi-trusted insider client |
| E03 | OCI network edge (VCN, security list, public IP) | provider-managed, our rules |
| E04 | Nginx TLS reverse proxy | terminates TLS; sets forwarded headers |
| E05 | Java API server (Server, AccountSecurity, RequestLimiter, Totp) | the only code that decides who may do what |
| E06 | MySQL 8 with RecordCrypto-encrypted records | the crown jewels at rest |
| E07 | Document store | location and format NOT_READ |
| E08 | Python worker (optional ITR JSON check) | parses untrusted JSON |
| E09 | Payment gateway (inbound webhook, outbound API) | third party |
| E10 | E-mail and SMS provider | third party; carries reset links and OTPs |
| E11 | Admin and ops path (SSH, OCI console, DB admin) | one human holds every key |
| E12 | Backups (FramedBackup, dumps, OCI Object Storage) | off-box copy of everything |
| E13 | Secrets and keys (record-key folder, env file, provider secrets) | decrypt everything |
| E14 | Build and supply chain (public GitHub repo, JDK, OS packages, JDBC jar, CI) | code that reaches production |
| E15 | Humans: support channel and CA-firm office processes | can be talked into things |
| E16 | Domain, DNS and public brand (registrar, mail DNS, look-alike domains) | where users decide whom to trust |
<!-- TM:ELEMENTS:END -->

### 1.2 Assets

<!-- TM:ASSETS:BEGIN -->
| A01 | PAN with name and date of birth | identifier used for fraud and phishing; personal data |
| A02 | Income, TDS, deductions and tax computation | financial profile; wrong values cause notices |
| A03 | Bank account number, IFSC and refund details | direct financial loss |
| A04 | Passwords (hashes), sessions, TOTP seeds, recovery codes | account takeover |
| A05 | Record key and backup key | decrypts every record; loss means total data loss |
| A06 | Uploaded documents and import files | Form 16, statements, AIS and 26AS extracts |
| A07 | Audit and operational logs | evidence, and a leak source if careless |
| A08 | Backups and dumps (off-box) | a second copy of A01-A03 |
| A09 | Payment and order data, webhook secrets | revenue integrity; no card data is stored by design (NOT_READ, verify) |
| A10 | CA-firm client lists, assignments and working papers | business confidentiality; professional duty of the CA |
| A11 | Rule packs, legal parameters, result-signing material | wrong tax results at scale |
| A12 | E-mail and SMS provider credentials, sender reputation | impersonation and cost |
| A13 | Control-plane accounts (GitHub, OCI, registrar, mailbox, payment dashboard) | whoever holds these owns the product |
| A14 | Availability in filing season | belated-return season to 31 Dec 2026; the next big season is Apr-Jul 2027 |
| A15 | Brand trust and canonical channels | users must be able to tell real from fake |
<!-- TM:ASSETS:END -->

### 1.3 Actors

AT1 anonymous internet attacker (credential stuffing, scanning, forged requests); AT2 registered taxpayer (curious or malicious); AT3 CA-firm staff or owner (insider, may leave with the client book); AT4 TaxDesk support or admin (the founder now, contractors later); AT5 a compromised third party (payment, e-mail or SMS provider, cloud console); AT6 look-alike phisher; AT7 supply-chain attacker (malicious pull request, dependency, stolen maintainer account); AT8 the operator making an honest mistake.

### 1.4 Assumptions and out of scope

- Real taxpayer data is stored, so PAN, income and bank data are in scope. Salary and ordinary interest for resident individuals is the 5.5.0 product scope (PROMPT_FACT); documents, CA firms and payments are planned or partly present, so threats about them are written for the planned shape and marked UNKNOWN where the current state is unread.
- One VM runs Nginx, the Java app, MySQL, the key folder and backup staging. The sizes 100,000 registered users, 30 concurrent sessions and p95 compute of 300 ms are TARGET figures, NOT_MEASURED.
- **Out of scope here:** malware on the user's own phone or PC (partly addressed in T11 and T13); nation-state attackers; physical access; the e-filing portal's own security; the DPDP duty matrix, consent texts and retention schedule (slice S2); the server and Nginx configuration (S3, S4); the penetration test itself (later; its scope list is in S4); legal opinions of any kind.

## 2. What exists and what is missing (control inventory)

Status: EXISTS, PARTIAL, MISSING or UNKNOWN. A row tagged NOT_READ can only be UNKNOWN. A row tagged STALE_README_3_0_0 describes version 3.0.0 and may have changed in 5.5.0. The `claim` column links to `docs/security/claims.json`, which `verify_source_claims.py` checks against the real source with plain pattern matching (a hint to read the file, not a proof).

<!-- TM:CONTROLS:BEGIN -->
| C01 | Registration and login with server-side sessions; process-local, a restart invalidates them | Server, AccountSecurity | EXISTS | STALE_README_3_0_0 | - | T02 | SEC-T02-04 |
| C02 | Slow, salted password hashing | AccountSecurity | UNKNOWN | NOT_READ | CL-01 | T02 | SEC-T02-05 |
| C03 | Failed-attempt tracking or lockout per account | AccountSecurity | UNKNOWN | NOT_READ | CL-02 | T02,T14 | SEC-T02-02 |
| C04 | TOTP second-factor module | Totp | EXISTS | PROMPT_FACT | - | T02 | SEC-T02-03 |
| C05 | TOTP compare in constant time and replay protection | Totp | UNKNOWN | NOT_READ | CL-05,CL-06 | T02 | SEC-T02-03 |
| C06 | Per-client request limiter module | RequestLimiter | EXISTS | PROMPT_FACT | - | T02,T17 | SEC-T02-02 |
| C07 | Limiter keyed on the trusted client address behind Nginx, bounded memory | RequestLimiter | UNKNOWN | NOT_READ | CL-07,CL-08 | T02,T17 | SEC-T02-02,SEC-T17-05 |
| C08 | Record encryption with a dedicated key for saved cases | RecordCrypto | EXISTS | STALE_README_3_0_0 | - | T06,T07 | SEC-T07-05 |
| C09 | Authenticated mode, random nonce, no ECB | RecordCrypto | UNKNOWN | NOT_READ | CL-03,CL-04 | T07 | SEC-T07-05 |
| C10 | Authenticated, encrypted logical backup with a dedicated key | FramedBackup | EXISTS | STALE_README_3_0_0 | CL-09 | T07 | SEC-T07-02 |
| C11 | Restore only into an empty database, isolated state, no activation command | launcher | EXISTS | STALE_README_3_0_0 | - | T04,T07 | SEC-T04-02,SEC-T07-02 |
| C12 | Key rotation tooling | RecordCrypto | MISSING | STALE_README_3_0_0 | - | T07 | SEC-T07-01 |
| C13 | Roles customer, team, admin; ADMIN cannot read private case inputs | Server | EXISTS | STALE_README_3_0_0 | - | T01,T10 | SEC-T01-01 |
| C14 | Generated ownership-denial tests | tests | PARTIAL | STALE_README_3_0_0 | - | T01 | SEC-T01-01 |
| C15 | Consent with expiry and revocation | Server | EXISTS | STALE_README_3_0_0 | - | T10 | SEC-T10-02 |
| C16 | Signed, expiring review bundles and expert requests with revocation | Server | PARTIAL | STALE_README_3_0_0 | - | T01 | SEC-T01-03 |
| C17 | Operational activity trail without amounts; tamper-evidence unknown | Server | PARTIAL | STALE_README_3_0_0 | CL-19 | T05,T20 | SEC-T20-01 |
| C18 | Strict HTTPS reverse-proxy mode | Server | EXISTS | STALE_README_3_0_0 | - | T11,T17 | SEC-T11-02 |
| C19 | Security headers and cookie flags | Server | UNKNOWN | NOT_READ | CL-10,CL-11 | T11 | SEC-T11-02 |
| C20 | Payload caps and bounded limits (16 MiB in the legacy profile; session and worker limits) | Server | PARTIAL | STALE_README_3_0_0 | - | T09,T17 | SEC-T09-01 |
| C21 | Bounded Python worker for the ITR JSON check, off by default | Server, worker | PARTIAL | STALE_README_3_0_0 | CL-15 | T09,T18 | SEC-T09-02 |
| C22 | Parameterised SQL only | Server | UNKNOWN | NOT_READ | CL-12 | T18 | SEC-T18-01 |
| C23 | Secrets kept out of the repo; record-key folder (known issue F-2: folder mode 700) | launcher, RecordCrypto | PARTIAL | PROMPT_FACT | CL-17 | T04,T06 | SEC-T04-01 |
| C24 | MySQL evidence gate for a new JAR (known issue F-1: it cannot open for a new JAR) | launcher | PARTIAL | PROMPT_FACT | CL-18 | T04 | SEC-T04-01 |
| C25 | Real payment-webhook signature verification | Server | MISSING | STALE_README_3_0_0 | - | T15 | SEC-T15-01 |
| C26 | E-mail and SMS sending, reset and verification flows | Server | UNKNOWN | NOT_READ | - | T12 | SEC-T12-01 |
| C27 | Document upload handling: type allow-list, storage outside the web root | Server | UNKNOWN | NOT_READ | - | T09 | SEC-T09-01 |
| C28 | Alerting, health checks and off-box logs | ops | MISSING | PROMPT_FACT | - | T05,T17 | SEC-T05-02 |
| C29 | Incident-response playbook | docs | MISSING | PROMPT_FACT | - | T05 | SEC-T05-01 |
| C30 | Support identity-verification procedure | process | UNKNOWN | NOT_READ | - | T03 | SEC-T03-01 |
| C31 | Brand and DNS protections: SPF, DKIM, DMARC, CAA, look-alike registrations | DNS | UNKNOWN | NOT_READ | - | T08 | SEC-T08-01 |
| C32 | Log redaction of PAN, numbers, e-mail and tokens | Server | UNKNOWN | NOT_READ | CL-13 | T16 | SEC-T16-01 |
| C33 | Output encoding in the UI (no innerHTML on dynamic data) | UI | UNKNOWN | NOT_READ | CL-14 | T11 | SEC-T11-01 |
| C34 | Pinned and checksummed artefacts (root checksums file, hash-pinned schema) | repo | PARTIAL | STALE_README_3_0_0 | - | T19 | SEC-T19-03 |
| C35 | Version-bound input confirmation and change history | Server | EXISTS | STALE_README_3_0_0 | - | T13 | SEC-T13-03 |
<!-- TM:CONTROLS:END -->

## 3. STRIDE walk, element by element

Each cell lists the threats (section 4) that attack that element in that way. S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege. Every threat card repeats its elements and STRIDE letters; the checker compares card and matrix.

<!-- TM:MATRIX:BEGIN -->
| E01 | Taxpayer browser | T02,T08 | T11,T13 | - | T08,T11 | - | - |
| E02 | CA staff browser | T02 | - | - | T10 | - | T09,T10,T11 |
| E03 | OCI edge | - | - | - | - | T06,T17 | T06 |
| E04 | Nginx | T02,T12 | - | - | T11,T14,T16 | T17 | - |
| E05 | Java API | T02,T03 | T01,T09,T11,T13,T15,T18 | T05,T10,T13,T15,T20 | T01,T12,T14,T16 | T09,T17 | T01,T02,T06,T18 |
| E06 | MySQL | - | T06,T07,T13,T18 | T20 | T01,T06,T18 | T04,T17 | - |
| E07 | Document store | - | T09 | - | T01,T09 | - | - |
| E08 | Python worker | - | - | - | - | T09 | T09,T18 |
| E09 | Payment gateway | T15 | - | - | - | - | - |
| E10 | E-mail and SMS | T08,T12 | - | - | - | T12 | - |
| E11 | Admin and ops | T19 | T04,T06 | T05,T20 | T05,T10,T16 | T04 | T04,T06,T19 |
| E12 | Backups | - | T07 | - | T07 | T07 | - |
| E13 | Secrets and keys | - | - | - | T04,T07 | T07 | - |
| E14 | Build and supply chain | - | T19 | - | - | - | T19 |
| E15 | Humans | T03 | - | - | T10 | - | T03 |
| E16 | Domain and brand | T08,T19 | T19 | - | - | - | - |
<!-- TM:MATRIX:END -->

## 4. Top 20 threats, ranked

Ranked by current score (likelihood x impact), then impact, then T-number. Each card carries: an attack story, four metadata lines, what exists, what is missing, mitigations (cost LOW, MED or HIGH in founder effort; every mitigation names the test that would prove it), and the residual risk. The summary table below is generated by `check_threat_model.py --write-summary` and checked for drift.

The nine tax-specific abuse cases required for this slice map to cards as follows: AC-01 PAN enumeration is T14; AC-02 credential stuffing on CA accounts is T02; AC-03 malicious document upload is T09; AC-04 IDOR on client returns is T01; AC-05 refund bank-account tampering is T13; AC-06 payment-webhook forgery is T15; AC-07 insider access is T10; AC-08 look-alike phishing domain is T08; AC-09 support social engineering is T03.

<!-- TM:SUMMARY:BEGIN -->
| Rank | ID | Threat | L | I | Score | Band | Residual | Owner | When | Tests |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | T01 | Broken object-level authorization (IDOR) on returns, documents, bank details and bearer links | 4 | 5 | 20 | CRITICAL | 10 | DEV-06 | P0 | SEC-T01-01 (L6), SEC-T01-02 (L6), SEC-T01-03 (L6) |
| 2 | T02 | Account takeover: credential stuffing, optional 2FA, limiter bypass, TOTP and recovery abuse | 4 | 5 | 20 | CRITICAL | 12 | DEV-06 | P0 | SEC-T02-01 (L6), SEC-T02-02 (L7), SEC-T02-03 (L7), SEC-T02-04 (L7), SEC-T02-05 (L1) |
| 3 | T03 | Support social engineering and account-recovery abuse | 4 | 4 | 16 | HIGH | 8 | FOUNDER | P0 | SEC-T03-01 (L10), SEC-T03-02 (L6), SEC-T03-03 (L6), SEC-T03-04 (L6) |
| 4 | T04 | Operator mistake or unsafe workaround under pressure (known issues F-1 and F-2) | 4 | 4 | 16 | HIGH | 9 | FOUNDER | P0 | SEC-T04-01 (L8), SEC-T04-02 (L8), SEC-T04-03 (L10) |
| 5 | T05 | Undetected breach and no response plan (6-hour and 72-hour clocks) | 4 | 4 | 16 | HIGH | 9 | FOUNDER | P0 | SEC-T05-01 (L10), SEC-T05-02 (L8), SEC-T05-03 (L8), SEC-T05-04 (L7) |
| 6 | T06 | Compromise of the VM: SSH, network rules, unpatched packages, root services | 3 | 5 | 15 | HIGH | 10 | FOUNDER | P0 | SEC-T06-01 (L8), SEC-T06-02 (L8), SEC-T06-03 (L8), SEC-T06-04 (L8) |
| 7 | T07 | Backup and key lifecycle failure: loss, exposure, resurrection of erased data | 3 | 5 | 15 | HIGH | 8 | FOUNDER | P0 | SEC-T07-01 (L10), SEC-T07-02 (L10), SEC-T07-03 (L8), SEC-T07-04 (L8), SEC-T07-05 (L1) |
| 8 | T08 | Look-alike phishing domain and brand impersonation | 5 | 3 | 15 | HIGH | 12 | FOUNDER | P1 | SEC-T08-01 (L8), SEC-T08-02 (L8), SEC-T08-03 (L9), SEC-T08-04 (L10) |
| 9 | T09 | Malicious document upload | 3 | 4 | 12 | MEDIUM | 6 | DEV-08 | P1 | SEC-T09-01 (L4), SEC-T09-02 (L4), SEC-T09-03 (L1), SEC-T09-04 (L10) |
| 10 | T10 | Insider misuse by CA staff, firm owners, support or admin | 3 | 4 | 12 | MEDIUM | 6 | DEV-08 | P2 | SEC-T10-01 (L6), SEC-T10-02 (L6), SEC-T10-03 (L6), SEC-T10-04 (L10) |
| 11 | T11 | Cross-site scripting, CSRF and session theft in the vanilla-JavaScript UI | 3 | 4 | 12 | MEDIUM | 6 | DEV-08 | P1 | SEC-T11-01 (L7), SEC-T11-02 (L7), SEC-T11-03 (L7), SEC-T11-04 (L9) |
| 12 | T12 | E-mail and SMS channel abuse: reset-link poisoning, header injection, OTP flooding, spoofing | 3 | 4 | 12 | MEDIUM | 6 | DEV-06 | P1 | SEC-T12-01 (L7), SEC-T12-02 (L7), SEC-T12-03 (L4), SEC-T12-04 (L7) |
| 13 | T13 | Tampering with return data, including the refund bank account | 3 | 4 | 12 | MEDIUM | 6 | DEV-06 | P1 | SEC-T13-01 (L6), SEC-T13-02 (L7), SEC-T13-03 (L9), SEC-T13-04 (L10) |
| 14 | T14 | PAN enumeration and identifier harvesting | 4 | 3 | 12 | MEDIUM | 6 | DEV-06 | P1 | SEC-T14-01 (L7), SEC-T14-02 (L7), SEC-T14-03 (L6), SEC-T14-04 (L7) |
| 15 | T15 | Payment and billing fraud, including webhook forgery and replay | 4 | 3 | 12 | MEDIUM | 6 | DEV-06 | P1 | SEC-T15-01 (L7), SEC-T15-02 (L7), SEC-T15-03 (L6), SEC-T15-04 (L8), SEC-T15-05 (L10) |
| 16 | T16 | PAN, income and tokens leaking through logs, errors, URLs and analytics | 4 | 3 | 12 | MEDIUM | 6 | DEV-06 | P0 | SEC-T16-01 (L1), SEC-T16-02 (L8), SEC-T16-03 (L4), SEC-T16-04 (L9) |
| 17 | T17 | Outage on one free VM: flooding, resource exhaustion, idle reclaim, no SLA | 4 | 3 | 12 | MEDIUM | 9 | FOUNDER | P1 | SEC-T17-01 (L8), SEC-T17-02 (L10), SEC-T17-03 (L8), SEC-T17-04 (L9), SEC-T17-05 (L10) |
| 18 | T18 | Injection into SQL, subprocess arguments, paths and headers | 2 | 5 | 10 | MEDIUM | 5 | DEV-06 | P1 | SEC-T18-01 (L7), SEC-T18-02 (L8), SEC-T18-03 (L4), SEC-T18-04 (L4) |
| 19 | T19 | Supply chain and control-plane takeover: GitHub, OCI console, registrar, mailbox, JDBC jar | 2 | 5 | 10 | MEDIUM | 5 | FOUNDER | P1 | SEC-T19-01 (L10), SEC-T19-02 (L7), SEC-T19-03 (L8), SEC-T19-04 (L10) |
| 20 | T20 | Repudiation and a weak audit trail | 3 | 3 | 9 | LOW | 4 | DEV-06 | P2 | SEC-T20-01 (L6), SEC-T20-02 (L1), SEC-T20-03 (L8), SEC-T20-04 (L6) |
<!-- TM:SUMMARY:END -->

<!-- TM:CARDS:BEGIN -->

### T01 - Broken object-level authorization (IDOR) on returns, documents, bank details and bearer links

> **Attack story.** A logged-in taxpayer or CA staffer changes an object id (case, return, document, export, client) in a request and reads or edits someone else's data. A CA staffer sees clients who are not assigned to them, or another firm's clients. A share or export link leaks (forwarded e-mail, browser history, referrer) and keeps working after the owner revoked it. One missed check exposes PAN, income and bank data, and guessable ids turn one bug into a full dump.

`rank=1; L=4; I=5; score=20; band=CRITICAL; stride=T,I,E`
`owner=DEV-06; with=DEV-08,DEV-09; when=P0`
`elements=E05,E06,E07; assets=A01,A02,A03,A06,A10; abuse=AC-04; owasp=API1:2023,API3:2023,API5:2023`
`residual_L=2; residual_I=5; residual_score=10`

**exists:**
- C13 [EXISTS|STALE_README_3_0_0] Roles customer, team and admin; ADMIN cannot read private customer case inputs (as of 3.0.0).
- C14 [PARTIAL|STALE_README_3_0_0] Generated ownership-denial checks existed for customer cases in 1.x and 3.0.0; nothing shows a firm-to-client assignment test.
- C16 [PARTIAL|STALE_README_3_0_0] Signed, expiring review bundles and expert requests with revocation exist (3.0.0); their lifetime and logging are not known.

**missing:**
- No evidence that every handler calls one central, deny-by-default authorization check.
- No evidence of a firm, staff and client tenancy model, or of a route-by-role test matrix.

**mitigations:**
- M1 [LOW] One `authorize(actor, action, object)` choke point, deny by default. Opaque ids are defence in depth, never the control. (tests: SEC-T01-01)
- M2 [LOW] Generate the route x role matrix from the route table (anonymous, taxpayer A, taxpayer B, staff assigned, staff unassigned, other firm, admin, support) so a new route without a row fails CI. (tests: SEC-T01-01)
- M3 [LOW] Return the same 404 for "missing" and "not yours" so ids cannot be probed (see T14). (tests: SEC-T01-01)
- M4 [MED] Server-side allow-list of writable fields per role: owner, firm, role, price and status never come from the client. (tests: SEC-T01-02)
- M5 [MED] Bearer links carry at least 128 random bits, serve one purpose, expire quickly, can be revoked on the server, are never logged and never grant write from a URL alone. (tests: SEC-T01-03)

**residual:** Authorization bugs return with every new route, so the residual stays at 2 x 5. The matrix in CI plus an independent test before the CA beta are what hold it there.

### T02 - Account takeover: credential stuffing, optional 2FA, limiter bypass, TOTP and recovery abuse

> **Attack story.** Attackers replay breached e-mail and password pairs against the login; password reuse is common. A CA account holds hundreds of clients' PAN, income and bank data, so it is the prize. Botnets defeat per-address limits. Behind Nginx, a limiter that keys on the proxy's own address puts every user in one bucket (everyone locked out, or nobody), and one that trusts a client-supplied forwarding header is fooled by changing it. 2FA that is optional protects nobody who did not opt in; a six-digit code with no attempt limit can be guessed; reset and recovery flows can sidestep 2FA.

`rank=2; L=4; I=5; score=20; band=CRITICAL; stride=S,E`
`owner=DEV-06; with=DEV-09; when=P0`
`elements=E01,E02,E04,E05; assets=A01,A02,A03,A04,A10; abuse=AC-02; owasp=API2:2023`
`residual_L=3; residual_I=4; residual_score=12`

**exists:**
- C01 [EXISTS|STALE_README_3_0_0] Registration and login with process-local sessions; a restart invalidates them (3.0.0).
- C02 [UNKNOWN|NOT_READ] Whether passwords use a slow salted hash, and with what parameters, is not known.
- C03 [UNKNOWN|NOT_READ] Whether failed attempts are tracked or locked out per account is not known.
- C04 [EXISTS|PROMPT_FACT] A Totp class exists in 5.5.0; its behaviour is not read.
- C05 [UNKNOWN|NOT_READ] Constant-time compare and replay protection for TOTP codes are not known.
- C06 [EXISTS|PROMPT_FACT] A RequestLimiter class exists in 5.5.0; its behaviour is not read.
- C07 [UNKNOWN|NOT_READ] Which client address the limiter keys on behind Nginx, and whether its memory is bounded, are not known.

**missing:**
- No evidence that 2FA is mandatory for CA roles or ADMIN.
- No evidence of a common-password check, new-login alerts or a "log out everywhere" action.

**mitigations:**
- M1 [LOW] 2FA is mandatory for CA-firm roles and ADMIN after a short grace period, and strongly nudged for taxpayers. (tests: SEC-T02-01)
- M2 [LOW] Limiter keys are (account) and (account, client address). The client address comes only from the proxy hop: Nginx overwrites the forwarding headers and the app trusts them only from the loopback peer. (tests: SEC-T02-02)
- M3 [LOW] Length-first password rule with an offline common-password blocklist (the NIST SP 800-63B approach, MEMORY_ONLY) and a slow salted hash with stored parameters. (tests: SEC-T02-05)
- M4 [MED] TOTP is single-use per time step with a narrow window and a shared attempt counter; recovery codes are hashed and shown once; recovery needs e-mail verification, a delay and a notice to the old channels (see T03). (tests: SEC-T02-03)
- M5 [LOW] Password change, 2FA reset and "log out everywhere" revoke all other sessions; a new-login e-mail carries a "not me" link. (tests: SEC-T02-04)

**residual:** Real-time phishing of a TOTP code (T08) still beats a determined attacker, and taxpayers who skip 2FA stay exposed, so the residual is 3 x 4.

### T03 - Support social engineering and account-recovery abuse

> **Attack story.** Near a filing deadline someone writes to the founder on WhatsApp or e-mail as a taxpayer who "lost the phone", or as a CA firm owner who "needs a new staff member added and all clients exported today". Urgency, a plausible PAN and a polite tone are enough for a tired one-person support desk. The prize is a 2FA reset, a changed e-mail address, a return PDF or a bulk export.

`rank=3; L=4; I=4; score=16; band=HIGH; stride=S,E`
`owner=FOUNDER; with=DEV-06; when=P0`
`elements=E05,E15; assets=A01,A02,A04,A10; abuse=AC-09; owasp=none`
`residual_L=2; residual_I=4; residual_score=8`

**exists:**
- C30 [UNKNOWN|NOT_READ] Nothing is known about a support procedure; the 3.0.0 README only mentions in-app support.

**missing:**
- A written rule that support never changes 2FA, e-mail or phone on request and never sends returns or documents over chat or e-mail.
- A recovery flow with a delay and notices to the old channels.
- A firm-level step-up for adding staff, transferring ownership or exporting all clients.

**mitigations:**
- M1 [LOW] Write the support rules on one page: support never resets 2FA, e-mail or phone, never sends a return or document over chat or e-mail, never exports on request; the only path is self-service recovery. Practise with a friend playing the attacker each quarter. (tests: SEC-T03-01)
- M2 [LOW] Self-service recovery: verified e-mail link, a 24 to 72 hour delay, notices to the old e-mail and phone, one-click cancel. (tests: SEC-T03-02)
- M3 [LOW] Firm changes (add staff, transfer ownership, export all clients) need the firm owner's fresh 2FA and a notice to every owner. (tests: SEC-T03-03)
- M4 [MED] The support console shows masked fields and no tax content, and every support action is logged with a reason code. (tests: SEC-T03-04)

**residual:** A person can still be tricked into a bad decision, but the tools give support no power to do the damaging things.

### T04 - Operator mistake or unsafe workaround under pressure (known issues F-1 and F-2)

> **Attack story.** Known issue F-1 (details NOT_READ) and known issue F-2 (details NOT_READ) are two places where the safe path is blocked and an unsafe shortcut is one command away: disable the MySQL gate, run the local file profile with real data, run as root, chmod 777 the key folder, copy the key into the home folder or the repo. Other classic one-person mistakes: deleting the wrong key or directory, restoring over the live database, opening a firewall port "for a minute", running tests against production, pasting a secret into a chat. Deadline pressure makes each of these more likely.

`rank=4; L=4; I=4; score=16; band=HIGH; stride=T,I,D,E`
`owner=FOUNDER; with=none; when=P0`
`elements=E06,E11,E13; assets=A01,A02,A03,A05,A08; abuse=none; owasp=none`
`residual_L=3; residual_I=3; residual_score=9`

**exists:**
- C11 [EXISTS|STALE_README_3_0_0] Restore refuses a non-empty target and creates an isolated state with no activation command (3.0.0): a good guard against restoring over live data.
- C23 [PARTIAL|PROMPT_FACT] Secrets are kept out of the repo, but known issue F-2 concerns the record-key folder mode 700 (details NOT_READ).
- C24 [PARTIAL|PROMPT_FACT] Known issue F-1: the MySQL evidence gate cannot open for a new JAR (details NOT_READ).

**missing:**
- Exact, scripted workarounds for F-1 and F-2 that keep the control on (slice S3 delivers them as runbook warnings and dry-run scripts).
- A staging copy that mirrors production, an ops change log, and typed confirmation for destructive commands.

**mitigations:**
- M1 [LOW] A scripted, dry-run-by-default workaround for each of F-1 and F-2 that leaves the gate and the key permissions in a safe state and refuses chmod 777, root and a disabled gate. (tests: SEC-T04-01)
- M2 [LOW] Destructive commands (restore, key rotation, DROP, deleting bucket objects) require typing the host name and the database name. (tests: SEC-T04-02)
- M3 [LOW] Separate production and staging host names, credentials and shell prompt colour; never run tests against production; keep a dated ops change log. (tests: SEC-T04-03)
- M4 [MED] Once a quarter run a timed game day on staging: deploy, roll back, restore, rotate a key, recover from a lost key copy. (tests: SEC-T04-03)

**residual:** People still make mistakes. Scripts, typed confirmations and rehearsal make the common ones harder and the rare ones recoverable.

### T05 - Undetected breach and no response plan (6-hour and 72-hour clocks)

> **Attack story.** An attacker or a bug leaks data for weeks because nothing alerts and nobody reads logs; users notice first. When it is found there is no plan: logs on the compromised disk are lost or overwritten, the 6-hour CERT-In clock and the DPDP intimation duties are missed (SECONDARY_SOURCE, NEEDS_VERIFICATION), nobody knows whom to call, and panic deletes evidence.

`rank=5; L=4; I=4; score=16; band=HIGH; stride=R,I`
`owner=FOUNDER; with=DEV-06; when=P0`
`elements=E05,E11; assets=A01,A02,A03,A07; abuse=none; owasp=A09:2021`
`residual_L=3; residual_I=3; residual_score=9`

**exists:**
- C17 [PARTIAL|STALE_README_3_0_0] An operational activity trail without amounts exists (3.0.0); alerting and tamper-evidence are not known.
- C28 [MISSING|PROMPT_FACT] Alerting, health checks and off-box logs are not in the repo; slice S3 delivers them.
- C29 [MISSING|PROMPT_FACT] No incident-response playbook exists ("a breach with no plan" is a named real problem).

**missing:**
- Alerts on failed-login bursts, a new admin, 5xx spikes, disk and service down; a decoy account that must never be touched.
- An off-box log copy kept at least 180 days in India (SECONDARY_SOURCE) and a procedure for taking a forensic copy.
- A contact list and report templates for the CERT-In 6-hour report and the DPDP Board duties.

**mitigations:**
- M1 [LOW] One-page playbook: detect, contain, preserve (snapshot the disk and copy the logs before touching anything), notify (CERT-In within 6 hours; the DPDP route from slice S2), recover, review. Rehearse it as a tabletop. (tests: SEC-T05-01)
- M2 [LOW] Free alerts to the founder's phone: failed-login burst, new admin or role change, 5xx spike, disk at 80 percent, service down, certificate expiry. (tests: SEC-T05-02)
- M3 [MED] Ship logs off the box nightly to a write-only location in an India region, kept at least 180 days and PII-light (see T16). (tests: SEC-T05-03)
- M4 [LOW] A decoy admin-looking account and a synthetic decoy record that nobody should ever open; any touch raises an alert. (tests: SEC-T05-04)

**residual:** A quiet attacker can still stay hidden for a while; the goal is hours, not weeks, and a rehearsed response.

### T06 - Compromise of the VM: SSH, network rules, unpatched packages, root services

> **Attack story.** One VM holds Nginx, the app, MySQL, the key folder and backup staging, so one foothold is total. Likely roads in: a leaked or weak SSH credential, a network rule that exposes MySQL or the app port, an unpatched package, a service running as root, a default image rule left in place, or the founder's laptop being compromised.

`rank=6; L=3; I=5; score=15; band=HIGH; stride=T,I,D,E`
`owner=FOUNDER; with=none; when=P0`
`elements=E03,E05,E06,E11; assets=A01,A02,A03,A04,A05,A06; abuse=none; owasp=A05:2021`
`residual_L=2; residual_I=5; residual_score=10`

**exists:**
- C08 [EXISTS|STALE_README_3_0_0] Saved cases are encrypted with a dedicated record key (3.0.0), which limits what a database-only leak reveals; it does not help once the key folder is readable.
- C23 [PARTIAL|PROMPT_FACT] Secrets are outside the repo; the record-key folder is mode 700 (known issue F-2, details NOT_READ).

**missing:**
- No VM hardening is in the repo (slice S3 delivers it): SSH, firewall, patching, service sandboxing, separate OS users.
- No evidence of an external port-scan routine.

**mitigations:**
- M1 [LOW] SSH by key only, no root login, no password login, fail2ban; allow-list the founder's address if it is static. (tests: SEC-T06-01)
- M2 [LOW] Open only the web ports (and SSH) in the network security list; bind MySQL and the app to loopback; scan from outside after every network change. (tests: SEC-T06-02)
- M3 [LOW] Automatic security updates and a reboot window; no package left unpatched for more than 7 days. (tests: SEC-T06-03)
- M4 [MED] Systemd sandboxing for the app (non-root user, NoNewPrivileges, read-only system, minimal writable paths, memory cap); separate OS users for app, database and backup; key files readable only by the app user. (tests: SEC-T06-04)

**residual:** A zero-day or a stolen founder laptop can still win; encryption at rest and off-box keys limit what a database-only theft reveals.

### T07 - Backup and key lifecycle failure: loss, exposure, resurrection of erased data

> **Attack story.** Loss: the record key exists only on the VM's disk, or no backup has ever been restored, so on the day the VM is reclaimed, corrupted or deleted nothing is usable. Exposure: the backup and its key sit in the same bucket, the bucket or a pre-authenticated link is public, or a dump is unencrypted. Resurrection: a restore after an incident brings back records the user already erased, consents already revoked or sessions already killed.

`rank=7; L=3; I=5; score=15; band=HIGH; stride=T,I,D`
`owner=FOUNDER; with=DEV-06; when=P0`
`elements=E06,E12,E13; assets=A01,A02,A03,A05,A08; abuse=none; owasp=none`
`residual_L=2; residual_I=4; residual_score=8`

**exists:**
- C08 [EXISTS|STALE_README_3_0_0] Records are encrypted with a dedicated key (3.0.0).
- C09 [UNKNOWN|NOT_READ] Whether the cipher mode is authenticated with a fresh nonce per record is not known.
- C10 [EXISTS|STALE_README_3_0_0] A dedicated-key, authenticated, encrypted logical backup and an isolated restore exist (3.0.0); the FramedBackup class is named in the task.
- C11 [EXISTS|STALE_README_3_0_0] Restore goes into an empty database in an isolated state with no activation command; reconciling deletions and revocations after a restore is described as future work in the 3.0.0 README.
- C12 [MISSING|STALE_README_3_0_0] Key rotation was listed as pending in the 1.1.0 README; slice S3 writes the plan.

**missing:**
- Key escrow (a second and third copy of the record key, kept apart from backups) and a tested recovery from it.
- A scheduled restore drill with a measured RPO and RTO.
- A record of erasures and revocations that is re-applied after any restore.

**mitigations:**
- M1 [LOW] Three copies of the record key: on the VM at mode 600, a sealed offline copy, and a password manager protected by the founder's 2FA; never in the backup bucket. (tests: SEC-T07-01)
- M2 [LOW] Monthly restore drill into a scratch database: row counts and checksums compared, time measured against the RPO and RTO written in the runbook (measured, not assumed). (tests: SEC-T07-02)
- M3 [LOW] Backup bucket private, no pre-authenticated links, backups and keys in different places, dumps encrypted with an authenticated mode and test-decrypted after each run. (tests: SEC-T07-03)
- M4 [MED] An append-only list of erasures and revocations goes into every backup and is re-applied after every restore, before the service opens. (tests: SEC-T07-04)
- M5 [LOW] Unit-test the record cipher: no ECB, a fresh nonce for every encryption, one flipped bit fails to decrypt. (tests: SEC-T07-05)

**residual:** A lost record key cannot be recovered from the backup alone; the offline copy and the drill are the only cure.

### T08 - Look-alike phishing domain and brand impersonation

> **Attack story.** Someone registers a look-alike domain, or sends SMS and WhatsApp messages such as "your refund is on hold, verify PAN and OTP" pointing at a clone. Tax time is peak season for this kind of fraud (MEMORY_ONLY). If our own domain has no SPF, DKIM and DMARC policy, fake mail can even come from our exact address. Users blame the brand they trusted.

`rank=8; L=5; I=3; score=15; band=HIGH; stride=S,I`
`owner=FOUNDER; with=none; when=P1`
`elements=E01,E10,E16; assets=A01,A04,A13,A15; abuse=AC-08; owasp=none`
`residual_L=4; residual_I=3; residual_score=12`

**exists:**
- C31 [UNKNOWN|NOT_READ] Nothing is known about DNS and mail records for the brand domain.

**missing:**
- SPF, DKIM and DMARC with a reject policy; CAA records; a registrar lock.
- Registered variants of the name, a weekly look-alike and certificate watch, and a takedown routine.
- A fixed "how we contact you" page and a footer in every message saying TaxDesk never asks for the e-filing password, an OTP or a bank PIN.

**mitigations:**
- M1 [LOW] SPF, DKIM and DMARC with `p=reject` on the sending domain; transactional mail from a separate sub-domain. (tests: SEC-T08-01)
- M2 [LOW] Register the obvious variants (.in, .co.in, .com, a hyphenated form, common misspellings); set CAA; lock the domain at the registrar; send HSTS on every host. (tests: SEC-T08-02)
- M3 [LOW] One fixed anti-phishing footer and a link to the canonical domain in every e-mail, SMS and in-product banner; no template ever asks for an e-filing password or an OTP. (tests: SEC-T08-03)
- M4 [LOW] A weekly look-alike domain and certificate-log check with free tools; a one-page takedown routine (registrar, hosting provider, CERT-In, browser safe-browsing report). (tests: SEC-T08-04)

**residual:** Nobody can stop a clone from existing. The controls shrink its reach and the time to take it down, so likelihood stays high and impact stays moderate.

### T09 - Malicious document upload

> **Attack story.** A taxpayer, or someone who has taken over an account, uploads a crafted file in place of a Form 16, a bank statement or an AIS extract: an image or HTML that carries a script and runs when shown from our own address; a file name with path separators; a zip or JSON bomb; a spreadsheet whose cells start with a formula character and run on a CA's computer; or malware aimed at the CA staff who download client files all day. Parsers (the optional Python worker, any PDF or spreadsheet reader) are an attack surface of their own.

`rank=9; L=3; I=4; score=12; band=MEDIUM; stride=T,I,D,E`
`owner=DEV-08; with=DEV-06,DEV-09; when=P1`
`elements=E02,E05,E07,E08; assets=A04,A06,A10; abuse=AC-03; owasp=API4:2023,A03:2021`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C20 [PARTIAL|STALE_README_3_0_0] Payload caps and bounded limits exist (a 16 MiB cap in the legacy profile; bounded session and worker limits).
- C21 [PARTIAL|STALE_README_3_0_0] The optional ITR JSON check runs in a bounded Python worker and is off by default (JSON only).
- C27 [UNKNOWN|NOT_READ] Whether 5.5.0 accepts documents at all, and how it stores and serves them, is not known.

**missing:**
- Evidence of a magic-byte and extension allow-list, a random server-side file name, `attachment` delivery with `nosniff`, and a cookie-less download host.
- A rule that CA exports neutralise formula cells.
- Any scanner or sandbox advice for CA staff.

**mitigations:**
- M1 [LOW] Allow-list by magic bytes plus extension plus size per type; reject archives, HTML, SVG and macro files; store under a random name outside the web root; serve as `attachment` with `nosniff`, ideally from a separate cookie-less host name. (tests: SEC-T09-01)
- M2 [LOW] Never parse in the main Java process; parsers run in a separate unprivileged process with time, memory and nesting limits and fail with a clear error code. (tests: SEC-T09-02)
- M3 [LOW] CSV and spreadsheet exports prefix any cell that starts with an equals sign, plus, minus or at sign. (tests: SEC-T09-03)
- M4 [MED] Optional on-demand malware scan before a CA can download a client file, plus a UI warning that files are untrusted; test with the harmless EICAR string. (tests: SEC-T09-04)

**residual:** Parsers keep finding bugs; keeping them out of the main process and off the web origin caps the damage.

### T10 - Insider misuse by CA staff, firm owners, support or admin

> **Attack story.** A CA staffer who is leaving exports the client book. Another looks up a neighbour's PAN out of curiosity. Two staff share one login, so nobody can say who did what. A former employee still has access months later. On TaxDesk's side, the founder or a future contractor reads customer data "just to debug".

`rank=10; L=3; I=4; score=12; band=MEDIUM; stride=R,I,E`
`owner=DEV-08; with=DEV-06; when=P2`
`elements=E02,E05,E11,E15; assets=A01,A02,A03,A10; abuse=AC-07; owasp=API5:2023`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C13 [EXISTS|STALE_README_3_0_0] Roles customer, team and admin; ADMIN cannot read private case inputs; PREPARER is an unverified preparation role (3.0.0).
- C15 [EXISTS|STALE_README_3_0_0] Consent with expiry and revocation exists (3.0.0).

**missing:**
- Evidence of a firm-owner role, named staff accounts, per-client assignment, a "who viewed or exported" log visible to the client and the firm owner, and a rate-limited bulk export.
- A break-glass procedure for the founder's own access.

**mitigations:**
- M1 [LOW] Least privilege: staff see only assigned clients, the firm owner reassigns, one named login per human, 2FA mandatory (see T02). (tests: SEC-T10-01)
- M2 [MED] An access log per client (who viewed, who exported, when), readable by the client and the firm owner. (tests: SEC-T10-02)
- M3 [LOW] Bulk export is a privileged action: firm owner only, rate-limited, logged, notified and watermarked. (tests: SEC-T10-03)
- M4 [LOW] Off-boarding: disabling a user kills their sessions within one minute and unassigns their clients; a quarterly access review; founder access is break-glass, time-boxed and logged. (tests: SEC-T10-04)

**residual:** A trusted person can always memorise or photograph data; logs and limits make misuse visible and slow, not impossible.

### T11 - Cross-site scripting, CSRF and session theft in the vanilla-JavaScript UI

> **Attack story.** Names, notes, comments, file names and support messages typed by one person are shown to another. The UI is vanilla JavaScript with no framework that escapes output automatically, so one `innerHTML` on user text becomes stored script execution inside a CA or admin console, where it can read data or act as that user. Cookie-authenticated POST requests without a CSRF defence can be fired from another site, and a missing CSP or frame-ancestors rule lets pages be framed or injected.

`rank=11; L=3; I=4; score=12; band=MEDIUM; stride=T,I,E`
`owner=DEV-08; with=DEV-06,DEV-09; when=P1`
`elements=E01,E02,E04,E05; assets=A01,A02,A04,A10; abuse=none; owasp=A03:2021,A01:2021`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C18 [EXISTS|STALE_README_3_0_0] Strict HTTPS reverse-proxy mode exists (3.0.0).
- C19 [UNKNOWN|NOT_READ] Whether security headers and cookie flags are set is not known (claims CL-10 and CL-11 look for them).
- C33 [UNKNOWN|NOT_READ] Whether dynamic data is written with `textContent` or with `innerHTML` is not known (claim CL-14 lists the occurrences).

**missing:**
- A CI rule that forbids HTML-string sinks on dynamic data, a CSP without inline script, and a CSRF defence for cookie-authenticated state changes.

**mitigations:**
- M1 [LOW] Ban `innerHTML`, `outerHTML`, `insertAdjacentHTML` and `document.write` for anything dynamic; write text with `textContent`; enforce it with a CI search. (tests: SEC-T11-01)
- M2 [LOW] A Content-Security-Policy with no inline script (`default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`), `nosniff`, a strict Referrer-Policy, and a session cookie with `HttpOnly`, `Secure`, `SameSite` and the `__Host-` prefix (details in slice S4). (tests: SEC-T11-02)
- M3 [LOW] State-changing requests need a CSRF proof: an Origin check plus a custom header on the JSON API. (tests: SEC-T11-03)
- M4 [MED] Browser test: inject script payloads into every text field and check that they stay inert in the UI, in exports and in e-mails. (tests: SEC-T11-04)

**residual:** Stored XSS in a privileged console is the one that matters; the CI search plus the CSP make a single slip survivable.

### T12 - E-mail and SMS channel abuse: reset-link poisoning, header injection, OTP flooding, spoofing

> **Attack story.** A password-reset link built from the request's Host header sends the victim to an attacker's site. Reset tokens that live long or can be reused are replayed. A name or subject with a line break injects headers or extra recipients. An OTP endpoint with no cap is used to flood a victim or to burn the SMS budget (SMS pumping). Our provider key leaks and the attacker sends as us. A SIM swap or a hijacked mailbox defeats a weak recovery.

`rank=12; L=3; I=4; score=12; band=MEDIUM; stride=S,I,D`
`owner=DEV-06; with=none; when=P1`
`elements=E04,E05,E10; assets=A01,A04,A12; abuse=none; owasp=API2:2023,API6:2023`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C26 [UNKNOWN|NOT_READ] Whether 5.5.0 sends e-mail or SMS, and how reset links are built, is not known.

**missing:**
- A configured canonical base URL for links, single-use hashed reset tokens, send caps per destination, per account and per day, and a spend alarm at the provider.

**mitigations:**
- M1 [LOW] Build every link from a configured canonical base URL, never from the Host header; Nginx rejects unknown Host values. (tests: SEC-T12-01)
- M2 [LOW] Reset and verification tokens carry at least 128 random bits, are single-use, live 30 minutes and are stored hashed. (tests: SEC-T12-02)
- M3 [LOW] Strip CR and LF from every header-bound value and use the provider's API rather than hand-built SMTP text. (tests: SEC-T12-03)
- M4 [LOW] Caps on sends per destination, per account and per day, plus a spend alarm at the provider; prefer authenticator-app 2FA to SMS for sensitive steps. (tests: SEC-T12-04)

**residual:** Mailbox takeover and SIM swap are outside our control; short-lived single-use tokens and notices to the old channel limit them.

### T13 - Tampering with return data, including the refund bank account

> **Attack story.** After an account takeover (T02), by an insider (T10) or through malware or a browser extension on the user's device, someone changes the bank account, name, PAN, income, TDS or regime in a draft and the user files without noticing. Only a bank account validated on the income-tax portal can receive a refund (EXCERPT), so changing the number inside TaxDesk alone does not divert money. The realistic roads are: persuading the taxpayer to validate an account the attacker supplied; a CA or insider who holds the client's portal login; and changing other fields (TDS credit, income) to cause a wrong refund or a later notice.

`rank=13; L=3; I=4; score=12; band=MEDIUM; stride=T,R`
`owner=DEV-06; with=DEV-08; when=P1`
`elements=E01,E05,E06; assets=A01,A02,A03; abuse=AC-05; owasp=API3:2023`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C35 [EXISTS|STALE_README_3_0_0] Input confirmation is bound to the version of the data shown, and a change history exists (3.0.0). Whether 5.5.0 stores bank details at all is not known; the 3.0.0 README says the native ITR import does not save raw JSON, PAN or bank and contact details.

**missing:**
- A design rule for any future refund-account field (display only, masked, no free typing), step-up authentication, a notice and a cool-off before an identity or bank change can be exported, and a hash-chained record of before and after values.

**mitigations:**
- M1 [LOW] Design rule before bank fields exist: the refund account is copied from the portal pre-fill, shown masked and never typed free; changing it needs fresh 2FA, a notice with a cancel link to the taxpayer, and a 24 hour cool-off before export or filing. (tests: SEC-T13-01)
- M2 [LOW] Every change to identity, bank, regime, income or TDS fields is recorded with hashes of the before and after values (see T20). (tests: SEC-T13-02)
- M3 [LOW] The review screen shows what changed since the user's last confirmation, and export is blocked while unconfirmed changes exist. (tests: SEC-T13-03)
- M4 [LOW] Plain words in the app and in e-mails: bank accounts are validated only inside the income-tax portal, and TaxDesk or a CA never asks you to validate an account they give you; CA-assisted returns need the client's own confirmation from the client's own session. (tests: SEC-T13-04)

**residual:** A taxpayer who is talked into validating a mule account on the portal cannot be protected by us; warnings and the client's own confirmation reduce it.

### T14 - PAN enumeration and identifier harvesting

> **Attack story.** Fraudsters and data brokers feed lists of PANs, e-mail addresses and phone numbers into registration, login, password reset and "add client by PAN" to learn who is registered, and so who has income worth phishing. Different messages, status codes or response times give the answer away; PANs in URLs and logs leak further. A PAN has a fixed shape of five letters, four digits and one letter (MEMORY_ONLY), so lists are easy to generate and to check.

`rank=14; L=4; I=3; score=12; band=MEDIUM; stride=I`
`owner=DEV-06; with=DEV-09; when=P1`
`elements=E04,E05; assets=A01,A04; abuse=AC-01; owasp=API2:2023,API6:2023`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C03 [UNKNOWN|NOT_READ] Whether failed-attempt handling also covers identifier look-ups is not known.

**missing:**
- Uniform responses for known and unknown identifiers, masked display, and a client-invite flow that does not reveal whether an account exists.

**mitigations:**
- M1 [LOW] Register, login and reset answer identically for known and unknown identifiers (same text, status code, shape and about the same time): "if this account exists we have sent a message". (tests: SEC-T14-01)
- M2 [LOW] A PAN never appears in a URL, path, log line or analytics event; show it masked except where the user must verify it. (tests: SEC-T14-02)
- M3 [MED] "Add client by PAN" in the CA workbench never reveals whether a PAN already has an account; the client is invited at an address the CA supplies and accepts with their own consent. (tests: SEC-T14-03)
- M4 [LOW] Every endpoint that accepts an identifier is rate-limited on the same trusted-address key as the login (see T02). (tests: SEC-T14-04)

**residual:** Some signal always remains (people who answer the invitation); the cheap uniformity rules remove the bulk look-up.

### T15 - Payment and billing fraud, including webhook forgery and replay

> **Attack story.** Anyone can POST to a public webhook URL. A forged "payment captured" message unlocks a paid plan or credits; a replayed genuine one credits twice; an order for a small amount is accepted for a large plan because amount, currency and order were not matched; the browser's success redirect is trusted instead of the server's own check; two parallel requests spend the same credit. The webhook secret sits in the repo or a log. The 3.0.0 README describes test-mode billing with a fake provider only, so the real gateway code is still to be written, which is the moment to get it right.

`rank=15; L=4; I=3; score=12; band=MEDIUM; stride=S,T,R`
`owner=DEV-06; with=none; when=P1`
`elements=E05,E09; assets=A09,A13; abuse=AC-06; owasp=API6:2023,API10:2023`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C25 [MISSING|STALE_README_3_0_0] Real payment-webhook signature verification does not exist yet: the 3.0.0 README describes test-mode billing with a fake provider and signed test credentials, plus protection against repeated requests while an order is unresolved.

**missing:**
- A signature check on the raw body, idempotency by provider event id, an amount, currency and order match, a server-side status fetch, secrets in the env file, and a daily reconciliation.

**mitigations:**
- M1 [LOW] Verify the provider's HMAC over the raw request body with a constant-time compare; reject unsigned, malformed and stale messages. (tests: SEC-T15-01)
- M2 [LOW] Store the provider's event id with a unique constraint so a replay is a no-op; check amount, currency and order id against the server-side order. (tests: SEC-T15-02)
- M3 [LOW] Grant paid access only from a verified webhook or a server-side status fetch, never from the browser's redirect or a client-supplied flag; credit spending is atomic. (tests: SEC-T15-03)
- M4 [LOW] Webhook and API secrets live in the mode-600 env file, never in the repo or logs; rotate on any doubt. (tests: SEC-T15-04)
- M5 [MED] A daily reconciliation compares the provider's settlement report with granted access and flags any mismatch. (tests: SEC-T15-05)

**residual:** A provider outage or a logic flaw nobody thought of remains; the reconciliation turns it into a same-day finding.

### T16 - PAN, income and tokens leaking through logs, errors, URLs and analytics

> **Attack story.** A developer logs a request body to debug a failure; an error page prints a stack trace with a PAN in it; a token travels in a query string and lands in the proxy log; a third-party analytics or error-tracking script receives URLs with identifiers; support screenshots show full data. Logs are copied around, rotated rarely and must be kept 180 days (SECONDARY_SOURCE), so a careless log is a long-lived second database.

`rank=16; L=4; I=3; score=12; band=MEDIUM; stride=I`
`owner=DEV-06; with=DEV-09; when=P0`
`elements=E04,E05,E11; assets=A01,A02,A03,A07; abuse=none; owasp=A09:2021`
`residual_L=2; residual_I=3; residual_score=6`

**exists:**
- C32 [UNKNOWN|NOT_READ] Whether general logging redacts PAN, numbers, e-mail and tokens is not known. The 3.0.0 README says the native ITR import keeps raw JSON, PAN and bank or contact details out of cases, receipts, previews and the audit trail, which shows the intent.

**missing:**
- Central redaction, no sensitive data in URLs, generic error bodies with a correlation id, no third-party scripts on authenticated pages, and a canary test.

**mitigations:**
- M1 [LOW] One logging gateway redacts PAN-shaped text, 12-digit numbers, long digit runs that look like bank accounts, e-mail addresses, phone numbers and tokens before anything is written; a canary run proves it end to end. (tests: SEC-T16-01)
- M2 [LOW] No sensitive value in any URL; Nginx logs without query strings on sensitive paths; the log directory readable only by the service and the founder. (tests: SEC-T16-02)
- M3 [LOW] Error bodies carry a code and a correlation id only; stack traces stay in the log. (tests: SEC-T16-03)
- M4 [LOW] No third-party scripts, fonts or trackers on authenticated pages; the browser test fails on any outside request. (tests: SEC-T16-04)

**residual:** New log statements arrive with every feature; the canary test (synthetic values searched for in every log and artefact) is the safety net.

### T17 - Outage on one free VM: flooding, resource exhaustion, idle reclaim, no SLA

> **Attack story.** Three different things end the same way. A botnet or a burst of season traffic fills the single VM; one huge request or one slow write blocks the rest (the 3.0.0 README describes global write serialisation and a 16 MiB cap in the legacy profile); the disk fills with logs or backups and MySQL stops. Separately, Oracle may reclaim an Always Free instance that looks idle for 7 days (CPU, network and memory under about 20 percent; PROMPT_FACT, NEEDS_VERIFICATION in slice S3), which is exactly what a quiet pre-season service looks like. There is no SLA. The sizes 100,000 registered users, 30 concurrent sessions and a p95 compute of 300 ms are TARGET figures, NOT_MEASURED.

`rank=17; L=4; I=3; score=12; band=MEDIUM; stride=D`
`owner=FOUNDER; with=DEV-06; when=P1`
`elements=E03,E04,E05,E06; assets=A01,A14; abuse=none; owasp=API4:2023`
`residual_L=3; residual_I=3; residual_score=9`

**exists:**
- C06 [EXISTS|PROMPT_FACT] A RequestLimiter class exists in 5.5.0; its behaviour is not read.
- C07 [UNKNOWN|NOT_READ] Whether the limiter's memory is bounded and which address it keys on are not known.
- C18 [EXISTS|STALE_README_3_0_0] Strict HTTPS reverse-proxy mode exists (3.0.0).
- C20 [PARTIAL|STALE_README_3_0_0] Payload caps and bounded limits exist (16 MiB in the legacy profile); the 3.0.0 README also describes an opt-in concurrent MySQL schema.
- C28 [MISSING|PROMPT_FACT] Alerting, health checks and off-box logs are not in the repo.

**missing:**
- No load evidence at all: every capacity figure is NOT_MEASURED. No maintenance mode, no Pay-As-You-Go upgrade, no disk alert.

**mitigations:**
- M1 [LOW] Nginx request and connection limits, a body-size cap and timeouts (slice S4 gives the values). (tests: SEC-T17-01)
- M2 [LOW] Upgrade the account to Pay-As-You-Go before launch, with a budget alert; confirm the reclaim rule in slice S3. (tests: SEC-T17-02)
- M3 [LOW] Disk, CPU and memory alerts, log rotation and backup pruning so the disk cannot fill silently. (tests: SEC-T17-03)
- M4 [MED] A static "busy" page and a read-only mode that stays up when writes fail. (tests: SEC-T17-04)
- M5 [MED] A measured load test on staging that records hardware, date and method; until then every capacity statement stays NOT_MEASURED. (tests: SEC-T17-05)

**residual:** A single free VM has no redundancy and no SLA, so some outage risk always remains; the goal is that it is short, visible and never loses data.

### T18 - Injection into SQL, subprocess arguments, paths and headers

> **Attack story.** A hand-written JDK-only server talks to MySQL through JDBC; one string-built query turns a name field into a database command. The optional Python worker is started from Java; user text that reaches its arguments, file paths or environment becomes command or path injection. Line breaks in header values split responses or e-mails. The likelihood of 2 is an assumption made without reading the source; claims CL-12 and CL-15 are the first things to run.

`rank=18; L=2; I=5; score=10; band=MEDIUM; stride=T,I,E`
`owner=DEV-06; with=DEV-09; when=P1`
`elements=E05,E06,E08; assets=A01,A02,A03,A05; abuse=none; owasp=A03:2021`
`residual_L=1; residual_I=5; residual_score=5`

**exists:**
- C21 [PARTIAL|STALE_README_3_0_0] The optional ITR JSON check runs in a bounded Python worker and is off by default (JSON only); how the worker is started is not known.
- C22 [UNKNOWN|NOT_READ] Whether every query is parameterised is not known.

**missing:**
- A CI rule against string-built SQL, a least-privilege runtime database account, and a hostile-string corpus run against every field.

**mitigations:**
- M1 [LOW] Parameterised statements only; a CI search rejects SQL built by string concatenation. (tests: SEC-T18-01)
- M2 [LOW] The runtime MySQL account has data privileges on its own schema only (no FILE, no SUPER, no DDL); schema changes use a separate account. (tests: SEC-T18-02)
- M3 [LOW] Start subprocesses with an argument array, a fixed executable path and a clean environment; user text never reaches arguments or paths. (tests: SEC-T18-03)
- M4 [LOW] A hostile-string corpus (quotes, SQL fragments, NUL, `../`, CR LF, odd Unicode) is run against every string field. (tests: SEC-T18-04)

**residual:** Low likelihood after the controls, but still severe if it happens, hence 1 x 5.

### T19 - Supply chain and control-plane takeover: GitHub, OCI console, registrar, mailbox, JDBC jar

> **Attack story.** The repository is public and one person controls it. A stolen GitHub session, a malicious pull request or a poisoned dependency puts code into production; a replaced JDBC jar runs inside the database connection; a takeover of the OCI console deletes the instance and the backup bucket; a registrar takeover redirects the domain and its mail. The founder's mailbox can reset all of the above.

`rank=19; L=2; I=5; score=10; band=MEDIUM; stride=S,T,E`
`owner=FOUNDER; with=DEV-09; when=P1`
`elements=E11,E14,E16; assets=A05,A11,A13,A15; abuse=none; owasp=A08:2021,A06:2021`
`residual_L=1; residual_I=5; residual_score=5`

**exists:**
- C34 [PARTIAL|STALE_README_3_0_0] A root checksums file and a hash-pinned official schema exist (3.0.0); the 3.0.0 README says no JDBC binary is packaged, so the jar is fetched separately.

**missing:**
- Hardware-key 2FA on the control-plane accounts, branch protection and signed tags, a CI secret scan (DEV-09 owns workflows), a checksum check of the JDBC jar before install, and a separate OCI operations user.

**mitigations:**
- M1 [LOW] Hardware-key or passkey 2FA on GitHub, OCI, the registrar, the mailbox and the payment dashboard; recovery codes stored offline. (tests: SEC-T19-01)
- M2 [LOW] Branch protection on main, required review, signed release tags, no auto-deploy on push, and a secret scan in CI (DEV-09 owns the workflow). (tests: SEC-T19-02)
- M3 [LOW] Deploy only a tagged, checksum-verified artefact and verify the JDBC jar's SHA-256 before installing it (slice S4). (tests: SEC-T19-03)
- M4 [LOW] A separate OCI IAM user for daily work without tenancy-admin rights; registrar lock and CAA records (see T08). (tests: SEC-T19-04)

**residual:** A determined attacker with a zero-day on the maintainer's device can still win; the aim is that no single stolen password is enough.

### T20 - Repudiation and a weak audit trail

> **Attack story.** Nobody can prove who viewed, changed, confirmed or exported what. A CA says the client approved a figure; the client says they never did. After an incident nobody can reconstruct what the attacker touched. Anyone with root or a database account can edit the log without a trace, and clocks that drift make the order of events unclear.

`rank=20; L=3; I=3; score=9; band=LOW; stride=R`
`owner=DEV-06; with=none; when=P2`
`elements=E05,E06,E11; assets=A02,A07,A10; abuse=none; owasp=A09:2021`
`residual_L=2; residual_I=2; residual_score=4`

**exists:**
- C17 [PARTIAL|STALE_README_3_0_0] An operational activity trail without amounts exists (3.0.0); tamper-evidence is not known (claim CL-19 looks for audit code).

**missing:**
- Complete event fields, a hash chain, an off-box head hash, a confirmation that stores a hash of the displayed values, and time synchronisation.

**mitigations:**
- M1 [LOW] Every privileged action writes one event: actor, role, action, object id, result, UTC time, source address and request id, with no tax content. (tests: SEC-T20-01)
- M2 [MED] Each event includes the hash of the previous event; the day's head hash is sent off the box; a test shows that insertion, deletion and edits are detected. (tests: SEC-T20-02)
- M3 [LOW] Time synchronisation (chrony or NTP) on the VM, watched by the alert rules. (tests: SEC-T20-03)
- M4 [LOW] A user's confirmation stores a hash of the exact values shown, so "what did you approve" has an answer. (tests: SEC-T20-04)

**residual:** A root-level attacker can still rewrite local history; the off-box head hash is what makes that visible.

<!-- TM:CARDS:END -->

## 5. Watch list (scored, below the top 20)

These were scored and ranked below the 20th threat (score 9). They are kept visible so they are not forgotten; they have no cards.

<!-- TM:WATCH:BEGIN -->
| W01 | Rule-pack or legal-parameter tampering, or stale parameters shown as current | 2 | 4 | 8 | DEV-09 | Guard and hash pins existed in 3.0.0; check in CI that they cover rule packs and legal parameters. Wrong-law risk is a quality item for the rule-pack owners. |
| W02 | Shared or cheap-device exposure: cached pages after logout, no auto-logout, screenshots, shoulder surfing | 4 | 2 | 8 | DEV-08 | no-store on authenticated pages, idle timeout, a clear log-out on shared devices. |
| W03 | TLS certificate expiry or weak TLS settings | 3 | 2 | 6 | FOUNDER | Expiry alert comes with T05; settings in slice S4. |
| W04 | Clock skew breaks TOTP and the order of audit events | 3 | 2 | 6 | FOUNDER | Time synchronisation, see T20. |
| W05 | Third-party scripts, fonts or analytics leak identifiers through URLs or referrers | 2 | 3 | 6 | DEV-08 | Covered by SEC-T16-04 once authenticated pages exist. |
| W06 | Cloud-provider insider or lawful-access request | 1 | 4 | 4 | FOUNDER | Accepted for now: encryption at rest with keys held off the provider's storage limits exposure. Revisit if a legal request arrives. |
<!-- TM:WATCH:END -->

Compliance gaps that are not attacks (retention schedule, erasure against backups, consent texts, nominee and children rules) are mapped in slice S2, not scored here; the backup resurrection case is in T07.

## 6. Tax-specific abuse cases

<!-- TM:ABUSE:BEGIN -->
| AC-01 | PAN enumeration | T14 | register, login, reset, "add client by PAN", API look-ups | identical responses for known and unknown identifiers |
| AC-02 | Credential stuffing on CA accounts | T02 | CA login, the TOTP step, reset | mandatory 2FA for CA roles and a limiter keyed on the trusted address |
| AC-03 | Malicious document upload | T09 | document and import endpoints, CA downloads, exports | allow-list by magic bytes, serve as attachment, parse out of process |
| AC-04 | IDOR on client returns | T01 | every route that takes an object id, share links | deny-by-default authorization and the generated route x role matrix |
| AC-05 | Refund bank-account tampering | T13 | profile and return fields, CA-assisted filing | step-up, notice and cool-off; accounts validated only on the portal |
| AC-06 | Payment-webhook forgery | T15 | the public webhook URL, the checkout redirect | HMAC over the raw body, idempotency, amount and order match |
| AC-07 | Insider access | T10 | CA staff roles, support console, admin | per-client assignment, an access log the client can read, rate-limited export |
| AC-08 | Look-alike phishing domain | T08 | SMS, WhatsApp, search ads, spoofed e-mail | DMARC p=reject, registered variants, a fixed anti-phishing footer |
| AC-09 | Support social engineering | T03 | WhatsApp, e-mail or phone to the founder | one-page rules: no 2FA, e-mail or phone change on request |
<!-- TM:ABUSE:END -->

## 7. Test catalogue (the test that would prove each mitigation)

Every test below is `NOT_WRITTEN`. A test may only change status when it exists in the repo and a run is recorded in a report; the checker refuses any other status while `test_status_policy` is `ALL_NOT_WRITTEN`. Kinds: UNIT, API_AUTHZ, API_SECURITY, API_HOSTILE, CONFIG_SCAN, SCRIPT, INTEGRATION, BROWSER, DNS_SCAN, DRILL, PROCESS, PENTEST. Runs-in: CI, PRE_RELEASE, DRILL_MONTHLY, DRILL_QUARTERLY, MANUAL, PENTEST. Levels follow the assumed map in section 0.3.

<!-- TM:TESTS:BEGIN -->
| SEC-T01-01 | T01 | API_AUTHZ | L6 | CI | Route x role matrix generated from the route table: every cell that is not allowed returns 403 or 404 with no bytes of the object; a route missing from the matrix fails CI | NOT_WRITTEN |
| SEC-T01-02 | T01 | API_AUTHZ | L6 | CI | Mass assignment: owner, firm, role, price and status sent by a client are ignored or rejected on every write route | NOT_WRITTEN |
| SEC-T01-03 | T01 | API_AUTHZ | L6 | CI | Bearer links: expired, revoked, tampered, truncated and wrong-purpose tokens are refused; no token appears in any log line | NOT_WRITTEN |
| SEC-T02-01 | T02 | API_AUTHZ | L6 | CI | A CA-firm or ADMIN account without 2FA enrolled is refused after the grace period | NOT_WRITTEN |
| SEC-T02-02 | T02 | API_SECURITY | L7 | CI | A forged forwarding header from a non-proxy peer does not change the limiter key; 1000 failures against one account from rotating spoofed addresses trigger backoff while another account is unaffected; limiter memory stays bounded | NOT_WRITTEN |
| SEC-T02-03 | T02 | API_SECURITY | L7 | CI | A used TOTP code cannot be replayed; 1000 wrong codes are stopped by the attempt counter; a recovery code works once only | NOT_WRITTEN |
| SEC-T02-04 | T02 | API_SECURITY | L7 | CI | A password change, 2FA reset or log-out-everywhere revokes every other session; a session id set before login is not accepted after it | NOT_WRITTEN |
| SEC-T02-05 | T02 | UNIT | L1 | CI | The password hash is a slow salted function with stored parameters at or above policy; common passwords are refused (hand-derived vectors) | NOT_WRITTEN |
| SEC-T03-01 | T03 | PROCESS | L10 | DRILL_QUARTERLY | Three scripted pretexts are played against the founder by a friend; none yields a reset, a change or a document | NOT_WRITTEN |
| SEC-T03-02 | T03 | API_AUTHZ | L6 | CI | Recovery waits the full delay, notifies the old e-mail and phone, and the cancel link stops it | NOT_WRITTEN |
| SEC-T03-03 | T03 | API_AUTHZ | L6 | CI | Adding staff, transferring ownership and exporting all clients each need the firm owner's fresh 2FA and notify every owner | NOT_WRITTEN |
| SEC-T03-04 | T03 | API_AUTHZ | L6 | CI | The support console returns masked fields and no tax content, and every action leaves a log entry with a reason code | NOT_WRITTEN |
| SEC-T04-01 | T04 | SCRIPT | L8 | PRE_RELEASE | The F-1 and F-2 workaround scripts default to dry-run, are idempotent, print a diff, and refuse chmod 777, root and a disabled gate | NOT_WRITTEN |
| SEC-T04-02 | T04 | SCRIPT | L8 | PRE_RELEASE | Restore, key rotation and DROP refuse to run unless the host name and database name are typed correctly | NOT_WRITTEN |
| SEC-T04-03 | T04 | DRILL | L10 | DRILL_QUARTERLY | Timed game day on staging: deploy, roll back, restore, rotate a key and recover from a lost key copy within the written time box | NOT_WRITTEN |
| SEC-T05-01 | T05 | PROCESS | L10 | DRILL_QUARTERLY | Tabletop exercise with a simulated 6-hour clock: the report, the contacts and the evidence copy are produced in time | NOT_WRITTEN |
| SEC-T05-02 | T05 | CONFIG_SCAN | L8 | PRE_RELEASE | Injected failures (login burst, new admin, 5xx spike, disk at 90 percent, service down) each raise an alert on the founder's phone | NOT_WRITTEN |
| SEC-T05-03 | T05 | CONFIG_SCAN | L8 | DRILL_MONTHLY | The off-box log copy is complete and readable after the VM is wiped on staging | NOT_WRITTEN |
| SEC-T05-04 | T05 | API_SECURITY | L7 | CI | Touching the decoy account or decoy record raises an alert | NOT_WRITTEN |
| SEC-T06-01 | T06 | CONFIG_SCAN | L8 | PRE_RELEASE | sshd allows keys only, no root login, no password login; the audit script reports PASS | NOT_WRITTEN |
| SEC-T06-02 | T06 | CONFIG_SCAN | L8 | PRE_RELEASE | An outside port scan finds only the web ports (and SSH from the allow-list) | NOT_WRITTEN |
| SEC-T06-03 | T06 | CONFIG_SCAN | L8 | PRE_RELEASE | Automatic security updates are on and no security update is older than 7 days | NOT_WRITTEN |
| SEC-T06-04 | T06 | CONFIG_SCAN | L8 | PRE_RELEASE | The app runs as a non-root user with the hardening options; key files are readable only by the app user | NOT_WRITTEN |
| SEC-T07-01 | T07 | DRILL | L10 | DRILL_QUARTERLY | The record key is rebuilt from the offline copy alone and decrypts a sample record | NOT_WRITTEN |
| SEC-T07-02 | T07 | DRILL | L10 | DRILL_MONTHLY | A backup is restored into a scratch database; row counts and checksums match; the time taken is recorded against the RPO and RTO | NOT_WRITTEN |
| SEC-T07-03 | T07 | CONFIG_SCAN | L8 | PRE_RELEASE | The backup bucket is private, has no pre-authenticated links, and holds no key material | NOT_WRITTEN |
| SEC-T07-04 | T07 | INTEGRATION | L8 | PRE_RELEASE | After a restore, erased records and revoked consents stay gone because the tombstone list is re-applied before the service opens | NOT_WRITTEN |
| SEC-T07-05 | T07 | UNIT | L1 | CI | Record cipher: no ECB, a fresh nonce for every encryption (no repeat in 100000 encryptions), one flipped bit fails to decrypt | NOT_WRITTEN |
| SEC-T08-01 | T08 | DNS_SCAN | L8 | PRE_RELEASE | SPF, DKIM and DMARC with p=reject are present for the sending domain (parsed from a DNS export) | NOT_WRITTEN |
| SEC-T08-02 | T08 | DNS_SCAN | L8 | PRE_RELEASE | CAA records exist, HSTS is sent on every host, and the registrar lock is on (checklist) | NOT_WRITTEN |
| SEC-T08-03 | T08 | BROWSER | L9 | PRE_RELEASE | Every e-mail, SMS and banner template carries the anti-phishing footer and canonical link and never asks for an e-filing password or OTP | NOT_WRITTEN |
| SEC-T08-04 | T08 | PROCESS | L10 | DRILL_QUARTERLY | The weekly look-alike watch is done and a takedown tabletop produces the right reports | NOT_WRITTEN |
| SEC-T09-01 | T09 | API_HOSTILE | L4 | CI | Hostile uploads (wrong magic bytes, polyglot, path-separator names, over the size cap, zip bomb, SVG, HTML) give a clear error code, never a crash, and a stored file is never served inline | NOT_WRITTEN |
| SEC-T09-02 | T09 | API_HOSTILE | L4 | CI | The parser process hits its time, memory and nesting limits on deeply nested or huge JSON and the server stays up | NOT_WRITTEN |
| SEC-T09-03 | T09 | UNIT | L1 | CI | Cells that start with an equals sign, plus, minus or at sign are neutralised in CSV and spreadsheet exports | NOT_WRITTEN |
| SEC-T09-04 | T09 | DRILL | L10 | PRE_RELEASE | The EICAR test string is detected and quarantined if a scanner is enabled | NOT_WRITTEN |
| SEC-T10-01 | T10 | API_AUTHZ | L6 | CI | Staff see only assigned clients; an unassigned client returns 403 or 404 (shares the matrix of SEC-T01-01) | NOT_WRITTEN |
| SEC-T10-02 | T10 | API_AUTHZ | L6 | CI | Each view and export writes an access-log entry that the client and the firm owner can read | NOT_WRITTEN |
| SEC-T10-03 | T10 | API_AUTHZ | L6 | CI | Bulk export is allowed to the firm owner only, is rate-limited, logged and notified | NOT_WRITTEN |
| SEC-T10-04 | T10 | PROCESS | L10 | DRILL_QUARTERLY | Disabling a user ends their sessions within one minute; the quarterly access-review checklist is completed | NOT_WRITTEN |
| SEC-T11-01 | T11 | CONFIG_SCAN | L7 | CI | A search of the UI source finds no innerHTML, outerHTML, insertAdjacentHTML or document.write on dynamic data | NOT_WRITTEN |
| SEC-T11-02 | T11 | CONFIG_SCAN | L7 | PRE_RELEASE | Responses carry CSP, nosniff, Referrer-Policy and HSTS, and the session cookie has HttpOnly, Secure, SameSite and the __Host- prefix | NOT_WRITTEN |
| SEC-T11-03 | T11 | API_SECURITY | L7 | CI | A cross-origin state-changing request without the CSRF proof is rejected | NOT_WRITTEN |
| SEC-T11-04 | T11 | BROWSER | L9 | PRE_RELEASE | A script-payload corpus typed into every text field stays inert in the UI, in exports and in e-mails | NOT_WRITTEN |
| SEC-T12-01 | T12 | API_SECURITY | L7 | CI | A reset request with a forged Host header produces a link on the canonical domain only | NOT_WRITTEN |
| SEC-T12-02 | T12 | API_SECURITY | L7 | CI | A reset token works once, expires after 30 minutes and is stored hashed | NOT_WRITTEN |
| SEC-T12-03 | T12 | API_HOSTILE | L4 | CI | CR and LF in names and subjects do not add headers or recipients | NOT_WRITTEN |
| SEC-T12-04 | T12 | API_SECURITY | L7 | CI | Per-destination, per-account and daily send caps hold under a flood | NOT_WRITTEN |
| SEC-T13-01 | T13 | API_AUTHZ | L6 | CI | A bank or identity change needs fresh 2FA, notifies the taxpayer with a cancel link and cannot be exported for 24 hours | NOT_WRITTEN |
| SEC-T13-02 | T13 | API_SECURITY | L7 | CI | Every change to identity, bank, regime, income or TDS fields writes an event with before and after hashes | NOT_WRITTEN |
| SEC-T13-03 | T13 | BROWSER | L9 | PRE_RELEASE | The review screen lists changes since the last confirmation and export is blocked until they are confirmed | NOT_WRITTEN |
| SEC-T13-04 | T13 | PROCESS | L10 | PRE_RELEASE | The portal-only bank validation message is present in the UI and e-mails; a CA-assisted return cannot be exported without the client's own confirmation | NOT_WRITTEN |
| SEC-T14-01 | T14 | API_SECURITY | L7 | CI | Register, login and reset give identical bodies, codes and shape (and statistically similar timing) for known and unknown identifiers | NOT_WRITTEN |
| SEC-T14-02 | T14 | CONFIG_SCAN | L7 | CI | A canary PAN never appears in any URL, log or analytics event after the end-to-end run | NOT_WRITTEN |
| SEC-T14-03 | T14 | API_AUTHZ | L6 | CI | "Add client by PAN" reveals nothing about whether an account exists | NOT_WRITTEN |
| SEC-T14-04 | T14 | API_SECURITY | L7 | CI | Identifier endpoints are rate-limited on the same trusted-address key (shares the setup of SEC-T02-02) | NOT_WRITTEN |
| SEC-T15-01 | T15 | API_SECURITY | L7 | CI | Unsigned, forged, modified-body, wrong-secret and stale webhooks are rejected | NOT_WRITTEN |
| SEC-T15-02 | T15 | API_SECURITY | L7 | CI | A replayed or duplicate event is a no-op; an amount, currency or order mismatch is rejected | NOT_WRITTEN |
| SEC-T15-03 | T15 | API_AUTHZ | L6 | CI | Access is granted only from a verified event or a server-side status fetch; two parallel requests cannot spend one credit twice | NOT_WRITTEN |
| SEC-T15-04 | T15 | CONFIG_SCAN | L8 | PRE_RELEASE | The webhook secret is in the env file at mode 600 and a secret scan of the repo finds none | NOT_WRITTEN |
| SEC-T15-05 | T15 | PROCESS | L10 | DRILL_MONTHLY | The reconciliation job finds an injected mismatch within one day | NOT_WRITTEN |
| SEC-T16-01 | T16 | UNIT | L1 | CI | Redaction vectors for PAN-shaped text, 12-digit numbers, long digit runs, e-mails, phone numbers and tokens; a canary run leaves no canary in any log or artefact | NOT_WRITTEN |
| SEC-T16-02 | T16 | CONFIG_SCAN | L8 | PRE_RELEASE | The Nginx log format has no query strings on sensitive paths and the log directory permissions are as written | NOT_WRITTEN |
| SEC-T16-03 | T16 | API_HOSTILE | L4 | CI | Error bodies contain no stack trace or personal data and carry a correlation id | NOT_WRITTEN |
| SEC-T16-04 | T16 | BROWSER | L9 | PRE_RELEASE | An authenticated page session makes no request to any outside host | NOT_WRITTEN |
| SEC-T17-01 | T17 | CONFIG_SCAN | L8 | PRE_RELEASE | The Nginx request limit, connection limit, body-size cap and timeouts are present with the baseline values | NOT_WRITTEN |
| SEC-T17-02 | T17 | PROCESS | L10 | PRE_RELEASE | The account is Pay-As-You-Go and a budget alert exists (checklist with date) | NOT_WRITTEN |
| SEC-T17-03 | T17 | CONFIG_SCAN | L8 | PRE_RELEASE | A filled test disk raises the alert and log rotation keeps the disk below the threshold | NOT_WRITTEN |
| SEC-T17-04 | T17 | BROWSER | L9 | PRE_RELEASE | The maintenance page and read-only mode render and block writes | NOT_WRITTEN |
| SEC-T17-05 | T17 | DRILL | L10 | PRE_RELEASE | A load test on staging records hardware, date and method and shows bounded limiter memory; a result is labelled MEASURED only with all three | NOT_WRITTEN |
| SEC-T18-01 | T18 | CONFIG_SCAN | L7 | CI | A search of the server source finds no SQL built by string concatenation | NOT_WRITTEN |
| SEC-T18-02 | T18 | CONFIG_SCAN | L8 | PRE_RELEASE | The runtime database account's grants match the least-privilege list | NOT_WRITTEN |
| SEC-T18-03 | T18 | API_HOSTILE | L4 | CI | Hostile file names and strings never reach subprocess arguments, paths or the shell | NOT_WRITTEN |
| SEC-T18-04 | T18 | API_HOSTILE | L4 | CI | The hostile-string corpus produces clean errors or clean storage in every string field | NOT_WRITTEN |
| SEC-T19-01 | T19 | PROCESS | L10 | PRE_RELEASE | Checklist with date: hardware-key or passkey 2FA is on GitHub, OCI, the registrar, the mailbox and the payment dashboard | NOT_WRITTEN |
| SEC-T19-02 | T19 | CONFIG_SCAN | L7 | CI | Branch protection is on, the secret scan runs in CI and a planted fake secret is caught | NOT_WRITTEN |
| SEC-T19-03 | T19 | SCRIPT | L8 | PRE_RELEASE | The checksum script refuses a tampered JAR or JDBC jar fixture | NOT_WRITTEN |
| SEC-T19-04 | T19 | PROCESS | L10 | PRE_RELEASE | Daily operations use an IAM user without tenancy-admin rights (checklist with date) | NOT_WRITTEN |
| SEC-T20-01 | T20 | API_AUTHZ | L6 | CI | Each privileged action writes an event with all required fields and no tax content | NOT_WRITTEN |
| SEC-T20-02 | T20 | UNIT | L1 | CI | The hash chain detects an inserted, deleted or edited event | NOT_WRITTEN |
| SEC-T20-03 | T20 | CONFIG_SCAN | L8 | PRE_RELEASE | Time synchronisation is active and within the allowed offset | NOT_WRITTEN |
| SEC-T20-04 | T20 | API_AUTHZ | L6 | CI | A confirmation stores a hash of the exact values shown | NOT_WRITTEN |
<!-- TM:TESTS:END -->

## 8. Decisions and residual risk for the founder

No question is blocking; these are the decisions that change what happens next.

1. **P0 blockers.** No real taxpayer data until T01, T02, T03, T04, T05, T06, T07 and T16 have their P0 mitigations built and their tests written and passing. Today every test is NOT_WRITTEN.
2. **Residual risk you are asked to accept at launch:** T08 (look-alike phishing, residual 12: cannot be removed, only shortened) and T02 (residual 12: real-time phishing of a TOTP code). Everything else is expected to fall to 10 or below *if* the mitigations pass their tests.
3. **Pay-As-You-Go before launch** (T17): a small cost for removing the idle-reclaim risk; verify the rule in slice S3.
4. **CA beta waits for T10 (P2)** and for the firm-level controls in T03 M3 and T01 M1; do not onboard a CA firm earlier.
5. **Owner names** for DEV-06 and DEV-08 are assumed by layer; correct them in the cards if they are wrong.

## 9. How to check this document and its claims

From the repo root, after unzipping into it:

```
python3 -I docs/security/tests/run_all.py
python3 -I docs/security/tools/check_threat_model.py --doc docs/security/THREAT_MODEL.md
python3 -I docs/security/tools/verify_source_claims.py --repo .
python3 -I docs/security/tools/make_manifest.py --verify docs/security/MANIFEST.sha256
```

The first two check this file's structure (counts, scores, ranking, owners, test ids, no overclaiming, no personal data). They check structure only: a passing check does not make any threat judgement true. The third reads the real `taxdesk/` source with plain pattern matching and prints, per claim, PATTERN_FOUND, PATTERN_NOT_FOUND, REVIEW_NEEDED, FORBIDDEN_FOUND or FILE_NOT_FOUND with file and line, and a SHA-256 of each file read. It only reads; it never changes the repo. Give its output to the next DEV-07 session so that `NOT_READ` rows can become `SOURCE_READ_5_5_0` where the output supports it and `source_verification` can change.

## 10. Change log

- 0.1.0-r1: first draft. Source of 5.5.0 not read (see 0.1). 20 threats, 6 watch items, 9 abuse cases, 35 controls, 82 tests, all tests NOT_WRITTEN.
