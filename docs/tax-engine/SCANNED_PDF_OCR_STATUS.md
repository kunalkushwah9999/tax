# Scanned PDF OCR Status & Safety Boundary (Blocker 6 / FUTURE-09)

**Status:** `PARTIAL` (fail-closed scanned-PDF detection, synthetic rasterized PDF corpus, non-zeroing extraction, and human-confirmation metadata verified; **actual local OCR text recognition for scanned image PDFs remains `BLOCKED` because Tesseract is not installed in this environment**).

## 1. Environment Check (`2026-12-24`)

- Installed: `pdftotext`, `pdftoppm`, `gs`, `convert`, `pypdf`, `PIL` (`Pillow`).
- Missing: `tesseract`, `pytesseract`, `easyocr`, `rapidocr_onnxruntime`.
- Zero-cost local option (no paid API, no cloud upload): **Tesseract OCR (`tesseract-ocr` + `tesseract-ocr-eng` + `tesseract-ocr-hin`, Apache 2.0)** invoked via capped subprocess (`--stdin` / bounded output, similar to `_run_pdftotext_capped`). Not installed here without explicit user approval for system package installs.

## 2. Hardening Completed in This Phase

- **`autoca/backend/doc_parser.py`:**
  - Removed silent zeroing of missing Form 16 and CAS fields (`MISSING_NOT_ZEROED` -> `null`).
  - Removed silent `basic_plus_da = 50% of Gross Salary` fabrication.
  - Added explicit metadata on every parse result: `untrusted_ocr_data: true`, `human_confirmation_required: true`, `auto_applied_to_tax_engine: false`, `extraction_confidence`, `missing_fields`, `field_status`.
- **`autoca/web/src/app.js`:**
  - Guarded `null` extracted values cleanly so missing fields never populate `"null"` or overwrite existing inputs.
  - Removed automatic `await runCompute()` invocation after PDF extraction and changed banner to `DRAFT ... human confirmation required` (`alert-warn`).
- **`autoca/tests/test_scanned_pdf_ocr_b6.py`:**
  - Synthetic Pillow rasterized PDF corpus: low-res 72 DPI, rotated 90° and 180°, multi-page (3 pages), blank page -> all return `OCR_REQUIRED_SCANNED_PDF`.
  - Malformed/truncated, oversized (`> 5 MB`), spoofed magic bytes (PNG/ELF/HTML/empty), encrypted `/Encrypt` -> fail closed.
  - Prompt-injection strings inside PDF text remain untrusted (`human_confirmation_required: true`, zero silent zeroing or approval).

## 3. Prerequisite Before Enabling Scanned OCR

1. Install local `tesseract-ocr` (`eng` + `hin`) with user approval.
2. Add bounded image-resolution/page-count rasterizer (`pdftoppm` cap, e.g. max 10 pages, max 300 DPI) + capped Tesseract subprocess.
3. Build real scanned synthetic Form 16 / AIS / 26AS fixtures, measure per-field CER/WER & rotation handling, and keep mandatory human confirmation before any extracted number enters tax calculations.
