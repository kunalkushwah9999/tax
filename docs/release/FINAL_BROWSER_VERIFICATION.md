# Browser Evidence Report (Phase 28 - DRAFT_UNAPPROVED)

Consolidates real browser automation executed in Phases 26–28 (see `docs/release/FINAL_BROWSER_TEST_REPORT.md` for viewport screenshot table).

- **Chromium `156.0.8078.149`:** `browser_qa.py --url http://127.0.0.1:8795` **`32/32` OK** (post-SEO/manifest edits, `0` console/CSP errors, `0` external requests); `certify_release_p26.py` **`9/9` tabs**, **`6/6` viewports `0 px` overflow** (`320`→`1920`), Journey A reload persistence `true`, `0` severe errors; live `#btn-run-tcs` & `#btn-add-loss` clicks verified.
- **Mozilla Firefox `153.8.0esr`:** `certify_release_p26.py` **`PASS`**, `0 px` overflow at `390×844`; visual screenshot (`p26_firefox_gst.png`) confirmed all 9 tabs on **one single row** at `1280×800`.
- **Slice 1 (`web/`):** `browser_e2e_slice1.py` **`1/1` OK** (`17.064s`).
- **WebKit / Safari:** **`NOT_RUN`** (unavailable on Linux).
