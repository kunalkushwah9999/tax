# TaxDesk 5.3.0 — ITR scope answers checked against form declarations

> Superseded by 5.3.1 (15 November 2026): see STARTUP_RELEASE_V5_3_1.md. 5.3.1 fixes a defect that this build had behind a
> reverse proxy (all visitors shared one sign-in/sign-up and anonymous-request limit) and adds a measured capacity baseline of
> the starter profile. Nothing in this file about the form guide or the scope-versus-declaration check changed. This file
> records 5.3.0 with its evidence and is kept for history.

Synthetic data only. 5.3.0 builds on the 5.2.1 ITR form-applicability guide and leaves its rules unchanged (17 declarations,
37 rules, rule set `ITR_FORM_APPLICABILITY_AY2026_27_V2`; the 5.2 line is described in `STARTUP_RELEASE_V5_2.md`). Everything
here is guidance for preparing a draft. It is not tax advice, not a CA opinion, not an official determination and not a
filing. Independent approvals are unchanged and still **0/30** golden cases and **0/12** ITR-form reviewer cases.

5.3.0 (11 November 2026) supersedes 5.2.1 (10 November 2026). Everything below was re-run on the 5.3.0 JAR.

Runtime JAR: `startup_app/build/tax-platform-startup-5.3.0.jar`,
SHA-256 `407f8329c050c827765259a6b5e2507ef854f7d85228c60e10d41e2814ab38fe`.

## What changed in 5.3.0 (11 November 2026)

**The gap.** A draft holds two sets of the person's own declarations that overlap: the 14 ITR scope answers (ITR preparation
tab) and the 17 declarations of the "Which ITR form" tab. Nothing compared them. A person could say "no house-property income"
in the scope check and "two house properties" in the form guide, and the draft could still read as ready.

**What it does now.** The two sets are compared whenever they are read.

- **Only certain contradictions are reported.** A contradiction needs both sides to be known. An `UNKNOWN` declaration or an
  unanswered scope question is never a disagreement.
- **Nothing is repaired, chosen or stored.** The comparison is computed from what is already saved. Neither side is changed,
  and it is not a tax determination.
- **Where it shows.** A warning box in the Which ITR form tab; `scope_conflicts` in `GET /api/cases/{id}/form-eligibility`;
  `declaration_conflicts` in `GET /api/cases/{id}/itr-readiness`; and an action-needed task `declarations_consistent`, which
  keeps the draft from reading "declared complete". Correcting either side clears all of it.
- **11 links** between scope questions and declarations: 7 are checked both ways, 3 only when the scope answer is "No" (the
  scope question is wider than the declarations it is linked to: loss adjustment, foreign income or assets, special-rate or
  other income) and 1 only when the scope answer is "Yes" (salary and ordinary interest only). The table is in
  `itr_forms/README.md`.
- **Wording.** For example: *The ITR scope answer is Yes to "House-property income or loss is present", but the form
  declarations say House properties with income or loss in the year: None.*

**A latent test flaw found and fixed.** The first full browser run of this release failed once, at an older check
("provider webhook reconciles paid access in browser"). Cause: the check waited with Playwright's `waitForFunction` and an
async predicate. Playwright evaluates such a predicate **once** (a Promise is truthy), so the check never waited for the
webhook; it passed when the webhook happened to arrive first and failed when it did not. A direct probe confirmed this (one
evaluation, resolved after 32 ms with `false`, against 16 polls for a normal predicate). With the webhook delayed by 3
seconds the old check failed with the same error message, and the check now polls from Node for up to 20 seconds. On the
build just before the final wording change the fixed check passed with the webhook delayed by 3 seconds and in two further
consecutive runs; it passed again in the final run on this JAR. This was a defect in the test, not in the application:
earlier browser runs (5.2.1 and before) passed this check because the webhook happened to arrive first, so that one check had
not proven that it waited. The other checks are unaffected.

**Other.** Version 5.3.0 across the tooling, a new browser check for the warning (43 checks now), a new screenshot
(`form-guide-conflict.png`), and the evidence snapshot `startup_app/evidence/v5_3_0/` (it also holds three compiled-defect
results that the 5.2.1 snapshot left out).

## Evidence for this build

All rows below were run against the 5.3.0 JAR above on a local-file profile with synthetic data, and are bound to it by
hash in `startup_app/build/*results.json`. `python3 -I startup_app/tools/release_preflight.py` re-checks the bindings.

| Check | Result |
|---|---|
| Startup unit / self-service / workbench unit groups | 27 / 27 / 26 |
| Form-guide unit groups (22,432 generated declarations; includes the scope-versus-declaration table) | 27 |
| Form-guide HTTP groups on the real server | 13 |
| Java vs independent Python verifier | 15 groups; 52,385 valid + 269 invalid declarations and 34,166 scope-and-declaration combinations identical |
| Compiled defects in the form guide, each detected by a behaviour assertion | 35 of 35 |
| Existing HTTP / HTTPS proxy / operations / workbench HTTP | 49 / 13 / 36 / 24 |
| Security HTTP (1 expected skip) / privacy HTTP (1 expected skip) | 25 / 13 |
| Existing compiled-defect checks: startup / self-service / operations / workbench / security | 6 of 6 / 6 of 6 / 8 of 8 / 8 of 8 / 10 of 10 |
| Real Chromium 153, desktop 1440 px and mobile 390 px | 43 checks passed, 2 optional native checks skipped, 0 JS errors |

## Release-site and delivery checks

Run against the same 5.3.0 JAR after the checksum manifests were regenerated (the release tools refuse to render when any
shipped file differs from its manifest):

| Check | Result |
|---|---|
| Installable web layer generator (`release/test_release.py`) | 8 groups |
| Real TLS handshakes and operations tooling (`release/test_operations.py`) | 13 groups; actual TLS Java probes; no Android build, no cloud deployment |
| Generated site in real Chromium 153 with a service worker, desktop and 390 px (`release/test_browser.py`) | 14 checks, 0 JS errors; Nginx and Android not run |
| Delivery tooling (`test_manage.py`) | 14 groups |

**Clean extraction.** The candidate ZIP (SHA-256 `4c44be96177dda9b362bddc7c5b5f648e84dbab7db72578d72db3584e2e1bd3f`) was extracted into an empty directory with no
compiled classes and checked without any rebuild: manifest verification of 554 files, `manage.py doctor`
(`ready_to_run_synthetic_app` true; MySQL and native evidence reported not current), the engineering preflight (no issues),
privacy HTTP (13 groups, 1 expected skip), form-guide HTTP (13 groups), release tool tests (8 groups) and
delivery tool tests (14 groups). The packaged launcher started and answered health (version 5.3.0), bootstrap and the public
form-guide catalog (17 questions, rule set `ITR_FORM_APPLICABILITY_AY2026_27_V2`, 6 official and 4 secondary sources,
11 open points, 0 reviewer cases approved). `run.py --storage mysql` was **refused** while the MySQL evidence is stale, and
`--allow-stale-backend-evidence` got past that gate. The final ZIP differs from the tested candidate only in
`final_delivery_checks.json`, this document and the root checksum manifest (verified entry by entry when the ZIP was built).

Evidence files: `deployment_release_checks.json`, `operations_tool_checks.json` (both rewritten from these runs) and
`startup_app/evidence/v5_3_0/` (the 5.2.1 snapshot stays in `v5_2_1` for history). `privacy_release_checks.json` still
records 5.1.0 and says so in an `evidence_status` block.

## Not re-run for this build

- **MySQL profile.** 15 evidence files (`*mysql*`, restore and concurrent-writer suites) still describe the 5.1.0 JAR
  (`2149851f…`). There is no MySQL server here. The new comparison is read-only and uses the same storage reads as the
  rest of the draft, but that is reasoning, not evidence. To refresh it, run `startup_app/test_mysql.py` with a disposable
  MySQL server and JDBC jar as described in `startup_app/CONCURRENT_STORAGE.md`.
- **Native ITR-1 worker.** `native_http_test_results.json` and two browser checks need a separate Python environment and
  the pinned official schema and PDF files, which could not be fetched here.
- The preflight lists every stale file under `backend_evidence.stale_or_missing`; `manage.py doctor` shows
  `mysql_evidence_current_for_this_jar` and `native_evidence_current_for_this_jar`.

## What the tests cannot prove

The verifier was written by the same author from the same reading of the same sources, so it catches **implementation slips**,
not **wrong rules**. That applies twice in 5.3.0. The form rules are unchanged from 5.2.1: mostly official pages and notified
forms that an automated tool read and summarised, with some bars still resting on earlier-year recollection and secondary
summaries. And the **table of which scope question corresponds to which declaration is a product decision by the author**:
the tests prove the code follows the table, not that the table is right. A missing link would let a contradiction through, and
a wrong one would report a false contradiction. Three links are deliberately one-directional because the scope question is wider
than the declarations. The table is short (11 rows) and should be confirmed by a reviewer together with the form rules. Only an
independent reviewer working from the official instructions can catch a wrong rule, and the 12 expectations are blank.

## Still pending — these need people, accounts or approvals, not code

1. **Independent review.** A CA or other qualified reviewer fills the 12 form cases (and the 30 golden cases) without
   looking at TaxDesk output: `python3 itr_forms/review_forms.py packet --out DIR`, then `import`, then `check`.
2. **A person's check** of all 37 form rules and the 11 open points against the official instructions for the exact year,
   and of the 11-row scope-to-declaration table.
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

5.3.0 me ek asli gap band hua: ek hi draft me "ITR scope" ke jawab aur "Which ITR form" ke jawab alag-alag bante the, aur
koi unhe milata nahi tha. Ab agar dono me saaf contradiction ho (jaise scope me "house property nahi" aur form me "do
properties"), to draft warning dikhata hai aur "declared complete" nahi padhta jab tak ek taraf theek na ho. Engine khud kuch
sudharta ya chunta nahi, aur "pata nahi" ko kabhi contradiction nahi maanta. Test karte waqt ek purane browser check me
timing wali galti mili (woh webhook ka intezaar kiye bina chal jata tha): use pehle bar-bar fail karke dikhaya, phir theek
kiya, to ab woh sach me intezaar karta hai. Dhyan rahe: scope-aur-declaration ki 11-row table mera apna product decision hai,
tests sirf yeh pakka karte hain ki code us table ko follow karta hai; use CA/reviewer se confirm karwana hai. Approvals ab bhi
0/30 aur 0/12 hain, aur MySQL/native evidence is machine par naya nahi ho saka. Ise "guidance" kahiye, "tax advice" nahi.
