# WP S03 — GST & TDS-Deductor Brief (`DRAFT_UNAPPROVED`)

Status: research & design boundary note (`NOT_RUN` for live GSTN/GSP or TRACES/NSDL FVU APIs — requires registered provider credentials, human item `H-5`).

- **Existing prototype:** `autoca/backend/gst_engine.py` and `autoca/backend/tds_recon.py` implement local offline arithmetic checks (GSTIN Mod-36 checksum, GSTR-1/2B/3B draft summaries, GSTR-9 draft aggregation, INV-01 v1.1 validation, TDS FVU precheck).
- **Hard boundary (`H1`):** zero electronic filing/upload to GSTN or TRACES; all rate/threshold tables MUST carry source citations + reading levels (`H7`) and validity dates; never claim return filed or approved.
- **Next step (`WP S03` service core):** extract pure validation/matching logic only after an ADR pins rates & reading levels and founder provides anonymized sample registers (`H-13`).
