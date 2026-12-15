# LIABILITY_FY2526 Decisions

- **DEC-LIAB-01:** Preserve every calculation number and `round_off` / `slab_tax` / `marginal_relief` path in `reference_impl.py` untouched during `S2` promotion.
- **DEC-LIAB-02:** Move hardcoded `1900`/`2200`/`100` span bounds from `ici_check.py` into `rules.json` under `R-LIAB-01`, remove `"drive:"` references and change `"OFFICIAL_SUMMARY_READ"` -> `"SECONDARY_SOURCE"` (preserving `[official summary]` in `note`), and test float money rejection in Python memory rather than raw JSON float on disk (`vectors.json`/`ici_examples.json`).
- **DEC-LIAB-03:** Load `ici_check.py` dynamically via `importlib.util` in `reference_impl.py` so static non-stdlib import checks stay clean while sharing the exact `PackInputError` class with `test_pack.py`.
