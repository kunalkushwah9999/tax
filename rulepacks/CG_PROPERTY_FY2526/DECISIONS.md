# DECISIONS - CG_PROPERTY_FY2526

| Id | Question | Options | Choice | Why | Who Can Reverse |
|---|---|---|---|---|---|
| D-01 | Default property option (`RD-CGP-01`) | (a) `LOWER_TAX_AUTO` (picks lower of 12.5% unindexed vs 20% indexed); (b) Always `NO_INDEX_12_5`; (c) Always `INDEXED_20` | (a) `LOWER_TAX_AUTO` + ADR-011 `alternative_total` | Matches Finance (No. 2) Act 2024 s.112(1)(a) 2nd proviso and ITR utility while surfacing the other bucket | CA (`params.reading.RD-CGP-01`) |
| D-02 | Proviso negative indexed gain when unindexed gain > 0 (`RD-CGP-02`) | (a) `FLOORED_ZERO_TAX_CAP` (gain capped at 0.00); (b) `ALLOW_INDEXED_LOSS` | (a) `FLOORED_ZERO_TAX_CAP` + ADR-011 | s.112(1)(a) second proviso ignores "excess tax" rather than authorizing an indexed carry-forward loss under s.48 | CA (`params.reading.RD-CGP-02`) |
| D-03 | CII indexation sum rounding | (a) Round each improvement term before summing; (b) Sum exact `(amt * cii_sale / cii_yr)` in `prec=60` and round once at end (`ROUND_HALF_UP`) | (b) Round final `indexed_cost_total` once | Prevents mid-way rounding drift across multiple improvements | Product / CA |
| D-04 | Pre-2001-04-01 improvements (`s.55(1)(b)`) | (a) Reject input; (b) Disallow (`0.00`) with `PRE_2001_IMPROVEMENT_IGNORED` warning | (b) Disallow with warning | s.55(1)(b) explicitly excludes improvements before 01-04-2001 while keeping post-2001 improvements intact | Team Lead |
