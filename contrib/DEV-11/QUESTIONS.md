# QUESTIONS - DEV-11 (Gemini 4 Neon)

Entries follow Section 9.5 (`id - date - step - question - option A / option B - default taken - impact (rupees or risk) - who can settle it`).

| id | date | step | question | option A | option B | default taken | impact | who can settle it |
|---|---|---|---|---|---|---|---|---|
| Q11-001 | 2026-12-15 | S0 | No Java JDK (`java`) is available on this machine (`JAVA_HOME` and `PATH` directories do not exist on disk). How should S5 (Platform Server in Java 17) proceed? | Founder installs JDK 17+ before S5 begins | Keep Java components uncompiled until CI/JDK is available | Record `SKIPPED_NO_JDK` honestly in S0 baseline and flag Q11-001 for S5 exit gate | S5 gate explicitly forbids `SKIPPED_NO_JDK` (must compile and run on real JDK 17+) | Founder |
| Q11-002 | 2026-12-15 | S0 | `python` / `py -3` / `python3` on default PATH resolve to Microsoft Store AppExecutionAlias instead of Python 3.14.3 in user AppData. Should founder-facing `cmd.exe` docs keep plain `python` (per R20) or add an AppExecutionAlias note? | Use plain `python` (R20 standard) and add a short troubleshooting note in `RUNBOOK_FOUNDER.md` | Hardcode an environment-specific path | Default: use plain `python` in committed docs (R5/R20) and note PATH/alias behavior in S0 report | Prevents broken commands in `cmd.exe` if Store alias intercepts `python` | Founder |
