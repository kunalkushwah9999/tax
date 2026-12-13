# DEV-03 S1 - GAPS (STEP 3: re-read as hostile reviewer, CA, ordinary taxpayer)

| ID | Sev | Gap / disadvantage | Seen as | Fix now / next step |
|---|---|---|---|---|
| G-01 | HIGH | SPEC.md, V08, V09, I13 were never read. Some requests may already be covered by ICI 0.1.0 (e.g. a period field, a rejection status). | Hostile reviewer | Next: HANDOFF step 1 marks each PC as CONFIRMED / ALREADY_COVERED / WRONG. Until then every PC is CANDIDATE. Not fixable in this sandbox. |
| G-02 | HIGH | PRES zip not compared. PRES may already emit turnover facts or a presumptive flag. | Hostile reviewer | Next: attach the PRES zip, recheck PC-01, PC-09, PC-15. |
| G-03 | MED | The checker proves arithmetic and consistency, not legal correctness. Vectors and checker share one author. | Hostile reviewer | Fixed in part: checker recomputes independently of the hand-derived numbers and survives 15/15 mutants. Next: lead spot-checks three vectors by hand (suggest V-PC-01, V-PC-04, V-PC-10). |
| G-04 | MED | Key legal readings come from memory: s.115BAC(6) timing, s.80 vs s.71B, s.115BBH(2), s.115BBJ set-off bar, s.73A, 44AD rates. | CA | Next: CA or primary-text check before any request is accepted into ICI. Labelled MEMORY_ONLY in text and params. |
| G-05 | MED | Every Income-tax Act 2025 citation is NEEDS_VERIFICATION; FY2025-26 is assessed under the 1961 Act, but the Apr-Jul 2027 season is not. | CA | Next: fill 2025-Act references once a primary text is read; parameters already carry the slot. |
| G-06 | MED | PC-01 assumes intra-head netting of a books loss against presumptive profit (s.70(1)) is allowed. Practitioners may differ. | CA | Next: question for the CA, with both numbers (9,00,000.00 vs 11,00,000.00 GTI), goes into S2 OPEN_QUESTIONS. |
| G-07 | LOW | "How others do it" is MEMORY_ONLY; no competitor product was inspected. | Hostile reviewer | Labelled in DESIGN.md. Next: only if the lead asks (web search budget: 1 of 5 used, spent trying to reach the repo). |
| G-08 | LOW | Vectors use logical inputs, so they cannot be fed to a real ICI validator. | Hostile reviewer | S2 scenarios use a full assumed document shape; S2 ships `contract_probe.py` to compare with the real examples once readable. |
| G-09 | LOW | PC-05 and PC-04 change what users see in the belated-return season (open until 31 Dec 2026). | Taxpayer on a cheap phone | Message wording belongs to ASSEMBLER (S3): one short line per side ("old regime not available for this filing - to be verified"), en + hi, never a saving figure. |
| G-10 | LOW | Severity labels are DEV-03's judgement, not a risk score. | Hostile reviewer | Lead may re-rank; vectors do not depend on severity. |

Rerun after fixes: `python3 -I contrib/DEV-03/ICI_PEER_CHECK/check_peer_vectors.py --mutate`.
