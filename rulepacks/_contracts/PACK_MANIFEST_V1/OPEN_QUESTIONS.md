# PACK_MANIFEST_V1 Open Questions

- **OQ-PM-01:** Which optional `HEAD` packs (e.g. `HPOS_FY2526`, salary, capital gains, business/presumptive) will be mandatory in the full production ITR-1..ITR-4 matrix? `PACK_MANIFEST_V1` supports zero or more ordered `HEAD` packs cleanly before `SETOFF`.
- **OQ-PM-02:** Once `HPOS_FY2526` and `LIABILITY_FY2526` are promoted in `S2` and `ICI_0_1` compatibility is unified (`0.1` vs `0.1.1`), should `manifest_version` require `CONTRACT_VERSION == "0.1.1"` across all pipeline packs? Kept open until `S2`/`S3`.
