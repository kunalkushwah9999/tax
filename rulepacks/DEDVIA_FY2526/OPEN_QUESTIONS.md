# OPEN QUESTIONS - DEDVIA_FY2526 (ADR-011: law silent or ambiguous)

Status of every item: **OPEN** (no CA has answered; nothing here is approved). Each reading below is a *parameter* in
`pack.json` (`parameters.reading.RD-xx`) with a stated default. When a document is affected the pack still answers
(default reading), raises a warning and puts the other number in `workings.by_regime.<R>.alternative_total`.
The "Both numbers" tables are the exact outputs pinned by the vectors named in each section (hand-derived, see `scenarios.json`).
Reading level of the underlying law for all five: **NEEDS_VERIFICATION** (no primary text was opened).

## RD-01 - Can Chapter VI-A be claimed against virtual-digital-asset income (s.115BBH)?

**Question for the CA.** A resident individual has salary of Rs 1,00,000 and a gain of Rs 2,00,000 from virtual digital
assets, taxed at 30% under s.115BBH. She claims Rs 1,50,000 under 80C. Is any Chapter VI-A deduction allowed against the VDA
income? (A secondary source says deductions cannot be set off against income under ss.111A, 112, 112A and 115BB; s.115BBH is not named there.)

* Default reading `VDA_EXCLUDED` (conservative): the base is salary only, Rs 1,00,000.
* Alternative `VDA_IN_BASE`: the base is Rs 3,00,000.

| | Default | Alternative |
|---|---|---|
| `chapter_via_allowed` | **Rs 1,00,000.00** | **Rs 1,50,000.00** |

Vectors: DV-RDG-01-01 (both numbers, warning `SPECIAL_RATE_BASE_READING`), DV-RDG-01-02 (winnings are always excluded, no reading
involved), DV-RDG-01-03 (reading switched), DV-RDG-01-04 (deductions small, both agree at Rs 50,000.00).
Why it matters: only when VDA income is present *and* deductions exceed the other income.

## RD-02 - Order of 80G and 80GG (each reduces the other's base)

**Question for the CA.** 80G limits itself to 10% of income reduced by "any amount in respect of which the assessee is entitled
to a deduction under any other provision of this Chapter" (which includes 80GG); 80GG limits itself to 25% of total income
"computed before making any deduction under this section" (which, read literally, includes 80G). Which is computed first?
Example: salary Rs 4,00,000, rent Rs 1,20,000 for 12 months with no HRA, donation Rs 50,000 to a 100%-with-limit donee.

* Default `80GG_FIRST`: 80GG = Rs 60,000, income for 80G = Rs 3,40,000, 80G = Rs 34,000.
* Alternative `80G_FIRST`: 80G = Rs 40,000, income for 80GG = Rs 3,60,000, 80GG = Rs 60,000.

| | Default | Alternative |
|---|---|---|
| `chapter_via_allowed` | **Rs 94,000.00** | **Rs 1,00,000.00** |

Vectors: DV-RDG-02-01 (both numbers, `ORDER_DEPENDENT`), DV-RDG-02-02 (small donation, both Rs 80,000.00), DV-RDG-02-03 (reading
switched), DV-RDG-02-04 (both limits bind, the order cancels out: Rs 65,000.00 either way).

## RD-03 - Sharing the 10% qualifying limit between 100% and 50% donations

**Question for the CA.** If donations that carry the 10% qualifying limit are in both the 100% and the 50% class and exceed
the limit, which class absorbs the limit first? The text limits the *sums*, not the deductions. Example: salary Rs 12,00,000
(limit Rs 1,20,000), Rs 1,00,000 to a 100% donee and Rs 1,00,000 to a 50% donee, both with the limit.

* Default `HUNDRED_FIRST` (taxpayer-favourable): 100% class Rs 1,00,000 + 50% class Rs 20,000 -> 1,00,000 + 10,000.
* Alternative `FIFTY_FIRST`: 50% class Rs 1,00,000 + 100% class Rs 20,000 -> 50,000 + 20,000.

| | Default | Alternative |
|---|---|---|
| 80G deduction = `chapter_via_allowed` | **Rs 1,10,000.00** | **Rs 70,000.00** |

Vectors: DV-RDG-03-01 (both numbers), DV-RDG-03-02 (limit not exceeded, Rs 75,000.00 both), DV-RDG-03-03 (reading switched),
DV-RDG-03-04 (single limited class, Rs 60,000.00 both).

## RD-04 - Where the Rs 5,000 preventive check-up aggregate is spent (80D)

**Question for the CA.** 80D(2A) caps preventive health check-up at Rs 5,000 "in the aggregate" across self-family and parents.
If both buckets claim check-up and one bucket is already at its limit, may the Rs 5,000 be spent where it still helps?
Example: self-family premium Rs 25,000 (at its limit) + check-up Rs 5,000; parents (not senior) premium Rs 10,000 + check-up Rs 5,000.

* Default `OPTIMAL`: the Rs 5,000 goes to parents (headroom Rs 15,000): 25,000 + 15,000.
* Alternative `SELF_FAMILY_FIRST` (statute listing order): it goes to self-family and is wasted above its limit: 25,000 + 10,000.

| | Default | Alternative |
|---|---|---|
| `chapter_via_allowed` | **Rs 40,000.00** | **Rs 35,000.00** |

Vectors: DV-RDG-04-01 (both numbers), DV-RDG-04-02 (headroom in both, Rs 25,000.00 either way), DV-RDG-04-03 (reading
switched), DV-RDG-04-04 (`PARENTS_FIRST`, same total, different split).

## RD-05 - Base of the 20% limit in 80CCD(1) for a person who is not an employee

**Question for the CA.** "20% of gross total income": is that GTI including special-rate income (default) or GTI reduced by
special-rate income (the deduction base)? Example: business income Rs 1,00,000, LTCG s.112A Rs 9,00,000, claim Rs 1,50,000.

* Default `GTI`: 20% x Rs 10,00,000 = Rs 2,00,000, so the claim stands (Rs 1,50,000 after the combined cap), then the overall
  limit cuts the total to the base Rs 1,00,000.
* Alternative `DEDUCTION_BASE`: 20% x Rs 1,00,000 = Rs 20,000.

| | Default | Alternative |
|---|---|---|
| `chapter_via_allowed` | **Rs 1,00,000.00** | **Rs 20,000.00** |

Vectors: DV-RDG-05-01 (both numbers), DV-RDG-05-02 (no special-rate income, Rs 1,50,000.00 both), DV-RDG-05-03 (reading
switched), DV-RDG-05-04 (an employee's 80CCD(1) is not affected).

---

## Other assumptions a CA should check (not modelled as a reading, no second number)

| Id | Assumption | Why no alternative number |
|---|---|---|
| OQ-06 | 80D parents: **one senior parent lifts the parents' limit to Rs 50,000** for the whole bucket (not Rs 50,000 for the senior plus Rs 25,000 for the other). Flag must be true only for a *resident* senior citizen (MEMORY_ONLY). Vector DV-D80-16. | Computing the alternative needs the premium split per parent, which the input does not carry. Add per-parent fields in M2 if a CA disagrees. |
| OQ-07 | 80G cash limit applies **per donation entry**; splitting one cash donation into several payments of Rs 2,000 each is not aggregated. Vectors DV-G80-03, -04. | Needs a donee identifier the input does not carry. |
| OQ-08 | 80G(4) basis: "entitled to a deduction under other provisions" is read as the **amounts after section caps** (before 80A(2)). Reading it as the amounts after the overall limit gives the same number, because `base - min(x, base) = max(0, base - x)`. | No numeric difference. |
| OQ-09 | 80CCE combined cap is shared in listing order 80C, 80CCC, 80CCD(1). The total never depends on the order; only the split between the three lines does. Vectors DV-CCE-01..06. | No numeric difference in totals. |
| OQ-10 | 80CCD(1) and 80CCD(1B): the same rupee cannot be claimed twice; the pack takes both amounts as typed and only raises `NPS_SAME_RUPEE_CHECK`. NPS Vatsalya contributions may also qualify under 80CCD(1B) from AY 2026-27 (NEEDS_VERIFICATION). | Needs the total contribution, which the input does not carry. |
| OQ-11 | Rounding of every derived limit: `ROUND_DOWN` (default) vs `ROUND_HALF_UP`. Difference is at most Rs 0.01 per derived limit. Vectors DV-CCD-04/05, DV-G80-14..17. | One paisa; chosen so the pack never gives more than the exact limit. |
| OQ-12 | 80TTA / 80TTB: the entered interest is assumed to be included in income; the pack cannot see AIS / Form 26AS. | Needs AIS data. |
| OQ-13 | 80DD / 80DDB / 80U: the severity threshold (40% / 80%) and the dependant's relationship are stated by the user and not checked. | Needs the certificate. |
| OQ-14 | 80GG "adjusted total income" is `B - other deductions`, i.e. special-rate income and other Chapter VI-A deductions are removed (secondary source for the rule, MEMORY_ONLY for the details). Vectors DV-GG-01..09. | Single reading used; confirm. |

Next step for each OPEN item: a CA answers; if the answer differs from the default, change `default` in `pack.json`
(one line), regenerate nothing else, rerun `python3 -I test_pack.py` - the vectors named above will point to every
number that moves.
