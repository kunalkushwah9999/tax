# HANDOFF — Team Lead (updated 2026-12-10)

## Who does what
- **Founder (Kunal):** pastes the developer prompts into the developers' Claude chats, says "Continue" in the Team Lead chat to trigger a review pass, pushes to GitHub, arranges the independent CA, supplies official inputs only where the Team Lead cannot fetch them. **He wants to be told only what he must do himself** (the GitHub push, starting a developer chat, a document only he can provide); everything else is handled by the Team Lead directly on Drive.
- **Team Lead:** architecture, standards, review, running tests/tools, merging into one master tree, telling the founder what to push. Writes **no project code**. Does not push to GitHub.
- **DEV-01 … DEV-09:** all code and specs, delivered as zips to Google Drive (`AI-DEVELOPMENT-TEAM/08-DEVELOPERS/DEV-0X/COMPLETED-TASKS`).

## State on 2026-12-10
1. **GitHub:** the update in `GITHUB_PUSH_GUIDE.md` (round r1) contains the sealed 5.5.0 baseline (`taxdesk/`, v1_8), `legacy/`, the root documents, the team summary and the first accepted developer work, `rulepacks/_contracts/ICI_0_1/`. Until the founder pushes it, origin/main is still the old flat 3.0.0 snapshot (commit `c596276`). v1_3 … v1_7 contain nothing that v1_8 lacks.
2. **Drive (`AI-DEVELOPMENT-TEAM`)** is the source of truth for the team documents (master prompt, standards, project context, team rules, review protocol, sprint plan, task board, decision log, per-developer task files). `01-CONTROL-CENTER/LEAD-RESTART_*` tells a new Team Lead chat exactly how to pick the work up.
3. **Developers:** DEV-01, DEV-02, DEV-04, DEV-05, DEV-07 and DEV-09 have started; DEV-03, DEV-06 and DEV-08 have not. Accepted: DEV-04 `ICI_0_1` (0.1.0 frozen; four small changes requested for 0.1.1). Delivered and waiting for review at the time of writing: DEV-05 `DOCCHK_FY2526` M1 r1. Milestone M1 for the first group is due 2026-12-10; later starters get start + 3 days.
4. **Decisions in force:** the contract is the hand-derived vector; ADR-011 (order-dependent results); ADR-012 (who sets off what); see `team/`.

## What the Team Lead does on every "Continue"
1. List Drive for new files (COMPLETED-TASKS, REPORTS, QUESTIONS, 05-BLOCKERS) since the last pass. 2. Triage: blockers, questions, deliverables, reports. 3. For each deliverable: download to a quarantine directory, verify the manifest, run the standard checks and the pack's tests and mutation checks, review contracts, sources and claims, write `LEAD-REVIEW_*` into `09-CODE-REVIEW`. 4. Answer questions (`LEAD-A_*`). 5. Merge accepted work into the master tree, update `MASTER_MANIFEST.json` and `INTEGRATION_LOG.md`, build the bundle. 6. Tell the founder only what he must do (usually: the one bundle to push, with the commands).

## Open items
- **Kits (not in this repository):** a workbook builder/importer for the independent CA (12 ITR-form cases + 30 golden cases, inputs only) and a kit for the MySQL + Nginx TLS capacity run were built in an earlier working session but never delivered, so they are not here. They will be re-specified and rebuilt by the developers in Sprint 2 (DEV-09 and DEV-04). Interim for the CA: `taxdesk/itr_forms/review_forms.py packet`. The capacity run still needs a real Linux machine; no capacity claim exists and none is made for 100,000 users.
- **Official texts:** developers cannot read many statute and circular texts. The Team Lead fetches what the web tools allow and saves it on Drive with its reading level; only what cannot be fetched is requested from the founder (`07-MASTER-SOURCE/OFFICIAL-INPUTS/`).
- **5.6.0 backlog:** fix F-1 (MySQL evidence gate for a new JAR) and F-2 (record-key folder mode 700); merge accepted rule packs; Java ports against the packs' vectors; UI/UX and Hindi/English content.
- **Independent CA** (the founder cannot fill the cases himself) and a **real Linux machine** for the capacity test.

## Gotchas found while testing the push (keep in mind for every master zip)
- `taxdesk/java_result_safety/.gitignore` (part of the sealed package) contains `build/`. Eight tracked files under `taxdesk/java_result_safety/build/` survive only because they were force-added. Whenever a tree is re-created from a zip (Method B in `GITHUB_PUSH_GUIDE.md`) use `git add -A -f` and check the file count. Plain `git add` inside the existing repository is not affected, and the bundle (Method A) is not affected.
- A fresh-clone dry run of both push methods (bundle applied with `git pull --ff-only`; zip method with `git add -A -f`; resulting trees compared with the Team Lead's tree) is part of building every master zip.
- `legacy/statutory_review/` scripts write their result files next to themselves: run them on a copy.

## Rules that never change
Synthetic data only. Never fake approval (0/30 golden cases and 0/12 ITR-form cases stay as they are until an independent CA has filled them). Never modify the sealed 5.5.0 baseline except through an approved patch. Never claim capacity for 100,000 users. This repository is public: no real data, no secrets, no Drive links or folder ids. The Team Lead does not push to GitHub and does not write project code.
