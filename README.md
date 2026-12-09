# TaxDesk — Indian tax-preparation startup (synthetic-data stage)

TaxDesk is being built as a fast, auditable tax-preparation product for individuals and Chartered Accountants in India. **Everything here is synthetic-data engineering work. Nothing is approved by an independent CA, nothing files a return, nothing takes payment, and no scale claim is made.** Independent approvals stand at **0 of 30** golden cases and **0 of 12** ITR-form reviewer cases.

## What is in this repository

| Folder | What it is |
|---|---|
| `taxdesk/` | **Sealed baseline, TaxDesk 5.5.0** — delivery `tax_platform_startup_v1_8` (SHA-256 `82b8d5da…658b`), 740 files, byte-identical to that zip. The delivery is cumulative: it already contains everything from v1_3 to v1_7. Java 17 web app (JDK only) with a vanilla JS UI, Python tooling, MySQL profiles, tests, release/Android/cloud templates. Start with `taxdesk/START_HERE.md`. Changed only through an approved patch. |
| `legacy/` | The standalone listed-equity `statutory_review` module from the old 3.0.0 root, kept byte-identical for reference (see `legacy/README.md`). Unapproved; not connected to the application. |
| `rulepacks/` | Accepted rule packs from the developers, one folder per pack (`rulepacks/<PACK_ID>/`). Empty until the first review round is merged. |
| `contrib/` | Accepted tools, specs and adapters, one folder per developer (`contrib/DEV-0X/`). Empty until merged. |
| `team/` | How the nine-developer programme is run, and the architecture decisions the code depends on. The full working documents live in the shared Drive folder, not here. |

## Honest status (2026-12-08)

- **Product:** prepares salary and ordinary interest for a resident individual, FY 2025-26 / AY 2026-27, synthetic data only. No filing, payment, real identity proofing or deployment.
- **Law and market context:** FY 2025-26 stays under the Income-tax Act, 1961; the Income-tax Act, 2025 applies from tax year 2026-27 (in force 1 April 2026). Rule packs are built to carry both Acts' citations (see `team/README.md`). Form renumbering under the 2025 Act has so far been taken from secondary sources and is marked for verification.
- **Known defects in 5.5.0 (to be fixed in 5.6.0, not hidden):** the MySQL evidence gate cannot open for a new JAR; the application sets the record-key folder to mode 700.
- **Pending production gates:** independent approvals, real identity and recovery, durable backend promotion, deployment, privacy/retention review, verified CA services, source documents, payments, filing/settlement, UX and security tests, scale evidence, broader schedules.
- **Not in this repository yet:** the workbook builder/importer for the independent CA, and the kit for the MySQL + Nginx TLS capacity run on a real machine. Both are to be re-specified and rebuilt by the developers (see `HANDOFF.md`). Until then the CA can use the baseline's own `taxdesk/itr_forms/review_forms.py packet` (blank inputs-only packet).

## How the work is organised

One founder (Kunal Kushwah), one **Team Lead** (architecture, review, integration — writes no project code) and **nine AI developers** (DEV-01 … DEV-09) who work through a shared Google Drive folder (`AI-DEVELOPMENT-TEAM`). Developers deliver zips; the Team Lead reviews, runs tests, merges accepted work into ONE master tree and tells the founder which commit or zip to push here. See `team/README.md`.

## Run the baseline

```sh
cd taxdesk
python3 manage.py doctor      # checks Java 17+, Python 3.10+, files
python3 manage.py start       # http://127.0.0.1:8788 — use synthetic data only
```

Run exactly ONE instance (sessions and counters are process-local). Behind a proxy use the shipped Nginx templates (they set `X-Real-IP`).

## Pushing and updating

Only the founder pushes to GitHub: see `GITHUB_PUSH_GUIDE.md`. `HANDOFF.md` says what happened last and what comes next; `INTEGRATION_LOG.md` and `MASTER_MANIFEST.json` record what each master round contains.
