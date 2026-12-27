# Target User Journeys (`docs/ux/JOURNEYS.md`, `WP D08`)

## 1. Individual Taxpayer Journeys (Simple Mode Default)

```text
First visit
  -> Landing (brand + DRAFT strip + Language switch + "Check my tax" + "Try a sample")
  -> Quick Tax Check (3 inputs, whole rupees, zero prefilled personal data)
  -> Hero Result (1 headline, 3-line why, better regime unless belated, DRAFT note)

Check my tax from a salary slip (<= 12 taps, <= 90s)
  -> Step 1: Age band & residency (ROR / other -> safe escalation note)
  -> Step 2: Income gates (Salary / Interest / House / Capital gains -> Haan / Nahi / Pata nahi)
  -> Step 3: Follow-up amounts only for "Haan" gates (Indian digit grouping, "what is this?" hint)
  -> Step 4: Deductions (Haan / Nahi / Pata nahi; Pata nahi -> NEEDS_INFO, never zero)
  -> Step 5: Review (masked summary, edit any step without losing data)
  -> Step 6: Result (whole rupees, expandable workings with paise & sections, server draft save)

Upload documents and confirm (`WP D12`)
  -> My documents -> Choose PDF/CSV (Form 16 / AIS / broker)
  -> Parsed preview (unverified banner) -> User confirms each value -> Recompute

Come back next year
  -> Sign in (cookie session) -> My returns -> Compare draft history -> New FY workspace
```

## 2. CA Firm Journeys (Pro / CA Role Only)

```text
Sign in (FIRM_OWNER / STAFF)
  -> Opens Firm View (clients queue with masked PAN ******234F, tasks, review flags)
  -> Open client -> P4 Reveal (password step-up, 30s countdown, auto-hide, zero-PII audit)
  -> Run Tax Studio Pro / Smart Import / GST & TDS / Notice Doctor / AIS Recon
  -> Bulk job queue -> Export attachment (no-store, X-Contains-Personal-Data: true)
```

## 3. Navigation Cap
Simple Mode exposes at most **5** destinations (`Check my tax`, `My documents`, `My returns`, `Help`, `More`). Pro/CA tools (`Smart Import`, `Tax Saver`, `Advance Tax & CTC`, `AIS / 26AS Sync`, `Notice Doctor`, `GST & TDS`, `CA Firm Desk`, engine details) live behind **More** or the explicit **CA Pro** switch, enforced in JS routing (not CSS only).
