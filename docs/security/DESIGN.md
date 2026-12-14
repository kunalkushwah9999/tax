# DESIGN - S1 threat model (DEV-07)

Status: DRAFT_UNAPPROVED. Written before any tool or test (STEP 1). Facts about competitors were not re-researched (the task says not to); they are tagged MEMORY_ONLY or NEEDS_VERIFICATION.

## 1. Who is hurt today

- **Taxpayer.** PAN, income and bank details sit in one account; a stolen password or a fake "refund on hold" message is enough to be defrauded. Many use a shared or cheap phone, reuse passwords and cannot tell a real site from a clone. Their question: "Is my PAN safe? Can I delete it?"
- **CA or firm.** One login opens a whole client book; staff leave with client lists; shared logins leave no trail; "I never approved that" cannot be answered. Professional confidentiality duties apply (NEEDS_VERIFICATION, slice S2).
- **Founder (operations).** One person, one free VM, no on-call, two known deploy blockers (F-1, F-2) and an idle-reclaim risk. One tired mistake loses the data or opens the door.

## 2. How the alternatives handle it

| Alternative | Security and privacy today | Gap TaxDesk can fill |
|---|---|---|
| Government portal | PAN-based login with OTP or EVC; only a validated bank account receives a refund (EXCERPT, portal help) | Look-alike phishing targets it; no CA workflow help |
| ClearTax, Tax2win, Quicko, TaxBuddy, myITreturn | Hosted accounts with OTP login; pages advertise encryption and certifications (NEEDS_VERIFICATION) | Public complaints are about pay-first, upsell, refunds and support, not breaches; phishing in their names is common (MEMORY_ONLY) |
| Winman, CompuTax (CA desktop tools) | Client files on the CA's PC or office network; security is office hygiene (MEMORY_ONLY) | No central access control, no per-client audit trail, no off-site backup unless the CA sets one up |

Lesson: security is table stakes everywhere. TaxDesk can show what the others do not: controls that are *tested*, an honest limits page and a working delete path.

## 3. Options for this slice

**A. Long prose STRIDE essay.** ADVANTAGES: quick to read, familiar. DISADVANTAGES: no owner or test per threat (paper security); drifts from the code; cannot be checked. FIX: none that keeps it an essay.

**B. Structured register with a checker (chosen).** Threat cards with strict fields, a test catalogue, a STRIDE matrix, and scripts that check structure and read the source. ADVANTAGES: every threat has an owner and a test id; drift is caught; a CA or reviewer can read the cards. DISADVANTAGES: (1) tooling overhead for a solo founder; FIX: standard library only and one command, `run_all.py`. (2) A clean check looks like assurance; FIX: the checker says "structure only", every test is NOT_WRITTEN, GAPS.md says so. (3) The 5.5.0 source could not be read in this session; FIX: an evidence tag on every row plus `verify_source_claims.py` to upgrade rows from real files.

**C. A threat-modelling tool (diagram editor or generator).** ADVANTAGES: drawn diagrams, generated threats. DISADVANTAGES: needs installs (network is off), generic output, locked formats. FIX: none in scope; the ASCII data-flow diagram is enough for now.

**Chosen: B.** A solo founder cannot afford a document nobody tests, and the lead needs an owner and a test id on every row.

## 4. Out of scope

The penetration test itself; DPDP matrix, consent texts and retention schedule (S2); server, Nginx and OS configuration (S3, S4); GitHub workflows (DEV-09); legal opinions; any change to `taxdesk/`.

## 5. PROBLEM -> FEATURE/RULE -> TEST ID

| PROBLEM | FEATURE or RULE | TEST ID |
|---|---|---|
| Someone reads another person's return | Deny-by-default authorization and a generated route x role matrix | SEC-T01-01 |
| A CA account is taken over | Mandatory 2FA for CA roles; limiter keyed on the trusted address | SEC-T02-01, SEC-T02-02 |
| A fake support request resets 2FA | One-page support rules; self-service recovery with a delay | SEC-T03-01, SEC-T03-02 |
| The founder weakens a control to deploy | Scripted F-1 and F-2 workarounds; typed confirmations | SEC-T04-01, SEC-T04-02 |
| A breach goes unnoticed | Alerts, off-box logs, a rehearsed playbook | SEC-T05-01, SEC-T05-02 |
| The key or the VM is lost | Three key copies; a monthly restore drill | SEC-T07-01, SEC-T07-02 |
| A fake refund SMS or look-alike domain | DMARC reject, registered variants, a fixed footer | SEC-T08-01, SEC-T08-03 |
| PAN leaks through logs | Redaction gateway and a canary test | SEC-T16-01, SEC-T14-02 |
| A forged webhook fakes a payment | HMAC over the raw body; idempotency | SEC-T15-01, SEC-T15-02 |
| The free VM is reclaimed or flooded | Pay-As-You-Go upgrade; Nginx limits; a measured load test | SEC-T17-02, SEC-T17-05 |
| Nobody can say who changed what | Hash-chained audit events | SEC-T20-02 |

## 6. How this slice is checked

`docs/security/tests/run_all.py` (vectors, hostile input, seeded properties, repo hygiene), `check_mutations.py` (planted defects), and a clean-room rerun from the zip. Results are in `contrib/DEV-07/THREAT_MODEL_S1_REPORT.md`.
