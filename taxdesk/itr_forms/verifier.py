#!/usr/bin/env python3
"""Second, separate implementation of the ITR form-applicability decision table (AY 2026-27).

It was written from the plain-language rule table in README.md, not by porting the Java code, and it is
organised differently (a declarative table plus a preference walk). Two programs that agree guard against
implementation slips. They CANNOT detect a wrong rule: both encode the same reading of the same sources (the AY
2026-27 portal pages and notified forms as read by an automated tool, plus secondary summaries). Rule errors are
only caught by the independent reviewer expectations in reviewer_cases_v1.json, which are blank and unapproved.
Nothing here is tax advice, a CA opinion or a filing.
"""
from __future__ import annotations

UNKNOWN = "UNKNOWN"
PERIOD = "FY2025-26-AY2026-27"
FORMS = ("ITR-1", "ITR-2", "ITR-3", "ITR-4")

YES_NO = ("YES", "NO")
DOMAIN = {  # every fact also accepts UNKNOWN
    "individual": YES_NO,
    "residency": ("ROR", "RNOR", "NON_RESIDENT"),
    "income_above_50_lakh": YES_NO,
    "business_profession": ("NONE", "PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER"),
    "capital_gains": ("NONE", "LTCG_112A_WITHIN_LIMIT", "OTHER"),
    "losses_carried": YES_NO,
    "house_property": ("NONE", "ONE", "TWO", "MORE_THAN_TWO"),
    "agricultural_income": ("NONE", "UP_TO_5000", "ABOVE_5000"),
    "winnings": YES_NO,
    "virtual_digital_assets": YES_NO,
    "foreign_assets": YES_NO,
    "foreign_income": YES_NO,
    "foreign_tax_relief": YES_NO,
    "director": YES_NO,
    "unlisted_equity": YES_NO,
    "esop_deferred_tax": YES_NO,
    "tds_194n": YES_NO,
}

# What each form tolerates, per fact. A fact that a form does not list does not matter to that form.
_SIMPLE_FORM_COMMON = {
    "individual": {"YES"},
    "residency": {"ROR"},
    "income_above_50_lakh": {"NO"},
    "capital_gains": {"NONE", "LTCG_112A_WITHIN_LIMIT"},
    "losses_carried": {"NO"},
    "house_property": {"NONE", "ONE", "TWO"},
    "agricultural_income": {"NONE", "UP_TO_5000"},
    "winnings": {"NO"},
    "virtual_digital_assets": {"NO"},
    "foreign_assets": {"NO"},
    "foreign_income": {"NO"},
    "foreign_tax_relief": {"NO"},
    "director": {"NO"},
    "unlisted_equity": {"NO"},
    "esop_deferred_tax": {"NO"},
}
TOLERATES = {
    # Section 194N is a bar for ITR-1 only: neither the notified ITR-4 form nor the portal overview lists it for ITR-4.
    "ITR-1": dict(_SIMPLE_FORM_COMMON, business_profession={"NONE"}, tds_194n={"NO"}),
    "ITR-4": dict(_SIMPLE_FORM_COMMON, business_profession={"PRESUMPTIVE_ONLY"}),
    "ITR-2": {"individual": {"YES"}, "business_profession": {"NONE"}},
    "ITR-3": {"individual": {"YES"}, "business_profession": {"PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER"}},
}
# Simpler form first, then the broader form that can always take over once individual and business are settled.
# ---- ITR scope answers against form declarations -------------------------------------------------------------
# For each ITR scope question and each answer, the declared form facts that CONTRADICT that answer. Written as
# "what would contradict it", the opposite way round from the engine, so the two are not a copy of each other.
#   ("any", {fact: values})  the answer is contradicted when ANY listed fact holds one of its values
#   ("all", {fact: values})  the answer is contradicted when EVERY listed fact holds one of its values
# A fact that is UNKNOWN never holds any value, so UNKNOWN never contradicts anything. A scope answer other than
# YES or NO contradicts nothing. Questions that are not listed have no counterpart in the form declarations.
_INCOME_IS_PRESENT = {
    "business_profession": {"PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER"},
    "capital_gains": {"LTCG_112A_WITHIN_LIMIT", "OTHER"},
    "house_property": {"ONE", "TWO", "MORE_THAN_TWO"},
    "agricultural_income": {"UP_TO_5000", "ABOVE_5000"},
    "winnings": {"YES"},
    "virtual_digital_assets": {"YES"},
    "foreign_income": {"YES"},
}
SCOPE_CONTRADICTIONS = (
    ("individual", {"NO": ("any", {"individual": {"YES"}}), "YES": ("all", {"individual": {"NO"}})}),
    ("ordinary_resident", {"NO": ("any", {"residency": {"ROR"}}), "YES": ("all", {"residency": {"RNOR", "NON_RESIDENT"}})}),
    ("business_or_profession", {"NO": ("any", {"business_profession": {"PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER"}}),
                                "YES": ("all", {"business_profession": {"NONE"}})}),
    ("capital_gains", {"NO": ("any", {"capital_gains": {"LTCG_112A_WITHIN_LIMIT", "OTHER"}, "virtual_digital_assets": {"YES"}}),
                       "YES": ("all", {"capital_gains": {"NONE"}, "virtual_digital_assets": {"NO"}})}),
    ("house_property", {"NO": ("any", {"house_property": {"ONE", "TWO", "MORE_THAN_TWO"}}), "YES": ("all", {"house_property": {"NONE"}})}),
    ("agricultural_income", {"NO": ("any", {"agricultural_income": {"UP_TO_5000", "ABOVE_5000"}}),
                             "YES": ("all", {"agricultural_income": {"NONE"}})}),
    ("directorship_or_unlisted_shares", {"NO": ("any", {"director": {"YES"}, "unlisted_equity": {"YES"}}),
                                         "YES": ("all", {"director": {"NO"}, "unlisted_equity": {"NO"}})}),
    ("loss_adjustment", {"NO": ("any", {"losses_carried": {"YES"}})}),
    ("foreign_income_or_assets", {"NO": ("any", {"foreign_assets": {"YES"}, "foreign_income": {"YES"}, "foreign_tax_relief": {"YES"}})}),
    ("special_rate_or_other_income", {"NO": ("any", {"winnings": {"YES"}, "virtual_digital_assets": {"YES"}})}),
    ("salary_and_ordinary_interest_only", {"YES": ("any", _INCOME_IS_PRESENT)}),
)
SCOPE_QUESTIONS = (
    "individual", "ordinary_resident", "adult_under_60_throughout_fy", "salary_and_ordinary_interest_only", "business_or_profession",
    "capital_gains", "house_property", "foreign_income_or_assets", "agricultural_income", "special_rate_or_other_income",
    "loss_adjustment", "directorship_or_unlisted_shares", "audit_or_certification", "notice_or_dispute",
)


def scope_conflicts(answers: dict, facts: dict) -> list:
    """Contradictions between ITR scope answers and form declarations, as [{scope_question, scope_answer, form_facts}]."""
    found = []
    for question, by_answer in SCOPE_CONTRADICTIONS:
        answer = answers.get(question)
        if answer not in by_answer:
            continue
        mode, condition = by_answer[answer]
        holding = {fact: facts[fact] for fact, values in condition.items() if facts[fact] in values}
        if mode == "any" and holding:
            deciding = holding
        elif mode == "all" and len(holding) == len(condition):
            deciding = holding
        else:
            continue
        found.append({"scope_question": question, "scope_answer": answer, "form_facts": dict(deciding)})
    return found


PREFERENCE = {"NON_BUSINESS": ("ITR-1", "ITR-2"), "BUSINESS": ("ITR-4", "ITR-3")}


class Rejected(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def validate(facts) -> dict:
    """Same strictness as the service: exact key set, string values, listed values only."""
    if not isinstance(facts, dict) or set(facts) != set(DOMAIN):
        raise Rejected("FORM_FACTS_REQUIRED")
    for key, allowed in DOMAIN.items():
        value = facts[key]
        if not isinstance(value, str) or (value != UNKNOWN and value not in allowed):
            raise Rejected("FORM_FACT_VALUE_INVALID")
    return dict(facts)


def _verdict(form: str, facts: dict) -> dict:
    per_fact = {}
    for fact, tolerated in TOLERATES[form].items():
        value = facts[fact]
        per_fact[fact] = "UNKNOWN" if value == UNKNOWN else ("PASS" if value in tolerated else "FAIL")
    blocking = {f for f, r in per_fact.items() if r == "FAIL"}
    missing = {f for f, r in per_fact.items() if r == "UNKNOWN"}
    status = "NOT_ELIGIBLE" if blocking else ("UNDETERMINED" if missing else "ELIGIBLE")
    return {"status": status, "results": per_fact, "blocking": blocking, "missing": missing if status == "UNDETERMINED" else set()}


def evaluate(facts: dict) -> dict:
    facts = validate(facts)
    if facts["individual"] == "NO":
        forms = {f: {"status": "NOT_ASSESSED", "results": {}, "blocking": set(), "missing": set()} for f in FORMS}
        return {"path": "OUT_OF_SCOPE", "forms": forms,
                "suggestion": {"status": "OUT_OF_SCOPE_NOT_INDIVIDUAL", "form": None, "needs": set()},
                "starter": "NOT_DETERMINED"}
    forms = {f: _verdict(f, facts) for f in FORMS}
    business = facts["business_profession"]
    path = "UNDETERMINED" if business == UNKNOWN else ("NON_BUSINESS" if business == "NONE" else "BUSINESS")
    if path == "UNDETERMINED":
        needs = {"business_profession"} | ({"individual"} if facts["individual"] == UNKNOWN else set())
        suggestion = {"status": "NEEDS_INFORMATION", "form": None, "needs": needs}
    else:
        suggestion = None
        for form in PREFERENCE[path]:
            state = forms[form]["status"]
            if state == "ELIGIBLE":
                suggestion = {"status": "SUGGESTED_PENDING_REVIEW", "form": form, "needs": set()}
                break
            if state == "UNDETERMINED":
                suggestion = {"status": "NEEDS_INFORMATION", "form": None, "needs": set(forms[form]["missing"])}
                break
        if suggestion is None:  # unreachable with this table; kept so a table edit cannot silently suggest nothing
            raise AssertionError("no preference matched")
    chosen = suggestion["form"]
    simple_scope = (chosen == "ITR-1" and facts["house_property"] == "NONE" and facts["capital_gains"] == "NONE"
                    and facts["agricultural_income"] == "NONE")
    starter = ("NOT_DETERMINED" if chosen is None
               else "POSSIBLY_WITHIN_STARTER_PREPARATION_SCOPE" if simple_scope else "OUTSIDE_STARTER_PREPARATION_SCOPE")
    return {"path": path, "forms": forms, "suggestion": suggestion, "starter": starter}


def normalise_service_output(output: dict) -> dict:
    """Maps the service JSON onto the shape returned by evaluate() so the two can be compared exactly."""
    forms = {}
    for row in output["forms"]:
        forms[row["form"]] = {
            "status": row["status"],
            "results": {rule["fact"]: rule["result"] for rule in row["rules"]},
            "blocking": set(row["blocking_facts"]),
            "missing": set(row["missing_facts"]),
        }
    suggestion = output["suggestion"]
    return {"path": output["path"], "forms": forms,
            "suggestion": {"status": suggestion["status"], "form": suggestion["form"], "needs": set(suggestion["needs_information"])},
            "starter": output["starter_pack"]["status"]}


def describe_difference(left: dict, right: dict) -> str:
    parts = []
    for key in ("path", "starter", "suggestion"):
        if left[key] != right[key]:
            parts.append(f"{key}: {left[key]!r} != {right[key]!r}")
    for form in FORMS:
        for key in ("status", "results", "blocking", "missing"):
            if left["forms"][form][key] != right["forms"][form][key]:
                parts.append(f"{form}.{key}: {left['forms'][form][key]!r} != {right['forms'][form][key]!r}")
    return "; ".join(parts) or "no difference"
