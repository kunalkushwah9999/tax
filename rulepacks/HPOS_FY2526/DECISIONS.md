# HPOS_FY2526 Decisions (M3)

- **DEC-HPOS-01:** Preserve `reference_impl.compute` baseline behavior for existing single-property and other-sources rules while fixing only Step 0 confirmed defects (`F-HPOS-01..05, 07, 08`).
- **DEC-HPOS-02:** Expose `reference_model.py` (`run`, `run_json`, `compute`, `from_return_input`, `to_ici_part`) cleanly via stdlib `importlib.util` for pipeline orchestration (`ASSEMBLER_FY2526`, `SETOFF_FY2526`, `ICI_0_1`).
- **DEC-HPOS-03:** Normalize `sources.json` (`OFFICIAL_SUMMARY_READ` for all fragment-based statutory sources `S-ITA1961-S24-A`, `S-ITA1961-S71`, `S-ITA1961-S57-IIA`, `S-ITA1961-S56-2-X`) and set affected rules to `NEEDS_VERIFICATION` until bare-Act primary text is read (`F-HPOS-07`).
- **DEC-HPOS-04:** Enforce s.24(b) `2,00,000.00` aggregate cap across up to two `SELF_OCCUPIED` properties sequentially along `house_properties` (`F-HPOS-04`, updating `V-HPOS-032` from `-210000.00` to `-200000.00`), leaving mixed repair+acquisition priority ordering documented in `OPEN_QUESTIONS.md` (`Q-17`).
- **DEC-HPOS-05:** Keep existing `R-HPOS-17`/`R-HPOS-18` calculation intact so all `96` old tests remain green, while adding `other_sources.unmodelled_category` (`WINNINGS_115BBJ_ONLINE_GAMING`, `IMMOVABLE_PROPERTY_GIFT`) explicit `SCOPE_BLOCKED` pointer for future developer deferral.
