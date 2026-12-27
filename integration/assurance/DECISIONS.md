# Independent Assurance Calculator DECISIONS (`integration/assurance/DECISIONS.md`)

- `D-ASR-01`: `OFFICIAL_SUMMARY_READ` / `HAND_DERIVED` used honestly in `official_examples.json` and `params/fy2526.json` because bare Gazette/Act PDF text was not fetched directly.
- `D-ASR-02`: Ambiguous or outside-scope inputs (`RNOR`, `NON_RESIDENT`, `UNKNOWN`, duplicate conflicting interest blocks, `chapter_via` extended claims, vacancy loss) return `NOT_MODELLED` with explicit reason codes rather than guessing.
- `D-ASR-03`: Separate `calc/new_regime.py` and `calc/old_regime.py` linear paths reduce shared-bug risk against `rulepacks/` stage modules.
