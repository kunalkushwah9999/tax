# HANDOFF — Team Lead (updated 2026-12-10)

## Who does what
- **Founder (Kunal):** assigns developer prompts, triggers Team Lead review passes, merges accepted commits/zips, pushes to `main`, arranges the independent CA, and supplies official statutory inputs when unavailable offline.
- **Team Lead:** architecture, standards, review, running tests/tools, merging into one master tree, telling the founder what to push. Writes **no project code**. Does not push to GitHub.
- **DEV-01 .. DEV-10 & DEV-11:** 11 AI developers building rulepacks, contracts, backend, UI, QA, privacy/ops, CA kit, loadtest, and docs via reproducible per-unit zips (`DEV-0X_<UNIT>_M#_r#.zip`) and one integration branch (`neon/work`).

## State on 2026-12-10
1. **GitHub:** the update in `GITHUB_PUSH_GUIDE.md` (round r1) contains the sealed 5.5.0 baseline (`taxdesk/`, v1_8), `legacy/`, the root documents, the team summary and the first accepted developer work, `rulepacks/_contracts/ICI_0_1/`. Until the founder pushes it, origin/main is still the old flat 3.0.0 snapshot (commit `c596276`). v1_3 … v1_7 contain nothing that v1_8 lacks.
2. **Repository & Prompts (Zero Drive):** Project specs, contracts, `team/` ADRs, and `contrib/DEV-XX/` handoffs live directly in git or reproducible developer zips; Google Drive is no longer used.
3. **Developers:** DEV-01, DEV-02, DEV-04, DEV-05, DEV-07 and DEV-09 have started; DEV-03, DEV-06 and DEV-08 have not. Accepted: DEV-04 `ICI_0_1` (0.1.0 frozen; four small changes requested for 0.1.1). Delivered and waiting for review at the time of writing: DEV-05 `DOCCHK_FY2526` M1 r1. Milestone M1 for the first group is due 2026-12-10; later starters get start + 3 days.
4. **Decisions in force:** the contract is the hand-derived vector; ADR-011 (order-dependent results); ADR-012 (who sets off what); see `team/`.

## What the Team Lead does on every "Continue"
1. Inspect incoming developer zips or commits on `neon/work`. 2. Triage blockers, questions, deliverables, and reports. 3. Run automated gate (`qa/verify_delivery.py`, tests, mutation suites, manifest & byte hygiene scans), review claims/contracts/sources, and write review verdicts (`ACCEPT`, `ACCEPT_WITH_CHANGES`, `REWORK`, `HOLD`). 4. Merge accepted work onto the master tree and tell the founder the exact verified commit/steps to push to `main`.

## Open items
- **CA Kit & Load Kit:** Re-specified for `DEV-10` (`docs/ca_review/` and `ops/loadtest/`). All load metrics stay `NOT_REPRESENTATIVE` until executed on target Oracle VM hardware; `0/30` golden and `0/12` ITR approvals remain zero.
- **Official texts:** developers record honest reading levels (`PRIMARY_TEXT_READ` down to `NEEDS_VERIFICATION`); items requiring official primary text are escalated to the founder.
- **5.6.0 backlog:** fix F-1 (MySQL evidence gate for a new JAR) and F-2 (record-key folder mode 700); merge accepted rule packs; Java ports against the packs' vectors; UI/UX and Hindi/English content.
- **Independent CA** (the founder cannot fill the cases himself) and a **real Linux machine** for the capacity test.

## Gotchas found while testing the push (keep in mind for every master zip)
- `taxdesk/java_result_safety/.gitignore` (part of the sealed package) contains `build/`. Eight tracked files under `taxdesk/java_result_safety/build/` survive only because they were force-added. Whenever a tree is re-created from a zip (Method B in `GITHUB_PUSH_GUIDE.md`) use `git add -A -f` and check the file count. Plain `git add` inside the existing repository is not affected, and the bundle (Method A) is not affected.
- A fresh-clone dry run of both push methods (bundle applied with `git pull --ff-only`; zip method with `git add -A -f`; resulting trees compared with the Team Lead's tree) is part of building every master zip.
- `legacy/statutory_review/` scripts write their result files next to themselves: run them on a copy.

## Rules that never change
Synthetic data only. Never fake approval (0/30 golden cases and 0/12 ITR-form cases stay as they are until an independent CA has filled them). Never modify the sealed 5.5.0 baseline except through an approved patch. Never claim capacity for 100,000 users. This repository is public: no real data, no secrets, no Drive links or folder ids. The Team Lead does not push to GitHub and does not write project code.
