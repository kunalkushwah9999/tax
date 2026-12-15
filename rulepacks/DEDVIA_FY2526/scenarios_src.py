"""Source of scenarios.json for DEDVIA_FY2526.

Every expected number below was derived BY HAND from the law table in SPEC.md (arithmetic in each `derivation`).
This file never imports reference_model.py.  Regenerate with:  python3 -I scenarios_src.py
Synthetic data only: PAN-like and IFSC-like strings are obviously fake.
"""
import json
import os

OK = "CALCULATED_UNAPPROVED"
Z = "0.00"
PAN = "AAAAA0000A"
IFSC = "TEST0123456"
LINE_ORDER = ["80C", "80CCC", "80CCD_1", "80CCD_1B", "80CCD_2", "80D_SELF_FAMILY", "80D_PARENTS", "80DD", "80DDB",
              "80E", "80GGC", "80TTA", "80TTB", "80U", "80GG", "80G", "80EEB"]


# ------------------------------------------------------------------ document builders
def body(salary=Z, hp=Z, bp=Z, bps=Z, cg=None, other=Z, win=Z):
    buckets = {"STCG_111A": Z, "LTCG_112A": Z, "LTCG_112_NO_INDEX": Z, "LTCG_112_INDEXED_OPTION": Z, "VDA_115BBH": Z}
    buckets.update(cg or {})
    return {"salary": {"net": salary}, "house_property": {"net": hp},
            "business_profession": {"net": bp, "speculative_net": bps}, "capital_gains": buckets,
            "other_sources": {"ordinary": other, "special": {"WINNINGS_115BB": win}}}


def single(regime="OLD", age="BELOW_60", claims=None, context=None, residency="RESIDENT", kind="INDIVIDUAL", **kw):
    doc = {"ici_version": "0.1.0", "document_type": "SINGLE", "assessment_year": "2026-27", "regime": regime,
           "taxpayer": {"age_category": age}}
    if residency is not None:
        doc["taxpayer"]["residency"] = residency
    if kind is not None:
        doc["taxpayer"]["kind"] = kind
    doc.update(body(**kw))
    doc["chapter_via"] = {"claims": claims if claims is not None else {}, "context": context or {}}
    return doc


def dual(new_kw, old_kw, age="BELOW_60", claims=None, context=None):
    doc = {"ici_version": "0.1.0", "document_type": "DUAL", "assessment_year": "2026-27",
           "taxpayer": {"age_category": age, "residency": "RESIDENT", "kind": "INDIVIDUAL"},
           "by_regime": {"NEW": body(**new_kw), "OLD": body(**old_kw)}}
    doc["chapter_via"] = {"claims": claims if claims is not None else {}, "context": context or {}}
    return doc


def c80c(*items, proof="HAVE"):
    return {"80C": {"items": [{"type": t, "amount": a} for t, a in items], "proof": proof}}


def amt(key, amount, proof="HAVE", **kw):
    value = {"amount": amount, "proof": proof}
    value.update(kw)
    return {key: value}


def bucket(premium=Z, cash=Z, prev=Z, med=Z, flag=False, flag_name="spouse_senior", proof="HAVE"):
    return {"premium": premium, "premium_cash": cash, "preventive_checkup": prev, "medical_expenditure": med,
            flag_name: flag, "proof": proof}


def d80(sf=None, parents=None):
    value = {}
    if sf is not None:
        value["self_family"] = sf
    if parents is not None:
        value["parents"] = parents
    return {"80D": value}


def pbucket(**kw):
    kw["flag_name"] = "any_parent_senior"
    return bucket(**kw)


def dd(level="NORMAL", cert=True, dep80u=False, exp=True, proof="HAVE"):
    return {"80DD": {"disability": level, "certificate_held": cert, "dependant_claims_80U": dep80u,
                     "expenditure_incurred": exp, "proof": proof}}


def ddb(exp, reimb=Z, senior=False, disease=True, rx=True, proof="HAVE"):
    return {"80DDB": {"expenditure": exp, "reimbursement": reimb, "patient_senior": senior,
                      "specified_disease": disease, "prescription_held": rx, "proof": proof}}


def e80(interest, index=1, lender=True, edu=True, proof="HAVE"):
    return {"80E": {"interest_paid": interest, "deduction_year_index": index, "lender_eligible": lender,
                    "higher_education": edu, "proof": proof}}


def eeb(interest, sanction="2022-01-15", lender=True, ev=True, proof="HAVE"):
    return {"80EEB": {"interest_paid": interest, "loan_sanction_date": sanction, "lender_eligible": lender,
                      "electric_vehicle": ev, "proof": proof}}


def tt(key, amount, proof="HAVE"):
    return {key: {"interest_income": amount, "proof": proof}}


def u80(level="NORMAL", cert=True, proof="HAVE"):
    return {"80U": {"disability": level, "certificate_held": cert, "proof": proof}}


def don(cls, amount, mode="NON_CASH", pan=PAN, txn="TXN000001", ifsc=IFSC, proof="HAVE"):
    row = {"cls": cls, "amount": amount, "mode": mode, "proof": proof}
    if pan is not None:
        row["donee_pan"] = pan
    if txn is not None:
        row["transaction_ref"] = txn
    if ifsc is not None:
        row["ifsc"] = ifsc
    return row


def g80(*rows):
    return {"80G": {"donations": list(rows)}}


def pol(amount, mode="NON_CASH", name="Synthetic Party", pan=PAN, txn="TXN000002", ifsc=IFSC, proof="HAVE"):
    row = {"amount": amount, "mode": mode, "proof": proof}
    for key, val in (("party_name", name), ("party_pan", pan), ("transaction_ref", txn), ("ifsc", ifsc)):
        if val is not None:
            row[key] = val
    return row


def gg80(rent, months=12, hra=False, owns=False, other=False, f10ba=True, proof="HAVE"):
    return {"80GG": {"rent_paid": rent, "months_rented": months, "hra_received": hra,
                     "owns_residence_at_place": owns, "other_house_self_occupied": other,
                     "form_10ba_filed": f10ba, "proof": proof}}


def merge(*parts):
    out = {}
    for part in parts:
        out.update(part)
    return out


# ------------------------------------------------------------------ expectation builders
def ln(claimed, allowed, status, reason=None, applied=None, sup=None, **extra):
    out = {"claimed": claimed, "allowed": allowed, "line_status": status, "cap_reason": reason,
           "cap_applied": applied}
    if sup is not None:
        out["supportable"] = sup
    out.update(extra)
    return out


def R(chapter, lines=None, gti=None, base=None, sup=None, sumcaps=None, red=Z, special=None, **extra):
    fields = {"chapter_via_allowed": chapter, "overall_limit_reduction": red}
    fields["supportable_chapter_via"] = chapter if sup is None else sup
    fields["sum_after_section_caps"] = chapter if sumcaps is None else sumcaps
    if gti is not None:
        fields["gross_total_income"] = gti
    if base is not None:
        fields["deduction_base"] = base
    if special is not None:
        fields["special_rate_income_excluded"] = special
    fields.update(extra)
    return {"fields": fields, "lines": lines or {}}


SCEN = []


def add(sid, title, inp, expect, derivation, params=None):
    entry = {"id": sid, "group": sid.split("-")[1], "title": title, "input": inp, "expect": expect,
             "derivation": derivation}
    if params:
        entry["params"] = params
    SCEN.append(entry)


def ok(regimes, warnings=None, **extra):
    out = {"status": OK, "regimes": regimes, "warnings": warnings or []}
    out.update(extra)
    return out


def blocked(items):
    return {"status": "SCOPE_BLOCKED", "blocked": items}


BIG = "1200000.00"
SAL = {"salary": BIG}


# ================================================================== 80C
add("DV-C80-01", "80C exactly at the cap (PPF 1,00,000 + ELSS 50,000)",
    single(claims=c80c(("PPF", "100000.00"), ("ELSS", "50000.00")), **SAL),
    ok({"OLD": R("150000.00", {"80C": ln("150000.00", "150000.00", "ALLOWED", sup="150000.00")},
                 gti=BIG, base=BIG, claimed_total="150000.00", special=Z)}),
    "100000.00 + 50000.00 = 150000.00; cap 150000.00 not exceeded; base 1200000.00 > 150000.00.")
add("DV-C80-02", "80C just below the cap",
    single(claims=c80c(("PPF", "149999.99")), **SAL),
    ok({"OLD": R("149999.99", {"80C": ln("149999.99", "149999.99", "ALLOWED")})}),
    "149999.99 < 150000.00, nothing to cap.")
add("DV-C80-03", "80C just above the cap",
    single(claims=c80c(("PPF", "150000.01")), **SAL),
    ok({"OLD": R("150000.00", {"80C": ln("150000.01", "150000.00", "CAPPED", "SECTION_CAP_80C", "150000.00",
                                         steps=[["SECTION_CAP_80C", "150000.00", "150000.01", "150000.00"]])})}),
    "150000.01 - 150000.00 = 0.01 removed; one cap step.")
add("DV-C80-04", "80C zero amount is not a claim",
    single(claims=c80c(("PPF", "0.00")), **SAL),
    ok({"OLD": R(Z, {"80C": ln(Z, Z, "NOT_CLAIMED", proof_status="NOT_APPLICABLE")})}),
    "claimed 0.00 -> NOT_CLAIMED, total 0.00.")
add("DV-C80-05", "80C with a huge salary (13 digits) is still capped",
    single(claims=c80c(("PPF", "9000000000000.00")), salary="9999999999999.00"),
    ok({"OLD": R("150000.00", {"80C": ln("9000000000000.00", "150000.00", "CAPPED", "SECTION_CAP_80C",
                                         "150000.00")}, gti="9999999999999.00", base="9999999999999.00")}),
    "claim far above cap -> 150000.00; base is the whole salary.")
add("DV-C80-06", "80C mixed items: hints sorted, two rule-not-checked notes",
    single(claims=c80c(("LIFE_INSURANCE_PREMIUM", "40000.00"), ("TUITION_FEES", "30000.00"),
                       ("HOME_LOAN_PRINCIPAL", "100000.00")), **SAL),
    ok({"OLD": R("150000.00", {"80C": ln("170000.00", "150000.00", "CAPPED", "SECTION_CAP_80C", "150000.00",
                                         hint_startswith="HOME_LOAN_PRINCIPAL:",
                                         hint_contains=["LIFE_INSURANCE_PREMIUM:", "TUITION_FEES:"])})},
       [["LIFE_INSURANCE_RULE_NOT_CHECKED", "OLD"], ["TUITION_FEES_RULE_NOT_CHECKED", "OLD"]]),
    "40000.00 + 30000.00 + 100000.00 = 170000.00 -> capped 150000.00.")
add("DV-C80-07", "80C duplicate item types are summed and listed once",
    single(claims=c80c(("PPF", "100000.00"), ("PPF", "60000.00")), **SAL),
    ok({"OLD": R("150000.00", {"80C": ln("160000.00", "150000.00", "CAPPED", "SECTION_CAP_80C", "150000.00",
                                         hint_count={"PPF:": 1})})}),
    "100000.00 + 60000.00 = 160000.00 -> 150000.00.")

# ================================================================== 80CCE combined cap
CTX600 = {"salary_basic_da": "600000.00"}
add("DV-CCE-01", "80C + 80CCC + 80CCD(1) just over the combined cap: last line absorbs it",
    single(claims=merge(c80c(("PPF", "100000.00")), amt("80CCC", "30000.00"),
                        amt("80CCD_1", "40000.00", basis="EMPLOYEE")), context=CTX600, **SAL),
    ok({"OLD": R("150000.00", {
        "80C": ln("100000.00", "100000.00", "ALLOWED"),
        "80CCC": ln("30000.00", "30000.00", "ALLOWED"),
        "80CCD_1": ln("40000.00", "20000.00", "CAPPED", "COMBINED_CAP_80CCE", "20000.00",
                      steps=[["COMBINED_CAP_80CCE", "20000.00", "40000.00", "20000.00"]])},
        )}, work={"OLD": {"combined_cap_80CCE": "150000.00"}}),
    "80CCD(1) own cap 10% x 600000.00 = 60000.00 (not binding). Left after 80C and 80CCC: 150000 - 100000 - 30000 = 20000.00.")
add("DV-CCE-02", "combined cap exhausted by 80C: 80CCC and 80CCD(1) get zero",
    single(claims=merge(c80c(("PPF", "200000.00")), amt("80CCC", "50000.00"),
                        amt("80CCD_1", "100000.00", basis="EMPLOYEE")), context=CTX600, **SAL),
    ok({"OLD": R("150000.00", {
        "80C": ln("200000.00", "150000.00", "CAPPED", "SECTION_CAP_80C", "150000.00"),
        "80CCC": ln("50000.00", Z, "NOT_ALLOWED", "COMBINED_CAP_80CCE", Z),
        "80CCD_1": ln("100000.00", Z, "NOT_ALLOWED", "COMBINED_CAP_80CCE", Z,
                      steps=[["RATE_OF_SALARY_80CCD1", "60000.00", "100000.00", "60000.00"],
                             ["COMBINED_CAP_80CCE", Z, "60000.00", Z]])})}),
    "80C capped 150000.00 uses the whole combined cap; 80CCD(1) first limited to 10% x 600000 = 60000.00 then to 0.00.")
add("DV-CCE-03", "80C + 80CCC exactly at the combined cap",
    single(claims=merge(c80c(("PPF", "100000.00")), amt("80CCC", "50000.00")), **SAL),
    ok({"OLD": R("150000.00", {"80C": ln("100000.00", "100000.00", "ALLOWED"),
                               "80CCC": ln("50000.00", "50000.00", "ALLOWED")})}),
    "100000.00 + 50000.00 = 150000.00 = cap.")
add("DV-CCE-04", "80CCC one paisa-step over the combined cap",
    single(claims=merge(c80c(("PPF", "100000.00")), amt("80CCC", "50000.01")), **SAL),
    ok({"OLD": R("150000.00", {"80CCC": ln("50000.01", "50000.00", "CAPPED", "COMBINED_CAP_80CCE", "50000.00")})}),
    "150000.00 - 100000.00 = 50000.00 left; 50000.01 -> 50000.00.")
add("DV-CCE-06", "80CCC alone above its own section cap",
    single(claims=amt("80CCC", "160000.00"), **SAL),
    ok({"OLD": R("150000.00", {"80CCC": ln("160000.00", "150000.00", "CAPPED", "SECTION_CAP_80CCC", "150000.00")})}),
    "160000.00 -> 150000.00 by the 80CCC cap; the combined cap then leaves it unchanged.")
add("DV-CCE-05", "supportable differs from allowed when the proof-less line holds the combined cap",
    single(claims=merge(c80c(("PPF", "150000.00"), proof="MISSING"), amt("80CCC", "50000.00")), **SAL),
    ok({"OLD": R("150000.00", {"80C": ln("150000.00", "150000.00", "ALLOWED", sup=Z),
                               "80CCC": ln("50000.00", Z, "NOT_ALLOWED", "COMBINED_CAP_80CCE", Z, sup="50000.00")},
                 sup="50000.00")},
       [["PROOF_MISSING", "OLD"]]),
    "Allowed run: 80C takes 150000.00 -> 80CCC 0.00. Supportable run drops 80C (no proof) -> 80CCC 50000.00.")

# ================================================================== 80CCD
CTX500 = {"salary_basic_da": "500000.00"}
add("DV-CCD-01", "80CCD(1) employee: 10% of salary cap",
    single(claims=amt("80CCD_1", "60000.00", basis="EMPLOYEE"), context=CTX500, **SAL),
    ok({"OLD": R("50000.00", {"80CCD_1": ln("60000.00", "50000.00", "CAPPED", "RATE_OF_SALARY_80CCD1", "50000.00")})}),
    "10% x 500000.00 = 50000.00.")
add("DV-CCD-02", "80CCD(1) exactly at 10% of salary",
    single(claims=amt("80CCD_1", "50000.00", basis="EMPLOYEE"), context=CTX500, **SAL),
    ok({"OLD": R("50000.00", {"80CCD_1": ln("50000.00", "50000.00", "ALLOWED")})}), "50000.00 = limit.")
add("DV-CCD-03", "80CCD(1) just above 10% of salary",
    single(claims=amt("80CCD_1", "50000.01", basis="EMPLOYEE"), context=CTX500, **SAL),
    ok({"OLD": R("50000.00", {"80CCD_1": ln("50000.01", "50000.00", "CAPPED", "RATE_OF_SALARY_80CCD1", "50000.00")})}),
    "50000.01 -> 50000.00.")
add("DV-CCD-04", "80CCD(1) rounding: default ROUND_DOWN",
    single(claims=amt("80CCD_1", "20000.00", basis="EMPLOYEE"), context={"salary_basic_da": "123456.78"}, **SAL),
    ok({"OLD": R("12345.67", {"80CCD_1": ln("20000.00", "12345.67", "CAPPED", "RATE_OF_SALARY_80CCD1", "12345.67")})}),
    "0.10 x 123456.78 = 12345.678 -> ROUND_DOWN 12345.67.")
add("DV-CCD-05", "80CCD(1) rounding parameter ROUND_HALF_UP",
    single(claims=amt("80CCD_1", "20000.00", basis="EMPLOYEE"), context={"salary_basic_da": "123456.78"}, **SAL),
    ok({"OLD": R("12345.68", {"80CCD_1": ln("20000.00", "12345.68", "CAPPED", "RATE_OF_SALARY_80CCD1", "12345.68")})}),
    "12345.678 -> ROUND_HALF_UP 12345.68.", params={"policy": {"PP_ROUNDING_MODE": "ROUND_HALF_UP"}})
add("DV-CCD-06", "80CCD(1) not an employee: 20% of GTI then the combined cap",
    single(claims=amt("80CCD_1", "250000.00", basis="SELF_EMPLOYED"), **SAL),
    ok({"OLD": R("150000.00", {"80CCD_1": ln("250000.00", "150000.00", "CAPPED", "COMBINED_CAP_80CCE", "150000.00",
                                             steps=[["RATE_OF_GTI_80CCD1", "240000.00", "250000.00", "240000.00"],
                                                    ["COMBINED_CAP_80CCE", "150000.00", "240000.00", "150000.00"]])})}),
    "20% x 1200000.00 = 240000.00; combined cap 150000.00 (nothing else claimed).")
add("DV-CCD-07", "80CCD(1B): Rs 50,000 on top of 80C",
    single(claims=merge(c80c(("PPF", "150000.00")), amt("80CCD_1B", "50001.00")), **SAL),
    ok({"OLD": R("200000.00", {"80CCD_1B": ln("50001.00", "50000.00", "CAPPED", "SECTION_CAP_80CCD1B", "50000.00")})}),
    "150000.00 + min(50001.00, 50000.00) = 200000.00; 80CCD(1B) is outside the combined cap.")
add("DV-CCD-08", "80CCD(1) and 80CCD(1B) together: same-rupee note",
    single(claims=merge(amt("80CCD_1", "30000.00", basis="EMPLOYEE"), amt("80CCD_1B", "40000.00")),
           context=CTX500, **SAL),
    ok({"OLD": R("70000.00", {"80CCD_1": ln("30000.00", "30000.00", "ALLOWED"),
                              "80CCD_1B": ln("40000.00", "40000.00", "ALLOWED")})},
       [["NPS_SAME_RUPEE_CHECK", "OLD"]]),
    "30000.00 (<= 10% x 500000) + 40000.00 (<= 50000.00) = 70000.00.")
add("DV-CCD-09", "80CCD(2) old regime, private employer: 10%",
    single(claims=amt("80CCD_2", "120000.00"),
           context={"salary_basic_da": "1000000.00", "employer_type": "OTHER"}, **SAL),
    ok({"OLD": R("100000.00", {"80CCD_2": ln("120000.00", "100000.00", "CAPPED", "RATE_OF_SALARY_80CCD2", "100000.00")})}),
    "10% x 1000000.00 = 100000.00.")
add("DV-CCD-10", "80CCD(2) old regime, central/state government employer: 14%",
    single(claims=amt("80CCD_2", "120000.00"),
           context={"salary_basic_da": "1000000.00", "employer_type": "CENTRAL_STATE_GOVT"}, **SAL),
    ok({"OLD": R("120000.00", {"80CCD_2": ln("120000.00", "120000.00", "ALLOWED")})}),
    "14% x 1000000.00 = 140000.00 >= 120000.00.")
add("DV-CCD-11", "80CCD(2) new regime: 14% for every employer",
    single(regime="NEW", claims=amt("80CCD_2", "150000.00"),
           context={"salary_basic_da": "1000000.00", "employer_type": "OTHER"}, **SAL),
    ok({"NEW": R("140000.00", {"80CCD_2": ln("150000.00", "140000.00", "CAPPED", "RATE_OF_SALARY_80CCD2", "140000.00")})}),
    "14% x 1000000.00 = 140000.00.")
add("DV-CCD-12", "80CCD(2) new regime just above 14%",
    single(regime="NEW", claims=amt("80CCD_2", "140000.01"),
           context={"salary_basic_da": "1000000.00", "employer_type": "OTHER"}, **SAL),
    ok({"NEW": R("140000.00", {"80CCD_2": ln("140000.01", "140000.00", "CAPPED", "RATE_OF_SALARY_80CCD2", "140000.00")})}),
    "140000.01 -> 140000.00.")

# ================================================================== regimes
add("DV-REG-01", "new regime allows no 80C; the claim is reported as lost",
    single(regime="NEW", claims=c80c(("PPF", "150000.00")), **SAL),
    ok({"NEW": R(Z, {"80C": ln("150000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z, sup=Z,
                                citation_includes=["CIT_80C", "CIT_REGIME_NEW"])})},
       [["REGIME_CLAIMS_NOT_ALLOWED", "NEW"]]),
    "Only 80CCD(2), 80CCH(2), 80JJAA survive in the new regime; claimed 150000.00 -> 0.00.")
add("DV-REG-02", "DUAL document: both regimes, different income, one claims set",
    dual({"salary": "1100000.00"}, {"salary": "1150000.00"},
         claims=merge(c80c(("PPF", "150000.00")), amt("80CCD_2", "50000.00")),
         context={"salary_basic_da": "600000.00", "employer_type": "OTHER"}),
    ok({"OLD": R("200000.00", {"80C": ln("150000.00", "150000.00", "ALLOWED"),
                               "80CCD_2": ln("50000.00", "50000.00", "ALLOWED")}, gti="1150000.00", base="1150000.00"),
        "NEW": R("50000.00", {"80C": ln("150000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z),
                              "80CCD_2": ln("50000.00", "50000.00", "ALLOWED")}, gti="1100000.00", base="1100000.00")},
       [["REGIME_CLAIMS_NOT_ALLOWED", "NEW"]], dtype="DUAL"),
    "OLD: 150000 + min(50000, 10% x 600000 = 60000) = 200000.00. NEW: 80C lost; min(50000, 14% x 600000 = 84000) = 50000.00.")
add("DV-REG-03", "DUAL: 80CCD(2) 10% in old vs 14% in new",
    dual({"salary": BIG}, {"salary": BIG}, claims=amt("80CCD_2", "120000.00"),
         context={"salary_basic_da": "1000000.00", "employer_type": "OTHER"}),
    ok({"OLD": R("100000.00", {"80CCD_2": ln("120000.00", "100000.00", "CAPPED", "RATE_OF_SALARY_80CCD2", "100000.00")}),
        "NEW": R("120000.00", {"80CCD_2": ln("120000.00", "120000.00", "ALLOWED")})}, dtype="DUAL"),
    "OLD 10% x 1000000 = 100000.00; NEW 14% x 1000000 = 140000.00 >= 120000.00.")
add("DV-REG-04", "claim on an unsupported section that the new regime refuses: reported, not blocked",
    single(regime="NEW", claims=amt("80EEA", "150000.00"), **SAL),
    ok({"NEW": R(Z, {"80EEA": ln("150000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z)})},
       [["REGIME_CLAIMS_NOT_ALLOWED", "NEW"]]),
    "80EEA is not in the new-regime allow-list -> allowed 0.00 with an extra line.")
add("DV-REG-05", "unsupported section in the old regime is SCOPE_BLOCKED",
    single(regime="OLD", claims=amt("80EEA", "150000.00"), **SAL),
    blocked([["SECTION_NOT_SUPPORTED_M1", "$.chapter_via.claims.80EEA"]]),
    "Old regime allows 80EEA but M1 does not model it: never silently ignored.")
add("DV-REG-06", "80CCH(2) is allowed in the new regime but unsupported: SCOPE_BLOCKED",
    single(regime="NEW", claims=amt("80CCH_2", "5000.00"), **SAL),
    blocked([["SECTION_NOT_SUPPORTED_M1", "$.chapter_via.claims.80CCH_2"]]), "In the new-regime allow-list.")
add("DV-REG-07", "DUAL document with 80EEA: blocked because the old regime needs it",
    dual({"salary": BIG}, {"salary": BIG}, claims=amt("80EEA", "150000.00")),
    blocked([["SECTION_NOT_SUPPORTED_M1", "$.chapter_via.claims.80EEA"]]), "One entry, even though two regimes are checked.")
add("DV-REG-08", "catch-all 'other Chapter VI-A' claim is always blocked",
    single(regime="NEW", claims=amt("OTHER_CHAPTER_VIA", "1000.00", description="synthetic"), **SAL),
    blocked([["SECTION_NOT_SUPPORTED_M1", "$.chapter_via.claims.OTHER_CHAPTER_VIA"]]), "Cannot be classified.")
add("DV-REG-09", "unsupported section with 0.00 is not a claim",
    single(claims=amt("80EEA", "0.00"), **SAL),
    ok({"OLD": R(Z, {})}), "Zero claim: no block, no line.")

# ================================================================== 80D
add("DV-D80-01", "80D self-family below 60: Rs 25,000 limit",
    single(claims=d80(sf=bucket(premium="30000.00")), **SAL),
    ok({"OLD": R("25000.00", {
        "80D_SELF_FAMILY": ln("30000.00", "25000.00", "CAPPED", "BUCKET_CAP_80D_SELF_FAMILY", "25000.00",
                              workings={"bucket_limit": "25000.00", "senior_limit_applies": False,
                                        "preventive_kept": Z}),
        "80D_PARENTS": ln(Z, Z, "NOT_CLAIMED")})}),
    "limit 25000.00; 30000.00 -> 25000.00.")
add("DV-D80-02", "80D self senior: exactly Rs 50,000",
    single(age="SENIOR", claims=d80(sf=bucket(premium="50000.00")), **SAL),
    ok({"OLD": R("50000.00", {"80D_SELF_FAMILY": ln("50000.00", "50000.00", "ALLOWED",
                                                      workings={"bucket_limit": "50000.00", "senior_limit_applies": True})})}),
    "senior limit 50000.00.")
add("DV-D80-03", "80D self senior: just above Rs 50,000",
    single(age="SENIOR", claims=d80(sf=bucket(premium="50000.01")), **SAL),
    ok({"OLD": R("50000.00", {"80D_SELF_FAMILY": ln("50000.01", "50000.00", "CAPPED", "BUCKET_CAP_80D_SELF_FAMILY",
                                                      "50000.00")})}), "50000.01 -> 50000.00.")
add("DV-D80-04", "80D super senior self uses the senior limit",
    single(age="SUPER_SENIOR", claims=d80(sf=bucket(premium="45000.00")), **SAL),
    ok({"OLD": R("45000.00", {"80D_SELF_FAMILY": ln("45000.00", "45000.00", "ALLOWED")})}), "45000.00 <= 50000.00.")
add("DV-D80-05", "80D self 25,000 + senior parents 50,000",
    single(claims=d80(sf=bucket(premium="25000.00"), parents=pbucket(premium="50000.00", flag=True)), **SAL),
    ok({"OLD": R("75000.00", {"80D_SELF_FAMILY": ln("25000.00", "25000.00", "ALLOWED"),
                              "80D_PARENTS": ln("50000.00", "50000.00", "ALLOWED")})}),
    "25000.00 + 50000.00 = 75000.00.")
add("DV-D80-06", "80D parents not senior: Rs 25,000 limit",
    single(claims=d80(parents=pbucket(premium="30000.00", flag=False)), **SAL),
    ok({"OLD": R("25000.00", {"80D_PARENTS": ln("30000.00", "25000.00", "CAPPED", "BUCKET_CAP_80D_PARENTS", "25000.00")})}),
    "30000.00 -> 25000.00.")
add("DV-D80-07", "80D spouse senior lifts the self-family limit to Rs 50,000",
    single(claims=d80(sf=bucket(premium="40000.00", flag=True)), **SAL),
    ok({"OLD": R("40000.00", {"80D_SELF_FAMILY": ln("40000.00", "40000.00", "ALLOWED",
                                                      workings={"bucket_limit": "50000.00", "senior_limit_applies": True})})}),
    "limit 50000.00 >= 40000.00.")
add("DV-D80-08", "80D preventive check-up above Rs 5,000 aggregate",
    single(claims=d80(sf=bucket(premium="20000.00", prev="8000.00")), **SAL),
    ok({"OLD": R("25000.00", {"80D_SELF_FAMILY": ln("28000.00", "25000.00", "CAPPED", "PREVENTIVE_AGGREGATE_CAP_80D",
                                                      "5000.00",
                                                      steps=[["PREVENTIVE_AGGREGATE_CAP_80D", "5000.00", "28000.00", "25000.00"]],
                                                      workings={"preventive_kept": "5000.00"})})}),
    "20000.00 + min(8000.00, 5000.00) = 25000.00 (= bucket limit, so no bucket step).")
add("DV-D80-09", "80D preventive just below Rs 5,000",
    single(claims=d80(sf=bucket(prev="4999.99")), **SAL),
    ok({"OLD": R("4999.99", {"80D_SELF_FAMILY": ln("4999.99", "4999.99", "ALLOWED")})}), "below aggregate.")
add("DV-D80-10", "80D preventive exactly Rs 5,000",
    single(claims=d80(sf=bucket(prev="5000.00")), **SAL),
    ok({"OLD": R("5000.00", {"80D_SELF_FAMILY": ln("5000.00", "5000.00", "ALLOWED")})}), "at aggregate.")
add("DV-D80-11", "80D preventive just above Rs 5,000",
    single(claims=d80(sf=bucket(prev="5000.01")), **SAL),
    ok({"OLD": R("5000.00", {"80D_SELF_FAMILY": ln("5000.01", "5000.00", "CAPPED", "PREVENTIVE_AGGREGATE_CAP_80D",
                                                     "5000.00")})}), "5000.01 -> 5000.00.")
add("DV-D80-12", "80D cash premium is refused",
    single(claims=d80(sf=bucket(premium="5000.00", cash="10000.00")), **SAL),
    ok({"OLD": R("5000.00", {"80D_SELF_FAMILY": ln("15000.00", "5000.00", "CAPPED", "CASH_PREMIUM_NOT_ALLOWED_80D", None,
                                                     steps=[["CASH_PREMIUM_NOT_ALLOWED_80D", None, "15000.00", "5000.00"]])})}),
    "15000.00 - 10000.00 cash = 5000.00.")
add("DV-D80-13", "80D medical expenditure of an uninsured senior",
    single(age="SENIOR", claims=d80(sf=bucket(med="45000.00")), **SAL),
    ok({"OLD": R("45000.00", {"80D_SELF_FAMILY": ln("45000.00", "45000.00", "ALLOWED")})}), "45000.00 <= 50000.00.")
add("DV-D80-14", "80D medical expenditure for a non-senior is refused",
    single(claims=d80(sf=bucket(med="20000.00")), **SAL),
    ok({"OLD": R(Z, {"80D_SELF_FAMILY": ln("20000.00", Z, "NOT_ALLOWED", "MEDICAL_EXPENDITURE_NEEDS_SENIOR_80D", None,
                                              steps=[["MEDICAL_EXPENDITURE_NEEDS_SENIOR_80D", None, "20000.00", Z]])})}),
    "Not a senior: 20000.00 -> 0.00.")
add("DV-D80-15", "80D senior with premium and medical expenditure together",
    single(age="SENIOR", claims=d80(sf=bucket(premium="30000.00", med="25000.00")), **SAL),
    ok({"OLD": R("50000.00", {"80D_SELF_FAMILY": ln("55000.00", "50000.00", "CAPPED", "BUCKET_CAP_80D_SELF_FAMILY",
                                                      "50000.00")})},
       [["MEDICAL_EXPENDITURE_INSURANCE_CHECK", "OLD"]]),
    "30000.00 + 25000.00 = 55000.00 -> 50000.00 (senior limit).")
add("DV-D80-16", "80D parents: one senior parent raises the parents' limit",
    single(claims=d80(parents=pbucket(premium="45000.00", flag=True)), **SAL),
    ok({"OLD": R("45000.00", {"80D_PARENTS": ln("45000.00", "45000.00", "ALLOWED")})}), "limit 50000.00.")
add("DV-D80-17", "80D new regime: both buckets lost",
    single(regime="NEW", claims=d80(sf=bucket(premium="20000.00"), parents=pbucket(premium="10000.00")), **SAL),
    ok({"NEW": R(Z, {"80D_SELF_FAMILY": ln("20000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z),
                     "80D_PARENTS": ln("10000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z)})},
       [["REGIME_CLAIMS_NOT_ALLOWED", "NEW"]]),
    "20000.00 + 10000.00 lost.")
add("DV-D80-18", "80D preventive claimed in both buckets: Rs 5,000 aggregate shared",
    single(claims=d80(sf=bucket(prev="3000.00"), parents=pbucket(prev="4000.00")), **SAL),
    ok({"OLD": R("5000.00", {"80D_SELF_FAMILY": ln("3000.00", "3000.00", "ALLOWED"),
                             "80D_PARENTS": ln("4000.00", "2000.00", "CAPPED", "PREVENTIVE_AGGREGATE_CAP_80D", "5000.00")})}),
    "3000.00 + 4000.00 = 7000.00 > 5000.00; self kept 3000.00, parents 2000.00; total 5000.00.")

# ================================================================== 80DD / 80DDB / 80U
add("DV-DIS-01", "80DD normal disability: flat Rs 75,000",
    single(claims=dd("NORMAL"), **SAL), ok({"OLD": R("75000.00", {"80DD": ln("75000.00", "75000.00", "ALLOWED")})}),
    "flat amount.")
add("DV-DIS-02", "80DD severe disability: flat Rs 1,25,000",
    single(claims=dd("SEVERE"), **SAL), ok({"OLD": R("125000.00", {"80DD": ln("125000.00", "125000.00", "ALLOWED")})}),
    "flat amount.")
add("DV-DIS-03", "80DD without the certificate",
    single(claims=dd("NORMAL", cert=False), **SAL),
    ok({"OLD": R(Z, {"80DD": ln("75000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_CERTIFICATE", Z)})}), "certificate required.")
add("DV-DIS-04", "80DD refused when the dependant claims 80U",
    single(claims=dd("NORMAL", dep80u=True), **SAL),
    ok({"OLD": R(Z, {"80DD": ln("75000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_DEPENDANT_CLAIMS_80U", Z)})}), "no double claim.")
add("DV-DIS-05", "80DD without expenditure",
    single(claims=dd("SEVERE", exp=False), **SAL),
    ok({"OLD": R(Z, {"80DD": ln("125000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_NO_EXPENDITURE", Z)})}), "needs expenditure.")
add("DV-DIS-06", "80DDB below 60: net of reimbursement then Rs 40,000 cap",
    single(claims=ddb("55000.00", "5000.00"), **SAL),
    ok({"OLD": R("40000.00", {"80DDB": ln("55000.00", "40000.00", "CAPPED", "CAP_80DDB", "40000.00",
                                          steps=[["NET_OF_REIMBURSEMENT_80DDB", None, "55000.00", "50000.00"],
                                                 ["CAP_80DDB", "40000.00", "50000.00", "40000.00"]])})}),
    "55000 - 5000 = 50000.00 > 40000.00 -> 40000.00.")
add("DV-DIS-07", "80DDB senior patient: Rs 1,00,000 cap not reached",
    single(claims=ddb("120000.00", "30000.00", senior=True), **SAL),
    ok({"OLD": R("90000.00", {"80DDB": ln("120000.00", "90000.00", "CAPPED", "NET_OF_REIMBURSEMENT_80DDB", None)})}),
    "120000 - 30000 = 90000.00 < 100000.00.")
add("DV-DIS-08", "80DDB net exactly Rs 40,000",
    single(claims=ddb("45000.00", "5000.00"), **SAL),
    ok({"OLD": R("40000.00", {"80DDB": ln("45000.00", "40000.00", "CAPPED", "NET_OF_REIMBURSEMENT_80DDB", None)})}),
    "net 40000.00 = cap: only the reimbursement step.")
add("DV-DIS-09", "80DDB net just above Rs 40,000",
    single(claims=ddb("45000.01", "5000.00"), **SAL),
    ok({"OLD": R("40000.00", {"80DDB": ln("45000.01", "40000.00", "CAPPED", "CAP_80DDB", "40000.00")})}),
    "net 40000.01 -> 40000.00.")
add("DV-DIS-10", "80DDB reimbursement above expenditure never goes negative",
    single(claims=ddb("10000.00", "15000.00"), **SAL),
    ok({"OLD": R(Z, {"80DDB": ln("10000.00", Z, "NOT_ALLOWED", "NET_OF_REIMBURSEMENT_80DDB", None)})}),
    "max(0, 10000 - 15000) = 0.00.")
add("DV-DIS-11", "80DDB not a specified disease",
    single(claims=ddb("10000.00", disease=False), **SAL),
    ok({"OLD": R(Z, {"80DDB": ln("10000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_NOT_SPECIFIED_DISEASE", Z)})}), "refused.")
add("DV-DIS-12", "80DDB without a prescription",
    single(claims=ddb("10000.00", rx=False), **SAL),
    ok({"OLD": R(Z, {"80DDB": ln("10000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_NO_PRESCRIPTION", Z)})}), "refused.")
add("DV-DIS-13", "80U normal disability: flat Rs 75,000",
    single(claims=u80("NORMAL"), **SAL), ok({"OLD": R("75000.00", {"80U": ln("75000.00", "75000.00", "ALLOWED")})}), "flat.")
add("DV-DIS-14", "80U severe disability: flat Rs 1,25,000",
    single(claims=u80("SEVERE"), **SAL), ok({"OLD": R("125000.00", {"80U": ln("125000.00", "125000.00", "ALLOWED")})}), "flat.")
add("DV-DIS-15", "80U without the certificate",
    single(claims=u80("SEVERE", cert=False), **SAL),
    ok({"OLD": R(Z, {"80U": ln("125000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_CERTIFICATE", Z)})}), "refused.")

# ================================================================== 80E
add("DV-E80-01", "80E first year, full interest",
    single(claims=e80("85000.00", 1), **SAL), ok({"OLD": R("85000.00", {"80E": ln("85000.00", "85000.00", "ALLOWED")})}),
    "no cap on the amount.")
add("DV-E80-02", "80E eighth assessment year is still inside the window",
    single(claims=e80("85000.00", 8), **SAL), ok({"OLD": R("85000.00", {"80E": ln("85000.00", "85000.00", "ALLOWED")})}),
    "index 8 <= 8.")
add("DV-E80-03", "80E ninth assessment year is outside the window",
    single(claims=e80("85000.00", 9), **SAL),
    ok({"OLD": R(Z, {"80E": ln("85000.00", Z, "NOT_ALLOWED", "WINDOW_EXPIRED_80E", Z)})}), "index 9 > 8.")
add("DV-E80-04", "80E lender not eligible",
    single(claims=e80("85000.00", 1, lender=False), **SAL),
    ok({"OLD": R(Z, {"80E": ln("85000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_LENDER", Z)})}), "refused.")
add("DV-E80-05", "80E loan not for higher education",
    single(claims=e80("85000.00", 1, edu=False), **SAL),
    ok({"OLD": R(Z, {"80E": ln("85000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_NOT_HIGHER_EDUCATION", Z)})}), "refused.")

# ================================================================== 80G / 80GGC
add("DV-G80-01", "80G 100% no-limit donation",
    single(claims=g80(don("NO_LIMIT_100", "10000.00")), **SAL),
    ok({"OLD": R("10000.00", {"80G": ln("10000.00", "10000.00", "ALLOWED")})}, [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]),
    "100% x 10000.00.")
add("DV-G80-02", "80G 50% no-limit donation",
    single(claims=g80(don("NO_LIMIT_50", "10000.00")), **SAL),
    ok({"OLD": R("5000.00", {"80G": ln("10000.00", "5000.00", "CAPPED", "RATE_HALF_80G", None,
                                       steps=[["RATE_HALF_80G", None, "10000.00", "5000.00"]])})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "50% x 10000.00 = 5000.00.")
add("DV-G80-03", "80G cash donation exactly Rs 2,000 is eligible",
    single(claims=g80(don("NO_LIMIT_100", "2000.00", mode="CASH")), **SAL),
    ok({"OLD": R("2000.00", {"80G": ln("2000.00", "2000.00", "ALLOWED")})}, [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]),
    "cash limit is 'exceeding 2000.00'.")
add("DV-G80-04", "80G cash donation just above Rs 2,000 is refused",
    single(claims=g80(don("NO_LIMIT_100", "2000.01", mode="CASH")), **SAL),
    ok({"OLD": R(Z, {"80G": ln("2000.01", Z, "NOT_ALLOWED", "CASH_ABOVE_LIMIT_80G", None,
                               steps=[["CASH_ABOVE_LIMIT_80G", None, "2000.01", Z]])})}),
    "2000.01 > 2000.00 in cash -> 0.00.")
add("DV-G80-05", "80G 100% donation with qualifying limit: 10% of adjusted income",
    single(claims=g80(don("LIMIT_100", "200000.00")), **SAL),
    ok({"OLD": R("120000.00", {"80G": ln("200000.00", "120000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "120000.00",
                                         workings={"adjusted_gross_total_income": "1200000.00",
                                                   "qualifying_limit": "120000.00"})})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "10% x 1200000.00 = 120000.00.")
add("DV-G80-06", "80G 50% donation with qualifying limit",
    single(claims=g80(don("LIMIT_50", "200000.00")), **SAL),
    ok({"OLD": R("60000.00", {"80G": ln("200000.00", "60000.00", "CAPPED", "RATE_HALF_80G", None,
                                        steps=[["QUALIFYING_LIMIT_80G", "120000.00", "200000.00", "120000.00"],
                                               ["RATE_HALF_80G", None, "120000.00", "60000.00"]])})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "min(200000, 120000) = 120000; x 50% = 60000.00.")
add("DV-G80-07", "80G qualifying limit shrinks after other deductions",
    single(claims=merge(c80c(("PPF", "150000.00")), g80(don("LIMIT_100", "200000.00"))), **SAL),
    ok({"OLD": R("255000.00", {"80G": ln("200000.00", "105000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "105000.00",
                                         workings={"adjusted_gross_total_income": "1050000.00",
                                                   "qualifying_limit": "105000.00"})})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]),
    "AGTI = 1200000 - 150000 = 1050000; 10% = 105000.00; total 150000 + 105000 = 255000.00.")
add("DV-G80-08", "80G limit ignores special-rate income",
    single(claims=g80(don("LIMIT_100", "100000.00")), salary="600000.00", cg={"LTCG_112A": "400000.00"}),
    ok({"OLD": R("60000.00", {"80G": ln("100000.00", "60000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "60000.00")},
                 gti="1000000.00", special="400000.00", base="600000.00")},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "GTI 1000000 - 400000 special = 600000; 10% = 60000.00.")
add("DV-G80-09", "80G no-limit classes are not squeezed by the limit",
    single(claims=g80(don("NO_LIMIT_100", "300000.00"), don("LIMIT_100", "100000.00")), salary="400000.00"),
    ok({"OLD": R("340000.00", {"80G": ln("400000.00", "340000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "40000.00",
                                         steps=[["QUALIFYING_LIMIT_80G", "40000.00", "400000.00", "340000.00"]])},
                 gti="400000.00", base="400000.00")},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "limit 10% x 400000 = 40000; 300000 + 40000 = 340000.00.")
add("DV-G80-10", "80GGC non-cash contribution",
    single(claims={"80GGC": {"contributions": [pol("25000.00")]}}, **SAL),
    ok({"OLD": R("25000.00", {"80GGC": ln("25000.00", "25000.00", "ALLOWED", missing_details={})})}), "100%.")
add("DV-G80-11", "80GGC cash contribution is refused",
    single(claims={"80GGC": {"contributions": [pol("5000.00", mode="CASH", txn=None, ifsc=None)]}}, **SAL),
    ok({"OLD": R(Z, {"80GGC": ln("5000.00", Z, "NOT_ALLOWED", "CASH_NOT_ALLOWED_80GGC", None)})}), "cash not allowed.")
add("DV-G80-12", "80GGC details the return needs are missing",
    single(claims={"80GGC": {"contributions": [pol("25000.00", name=None, pan=None, txn=None, ifsc=None)]}}, **SAL),
    ok({"OLD": R("25000.00", {"80GGC": ln("25000.00", "25000.00", "ALLOWED",
                                          missing_details={"ifsc": 1, "party_name": 1, "party_pan": 1,
                                                           "transaction_ref": 1})})},
       [["DONATION_DETAILS_MISSING", "OLD"]]), "amount still allowed; four details missing.")
add("DV-G80-13", "80G malformed PAN and IFSC are reported",
    single(claims=g80(don("NO_LIMIT_100", "10000.00", pan="aaaaa0000a", ifsc="BAD")), **SAL),
    ok({"OLD": R("10000.00", {"80G": ln("10000.00", "10000.00", "ALLOWED",
                                        missing_details={"donee_pan_invalid": 1, "ifsc_invalid": 1})})},
       [["DONATION_DETAILS_MISSING", "OLD"], ["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]),
    "lower-case PAN and a short IFSC do not match the formats.")
add("DV-G80-14", "80G qualifying limit rounding: default ROUND_DOWN",
    single(claims=g80(don("LIMIT_100", "200000.00")), salary="1234567.89"),
    ok({"OLD": R("123456.78", {"80G": ln("200000.00", "123456.78", "CAPPED", "QUALIFYING_LIMIT_80G", "123456.78")})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "10% x 1234567.89 = 123456.789 -> 123456.78.")
add("DV-G80-15", "80G qualifying limit rounding: ROUND_HALF_UP",
    single(claims=g80(don("LIMIT_100", "200000.00")), salary="1234567.89"),
    ok({"OLD": R("123456.79", {"80G": ln("200000.00", "123456.79", "CAPPED", "QUALIFYING_LIMIT_80G", "123456.79")})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "123456.789 -> 123456.79.",
    params={"policy": {"PP_ROUNDING_MODE": "ROUND_HALF_UP"}})
add("DV-G80-16", "80G 50% rounding: default ROUND_DOWN",
    single(claims=g80(don("NO_LIMIT_50", "1001.01")), **SAL),
    ok({"OLD": R("500.50", {"80G": ln("1001.01", "500.50", "CAPPED", "RATE_HALF_80G", None)})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "0.50 x 1001.01 = 500.505 -> 500.50.")
add("DV-G80-17", "80G 50% rounding: ROUND_HALF_UP",
    single(claims=g80(don("NO_LIMIT_50", "1001.01")), **SAL),
    ok({"OLD": R("500.51", {"80G": ln("1001.01", "500.51", "CAPPED", "RATE_HALF_80G", None)})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]), "500.505 -> 500.51.",
    params={"policy": {"PP_ROUNDING_MODE": "ROUND_HALF_UP"}})
add("DV-G80-18", "80G in the new regime is lost",
    single(regime="NEW", claims=g80(don("NO_LIMIT_100", "10000.00")), **SAL),
    ok({"NEW": R(Z, {"80G": ln("10000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z)})},
       [["REGIME_CLAIMS_NOT_ALLOWED", "NEW"]]), "regime table.")

# ================================================================== 80GG
SAL600 = {"salary": "600000.00"}
add("DV-GG-01", "80GG monthly limit binds",
    single(claims=gg80("120000.00"), **SAL600),
    ok({"OLD": R("60000.00", {"80GG": ln("120000.00", "60000.00", "CAPPED", "CAP_80GG_MONTHLY", "60000.00",
                                         workings={"adjusted_total_income": "600000.00"})})}),
    "5000 x 12 = 60000; 25% x 600000 = 150000; 120000 - 60000 = 60000 -> 60000.00.")
add("DV-GG-02", "80GG rent minus 10% of income binds",
    single(claims=gg80("60000.00"), salary="200000.00"),
    ok({"OLD": R("40000.00", {"80GG": ln("60000.00", "40000.00", "CAPPED", "CAP_80GG_RENT_LESS_RATE", "40000.00",
                                         steps=[["CAP_80GG_RATE_OF_ADJ_INCOME", "50000.00", "60000.00", "50000.00"],
                                                ["CAP_80GG_RENT_LESS_RATE", "40000.00", "50000.00", "40000.00"]])})}),
    "monthly 60000 (no cut); 25% x 200000 = 50000; 60000 - 20000 = 40000 -> 40000.00.")
add("DV-GG-03", "80GG high income, low rent: nothing left after rent minus 10%",
    single(claims=gg80("30000.00", months=6), **SAL600),
    ok({"OLD": R(Z, {"80GG": ln("30000.00", Z, "NOT_ALLOWED", "CAP_80GG_RENT_LESS_RATE", Z)})}),
    "monthly 5000 x 6 = 30000; 25% x 600000 = 150000; 30000 - 60000 < 0 -> 0.00.")
add("DV-GG-04", "80GG six months: monthly limit scales",
    single(claims=gg80("60000.00", months=6), salary="200000.00"),
    ok({"OLD": R("30000.00", {"80GG": ln("60000.00", "30000.00", "CAPPED", "CAP_80GG_MONTHLY", "30000.00")})}),
    "5000 x 6 = 30000; 25% x 200000 = 50000; 60000 - 20000 = 40000 -> 30000.00.")
add("DV-GG-05", "80GG refused when HRA is received",
    single(claims=gg80("120000.00", hra=True), **SAL600),
    ok({"OLD": R(Z, {"80GG": ln("120000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_HRA_RECEIVED", Z)})}), "refused.")
add("DV-GG-06", "80GG refused when a residence is owned at the place",
    single(claims=gg80("120000.00", owns=True), **SAL600),
    ok({"OLD": R(Z, {"80GG": ln("120000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_OWNS_RESIDENCE", Z)})}), "refused.")
add("DV-GG-07", "80GG refused when another house is self-occupied",
    single(claims=gg80("120000.00", other=True), **SAL600),
    ok({"OLD": R(Z, {"80GG": ln("120000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_OTHER_HOUSE_SELF_OCCUPIED", Z)})}), "refused.")
add("DV-GG-08", "80GG refused without Form 10BA",
    single(claims=gg80("120000.00", f10ba=False), **SAL600),
    ok({"OLD": R(Z, {"80GG": ln("120000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_FORM_10BA_MISSING", Z)})}), "refused.")
add("DV-GG-09", "80GG income is reduced by other deductions",
    single(claims=merge(c80c(("PPF", "100000.00")), gg80("120000.00")), salary="300000.00"),
    ok({"OLD": R("150000.00", {"80GG": ln("120000.00", "50000.00", "CAPPED", "CAP_80GG_RATE_OF_ADJ_INCOME", "50000.00",
                                          workings={"adjusted_total_income": "200000.00"})})}),
    "adjusted income 300000 - 100000 = 200000; 25% = 50000; rent - 10% = 100000; monthly 60000 -> 50000; total 150000.00.")

# ================================================================== 80TTA / 80TTB
add("DV-TT-01", "80TTA above Rs 10,000",
    single(claims=tt("80TTA", "12000.00"), **SAL),
    ok({"OLD": R("10000.00", {"80TTA": ln("12000.00", "10000.00", "CAPPED", "CAP_80TTA", "10000.00")})}), "cap.")
add("DV-TT-02", "80TTA just below the cap",
    single(claims=tt("80TTA", "9999.99"), **SAL), ok({"OLD": R("9999.99", {"80TTA": ln("9999.99", "9999.99", "ALLOWED")})}), "ok.")
add("DV-TT-03", "80TTA exactly at the cap",
    single(claims=tt("80TTA", "10000.00"), **SAL), ok({"OLD": R("10000.00", {"80TTA": ln("10000.00", "10000.00", "ALLOWED")})}), "ok.")
add("DV-TT-04", "80TTA just above the cap",
    single(claims=tt("80TTA", "10000.01"), **SAL),
    ok({"OLD": R("10000.00", {"80TTA": ln("10000.01", "10000.00", "CAPPED", "CAP_80TTA", "10000.00")})}), "cap.")
add("DV-TT-05", "80TTA is not for a senior citizen",
    single(age="SENIOR", claims=tt("80TTA", "10000.00"), **SAL),
    ok({"OLD": R(Z, {"80TTA": ln("10000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_AGE_80TTA", Z)})}), "use 80TTB.")
add("DV-TT-06", "80TTB senior above Rs 50,000",
    single(age="SENIOR", claims=tt("80TTB", "60000.00"), **SAL),
    ok({"OLD": R("50000.00", {"80TTB": ln("60000.00", "50000.00", "CAPPED", "CAP_80TTB", "50000.00")})}), "cap.")
add("DV-TT-07", "80TTB super senior exactly Rs 50,000",
    single(age="SUPER_SENIOR", claims=tt("80TTB", "50000.00"), **SAL),
    ok({"OLD": R("50000.00", {"80TTB": ln("50000.00", "50000.00", "ALLOWED")})}), "ok.")
add("DV-TT-08", "80TTB is only for senior citizens",
    single(claims=tt("80TTB", "20000.00"), **SAL),
    ok({"OLD": R(Z, {"80TTB": ln("20000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_AGE_80TTB", Z)})}), "below 60.")

# ================================================================== overall limit (80A(2) + special-rate income)
add("DV-OVR-01", "deductions larger than income are cut to the base",
    single(claims=c80c(("PPF", "150000.00")), salary="100000.00"),
    ok({"OLD": R("100000.00", {"80C": ln("150000.00", "150000.00", "ALLOWED")}, gti="100000.00", base="100000.00",
                 sumcaps="150000.00", red="50000.00")}, [["OVERALL_LIMIT_BINDING", "OLD"]]),
    "sum 150000.00 > base 100000.00 -> chapter 100000.00, reduction 50000.00.")
add("DV-OVR-02", "income that is all special-rate leaves no base",
    single(claims=c80c(("PPF", "150000.00")), cg={"LTCG_112A": "500000.00"}),
    ok({"OLD": R(Z, {}, gti="500000.00", special="500000.00", base=Z, sumcaps="150000.00", red="150000.00")},
       [["OVERALL_LIMIT_BINDING", "OLD"]]), "GTI 500000 - special 500000 = 0.")
add("DV-OVR-03", "sum exactly equal to the base: no reduction",
    single(claims=c80c(("PPF", "150000.00")), salary="150000.00"),
    ok({"OLD": R("150000.00", {}, base="150000.00", red=Z)}), "150000.00 = 150000.00.")
add("DV-OVR-04", "base one paisa below the sum",
    single(claims=c80c(("PPF", "150000.00")), salary="149999.99"),
    ok({"OLD": R("149999.99", {}, base="149999.99", sumcaps="150000.00", red="0.01")}, [["OVERALL_LIMIT_BINDING", "OLD"]]),
    "150000.00 - 149999.99 = 0.01.")
add("DV-OVR-05", "base one paisa above the sum",
    single(claims=c80c(("PPF", "150000.00")), salary="150000.01"),
    ok({"OLD": R("150000.00", {}, base="150000.01", red=Z)}), "no reduction.")
add("DV-OVR-06", "huge 80E interest against a normal salary",
    single(claims=e80("5000000.00", 1), **SAL),
    ok({"OLD": R("1200000.00", {"80E": ln("5000000.00", "5000000.00", "ALLOWED")}, base=BIG, sumcaps="5000000.00",
                 red="3800000.00")}, [["OVERALL_LIMIT_BINDING", "OLD"]]), "5000000 - 1200000 = 3800000.00.")
add("DV-OVR-07", "every income bucket enters GTI; every special-rate bucket leaves the base",
    single(claims=c80c(("PPF", "100000.00")), salary="500000.00", hp="100000.00", bp="50000.00", bps="25000.00",
           other="10000.00",
           cg={"STCG_111A": "20000.00", "LTCG_112A": "30000.00", "LTCG_112_NO_INDEX": "40000.00",
               "LTCG_112_INDEXED_OPTION": "50000.00", "VDA_115BBH": "60000.00"}, win="70000.00"),
    ok({"OLD": R("100000.00", {}, gti="955000.00", special="270000.00", base="685000.00")}),
    "ordinary 500000+100000+50000+25000+10000 = 685000; special 20000+30000+40000+50000+60000+70000 = 270000; GTI 955000; base 685000.")

# ================================================================== ADR-011 readings (4 vectors each)
add("DV-RDG-01-01", "RD-01: VDA income and a deduction larger than the other income",
    single(claims=c80c(("PPF", "150000.00")), salary="100000.00", cg={"VDA_115BBH": "200000.00"}),
    ok({"OLD": R("100000.00", {}, gti="300000.00", special="200000.00", base="100000.00", sumcaps="150000.00",
                 red="50000.00")},
       [["OVERALL_LIMIT_BINDING", "OLD"], ["SPECIAL_RATE_BASE_READING", "OLD"]],
       alt={"OLD": "150000.00"}, alt_readings={"OLD": ["RD-01"]}),
    "default: VDA excluded, base 100000 -> 100000.00; alternative: base 300000 -> 150000.00.")
add("DV-RDG-01-02", "RD-01: lottery winnings are always excluded, no reading involved",
    single(claims=c80c(("PPF", "150000.00")), salary="100000.00", win="200000.00"),
    ok({"OLD": R("100000.00", {}, gti="300000.00", special="200000.00", base="100000.00", sumcaps="150000.00",
                 red="50000.00")}, [["OVERALL_LIMIT_BINDING", "OLD"]], alt={"OLD": None}),
    "winnings are on the legal exclusion list.")
add("DV-RDG-01-03", "RD-01 set to VDA_IN_BASE",
    single(claims=c80c(("PPF", "150000.00")), salary="100000.00", cg={"VDA_115BBH": "200000.00"}),
    ok({"OLD": R("150000.00", {}, gti="300000.00", special=Z, base="300000.00")},
       [["SPECIAL_RATE_BASE_READING", "OLD"]], alt={"OLD": "100000.00"}, alt_readings={"OLD": ["RD-01"]}),
    "current reading VDA_IN_BASE: base 300000 -> 150000.00; the other reading gives 100000.00.",
    params={"readings": {"RD-01": "VDA_IN_BASE"}})
add("DV-RDG-01-04", "RD-01: VDA present but deductions small - both readings agree",
    single(claims=c80c(("PPF", "50000.00")), salary="100000.00", cg={"VDA_115BBH": "200000.00"}),
    ok({"OLD": R("50000.00", {}, base="100000.00")}, [], alt={"OLD": None}),
    "50000 <= both bases.")
SAL400 = {"salary": "400000.00"}
add("DV-RDG-02-01", "RD-02: 80GG first or 80G first changes the total",
    single(claims=merge(gg80("120000.00"), g80(don("LIMIT_100", "50000.00"))), **SAL400),
    ok({"OLD": R("94000.00", {"80GG": ln("120000.00", "60000.00", "CAPPED", "CAP_80GG_MONTHLY", "60000.00"),
                              "80G": ln("50000.00", "34000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "34000.00",
                                        workings={"adjusted_gross_total_income": "340000.00"})})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"], ["ORDER_DEPENDENT", "OLD"]],
       alt={"OLD": "100000.00"}, alt_readings={"OLD": ["RD-02"]}),
    "default: 80GG = min(60000, 25% x 400000 = 100000, 120000 - 40000 = 80000) = 60000; AGTI 340000 -> 80G 34000; total 94000. "
    "Alternative: 80G = 10% x 400000 = 40000; ati 360000 -> 80GG 60000; total 100000.")
add("DV-RDG-02-02", "RD-02: small donation, both orders agree",
    single(claims=merge(gg80("120000.00"), g80(don("LIMIT_100", "20000.00"))), **SAL400),
    ok({"OLD": R("80000.00", {"80GG": ln("120000.00", "60000.00", "CAPPED", "CAP_80GG_MONTHLY", "60000.00"),
                              "80G": ln("20000.00", "20000.00", "ALLOWED")})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]], alt={"OLD": None}),
    "34000 and 40000 both exceed 20000; 60000 + 20000 either way.")
add("DV-RDG-02-03", "RD-02 set to 80G_FIRST",
    single(claims=merge(gg80("120000.00"), g80(don("LIMIT_100", "50000.00"))), **SAL400),
    ok({"OLD": R("100000.00", {"80GG": ln("120000.00", "60000.00", "CAPPED", "CAP_80GG_MONTHLY", "60000.00"),
                               "80G": ln("50000.00", "40000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "40000.00")})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"], ["ORDER_DEPENDENT", "OLD"]],
       alt={"OLD": "94000.00"}, alt_readings={"OLD": ["RD-02"]}),
    "80G first: 40000.00; 80GG 60000.00; total 100000.00; the other reading gives 94000.00.",
    params={"readings": {"RD-02": "80G_FIRST"}})
add("DV-RDG-02-04", "RD-02: both limits bind - the order cancels out",
    single(claims=merge(gg80("120000.00"), g80(don("LIMIT_100", "100000.00"))), salary="200000.00"),
    ok({"OLD": R("65000.00", {"80GG": ln("120000.00", "50000.00", "CAPPED", "CAP_80GG_RATE_OF_ADJ_INCOME", "50000.00"),
                              "80G": ln("100000.00", "15000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "15000.00")})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]], alt={"OLD": None}),
    "default: 80GG 25% x 200000 = 50000; AGTI 150000 -> 15000; 65000. Other order: 20000 + 25% x 180000 = 45000 -> 65000.")
add("DV-RDG-03-01", "RD-03: which limited class absorbs the 10% limit",
    single(claims=g80(don("LIMIT_100", "100000.00"), don("LIMIT_50", "100000.00")), **SAL),
    ok({"OLD": R("110000.00", {"80G": ln("200000.00", "110000.00", "CAPPED", "RATE_HALF_80G", None,
                                         steps=[["QUALIFYING_LIMIT_80G", "120000.00", "200000.00", "120000.00"],
                                                ["RATE_HALF_80G", None, "120000.00", "110000.00"]])})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"], ["ORDER_DEPENDENT", "OLD"]],
       alt={"OLD": "70000.00"}, alt_readings={"OLD": ["RD-03"]}),
    "limit 120000: 100% class takes 100000, 50% class 20000 -> 100000 + 10000 = 110000. Other order: 50% class 100000, 100% class 20000 -> 20000 + 50000 = 70000.")
add("DV-RDG-03-02", "RD-03: limit not exceeded, no difference",
    single(claims=g80(don("LIMIT_100", "50000.00"), don("LIMIT_50", "50000.00")), **SAL),
    ok({"OLD": R("75000.00", {"80G": ln("100000.00", "75000.00", "CAPPED", "RATE_HALF_80G", None)})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]], alt={"OLD": None}),
    "50000 + 25000 = 75000 either way.")
add("DV-RDG-03-03", "RD-03 set to FIFTY_FIRST",
    single(claims=g80(don("LIMIT_100", "100000.00"), don("LIMIT_50", "100000.00")), **SAL),
    ok({"OLD": R("70000.00", {"80G": ln("200000.00", "70000.00", "CAPPED", "RATE_HALF_80G", None)})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"], ["ORDER_DEPENDENT", "OLD"]],
       alt={"OLD": "110000.00"}, alt_readings={"OLD": ["RD-03"]}),
    "50% class 100000 first, 100% class 20000: 20000 + 50000 = 70000.00.",
    params={"readings": {"RD-03": "FIFTY_FIRST"}})
add("DV-RDG-03-04", "RD-03: a single limited class has no ordering question",
    single(claims=g80(don("LIMIT_50", "300000.00")), **SAL),
    ok({"OLD": R("60000.00", {"80G": ln("300000.00", "60000.00", "CAPPED", "RATE_HALF_80G", None)})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]], alt={"OLD": None}),
    "min(300000, 120000) x 50% = 60000.00.")
add("DV-RDG-04-01", "RD-04: where the Rs 5,000 preventive aggregate is spent",
    single(claims=d80(sf=bucket(premium="25000.00", prev="5000.00"), parents=pbucket(premium="10000.00", prev="5000.00")),
           **SAL),
    ok({"OLD": R("40000.00", {"80D_SELF_FAMILY": ln("30000.00", "25000.00", "CAPPED", "PREVENTIVE_AGGREGATE_CAP_80D",
                                                      "5000.00"),
                              "80D_PARENTS": ln("15000.00", "15000.00", "ALLOWED")})},
       [["ORDER_DEPENDENT", "OLD"]], alt={"OLD": "35000.00"}, alt_readings={"OLD": ["RD-04"]}),
    "self already at 25000 (no headroom), parents have 15000 headroom -> 5000 spent on parents: 25000 + 15000 = 40000. "
    "Self-family-first spends it on self: 25000 + 10000 = 35000.")
add("DV-RDG-04-02", "RD-04: headroom in both buckets, allocation does not change the total",
    single(claims=d80(sf=bucket(premium="10000.00", prev="5000.00"), parents=pbucket(premium="10000.00", prev="5000.00")),
           **SAL),
    ok({"OLD": R("25000.00", {"80D_SELF_FAMILY": ln("15000.00", "15000.00", "ALLOWED"),
                              "80D_PARENTS": ln("15000.00", "10000.00", "CAPPED", "PREVENTIVE_AGGREGATE_CAP_80D",
                                                "5000.00")})}, [], alt={"OLD": None}),
    "5000 kept once: 15000 + 10000 = 25000 either way.")
add("DV-RDG-04-03", "RD-04 set to SELF_FAMILY_FIRST",
    single(claims=d80(sf=bucket(premium="25000.00", prev="5000.00"), parents=pbucket(premium="10000.00", prev="5000.00")),
           **SAL),
    ok({"OLD": R("35000.00", {"80D_SELF_FAMILY": ln("30000.00", "25000.00", "CAPPED", "BUCKET_CAP_80D_SELF_FAMILY",
                                                      "25000.00"),
                              "80D_PARENTS": ln("15000.00", "10000.00", "CAPPED", "PREVENTIVE_AGGREGATE_CAP_80D",
                                                "5000.00")})},
       [["ORDER_DEPENDENT", "OLD"]], alt={"OLD": "40000.00"}, alt_readings={"OLD": ["RD-04"]}),
    "preventive 5000 goes to self (wasted above its limit): 25000 + 10000 = 35000.00.",
    params={"readings": {"RD-04": "SELF_FAMILY_FIRST"}})
add("DV-RDG-04-04", "RD-04 set to PARENTS_FIRST",
    single(claims=d80(sf=bucket(premium="10000.00", prev="5000.00"), parents=pbucket(premium="10000.00", prev="5000.00")),
           **SAL),
    ok({"OLD": R("25000.00", {"80D_SELF_FAMILY": ln("15000.00", "10000.00", "CAPPED", "PREVENTIVE_AGGREGATE_CAP_80D",
                                                      "5000.00"),
                              "80D_PARENTS": ln("15000.00", "15000.00", "ALLOWED")})}, [], alt={"OLD": None}),
    "5000 to parents first: self 10000, parents 15000 = 25000.00 (same total).",
    params={"readings": {"RD-04": "PARENTS_FIRST"}})
add("DV-RDG-05-01", "RD-05: 20% base for a person who is not an employee, with large special-rate income",
    single(claims=amt("80CCD_1", "150000.00", basis="SELF_EMPLOYED"), bp="100000.00", cg={"LTCG_112A": "900000.00"}),
    ok({"OLD": R("100000.00", {"80CCD_1": ln("150000.00", "150000.00", "ALLOWED")}, gti="1000000.00", special="900000.00",
                 base="100000.00", sumcaps="150000.00", red="50000.00")},
       [["OVERALL_LIMIT_BINDING", "OLD"], ["SELF_EMPLOYED_BASE_READING", "OLD"]],
       alt={"OLD": "20000.00"}, alt_readings={"OLD": ["RD-05"]}),
    "default 20% x GTI 1000000 = 200000 -> 150000 (combined cap) -> base 100000. Alternative: 20% x 100000 = 20000.")
add("DV-RDG-05-02", "RD-05: no special-rate income, both bases equal",
    single(claims=amt("80CCD_1", "150000.00", basis="SELF_EMPLOYED"), bp="1000000.00"),
    ok({"OLD": R("150000.00", {"80CCD_1": ln("150000.00", "150000.00", "ALLOWED")})}, [], alt={"OLD": None}),
    "20% x 1000000 = 200000 either way.")
add("DV-RDG-05-03", "RD-05 set to DEDUCTION_BASE",
    single(claims=amt("80CCD_1", "150000.00", basis="SELF_EMPLOYED"), bp="100000.00", cg={"LTCG_112A": "900000.00"}),
    ok({"OLD": R("20000.00", {"80CCD_1": ln("150000.00", "20000.00", "CAPPED", "RATE_OF_GTI_80CCD1", "20000.00")})},
       [["SELF_EMPLOYED_BASE_READING", "OLD"]], alt={"OLD": "100000.00"}, alt_readings={"OLD": ["RD-05"]}),
    "20% x 100000 = 20000.00; the other reading gives 100000.00.", params={"readings": {"RD-05": "DEDUCTION_BASE"}})
add("DV-RDG-05-04", "RD-05 does not touch an employee's 80CCD(1)",
    single(claims=amt("80CCD_1", "150000.00", basis="EMPLOYEE"), context={"salary_basic_da": "1000000.00"},
           bp="100000.00", cg={"LTCG_112A": "900000.00"}),
    ok({"OLD": R("100000.00", {"80CCD_1": ln("150000.00", "100000.00", "CAPPED", "RATE_OF_SALARY_80CCD1", "100000.00")})},
       [], alt={"OLD": None}),
    "10% x 1000000 = 100000 = base; no reduction.")

# ================================================================== claimed vs supportable
add("DV-SUP-01", "supportable counts only claims with proof on hand",
    single(claims=merge(c80c(("PPF", "100000.00")), d80(sf=bucket(premium="20000.00", proof="MISSING")),
                        tt("80TTA", "5000.00", proof="UNKNOWN")), **SAL),
    ok({"OLD": R("125000.00", {"80C": ln("100000.00", "100000.00", "ALLOWED", sup="100000.00", proof_status="HAVE"),
                               "80D_SELF_FAMILY": ln("20000.00", "20000.00", "ALLOWED", sup=Z, proof_status="MISSING"),
                               "80TTA": ln("5000.00", "5000.00", "ALLOWED", sup=Z, proof_status="UNKNOWN")},
                 sup="100000.00")},
       [["PROOF_MISSING", "OLD"], ["PROOF_UNKNOWN", "OLD"]]),
    "allowed 100000 + 20000 + 5000 = 125000; supportable only the 80C 100000.00.")
add("DV-SUP-02", "supportable equals allowed when every claim has proof",
    single(claims=merge(c80c(("PPF", "100000.00")), amt("80CCD_1B", "50000.00")), **SAL),
    ok({"OLD": R("150000.00", {"80C": ln("100000.00", "100000.00", "ALLOWED", sup="100000.00"),
                               "80CCD_1B": ln("50000.00", "50000.00", "ALLOWED", sup="50000.00")})}),
    "100000 + 50000 = 150000, all with proof.")
add("DV-SUP-03", "80G entries with mixed proof",
    single(claims=g80(don("NO_LIMIT_100", "10000.00"), don("NO_LIMIT_100", "20000.00", proof="MISSING")), **SAL),
    ok({"OLD": R("30000.00", {"80G": ln("30000.00", "30000.00", "ALLOWED", sup="10000.00", proof_status="MISSING")},
                 sup="10000.00")},
       [["PROOF_MISSING", "OLD"], ["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]),
    "allowed 30000; only the 10000 entry has proof.")
add("DV-SUP-04", "supportable total is also cut by the overall limit",
    single(claims=merge(c80c(("PPF", "150000.00")), e80("50000.00", 1, proof="MISSING")), salary="100000.00"),
    ok({"OLD": R("100000.00", {}, sumcaps="200000.00", red="100000.00", sup="100000.00",
                 supportable_sum_after_section_caps="150000.00", supportable_overall_limit_reduction="50000.00")},
       [["OVERALL_LIMIT_BINDING", "OLD"], ["PROOF_MISSING", "OLD"]]),
    "allowed sum 200000 > base 100000; supportable sum 150000 > 100000 -> 100000.00, reduction 50000.00.")

# ================================================================== kitchen sink (integration)
KS_CLAIMS = merge(
    c80c(("PPF", "100000.00"), ("ELSS", "80000.00")),
    amt("80CCD_1B", "50000.00"),
    amt("80CCD_2", "30000.00"),
    d80(sf=bucket(premium="40000.00"), parents=pbucket(premium="50000.00", prev="5000.00", flag=True)),
    dd("NORMAL"),
    ddb("90000.00", "10000.00", senior=True),
    e80("60000.00", 3),
    {"80GGC": {"contributions": [pol("10000.00")]}},
    tt("80TTB", "70000.00"),
    u80("SEVERE"),
    gg80("120000.00", hra=True),
    g80(don("NO_LIMIT_100", "20000.00"), don("LIMIT_50", "100000.00")),
)
add("DV-KS-01", "kitchen sink: senior taxpayer, fifteen sections at once",
    single(age="SENIOR", claims=KS_CLAIMS, context={"salary_basic_da": "800000.00", "employer_type": "OTHER"},
           salary="1500000.00", other="200000.00"),
    ok({"OLD": R("789000.00", {
        "80C": ln("180000.00", "150000.00", "CAPPED", "SECTION_CAP_80C", "150000.00"),
        "80CCC": ln(Z, Z, "NOT_CLAIMED"), "80CCD_1": ln(Z, Z, "NOT_CLAIMED"),
        "80CCD_1B": ln("50000.00", "50000.00", "ALLOWED"),
        "80CCD_2": ln("30000.00", "30000.00", "ALLOWED"),
        "80D_SELF_FAMILY": ln("40000.00", "40000.00", "ALLOWED"),
        "80D_PARENTS": ln("55000.00", "50000.00", "CAPPED", "BUCKET_CAP_80D_PARENTS", "50000.00"),
        "80DD": ln("75000.00", "75000.00", "ALLOWED"),
        "80DDB": ln("90000.00", "80000.00", "CAPPED", "NET_OF_REIMBURSEMENT_80DDB", None),
        "80E": ln("60000.00", "60000.00", "ALLOWED"),
        "80GGC": ln("10000.00", "10000.00", "ALLOWED"),
        "80TTA": ln(Z, Z, "NOT_CLAIMED"),
        "80TTB": ln("70000.00", "50000.00", "CAPPED", "CAP_80TTB", "50000.00"),
        "80U": ln("125000.00", "125000.00", "ALLOWED"),
        "80GG": ln("120000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_HRA_RECEIVED", Z),
        "80G": ln("120000.00", "69000.00", "CAPPED", "RATE_HALF_80G", None,
                  steps=[["QUALIFYING_LIMIT_80G", "98000.00", "120000.00", "118000.00"],
                         ["RATE_HALF_80G", None, "118000.00", "69000.00"]],
                  workings={"adjusted_gross_total_income": "980000.00", "qualifying_limit": "98000.00"})},
        gti="1700000.00", base="1700000.00", claimed_total="1025000.00")},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]], alt={"OLD": None}, lines_order=LINE_ORDER),
    "Others: 150000+50000+30000+40000+50000+75000+80000+60000+10000+50000+125000 = 720000. AGTI = 1700000-720000 = 980000; "
    "limit 98000; 80G: 20000 (100%) + 98000 (limited 50% class) = 118000 -> 20000 + 49000 = 69000. Total 789000.00.")

# ================================================================== structural / SCOPE_BLOCKED documents
add("DV-IN-01", "negative house property: run SETOFF first",
    single(hp="-100.00", **SAL), blocked([["SET_OFF_REQUIRED", "$.house_property.net"]]), "signed field < 0.")
add("DV-IN-02", "negative business income",
    single(bp="-1.00", **SAL), blocked([["SET_OFF_REQUIRED", "$.business_profession.net"]]), "signed field < 0.")
add("DV-IN-03", "negative speculative business income in a DUAL document",
    dual({"salary": BIG}, {"salary": BIG, "bps": "-0.01"}),
    blocked([["SET_OFF_REQUIRED", "$.by_regime.OLD.business_profession.speculative_net"]]), "per-regime path.")
add("DV-IN-04", "unknown capital-gain bucket is blocked, never ignored",
    dict(single(**SAL), capital_gains={"STCG_111A": Z, "LTCG_112A": Z, "LTCG_112_NO_INDEX": Z,
                                       "LTCG_112_INDEXED_OPTION": Z, "VDA_115BBH": Z, "STCG_SLAB": Z}),
    blocked([["ICI_UNKNOWN_CAPITAL_GAIN_BUCKET", "$.capital_gains.STCG_SLAB"]]), "cannot classify.")
add("DV-IN-05", "unknown special-rate item is blocked",
    dict(single(**SAL), other_sources={"ordinary": Z, "special": {"WINNINGS_115BB": Z, "FOO_XYZ": Z}}),
    blocked([["ICI_UNKNOWN_SPECIAL_RATE_ITEM", "$.other_sources.special.FOO_XYZ"]]), "cannot classify.")
add("DV-IN-06", "other ICI version",
    dict(single(**SAL), ici_version="0.2.0"), blocked([["ICI_VERSION_UNSUPPORTED", "$.ici_version"]]), "0.1.0 only.")
add("DV-IN-07", "other assessment year",
    dict(single(**SAL), assessment_year="2025-26"), blocked([["PERIOD_MISMATCH", "$.assessment_year"]]), "2026-27 only.")
add("DV-IN-08", "non-resident and non-individual taxpayers are out of M1 scope",
    single(residency="NON_RESIDENT", kind="HUF", **SAL),
    blocked([["NON_INDIVIDUAL_UNSUPPORTED", "$.taxpayer.kind"], ["NON_RESIDENT_UNSUPPORTED", "$.taxpayer.residency"]]),
    "both reported.")
add("DV-IN-09", "80CCD(2) without salary and employer type",
    single(claims=amt("80CCD_2", "1000.00"), **SAL),
    blocked([["INPUT_MISSING_FIELD", "$.chapter_via.context.employer_type"],
             ["INPUT_MISSING_FIELD", "$.chapter_via.context.salary_basic_da"]]), "needed for the cap.")
add("DV-IN-10", "typo in a claim key is not silently ignored",
    single(claims={"80c": {"items": [], "proof": "HAVE"}}, **SAL),
    blocked([["INPUT_UNKNOWN_FIELD", "$.chapter_via.claims.80c"]]), "strict claims block.")
add("DV-IN-11", "residency and kind missing: resident individual assumed, with notes",
    single(residency=None, kind=None, claims=c80c(("PPF", "10000.00")), **SAL),
    ok({"OLD": R("10000.00", {})}, [["KIND_ASSUMED_INDIVIDUAL", None], ["RESIDENCY_ASSUMED_RESIDENT", None]]),
    "absent -> assumed, reported.")
add("DV-IN-12", "SINGLE document must not carry by_regime",
    dict(single(**SAL), by_regime={}), blocked([["INPUT_CONFLICTING_FIELDS", "$.by_regime"]]), "wrong shape.")


add("DV-IN-13", "DUAL document must not carry a single regime",
    dict(dual({"salary": BIG}, {"salary": BIG}), regime="OLD"),
    blocked([["INPUT_CONFLICTING_FIELDS", "$.regime"]]), "wrong shape.")
add("DV-IN-14", "80EEB non-leap Feb 29 sanction date is rejected with INPUT_DATE_FORMAT",
    single(claims=eeb("60000.00", sanction="2022-02-29"), **SAL),
    blocked([["INPUT_DATE_FORMAT", "$.chapter_via.claims.80EEB.loan_sanction_date"]]),
    "2022 is not a leap year; invalid calendar date.")

# ================================================================== M2: F-DED-04 80D preventive_kept after bucket cap
add("DV-D80-21", "80D preventive_kept reflects bucket cap truncation when premium+prev > 25000",
    single(claims=d80(sf=bucket(premium="23000.00", prev="5000.00")), **SAL),
    ok({"OLD": R("25000.00", {"80D_SELF_FAMILY": ln("28000.00", "25000.00", "CAPPED", "BUCKET_CAP_80D_SELF_FAMILY",
                                                   "25000.00",
                                                   workings={"bucket_limit": "25000.00",
                                                             "senior_limit_applies": False,
                                                             "preventive_kept": "2000.00"})})}),
    "premium 23000 + preventive 5000 = 28000 -> capped at 25000; only 2000 of preventive survives bucket cap.")
add("DV-D80-22", "80D preventive_kept is 0.00 when senior premium alone saturates 50000 bucket limit",
    single(age="SENIOR", claims=d80(sf=bucket(premium="50000.00", prev="5000.00")), **SAL),
    ok({"OLD": R("50000.00", {"80D_SELF_FAMILY": ln("55000.00", "50000.00", "CAPPED", "BUCKET_CAP_80D_SELF_FAMILY",
                                                   "50000.00",
                                                   workings={"bucket_limit": "50000.00",
                                                             "senior_limit_applies": True,
                                                             "preventive_kept": Z})})}),
    "premium 50000 fills the 50000 bucket limit; preventive_kept = 0.00.")

# ================================================================== M2: Section 80EEB (electric vehicle loan interest)
add("DV-EEB-01", "80EEB sanction lower boundary 2019-04-01 at exact 150000.00 cap",
    single(claims=eeb("150000.00", sanction="2019-04-01"), **SAL),
    ok({"OLD": R("150000.00", {"80EEB": ln("150000.00", "150000.00", "ALLOWED",
                                          workings={"loan_sanction_date": "2019-04-01",
                                                    "lender_eligible": True, "electric_vehicle": True})})}),
    "Sanction date 2019-04-01 inclusive lower bound; interest 150000.00 <= 150000.00 -> 150000.00.")
add("DV-EEB-02", "80EEB sanction upper boundary 2023-03-31 capped one paisa above 150000.00",
    single(claims=eeb("150000.01", sanction="2023-03-31"), **SAL),
    ok({"OLD": R("150000.00", {"80EEB": ln("150000.01", "150000.00", "CAPPED", "CAP_80EEB", "150000.00",
                                          steps=[["CAP_80EEB", "150000.00", "150000.01", "150000.00"]])})}),
    "Sanction date 2023-03-31 inclusive upper bound; 150000.01 -> capped to 150000.00.")
add("DV-EEB-03", "80EEB loan sanctioned one day before window (2019-03-31): zero allowed",
    single(claims=eeb("80000.00", sanction="2019-03-31"), **SAL),
    ok({"OLD": R(Z, {"80EEB": ln("80000.00", Z, "NOT_ALLOWED", "SANCTION_OUTSIDE_WINDOW_80EEB", Z,
                                 steps=[["SANCTION_OUTSIDE_WINDOW_80EEB", Z, "80000.00", Z]])})}),
    "2019-03-31 < 2019-04-01 -> disallowed.")
add("DV-EEB-04", "80EEB loan sanctioned one day after window (2023-04-01): zero allowed",
    single(claims=eeb("80000.00", sanction="2023-04-01"), **SAL),
    ok({"OLD": R(Z, {"80EEB": ln("80000.00", Z, "NOT_ALLOWED", "SANCTION_OUTSIDE_WINDOW_80EEB", Z)})}),
    "2023-04-01 > 2023-03-31 -> disallowed.")
add("DV-EEB-05", "80EEB non-electric vehicle (hybrid/ICE): zero allowed",
    single(claims=eeb("95000.00", sanction="2021-06-15", ev=False), **SAL),
    ok({"OLD": R(Z, {"80EEB": ln("95000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_NOT_ELECTRIC_VEHICLE_80EEB", Z,
                                 steps=[["NOT_ELIGIBLE_NOT_ELECTRIC_VEHICLE_80EEB", Z, "95000.00", Z]])})}),
    "electric_vehicle=False -> 0.00.")
add("DV-EEB-06", "80EEB ineligible lender (not bank/NBFC): zero allowed",
    single(claims=eeb("95000.00", sanction="2021-06-15", lender=False), **SAL),
    ok({"OLD": R(Z, {"80EEB": ln("95000.00", Z, "NOT_ALLOWED", "NOT_ELIGIBLE_LENDER_80EEB", Z,
                                 steps=[["NOT_ELIGIBLE_LENDER_80EEB", Z, "95000.00", Z]])})}),
    "lender_eligible=False -> 0.00.")
add("DV-EEB-07", "80EEB is disallowed under the NEW tax regime",
    single(regime="NEW", claims=eeb("120000.00", sanction="2021-08-01"), **SAL),
    ok({"NEW": R(Z, {"80EEB": ln("120000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z)})},
       [["REGIME_CLAIMS_NOT_ALLOWED", "NEW"]]),
    "80EEB allowed in OLD only.")
add("DV-EEB-08", "80EEB DUAL regime alongside 80CCD(2)",
    dual({"salary": "1000000.00"}, {"salary": "1000000.00"},
         claims=merge(eeb("120000.00", sanction="2020-11-10"), amt("80CCD_2", "50000.00")),
         context={"salary_basic_da": "1000000.00", "employer_type": "OTHER"}),
    ok({"NEW": R("50000.00", {"80CCD_2": ln("50000.00", "50000.00", "ALLOWED"),
                              "80EEB": ln("120000.00", Z, "NOT_ALLOWED", "REGIME_NOT_ALLOWED", Z)}),
        "OLD": R("170000.00", {"80CCD_2": ln("50000.00", "50000.00", "ALLOWED"),
                               "80EEB": ln("120000.00", "120000.00", "ALLOWED")})},
       [["REGIME_CLAIMS_NOT_ALLOWED", "NEW"]], dtype="DUAL"),
    "NEW: 50000 (80CCD_2 only); OLD: 50000 + 120000 = 170000.")
add("DV-EEB-09", "80EEB with missing proof: allowed 100000.00, supportable 0.00",
    single(claims=eeb("100000.00", sanction="2021-01-15", proof="MISSING"), **SAL),
    ok({"OLD": R("100000.00", {"80EEB": ln("100000.00", "100000.00", "ALLOWED", sup=Z)}, sup=Z)},
       [["PROOF_MISSING", "OLD"]]),
    "Proof status affects supportable, not allowed.")
add("DV-EEB-10", "80EEB does not share 80CCE cap but participates in s.80A(2) overall limit",
    single(claims=merge(c80c(("PPF", "150000.00")), eeb("140000.00", sanction="2020-05-01")),
           salary="200000.00"),
    ok({"OLD": R("200000.00", {"80C": ln("150000.00", "150000.00", "ALLOWED"),
                               "80EEB": ln("140000.00", "140000.00", "ALLOWED")},
                 sumcaps="290000.00", red="90000.00", gti="200000.00", base="200000.00")},
       [["OVERALL_LIMIT_BINDING", "OLD"]]),
    "150000 + 140000 = 290000 > base 200000 -> reduced by 90000 to 200000.")
add("DV-EEB-11", "80EEB reduces AGTI before 80G 10% qualifying limit",
    single(claims=merge(eeb("100000.00", sanction="2021-03-01"),
                        g80(don("LIMIT_100", "120000.00"))), salary="1100000.00"),
    ok({"OLD": R("200000.00", {"80EEB": ln("100000.00", "100000.00", "ALLOWED"),
                               "80G": ln("120000.00", "100000.00", "CAPPED", "QUALIFYING_LIMIT_80G", "100000.00",
                                         workings={"adjusted_gross_total_income": "1000000.00",
                                                   "qualifying_limit": "100000.00"})})},
       [["DONEE_ELIGIBILITY_NOT_CHECKED", "OLD"]]),
    "GTI 1100000 - 80EEB 100000 = AGTI 1000000; 10% = 100000 -> total 200000.")
add("DV-EEB-12", "80EEB valid leap day 2020-02-29 inside sanction window",
    single(claims=eeb("75000.00", sanction="2020-02-29"), **SAL),
    ok({"OLD": R("75000.00", {"80EEB": ln("75000.00", "75000.00", "ALLOWED")})}),
    "2020 is leap year -> 2020-02-29 accepted inside [2019-04-01, 2023-03-31].")


def build():
    return SCEN


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "scenarios.json"), "w", encoding="utf-8") as fh:
        json.dump({"scenarios_version": "0.2.0", "pack_id": "DEDVIA_FY2526", "scenarios": build()}, fh, indent=1)
        fh.write("\n")
    print("wrote %d scenarios" % len(SCEN))
