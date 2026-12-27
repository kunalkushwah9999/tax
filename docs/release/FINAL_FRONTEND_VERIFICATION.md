# Frontend Evidence Report (Phase 28 - DRAFT_UNAPPROVED)

Verified on `autoca/web/` (`8795`) and `web/` (Slice 1 `8790`).

- **All 9 AutoCA tabs wired & visited:** `Tax Studio`, `Smart Import`, `Tax Saver`, `Advance Tax & CTC`, `AIS / 26AS Sync`, `Notice Doctor`, `GST & TDS` (incl. TCS Calculator), `CA Firm Desk` (incl. Bulk Client Status), `Saved & Account` (incl. Persistent Multi-Year Loss Ledger).
- **Controls verified live:** `#btn-dual-verify`, `#btn-run-dag` (`15 nodes`), `#btn-load-rules` (`Production-eligible: 0`), `#btn-run-tcs` (`₹1,00,000.00`), `#btn-add-loss` (`LTCL FY2032-33`), plus `browser_qa.py` **`32/32` OK** and Slice 1 `browser_e2e_slice1.py` **`1/1` OK**.
- **PWA, SEO & CSP Hygiene:** `manifest.webmanifest` (`200`), `icon.svg` (`200`), `robots.txt` (`200`), `sitemap.xml` (`200`), `<meta name="robots" content="noindex, nofollow">`, **zero external `https://` URLs** in `autoca/web/index.html` (`test_web_static_csp_hygiene` & `test_v3_web_files_csp_and_no_external_urls` both pass!).
- **Single-row tab bar verified:** Tightened `.tab-btn` padding fits all 9 tabs on one row at `1280×800` in **both** Chromium `156` and Firefox `153.8.0esr`.
- **Accessibility:** `<h1>` = `1`, `<main>` = `1`, `dupIds` = `[]`, `noNameBtns` = `[]`, explicit `aria-label` on textareas & task `<select>`.
