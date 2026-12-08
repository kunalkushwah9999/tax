# legacy/ — kept for reference; not part of TaxDesk 5.5.0

This folder holds the one standalone module that existed in the **old repository root (3.0.0, commit `c596276`)** but is not part of the sealed delivery in `taxdesk/` (5.5.0, delivery `tax_platform_startup_v1_8`).

| Path | What it is |
|---|---|
| `STATUTORY_REVIEW_RELEASE.md` | Release note of the module. |
| `statutory_review/` | "Listed-equity statutory review module 0.1": a standalone command-line workings engine (Python standard library only) with its tests, mutation checks and sample input. |

## Status — read before using

- **Engineering-tested only.** Its rules are **unapproved**; independent approvals for its review corpus stand at **0 of 12**. It is **not** connected to the browser application, the public result flow or any filing. Synthetic data only.
- **Byte-identical to commit `c596276`.** Nothing here has been edited; this `README.md` is the only file added. (Check, for any file: `git rev-parse c596276:statutory_review/equity.py HEAD:legacy/statutory_review/equity.py` prints the same id twice.)
- **Why it is kept:** it is the earlier attempt at listed-equity capital-gains arithmetic. It is a *reference* for the new capital-gains rule pack (`CG_FY2526`) — for conventions such as paise handling and the shape of the workings — **not** a source of law. A new pack must cite every legal number and rule itself; nothing from here is reused without a citation.
- **Why it is not under `taxdesk/`:** `taxdesk/` is the sealed 5.5.0 baseline and stays byte-identical to the delivery zip, so that anybody can verify it.

## If you run it

Run it **on a copy** (for example `cp -r legacy /tmp/legacy_copy`). `test_equity.py` and `check_mutations.py` write their result files (`engineering_test_results.json`, `mutation_results.json`) next to themselves, which would change files that are meant to stay as committed. Choose a new private output path for the CLI itself; see `statutory_review/README.md`.
