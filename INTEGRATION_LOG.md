# INTEGRATION LOG (Team Lead)

## r1 — 2026-12-10 — first accepted developer work (DEV-04 ICI_0_1) + ADR-012
- **Merged:** `rulepacks/_contracts/ICI_0_1/` — the Income Components Interface 0.1.0 from `DEV-04_ICI_0_1_M1_r1.zip` (75,975 bytes, sha256 `13b7a3f8f6277c61b50c4fd0b0bc56dc258fe608e37bcf6dd1d4be752f62134e`), pack folder only, byte-identical to the delivered folder (52 files). Verdict ACCEPT_WITH_CHANGES: 0.1.0 is accepted and frozen; four small changes ride with 0.1.1 (source for the age rule, an age-boundary warning under ADR-011, two documentation lines).
- **Checks run by the Team Lead:** zip integrity and safe-entry check; root manifest (53 lines) and pack manifest (51 lines) all OK; 51 tests pass; 28 of 28 planted defects killed, hashes equal to the delivered result file; adversarial probes of the validator (malformed money strings, Unicode digits, type confusion, non-object input) all rejected.
- **Added:** `team/ADR-012_set-off-ownership.md` (who sets off what), documentation updates.
- **Not done and not claimed:** the peer check by DEV-03 (has not started); no approval of any kind; status of the contract stays `DRAFT_UNAPPROVED`.
- **Process update:** Working exchange moved off external Drive to direct git (`neon/work` for `DEV-11`) plus reproducible zips (`DEV-01` .. `DEV-10`) gated by `qa/verify_delivery.py`, `integration/scan_repo.py`, and Team Lead review across all 11 developers.

## r0 — 2026-12-08 — sealed baseline + legacy reference + documents
- **Merged:** sealed TaxDesk 5.5.0 in `taxdesk/` (delivery v1_8, SHA-256 `82b8d5da…658b`, 740 files); `legacy/` (the standalone `statutory_review` module from the old repository main, 11 files, plus a README); root `README.md`, `HANDOFF.md`, `GITHUB_PUSH_GUIDE.md`, `MASTER_MANIFEST.json`, this log; placeholders `rulepacks/README.md` and `contrib/README.md`; `team/` (summary README and ADR-011).
- **Developer deliverables merged:** none.
- **Checks run by the Team Lead (reproducible):**
  - v1_3 … v1_7 contain no file that v1_8 lacks (file-by-file SHA-256 comparison).
  - The only files of the old repository main that v1_8 lacks are the 11 `statutory_review` files; each blob in `legacy/` has the same git id as in commit `c596276`.
  - `taxdesk/` equals the extracted delivery zip: `diff -r` printed nothing, and the 740-file tree digest is recorded in `MASTER_MANIFEST.json`.
- **Not in this round, and not claimed:** the CA-workbook kit and the real-stack capacity kit (to be rebuilt by developers in Sprint 2); any run on a real Nginx/MySQL machine; any independent CA review; any developer deliverable.
- **Known problems carried forward:** F-1 (MySQL evidence gate cannot open for a new JAR) and F-2 (record-key folder mode 700) — to be fixed in 5.6.0.
- **How a round is verified before it is handed over:** both push methods of `GITHUB_PUSH_GUIDE.md` are rehearsed in fresh clones of origin without pushing, and the resulting trees are compared with the Team Lead's tree.
