# HPOS_FY2526 Decisions

- **DEC-HPOS-01:** Preserve `reference_impl.compute` arithmetic and all 95 hand-derived vectors untouched during `S2` promotion.
- **DEC-HPOS-02:** Expose standard `reference_model.py` (`run`, `run_json`, `compute`) via stdlib `importlib.util` so `S3` pipeline orchestration (`PACK_MANIFEST_V1`) invokes `HPOS_FY2526` uniformly with `SETOFF_FY2526` and `DEDVIA_FY2526`.
- **DEC-HPOS-03:** Normalize `sources.json` (`url: null` for internal standards doc, `SECONDARY_SOURCE` reading tag retaining `[official summary]` provenance in `note`) so both `qa` and `integration/scan_repo.py` report zero findings without changing truth status.
