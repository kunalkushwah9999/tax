# Real-User Usability Test Script (`docs/ux/USABILITY_TEST.md`, `WP D15` / `H-16`)

Status: `DRAFT_UNAPPROVED` (for 5 non-expert testers using synthetic sample figures ONLY — never real PAN/Aadhaar/salary slips).

## Participants (`H-16`)
1. Salaried employee
2. Small shop owner (Dukaandaar)
3. Pensioner (Senior Citizen 60+)
4. Student / first-time filer
5. CA clerk

## 5 Core Tasks (Targets from `5.9 U12`)
| # | Task | Tap Budget | Time Budget | Pass Condition |
|---|---|---|---|---|
| T1 | Check tax from a sample salary slip (Simple Mode) | <= 12 taps | <= 90 s | Sees whole-rupee draft headline & honest DRAFT banner |
| T2 | Try `"Pata nahi"` on a screening question | <= 4 taps | <= 30 s | Sees `NEEDS_INFO` checklist; never guessed zero |
| T3 | Open `Smart Import` & confirm PDF review gate | <= 6 taps | <= 60 s | Sees `UNVERIFIED DRAFT` gate before values apply |
| T4 | Open `Saved & Account` & locate `"What we keep about you"` | <= 3 taps | <= 30 s | Reads storage `None (0 keys)`, `15 min` idle timeout |
| T5 | Sign out cleanly | <= 2 taps | <= 15 s | Session cleared; no sensitive field left on screen |

## Observation Sheet
Record per participant: task ID, taps taken, seconds taken, hesitation point, wording confusion, pass/fail, and device width (`360px` / `768px` / `1366px`).
