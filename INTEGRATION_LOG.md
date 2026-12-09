# INTEGRATION LOG (Team Lead)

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
