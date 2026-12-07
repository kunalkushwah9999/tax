# TaxDesk 5.2.1 — ITR form-applicability guide

> Superseded by 5.3.0 (11 November 2026): see STARTUP_RELEASE_V5_3.md. This file records 5.2.0 and 5.2.1, including their evidence, and is kept for history.

Synthetic data only. This release line adds a guide that tells a person which ITR form their **own declared facts do not rule
out**. It is guidance, not tax advice, not a CA opinion, not an official determination and not a filing. Independent
approvals are unchanged and still **0/30** golden cases and **0/12** ITR-form reviewer cases.

5.2.1 (10 November 2026) supersedes 5.2.0 (9 November 2026). Everything below was re-run on the 5.2.1 JAR.

Runtime JAR: `startup_app/build/tax-platform-startup-5.2.1.jar`,
SHA-256 `7dd67df7b3d3b2ad8a97be77e4f64263f4ff9bcd879777d2ef76cd33c63a9893`.

## What changed in 5.2.1 (10 November 2026)

5.2.0 built its rule table from secondary summaries, because the official pages could not be read when it was built. On
10 November the official AY 2026-27 portal help pages, CBDT Notification No. 45/2026 and the notified ITR-1, ITR-2 and ITR-4
forms were readable through the page-summarising fetch tool, and the rules were reconciled with them.

**Limit that matters.** That tool summarises pages. No person read those documents against the rule table, and a summary can
drop a condition: the portal pages say they are not exhaustive. This is an engineering reconciliation, **not** a review, and it
does not count toward the 0/12 approvals.

- **One wrong rule removed.** ITR-4 was barred by section 194N on the strength of an unverified earlier-year recollection.
  Neither the notified ITR-4 form nor the portal overview lists it for ITR-4. Section 194N is now a bar to ITR-1 only, so a
  presumptive-scheme filer with 194N tax is no longer pushed to ITR-3, and an unanswered 194N question no longer keeps ITR-4
  undetermined. **37 rules** now: ITR-1 17, ITR-4 16, ITR-2 2, ITR-3 2.
- **Confirmed as written** by the sources read: resident and ordinarily resident only for ITR-1 and ITR-4; total income up to
  ₹50 lakh not counting 112A gains up to ₹1.25 lakh; agricultural income up to ₹5,000; up to two house properties; no losses
  carried; no foreign assets; not a director; no unlisted equity; no deferred ESOP tax; ITR-2 for individuals without business
  income; non-residents use ITR-2 or ITR-3.
- **Kept on purpose as conservative** because the sources read do not settle them: lottery and race winnings, virtual digital
  asset income and foreign-tax relief (ITR-1 and ITR-4), and income from outside India (ITR-4, which the portal overview lists
  but the form header does not). A wrong bar only sends a person to the broader form; it never makes a form look usable when
  it is not.
- **Six official sources added** to the guide (P1–P6, shown as "official page read by tool"). Rules now cite them where they were read.
  The rule set is named `ITR_FORM_APPLICABILITY_AY2026_27_V2`.
- **Help text.** The ₹50 lakh question now says not to count 112A gains up to ₹1.25 lakh. The losses question says that a
  house-property loss above ₹2 lakh carries forward, which ITR-1 and ITR-4 have no place for.
- **Open review points** rewritten (11): the 50 lakh basis; presumptive conditions; clubbing; HUF and firms; residency; audit and
  due dates; ITR-2 versus ITR-1 and the optional ITR-4; the portal's "one house property" against the forms' two; 194N for ITR-1 only;
  ITR-4 and foreign income; and the conservative winnings, VDA and foreign-tax-relief bars.
- **New checks.** A unit group (194N bars ITR-1 only and never touches ITR-4), two public HTTP assertions, and two more
  compiled-defect variants (194N re-added to ITR-4; the ITR-1 bar dropped). The verifier and the README rule table were
  updated and are compared by test. The 12 reviewer cases are unchanged (all declare no 194N, so none depends on this change)
  and their expectations stay blank.

## What the 5.2 line contains

- **Public guide.** The landing page has a "Which ITR form?" section. Anyone can answer up to 17 questions without an
  account. The answers are evaluated and **not stored** (`stored:false`).
- **Draft guide.** Every draft has a "Which ITR form" tab. Declarations are saved only after the person confirms they
  reviewed them, with the same revision, idempotency and archive protections as other draft edits. They appear in the case
  export as `self_service_preparation.form_facts`, and the ITR preparation summary carries `form_guidance`.
- **Engine.** 17 declarations, 37 rules. Every question starts UNKNOWN; UNKNOWN is never no, zero or eligible. A definite bar
  wins over an unknown. The simpler form is suggested first, and a broader form only when the simpler one is ruled out. Legal
  fit and TaxDesk's starter preparation scope are two separate gates: a form can be legally usable and still outside what this
  product prepares.
- **Independent check.** `itr_forms/verifier.py` is a second implementation written from the plain rule table in
  `itr_forms/README.md`. `itr_forms/test_forms.py` compares it with the Java logic on 52,385 valid and 269 invalid
  declarations, and also checks that the README table and the verifier table say the same thing.
- **Reviewer kit.** `itr_forms/reviewer_cases_v1.json` holds 12 synthetic situations with **blank** expectations.
  `itr_forms/review_forms.py` writes a blank reviewer packet (inputs only), imports a reviewer's filled CSV into a *new*
  file, and counts an approval only when a named human supplied a complete record. It never fills or repairs anything.
- **Hugging Face review** (9 Nov 2026): see `hf_evaluation.md`, `hf_candidates.json`, `source_register.md` (H08–H12).
- **Release preflight.** Evidence is split into LOCAL (must describe the current JAR) and BACKEND (MySQL and native
  worker; reported as stale when it describes an earlier JAR). The preflight also fails if the shipped reviewer file ever
  carries an expectation or an approval. `run.py` refuses the MySQL profile while MySQL evidence is stale unless
  `--allow-stale-backend-evidence` is passed.
- **Browser test.** Three checks for the guide (public guide, saved case guide, 390 px layout). The two optional native-worker
  checks are skipped, and counted as skipped, when the native prerequisites are not supplied.

## Evidence for this build

All rows below were run against the 5.2.1 JAR above on a local-file profile with synthetic data, and are bound to it by
hash in `startup_app/build/*results.json`. `python3 -I startup_app/tools/release_preflight.py` re-checks the bindings.

| Check | Result |
|---|---|
| Startup unit / self-service / workbench unit groups | 27 / 27 / 26 |
| Form-guide unit groups (22,432 generated declarations) | 25 |
| Form-guide HTTP groups on the real server | 12 |
| Java vs independent Python verifier | 14 groups; 52,385 valid + 269 invalid inputs identical |
| Compiled defects in the form guide, each detected by a behaviour assertion | 27 of 27 |
| Existing HTTP / HTTPS proxy / operations / workbench HTTP | 49 / 13 / 36 / 24 |
| Security HTTP (1 expected skip) / privacy HTTP (1 expected skip) | 25 / 13 |
| Existing compiled-defect checks: workbench / security | 8 of 8 / 10 of 10 |
| Real Chromium 153, desktop 1440 px and mobile 390 px | 42 checks passed, 2 optional native checks skipped, 0 JS errors |

## Release-site and delivery checks

Run against the same 5.2.1 JAR after the checksum manifests were regenerated (the release tools refuse to render when any
shipped file differs from its manifest):

| Check | Result |
|---|---|
| Installable web layer generator (`release/test_release.py`) | 8 groups |
| Real TLS handshakes and operations tooling (`release/test_operations.py`) | 13 groups; actual TLS Java probes; no Android build, no cloud deployment |
| Generated site in real Chromium 153 with a service worker, desktop and 390 px (`release/test_browser.py`) | 14 checks, 0 JS errors; Nginx and Android not run |
| Delivery tooling (`test_manage.py`) | 14 groups |

**Clean extraction.** The candidate ZIP (SHA-256 `8b56f7e94498fa9466892bbaffc9ff05483f6c53670e17ed2f4ef6e6a8f43ef7`) was extracted into an empty directory with no
compiled classes and checked without any rebuild: manifest verification of 520 files, `manage.py doctor`
(`ready_to_run_synthetic_app` true; MySQL and native evidence reported not current), the engineering preflight (no issues),
privacy HTTP (13 groups, 1 expected skip), form-guide HTTP (12 groups), release tool tests (8 groups) and delivery tool tests
(14 groups). The packaged launcher started and answered health (version 5.2.1), bootstrap and the public form-guide catalog
(17 questions, rule set `ITR_FORM_APPLICABILITY_AY2026_27_V2`, 6 official and 4 secondary sources, 11 open points, 0 reviewer cases approved). `run.py --storage mysql` was **refused** while the MySQL evidence is stale, and
`--allow-stale-backend-evidence` got past that gate. The final ZIP differs from the tested candidate only in
`final_delivery_checks.json`, this document and the root checksum manifest (verified entry by entry when the ZIP was built).

Evidence files: `deployment_release_checks.json`, `operations_tool_checks.json` (both rewritten from these runs) and
`startup_app/evidence/v5_2_1/` (the 5.2.0 snapshot stays in `v5_2` for history). `privacy_release_checks.json` still records
5.1.0 and says so in an `evidence_status` block.

## Not re-run for this build

- **MySQL profile.** 15 evidence files (`*mysql*`, restore and concurrent-writer suites) still describe the 5.1.0 JAR
  (`2149851f…`). There is no MySQL server here. The form-guide routes use the same storage transaction path as every other
  draft edit, but that is reasoning, not evidence. To refresh it, run `startup_app/test_mysql.py` with a disposable MySQL
  server and JDBC jar as described in `startup_app/CONCURRENT_STORAGE.md`.
- **Native ITR-1 worker.** `native_http_test_results.json` and two browser checks need a separate Python environment and
  the pinned official schema and PDF files, which could not be fetched here.
- The preflight lists every stale file under `backend_evidence.stale_or_missing`; `manage.py doctor` shows
  `mysql_evidence_current_for_this_jar` and `native_evidence_current_for_this_jar`.

## What the tests cannot prove

The verifier was written by the same author from the same reading of the same sources, so it catches **implementation slips**,
not **wrong rules**. The sources are now mostly official pages and notified forms, but an automated tool read and summarised
them; the portal overview even contradicts the notified forms on the number of house properties, and says it is not
exhaustive. Some bars (winnings, VDA, foreign-tax relief) still rest on earlier-year recollection and secondary summaries. Only
an independent reviewer working from the official instructions can catch a wrong rule, and the 12 expectations are blank.
Open points are listed in the guide itself and in `itr_forms/README.md`.

## Still pending — these need people, accounts or approvals, not code

1. **Independent review.** A CA or other qualified reviewer fills the 12 form cases (and the 30 golden cases) without
   looking at TaxDesk output: `python3 itr_forms/review_forms.py packet --out DIR`, then `import`, then `check`.
2. **A person's check** of all 37 form rules and the 11 open points against the official instructions for the exact year.
3. **Full statutory coverage.** The preparation pack covers salary and ordinary interest. ITR-2, ITR-3 and ITR-4
   situations, capital gains, house property, business income and foreign income are *identified*, not prepared.
4. **Live integrations.** E-filing, real payments, identity verification and AIS/26AS retrieval are not connected. Each
   needs a provider or regulator agreement that must be confirmed with the relevant authority.
5. **Production release.** Hosting, TLS, backup and restore drills, an independent security review, privacy-law review for
   real personal data, support operations and measured capacity. `production_ready` stays `false`.

## Run and verify

```sh
python3 manage.py doctor            # integrity, Java/Python, engineering evidence; ready_to_run_synthetic_app
python3 manage.py start             # http://127.0.0.1:8788 (local profile; synthetic data only)
python3 -I startup_app/tools/release_preflight.py
cd startup_app && python3 build.py  # rebuild and unit suites; then: test_http.py, test_form_eligibility.py, check_form_mutations.py
python3 itr_forms/test_forms.py     # differential and reviewer-kit tests (needs build.py first)
```

## Owner note (Hinglish)

Jo banna tha woh ban gaya aur browser tak jur gaya: koi bhi bina account ke "Which ITR form?" try kar sakta hai, aur
draft ke andar apne answers save kar sakta hai. Engine kabhi guess nahi karta — "pata nahi" ko "nahi" ya "zero" nahi
maanta. 5.2.1 me maine rules ko official incometax.gov.in pages aur notified ITR-1/2/4 forms se milaya aur ek galat rule
hataya (ITR-4 ko 194N se rok rahe the, jo official source me nahi hai). Lekin dhyan rahe: yeh pages ek automatic tool ne padhe
aur summarise kiye, kisi insaan ne nahi, isliye yeh abhi **CA-approved nahi hai**: 12 reviewer cases blank hain, 0/12 approved.
Sabse zaroori agla kaam: kisi CA/qualified reviewer se `review_forms.py packet` wala packet bharwana aur 37 rules official
instructions se match karwana. Jab tak woh nahi hota, ise "guidance" kahiye, "tax advice" nahi. MySQL aur native worker ke
test is machine par nahi chal sake; apne system par `test_mysql.py` chalakar unka evidence naya kar lijiye.
