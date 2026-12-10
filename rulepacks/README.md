# rulepacks/

Each accepted rule pack lives in its own folder, `rulepacks/<PACK_ID>/` (for example `HPOS_FY2526`). One developer owns a pack; nobody edits another developer's pack except through that owner's review. Contracts that several packs depend on live in `rulepacks/_contracts/<ID>/`; the first one is `ICI_0_1` (the Income Components Interface 0.1.0, owned by DEV-04, accepted and frozen on 2026-12-09, status `DRAFT_UNAPPROVED`). Rule packs are merged here as the Team Lead accepts them.

A pack carries (summary — the full contract is in the team documents):

- rules and parameters, **every legal number with a citation** (the 1961 Act and the 2025 Act where both apply), kept by period — no legal constant in code;
- a sources register and an `OPEN_QUESTIONS.md` for the independent CA;
- hand-derived test vectors (the contract), a Python reference implementation, tests and mutation checks;
- a manifest and a report.

Status vocabulary: `DRAFT_UNAPPROVED`, `CALCULATED_UNAPPROVED`, `SCOPE_BLOCKED`. Every claim flag stays false until an independent CA has approved the cases; see `team/README.md`.
