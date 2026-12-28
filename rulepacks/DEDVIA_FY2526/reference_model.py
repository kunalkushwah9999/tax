"""DEDVIA_FY2526 reference model: Chapter VI-A deductions, milestone 1.

Python 3 standard library only.  Run with `python3 -I`; the module finds pack.json next to itself.
Status: DRAFT_UNAPPROVED.  Not CA reviewed, not filing ready.

HARD RULE 4: no legal constant lives in this file.  Every rate, limit, count and list is in pack.json
(parameters.legal / parameters.reading / parameters.product_policy / regimes / legal_lists).  The test-suite
scans this file's AST and fails on any numeric literal other than 0 and 1.

Public API:
    run(doc, pack=None, readings=None) -> envelope dict
        doc is a dict, or str / bytes holding JSON (parsed strictly).
    The envelope keys are: pack_id, pack_version, status, results, workings, warnings, scope_blocked.

ICI field paths are ASSUMED (the ICI_0_1 SPEC.md was not readable when this was written).  They live in
Engine._body_fields / Engine.validate only, see SPEC.md section 3.
"""
import decimal
import json
import os
import re
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
PACK_PATH = os.path.join(_HERE, "pack.json")

REGIME_ORDER = ("NEW", "OLD")
CG_BUCKETS = ("STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "VDA_115BBH")
WINNINGS_KEY = "WINNINGS_115BB"
AGE_CATEGORIES = ("BELOW_60", "SENIOR", "SUPER_SENIOR")
SENIOR_CATEGORIES = ("SENIOR", "SUPER_SENIOR")
PROOF_VALUES = ("HAVE", "MISSING", "UNKNOWN")
ZERO = Decimal(0)
_MISSING = object()


def load_pack(path=None):
    with open(path or PACK_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh, parse_float=Decimal)


# ----------------------------------------------------------------------------------------------
# strict JSON parsing helpers
# ----------------------------------------------------------------------------------------------
class _ParseError(Exception):
    def __init__(self, code):
        Exception.__init__(self, code)
        self.code = code


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise _ParseError("INPUT_DUPLICATE_KEY")
        out[key] = value
    return out


def _bad_float(_text):
    raise _ParseError("INPUT_FLOAT_NOT_ALLOWED")


def _bad_const(_name):
    raise _ParseError("INPUT_NONFINITE_NUMBER")


# ----------------------------------------------------------------------------------------------
# parameters
# ----------------------------------------------------------------------------------------------
class _MissingParameterError(Exception):
    def __init__(self, param_id):
        super().__init__(param_id)
        self.param_id = param_id


class Params(object):
    def __init__(self, pack, readings=None):
        self.pack = pack
        params = pack.get("parameters", {})
        self.legal = params.get("legal", {})
        self.policy_tab = params.get("product_policy", {})
        self.reading_tab = params.get("reading", {})
        self.legal_lists = pack.get("legal_lists", {})
        self.readings = dict(readings or {})

    def money(self, pid):
        if pid not in self.legal:
            raise _MissingParameterError(pid)
        return Decimal(self.legal[pid]["value"])

    def rate(self, pid):
        if pid not in self.legal:
            raise _MissingParameterError(pid)
        return Decimal(self.legal[pid]["value"])

    def integer(self, pid):
        if pid not in self.legal:
            raise _MissingParameterError(pid)
        return int(self.legal[pid]["value"])

    def policy(self, pid):
        if pid not in self.policy_tab:
            raise _MissingParameterError(pid)
        return self.policy_tab[pid]["value"]

    def reading(self, rid):
        if rid not in self.reading_tab:
            raise _MissingParameterError(rid)
        return self.readings.get(rid, self.reading_tab[rid]["default"])

    def legal_list(self, lid):
        if lid not in self.legal_lists:
            raise _MissingParameterError(lid)
        return self.legal_lists[lid]


# ----------------------------------------------------------------------------------------------
# tiny schema DSL
# ----------------------------------------------------------------------------------------------
def S_obj(fields, extra=False, unknown_code="INPUT_UNKNOWN_FIELD"):
    return ("obj", fields, extra, unknown_code)


def S_list(item):
    return ("list", item)


def S_enum(values):
    return ("enum", tuple(values))


def S_int(lo, source, pid):
    return ("int", lo, source, pid)


MONEY = ("money", False)
MONEY_SIGNED = ("money", True)
DATE_STR = ("date",)
BOOL = ("bool",)
STR = ("str",)


def REQ(schema):
    return (schema, True, None)


def OPT(schema, default=None):
    return (schema, False, default)


PROOF = OPT(S_enum(PROOF_VALUES), "UNKNOWN")


class Engine(object):
    def __init__(self, pack, readings=None):
        self.pack = pack
        self.P = Params(pack, readings)
        self._init_missing_param = None
        self.max_errors = 1
        try:
            places = self.P.policy("PP_MONEY_PLACES")
            self.unit = Decimal(1).scaleb(-places)
            self.rounding = getattr(decimal, self.P.policy("PP_ROUNDING_MODE"))
            self.money_re = re.compile(r"-?(0|[1-9][0-9]*)\.[0-9]{%d}" % places)
            self.max_errors = self.P.policy("PP_MAX_REPORTED_ERRORS")
        except _MissingParameterError as exc:
            self._init_missing_param = exc.param_id
            self.unit = ZERO
            self.rounding = decimal.ROUND_DOWN
            self.money_re = re.compile(r"$^")
        self.date_re = re.compile(pack.get("formats", {}).get("date", r"\A([0-9]{4})-([0-9]{2})-([0-9]{2})\Z"))
        self.vocab = pack["vocab"]
        self.order_ids = [s["id"] for s in pack["sections"]]
        self.section_index = dict((s["id"], s) for s in pack["sections"])
        self.unsupported = pack["unsupported_sections"]

    # ------------------------------------------------------------------ money helpers
    def q(self, value):
        return value.quantize(self.unit, rounding=self.rounding)

    def fmt(self, value):
        value = self.q(value)
        if value == ZERO:
            value = abs(value)
        return format(value, "f")

    @staticmethod
    def total(values):
        return sum(values, ZERO)

    # ------------------------------------------------------------------ strict input parsing
    def parse_json(self, data):
        limit = self.P.policy("PP_MAX_INPUT_BYTES")
        try:
            raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        except (UnicodeError, TypeError, ValueError):
            return None, [("INPUT_BAD_JSON", "$")]
        if len(raw) > limit:
            return None, [("INPUT_TOO_LARGE", "$")]
        try:
            obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                             parse_float=_bad_float, parse_constant=_bad_const)
        except _ParseError as exc:
            return None, [(exc.code, "$")]
        except RecursionError:
            return None, [("INPUT_TOO_DEEP", "$")]
        except (ValueError, UnicodeError):
            return None, [("INPUT_BAD_JSON", "$")]
        return obj, None

    # ------------------------------------------------------------------ schema validation
    def _v(self, schema, value, path, errs):
        kind = schema[0]
        if kind == "money":
            return self._v_money(value, schema[1], path, errs)
        if kind == "date":
            return self._v_date(value, path, errs)
        if kind == "bool":
            if value is True or value is False:
                return value
            errs.append(("INPUT_TYPE", path))
            return None
        if kind == "str":
            if (not isinstance(value, str) or len(value) > self.P.policy("PP_MAX_STRING_LENGTH")
                    or not value.isprintable()):
                errs.append(("INPUT_STRING_INVALID", path))
                return None
            return value
        if kind == "enum":
            if not isinstance(value, str):
                errs.append(("INPUT_TYPE", path))
                return None
            if value not in schema[1]:
                errs.append(("INPUT_ENUM", path))
                return None
            return value
        if kind == "int":
            _tag, low, source, pid = schema
            if type(value) is not int:
                errs.append(("INPUT_TYPE", path))
                return None
            hi = self.P.policy(pid) if source == "policy" else self.P.integer(pid)
            if value < low or value > hi:
                errs.append(("INPUT_INT_RANGE", path))
                return None
            return value
        if kind == "list":
            if not isinstance(value, list):
                errs.append(("INPUT_TYPE", path))
                return None
            if len(value) > self.P.policy("PP_MAX_LIST_ITEMS"):
                errs.append(("INPUT_LIST_TOO_LONG", path))
                return None
            return [self._v(schema[1], item, "%s[%s]" % (path, index), errs)
                    for index, item in enumerate(value)]
        if kind == "obj":
            return self._v_obj(schema, value, path, errs)
        raise ValueError("bad schema")

    def _v_money(self, value, signed, path, errs):
        if not isinstance(value, str):
            errs.append(("INPUT_MONEY_NOT_STRING", path))
            return None
        if not self.money_re.fullmatch(value):
            errs.append(("INPUT_MONEY_FORMAT", path))
            return None
        negative = value.startswith("-")
        int_part = value.lstrip("-").split(".")[0]
        if len(int_part) > self.P.policy("PP_MAX_MONEY_INT_DIGITS"):
            errs.append(("INPUT_MONEY_TOO_LARGE", path))
            return None
        number = Decimal(value)
        if negative and number == ZERO:
            errs.append(("INPUT_MONEY_NEGATIVE_ZERO", path))
            return None
        if negative and not signed:
            errs.append(("INPUT_MONEY_NEGATIVE", path))
            return None
        return number

    @staticmethod
    def _parse_date_yyyymmdd(value, date_re, P):
        if not isinstance(value, str):
            return None, "INPUT_TYPE"
        match = date_re.fullmatch(value)
        if match is None:
            return None, "INPUT_DATE_FORMAT"
        y_str, m_str, d_str = match.groups()
        month_days = P.legal_list("MONTH_MAX_DAYS")
        if m_str not in month_days:
            return None, "INPUT_DATE_FORMAT"
        year = int(y_str)
        day = int(d_str)
        max_day = month_days[m_str]
        if m_str == P.policy("PP_MONTH_FEB"):
            mod4 = P.policy("PP_LEAP_MOD_4")
            mod100 = P.policy("PP_LEAP_MOD_100")
            mod400 = P.policy("PP_LEAP_MOD_400")
            is_leap = (year % mod4 == 0 and year % mod100 != 0) or (year % mod400 == 0)
            if not is_leap:
                max_day = P.policy("PP_FEB_NORMAL_DAYS")
        if day < 1 or day > max_day:
            return None, "INPUT_DATE_FORMAT"
        return int(y_str + m_str + d_str), None

    def _v_date(self, value, path, errs):
        parsed, err_code = self._parse_date_yyyymmdd(value, self.date_re, self.P)
        if parsed is None:
            errs.append((err_code, path))
            return None
        return value

    def _v_obj(self, schema, value, path, errs):
        _tag, fields, extra, unknown_code = schema
        if not isinstance(value, dict):
            errs.append(("INPUT_NOT_OBJECT", path))
            return None
        out = {}
        if not extra:
            for key in value:
                if key not in fields:
                    errs.append((unknown_code, "%s.%s" % (path, key)))
        for key, (sub, required, default) in fields.items():
            if key in value:
                out[key] = self._v(sub, value[key], "%s.%s" % (path, key), errs)
            elif required:
                errs.append(("INPUT_MISSING_FIELD", "%s.%s" % (path, key)))
                out[key] = None
            else:
                out[key] = default
        return out

    # ------------------------------------------------------------------ document schema (ICI paths ASSUMED)
    def _body_fields(self):
        capital = S_obj(dict((b, REQ(MONEY)) for b in CG_BUCKETS), extra=False,
                        unknown_code="ICI_UNKNOWN_CAPITAL_GAIN_BUCKET")
        special = S_obj({WINNINGS_KEY: REQ(MONEY)}, extra=False, unknown_code="ICI_UNKNOWN_SPECIAL_RATE_ITEM")
        return {
            "salary": REQ(S_obj({"net": REQ(MONEY)}, extra=True)),
            "house_property": REQ(S_obj({"net": REQ(MONEY_SIGNED)}, extra=True)),
            "business_profession": REQ(S_obj({"net": REQ(MONEY_SIGNED), "speculative_net": REQ(MONEY_SIGNED)},
                                             extra=True)),
            "capital_gains": REQ(capital),
            "other_sources": REQ(S_obj({"ordinary": REQ(MONEY), "special": REQ(special)}, extra=True)),
        }

    def _bucket_schema(self, flag):
        return S_obj({
            "premium": OPT(MONEY, ZERO),
            "premium_cash": OPT(MONEY, ZERO),
            "preventive_checkup": OPT(MONEY, ZERO),
            "medical_expenditure": OPT(MONEY, ZERO),
            flag: REQ(BOOL),
            "proof": PROOF,
        })

    def _claims_schema(self):
        item_types = sorted(self.pack["item_types"])
        classes = sorted(self.pack["donation_classes"])
        modes = S_enum(("CASH", "NON_CASH"))
        levels = S_enum(("NORMAL", "SEVERE"))
        details = {"transaction_ref": OPT(STR), "ifsc": OPT(STR)}
        donation = dict(details)
        donation.update({"cls": REQ(S_enum(classes)), "amount": REQ(MONEY), "mode": REQ(modes),
                         "donee_pan": OPT(STR), "proof": PROOF})
        political = dict(details)
        political.update({"amount": REQ(MONEY), "mode": REQ(modes), "party_name": OPT(STR),
                          "party_pan": OPT(STR), "proof": PROOF})
        one_amount = S_obj({"amount": REQ(MONEY), "proof": PROOF})
        schema = {
            "80C": OPT(S_obj({"items": REQ(S_list(S_obj({"type": REQ(S_enum(item_types)),
                                                         "amount": REQ(MONEY)}))), "proof": PROOF})),
            "80CCC": OPT(one_amount),
            "80CCD_1": OPT(S_obj({"amount": REQ(MONEY), "basis": REQ(S_enum(("EMPLOYEE", "SELF_EMPLOYED"))),
                                  "proof": PROOF})),
            "80CCD_1B": OPT(one_amount),
            "80CCD_2": OPT(one_amount),
            "80D": OPT(S_obj({"self_family": OPT(self._bucket_schema("spouse_senior")),
                              "parents": OPT(self._bucket_schema("any_parent_senior"))})),
            "80DD": OPT(S_obj({"disability": REQ(levels), "certificate_held": REQ(BOOL),
                               "dependant_claims_80U": REQ(BOOL), "expenditure_incurred": REQ(BOOL),
                               "proof": PROOF})),
            "80DDB": OPT(S_obj({"expenditure": REQ(MONEY), "reimbursement": OPT(MONEY, ZERO),
                                "patient_senior": REQ(BOOL), "specified_disease": REQ(BOOL),
                                "prescription_held": REQ(BOOL), "proof": PROOF})),
            "80E": OPT(S_obj({"interest_paid": REQ(MONEY),
                              "deduction_year_index": REQ(S_int(1, "policy", "PP_MAX_SMALL_INT")),
                              "lender_eligible": REQ(BOOL), "higher_education": REQ(BOOL), "proof": PROOF})),
            "80EEB": OPT(S_obj({"interest_paid": REQ(MONEY), "loan_sanction_date": REQ(DATE_STR),
                                "lender_eligible": REQ(BOOL), "electric_vehicle": REQ(BOOL), "proof": PROOF})),
            "80G": OPT(S_obj({"donations": REQ(S_list(S_obj(donation)))})),
            "80GG": OPT(S_obj({"rent_paid": REQ(MONEY),
                               "months_rented": REQ(S_int(1, "legal", "L_80GG_MAX_MONTHS")),
                               "hra_received": REQ(BOOL), "owns_residence_at_place": REQ(BOOL),
                               "other_house_self_occupied": REQ(BOOL), "form_10ba_filed": REQ(BOOL),
                               "proof": PROOF})),
            "80GGC": OPT(S_obj({"contributions": REQ(S_list(S_obj(political)))})),
            "80TTA": OPT(S_obj({"interest_income": REQ(MONEY), "proof": PROOF})),
            "80TTB": OPT(S_obj({"interest_income": REQ(MONEY), "proof": PROOF})),
            "80U": OPT(S_obj({"disability": REQ(levels), "certificate_held": REQ(BOOL), "proof": PROOF})),
        }
        for key in self.unsupported:
            schema[key] = OPT(S_obj({"amount": REQ(MONEY), "description": OPT(STR), "proof": PROOF}))
        return schema

    def validate(self, doc):
        """Return (normalised, errors).  errors is a list of (code, path)."""
        if not isinstance(doc, dict):
            return None, [("INPUT_NOT_OBJECT", "$")]
        early = []
        version = doc.get("ici_version", _MISSING)
        if version is _MISSING:
            early.append(("INPUT_MISSING_FIELD", "$.ici_version"))
        elif version != self.pack["ici_version"]:
            early.append(("ICI_VERSION_UNSUPPORTED", "$.ici_version"))
        year = doc.get("assessment_year", _MISSING)
        if year is _MISSING:
            early.append(("INPUT_MISSING_FIELD", "$.assessment_year"))
        elif year != self.pack["period"]["assessment_year"]:
            early.append(("PERIOD_MISMATCH", "$.assessment_year"))
        dtype = doc.get("document_type", _MISSING)
        if dtype is _MISSING:
            early.append(("INPUT_MISSING_FIELD", "$.document_type"))
        elif dtype != "SINGLE" and dtype != "DUAL":
            early.append(("INPUT_ENUM", "$.document_type"))
        if early:
            return None, early

        errs = []
        top = {
            "taxpayer": REQ(S_obj({"age_category": REQ(S_enum(AGE_CATEGORIES)),
                                   "residency": OPT(STR), "kind": OPT(STR)}, extra=True)),
            "chapter_via": REQ(S_obj({
                "claims": REQ(S_obj(self._claims_schema())),
                "context": OPT(S_obj({"salary_basic_da": OPT(MONEY),
                                      "employer_type": OPT(S_enum(("CENTRAL_STATE_GOVT", "OTHER")))}), {}),
            })),
        }
        if dtype == "SINGLE":
            fields = dict(top)
            fields["regime"] = REQ(S_enum(REGIME_ORDER))
            fields.update(self._body_fields())
            if "by_regime" in doc:
                errs.append(("INPUT_CONFLICTING_FIELDS", "$.by_regime"))
        else:
            fields = dict(top)
            body = S_obj(self._body_fields(), extra=True)
            fields["by_regime"] = REQ(S_obj(dict((r, REQ(body)) for r in REGIME_ORDER)))
            if "regime" in doc:
                errs.append(("INPUT_CONFLICTING_FIELDS", "$.regime"))
        norm = self._v(S_obj(fields, extra=True), doc, "$", errs)
        if errs:
            return None, errs

        bodies = {}
        if dtype == "SINGLE":
            bodies[norm["regime"]] = self._body_of(norm)
        else:
            for regime in REGIME_ORDER:
                bodies[regime] = self._body_of(norm["by_regime"][regime])
        out = {
            "doc_type": dtype,
            "age": norm["taxpayer"]["age_category"],
            "residency": norm["taxpayer"].get("residency"),
            "kind": norm["taxpayer"].get("kind"),
            "bodies": bodies,
            "claims": norm["chapter_via"]["claims"],
            "context": norm["chapter_via"]["context"],
        }
        post = self._post_checks(out)
        if post:
            return None, post
        return out, []

    @staticmethod
    def _body_of(x):
        return {
            "salary": x["salary"]["net"],
            "hp": x["house_property"]["net"],
            "bp": x["business_profession"]["net"],
            "bps": x["business_profession"]["speculative_net"],
            "cg": x["capital_gains"],
            "other_ord": x["other_sources"]["ordinary"],
            "win": x["other_sources"]["special"][WINNINGS_KEY],
        }

    def _post_checks(self, norm):
        errs = []
        for regime, body in sorted(norm["bodies"].items()):
            base = "$" if norm["doc_type"] == "SINGLE" else "$.by_regime.%s" % regime
            for key, path in (("hp", "house_property.net"), ("bp", "business_profession.net"),
                              ("bps", "business_profession.speculative_net")):
                if body[key] < ZERO:
                    errs.append(("SET_OFF_REQUIRED", "%s.%s" % (base, path)))
        if norm["residency"] is not None and norm["residency"] != "RESIDENT":
            errs.append(("NON_RESIDENT_UNSUPPORTED", "$.taxpayer.residency"))
        if norm["kind"] is not None and norm["kind"] != "INDIVIDUAL":
            errs.append(("NON_INDIVIDUAL_UNSUPPORTED", "$.taxpayer.kind"))
        claims, context = norm["claims"], norm["context"]
        ccd1, ccd2 = claims.get("80CCD_1"), claims.get("80CCD_2")
        need_salary = ((ccd1 is not None and ccd1["basis"] == "EMPLOYEE" and ccd1["amount"] > ZERO)
                       or (ccd2 is not None and ccd2["amount"] > ZERO))
        if need_salary and context.get("salary_basic_da") is None:
            errs.append(("INPUT_MISSING_FIELD", "$.chapter_via.context.salary_basic_da"))
        if ccd2 is not None and ccd2["amount"] > ZERO and context.get("employer_type") is None:
            errs.append(("INPUT_MISSING_FIELD", "$.chapter_via.context.employer_type"))
        for key in sorted(self.unsupported):
            claim = claims.get(key)
            if claim is None or claim["amount"] <= ZERO:
                continue
            for regime in norm["bodies"]:
                if key in self.pack["regimes"][regime]["allowed_sections"]:
                    errs.append(("SECTION_NOT_SUPPORTED_M1", "$.chapter_via.claims.%s" % key))
                    break
        return errs

    # ------------------------------------------------------------------ line primitives
    @staticmethod
    def blank(lid):
        return {"id": lid, "claimed": ZERO, "amount": ZERO, "steps": [], "proof": "NOT_APPLICABLE",
                "missing": {}, "details": {}, "types": [], "flags": []}

    def new_line(self, lid, claimed, proof):
        line = self.blank(lid)
        line["claimed"] = claimed
        line["amount"] = claimed
        if claimed != ZERO:
            line["proof"] = proof
        return line

    def reduce(self, line, code, new_amount, limit=None, rate=None):
        if new_amount < line["amount"]:
            line["steps"].append({"code": code, "limit": limit, "rate": rate,
                                  "before": line["amount"], "after": new_amount})
            line["amount"] = new_amount

    def cap(self, line, code, limit):
        limit = self.q(limit)
        self.reduce(line, code, limit, limit=limit)

    def zero_out(self, line, code):
        self.reduce(line, code, ZERO, limit=ZERO)

    @staticmethod
    def gate(line, key, env, engine):
        if key in env["allowed"]:
            return True
        engine.zero_out(line, "REGIME_NOT_ALLOWED")
        return False

    @staticmethod
    def combine_proof(proofs, claimed):
        if claimed == ZERO or not proofs:
            return "NOT_APPLICABLE"
        if all(p == "HAVE" for p in proofs):
            return "HAVE"
        if any(p == "MISSING" for p in proofs):
            return "MISSING"
        return "UNKNOWN"

    @staticmethod
    def blank_text(value):
        return value is None or not value.strip()

    def missing_details(self, entries, political):
        pan_re = re.compile(self.pack["formats"]["pan"])
        ifsc_re = re.compile(self.pack["formats"]["ifsc"])
        pan_key = "party_pan" if political else "donee_pan"
        out = {}

        def bump(key):
            out[key] = out.get(key, 0) + 1

        for entry in entries:
            if entry["amount"] == ZERO:
                continue
            pan = entry.get(pan_key)
            if self.blank_text(pan):
                bump(pan_key)
            elif not pan_re.fullmatch(pan.strip()):
                bump(pan_key + "_invalid")
            if political and self.blank_text(entry.get("party_name")):
                bump("party_name")
            if entry["mode"] != "CASH":
                if self.blank_text(entry.get("transaction_ref")):
                    bump("transaction_ref")
                ifsc = entry.get("ifsc")
                if self.blank_text(ifsc):
                    bump("ifsc")
                elif not ifsc_re.fullmatch(ifsc.strip()):
                    bump("ifsc_invalid")
        return dict(sorted(out.items()))

    # ------------------------------------------------------------------ section handlers
    def h_80c(self, c, env):
        line = self.new_line("80C", self.total(i["amount"] for i in c["items"]), c["proof"])
        line["types"] = sorted(set(i["type"] for i in c["items"] if i["amount"] > ZERO))
        if self.gate(line, "80C", env, self):
            self.cap(line, "SECTION_CAP_80C", self.P.money("L_80C_CAP"))
        return line

    def h_80ccc(self, c, env):
        line = self.new_line("80CCC", c["amount"], c["proof"])
        if self.gate(line, "80CCC", env, self):
            self.cap(line, "SECTION_CAP_80CCC", self.P.money("L_80CCC_CAP"))
        return line

    def h_80ccd_1(self, c, env):
        line = self.new_line("80CCD_1", c["amount"], c["proof"])
        if self.gate(line, "80CCD_1", env, self):
            if c["basis"] == "EMPLOYEE":
                self.cap(line, "RATE_OF_SALARY_80CCD1",
                         self.P.rate("L_80CCD1_EMPLOYEE_RATE") * env["sal"])
            else:
                basis = env["gti"] if self.P.reading("RD-05") == "GTI" else env["base"]
                self.cap(line, "RATE_OF_GTI_80CCD1", self.P.rate("L_80CCD1_SELF_EMPLOYED_RATE") * basis)
        return line

    def h_80ccd_1b(self, c, env):
        line = self.new_line("80CCD_1B", c["amount"], c["proof"])
        if self.gate(line, "80CCD_1B", env, self):
            self.cap(line, "SECTION_CAP_80CCD1B", self.P.money("L_80CCD1B_CAP"))
        return line

    def h_80ccd_2(self, c, env):
        line = self.new_line("80CCD_2", c["amount"], c["proof"])
        if self.gate(line, "80CCD_2", env, self):
            rate_id = self.pack["regimes"][env["regime"]]["rate_80CCD2"][env["emp"]]
            self.cap(line, "RATE_OF_SALARY_80CCD2", self.P.rate(rate_id) * env["sal"])
        return line

    def apply_combined_cap(self, lines):
        limit = self.q(self.P.money("L_80CCE_COMBINED_CAP"))
        left = limit
        for lid in ("80C", "80CCC", "80CCD_1"):
            line = lines[lid]
            self.cap(line, "COMBINED_CAP_80CCE", left)
            left -= line["amount"]
        return limit

    def _preventive_survivors(self, mode, rows, aggregate):
        prev = [r[0] for r in rows]
        if mode == "OPTIMAL":
            head = [max(ZERO, lim - sub) for _prev, sub, lim in rows]
            useful = [min(prev[0], head[0]), min(prev[1], head[1])]
            first0 = min(useful[0], aggregate)
            first1 = min(useful[1], aggregate - first0)
            rest = aggregate - first0 - first1
            extra0 = min(prev[0] - first0, rest)
            extra1 = min(prev[1] - first1, rest - extra0)
            return [first0 + extra0, first1 + extra1]
        order = (0, 1) if mode == "SELF_FAMILY_FIRST" else (1, 0)
        surv = [ZERO, ZERO]
        left = aggregate
        for i in order:
            take = min(prev[i], left)
            surv[i] = take
            left -= take
        return surv

    def h_80d(self, c, env):
        buckets = (("80D_SELF_FAMILY", "self_family", "SELF_FAMILY", "spouse_senior"),
                   ("80D_PARENTS", "parents", "PARENTS", "any_parent_senior"))
        lines = {}
        rows = []
        live = []
        for lid, key, tag, flag in buckets:
            b = None if c is None else c.get(key)
            if b is None:
                lines[lid] = self.blank(lid)
                rows.append((ZERO, ZERO, ZERO))
                live.append(None)
                continue
            claimed = b["premium"] + b["premium_cash"] + b["preventive_checkup"] + b["medical_expenditure"]
            line = self.new_line(lid, claimed, b["proof"])
            lines[lid] = line
            if "80D" not in env["allowed"]:
                self.zero_out(line, "REGIME_NOT_ALLOWED")
                rows.append((ZERO, ZERO, ZERO))
                live.append(None)
                continue
            senior = (env["age"] in SENIOR_CATEGORIES or b[flag]) if tag == "SELF_FAMILY" else b[flag]
            limit = self.q(self.P.money("L_80D_%s_%s" % (tag, "SENIOR" if senior else "BASE")))
            if b["premium_cash"] > ZERO:
                self.reduce(line, "CASH_PREMIUM_NOT_ALLOWED_80D", line["amount"] - b["premium_cash"])
            med = b["medical_expenditure"]
            if med > ZERO and not senior:
                self.reduce(line, "MEDICAL_EXPENDITURE_NEEDS_SENIOR_80D", line["amount"] - med)
                med = ZERO
            if med > ZERO and b["premium"] > ZERO:
                line["flags"].append("MEDICAL_AND_PREMIUM")
            subtotal = b["premium"] + med
            rows.append((b["preventive_checkup"], subtotal, limit))
            live.append((b, tag, limit, senior, subtotal))
        aggregate = self.q(self.P.money("L_80D_PREVENTIVE_AGGREGATE"))
        surv = self._preventive_survivors(self.P.reading("RD-04"), rows, aggregate)
        for index, (lid, key, tag, flag) in enumerate(buckets):
            info = live[index]
            if info is None:
                continue
            b, tag, limit, senior, subtotal = info
            line = lines[lid]
            dropped = b["preventive_checkup"] - surv[index]
            if dropped > ZERO:
                self.reduce(line, "PREVENTIVE_AGGREGATE_CAP_80D", line["amount"] - dropped, limit=aggregate)
            self.cap(line, "BUCKET_CAP_80D_" + tag, limit)
            kept_prev = min(surv[index], max(ZERO, line["amount"] - subtotal))
            line["details"] = {"bucket_limit": limit, "senior_limit_applies": senior,
                               "preventive_kept": kept_prev}
        return lines

    def h_80dd(self, c, env):
        line = self.new_line("80DD", self.P.money("L_80DD_%s" % c["disability"]), c["proof"])
        if self.gate(line, "80DD", env, self):
            if not c["certificate_held"]:
                self.zero_out(line, "NOT_ELIGIBLE_CERTIFICATE")
            elif c["dependant_claims_80U"]:
                self.zero_out(line, "NOT_ELIGIBLE_DEPENDANT_CLAIMS_80U")
            elif not c["expenditure_incurred"]:
                self.zero_out(line, "NOT_ELIGIBLE_NO_EXPENDITURE")
        return line

    def h_80ddb(self, c, env):
        line = self.new_line("80DDB", c["expenditure"], c["proof"])
        if self.gate(line, "80DDB", env, self):
            if not c["specified_disease"]:
                self.zero_out(line, "NOT_ELIGIBLE_NOT_SPECIFIED_DISEASE")
            elif not c["prescription_held"]:
                self.zero_out(line, "NOT_ELIGIBLE_NO_PRESCRIPTION")
            else:
                if c["reimbursement"] > ZERO:
                    self.reduce(line, "NET_OF_REIMBURSEMENT_80DDB",
                                max(ZERO, c["expenditure"] - c["reimbursement"]))
                limit = self.P.money("L_80DDB_SENIOR" if c["patient_senior"] else "L_80DDB_BELOW_SENIOR")
                self.cap(line, "CAP_80DDB", limit)
        return line

    def h_80e(self, c, env):
        line = self.new_line("80E", c["interest_paid"], c["proof"])
        if self.gate(line, "80E", env, self):
            if not c["lender_eligible"]:
                self.zero_out(line, "NOT_ELIGIBLE_LENDER")
            elif not c["higher_education"]:
                self.zero_out(line, "NOT_ELIGIBLE_NOT_HIGHER_EDUCATION")
            elif c["deduction_year_index"] > self.P.integer("L_80E_MAX_ASSESSMENT_YEARS"):
                self.zero_out(line, "WINDOW_EXPIRED_80E")
        return line

    def h_80eeb(self, c, env):
        line = self.new_line("80EEB", c["interest_paid"], c["proof"])
        if self.gate(line, "80EEB", env, self):
            start_dt = self.P.integer("L_80EEB_SANCTION_START_YYYYMMDD")
            end_dt = self.P.integer("L_80EEB_SANCTION_END_YYYYMMDD")
            sanction_dt = int(c["loan_sanction_date"].replace("-", ""))
            if not c["electric_vehicle"]:
                self.zero_out(line, "NOT_ELIGIBLE_NOT_ELECTRIC_VEHICLE_80EEB")
            elif not c["lender_eligible"]:
                self.zero_out(line, "NOT_ELIGIBLE_LENDER_80EEB")
            elif sanction_dt < start_dt or sanction_dt > end_dt:
                self.zero_out(line, "SANCTION_OUTSIDE_WINDOW_80EEB")
            else:
                self.cap(line, "CAP_80EEB", self.P.money("L_80EEB_CAP"))
            line["details"] = {
                "loan_sanction_date": c["loan_sanction_date"],
                "lender_eligible": c["lender_eligible"],
                "electric_vehicle": c["electric_vehicle"],
            }
        return line

    def h_80ggc(self, c, env):
        entries = c["contributions"]
        claimed = self.total(e["amount"] for e in entries)
        line = self.new_line("80GGC", claimed, self.combine_proof([e["proof"] for e in entries], claimed))
        line["missing"] = self.missing_details(entries, True)
        if self.gate(line, "80GGC", env, self):
            limit = self.P.money("L_80GGC_CASH_LIMIT")
            kept = self.total(e["amount"] for e in entries if not (e["mode"] == "CASH" and e["amount"] > limit))
            self.reduce(line, "CASH_NOT_ALLOWED_80GGC", kept)
        return line

    def h_tt(self, key, c, env):
        line = self.new_line(key, c["interest_income"], c["proof"])
        if self.gate(line, key, env, self):
            rule = self.P.legal_list("AGE_RULES")[key]
            if env["age"] not in rule["allowed_age_categories"]:
                self.zero_out(line, "NOT_ELIGIBLE_AGE_" + key)
            else:
                self.cap(line, "CAP_" + key, self.P.money("L_%s_CAP" % key))
        return line

    def h_80u(self, c, env):
        line = self.new_line("80U", self.P.money("L_80U_%s" % c["disability"]), c["proof"])
        if self.gate(line, "80U", env, self):
            if not c["certificate_held"]:
                self.zero_out(line, "NOT_ELIGIBLE_CERTIFICATE")
        return line

    def h_80gg(self, c, env, income):
        line = self.new_line("80GG", c["rent_paid"], c["proof"])
        line["details"] = {"adjusted_total_income": income}
        if self.gate(line, "80GG", env, self):
            if c["hra_received"]:
                self.zero_out(line, "NOT_ELIGIBLE_HRA_RECEIVED")
            elif c["owns_residence_at_place"]:
                self.zero_out(line, "NOT_ELIGIBLE_OWNS_RESIDENCE")
            elif c["other_house_self_occupied"]:
                self.zero_out(line, "NOT_ELIGIBLE_OTHER_HOUSE_SELF_OCCUPIED")
            elif not c["form_10ba_filed"]:
                self.zero_out(line, "NOT_ELIGIBLE_FORM_10BA_MISSING")
            else:
                self.cap(line, "CAP_80GG_MONTHLY", self.P.money("L_80GG_MONTHLY_CAP") * c["months_rented"])
                self.cap(line, "CAP_80GG_RATE_OF_ADJ_INCOME", self.P.rate("L_80GG_RATE_OF_ADJ_INCOME") * income)
                rent_less = max(ZERO, c["rent_paid"] - self.q(self.P.rate("L_80GG_RENT_LESS_RATE") * income))
                self.cap(line, "CAP_80GG_RENT_LESS_RATE", rent_less)
        return line

    def h_80g(self, c, env, agti):
        entries = c["donations"]
        claimed = self.total(e["amount"] for e in entries)
        line = self.new_line("80G", claimed, self.combine_proof([e["proof"] for e in entries], claimed))
        line["missing"] = self.missing_details(entries, False)
        classes = self.pack["donation_classes"]
        line["details"] = {"adjusted_gross_total_income": agti}
        if not self.gate(line, "80G", env, self):
            return line
        cash_limit = self.P.money("L_80G_CASH_LIMIT")
        eligible = dict((k, ZERO) for k in classes)
        for e in entries:
            if e["mode"] == "CASH" and e["amount"] > cash_limit:
                continue
            eligible[e["cls"]] += e["amount"]
        self.reduce(line, "CASH_ABOVE_LIMIT_80G", self.total(eligible.values()))
        qualifying = self.q(self.P.rate("L_80G_QUALIFYING_RATE") * agti)
        limited = [k for k in sorted(classes) if classes[k]["limited"]]
        full_first = self.P.reading("RD-03") == "HUNDRED_FIRST"
        limited.sort(key=lambda k: self.P.rate(classes[k]["rate_param"]), reverse=full_first)
        used = dict(eligible)
        left = qualifying
        for k in limited:
            used[k] = min(eligible[k], left)
            left -= used[k]
        self.reduce(line, "QUALIFYING_LIMIT_80G", self.total(used.values()), limit=qualifying)
        deduction = self.total(self.q(self.P.rate(classes[k]["rate_param"]) * used[k]) for k in sorted(classes))
        self.reduce(line, "RATE_HALF_80G", deduction, rate=self.P.rate("L_80G_RATE_HALF"))
        line["details"]["qualifying_limit"] = qualifying
        return line

    # ------------------------------------------------------------------ one regime
    def regime_core(self, regime, body, norm, claims):
        P = self.P
        buckets = dict(body["cg"])
        buckets[WINNINGS_KEY] = body["win"]
        excluded = set(P.legal_list("SPECIAL_RATE_BUCKETS_EXCLUDED")["value"])
        if P.reading("RD-01") == "VDA_EXCLUDED":
            excluded |= set(P.reading_tab["RD-01"]["affected_buckets"])
        gti = (body["salary"] + body["hp"] + body["bp"] + body["bps"] + body["other_ord"]
               + self.total(buckets.values()))
        special = self.total(v for k, v in buckets.items() if k in excluded)
        base = max(ZERO, gti - special)
        context = norm["context"]
        env = {
            "regime": regime, "age": norm["age"], "gti": gti, "base": base, "special": special,
            "sal": context.get("salary_basic_da") or ZERO,
            "emp": context.get("employer_type") or "OTHER",
            "allowed": set(self.pack["regimes"][regime]["allowed_sections"]),
        }
        lines = {}
        for lid, fn in (("80C", self.h_80c), ("80CCC", self.h_80ccc), ("80CCD_1", self.h_80ccd_1),
                        ("80CCD_1B", self.h_80ccd_1b), ("80CCD_2", self.h_80ccd_2)):
            c = claims.get(lid)
            lines[lid] = self.blank(lid) if c is None else fn(c, env)
        combined_limit = self.apply_combined_cap(lines)
        lines.update(self.h_80d(claims.get("80D"), env))
        for lid, fn in (("80DD", self.h_80dd), ("80DDB", self.h_80ddb), ("80E", self.h_80e),
                        ("80EEB", self.h_80eeb), ("80GGC", self.h_80ggc),
                        ("80TTA", lambda c, e: self.h_tt("80TTA", c, e)),
                        ("80TTB", lambda c, e: self.h_tt("80TTB", c, e)), ("80U", self.h_80u)):
            c = claims.get(lid)
            lines[lid] = self.blank(lid) if c is None else fn(c, env)
        others = self.total(line["amount"] for line in lines.values())
        gg_claim, g_claim = claims.get("80GG"), claims.get("80G")

        def gg_line(income):
            return self.blank("80GG") if gg_claim is None else self.h_80gg(gg_claim, env, income)

        def g_line(agti):
            return self.blank("80G") if g_claim is None else self.h_80g(g_claim, env, agti)

        if P.reading("RD-02") == "80GG_FIRST":
            lines["80GG"] = gg_line(max(ZERO, base - others))
            lines["80G"] = g_line(max(ZERO, base - others - lines["80GG"]["amount"]))
            evaluation = ["80GG", "80G"]
        else:
            lines["80G"] = g_line(max(ZERO, base - others))
            lines["80GG"] = gg_line(max(ZERO, base - others - lines["80G"]["amount"]))
            evaluation = ["80G", "80GG"]
        extra = []
        for key in sorted(self.unsupported):
            claim = claims.get(key)
            if claim is None or claim["amount"] <= ZERO or key in env["allowed"]:
                continue
            line = self.new_line(key, claim["amount"], claim["proof"])
            self.zero_out(line, "REGIME_NOT_ALLOWED")
            lines[key] = line
            extra.append(key)
        order = self.order_ids + extra
        total_sum = self.total(lines[k]["amount"] for k in order)
        chapter = min(total_sum, base)
        return {
            "regime": regime, "gti": gti, "special": special, "base": base, "lines": lines, "order": order,
            "sum": total_sum, "chapter": chapter, "reduction": total_sum - chapter,
            "claimed_total": self.total(lines[k]["claimed"] for k in order),
            "combined_limit": combined_limit, "excluded": sorted(excluded), "evaluation": ["80C", "80CCC", "80CCD_1", "80CCD_1B", "80CCD_2",
                                                              "80D", "80DD", "80DDB", "80E", "80GGC",
                                                              "80TTA", "80TTB", "80U"] + evaluation,
        }

    # ------------------------------------------------------------------ proof filtering
    @staticmethod
    def filter_claims(claims):
        out = {}
        for key, c in claims.items():
            if c is None:
                out[key] = None
            elif key == "80D":
                kept = {}
                for bucket in ("self_family", "parents"):
                    b = c.get(bucket)
                    kept[bucket] = b if (b is not None and b["proof"] == "HAVE") else None
                out[key] = kept if any(v is not None for v in kept.values()) else None
            elif key == "80G":
                rows = [d for d in c["donations"] if d["proof"] == "HAVE"]
                out[key] = {"donations": rows} if rows else None
            elif key == "80GGC":
                rows = [d for d in c["contributions"] if d["proof"] == "HAVE"]
                out[key] = {"contributions": rows} if rows else None
            else:
                out[key] = c if c["proof"] == "HAVE" else None
        return out

    # ------------------------------------------------------------------ emission
    def _plain(self, value):
        if isinstance(value, Decimal):
            return self.fmt(value)
        if isinstance(value, dict):
            return dict((k, self._plain(v)) for k, v in value.items())
        return value

    def emit_line(self, line, supportable, regime):
        lid = line["id"]
        if lid in self.section_index:
            reg = self.section_index[lid]
        else:
            reg = {"label": self.unsupported[lid]["label"], "citations": self.unsupported[lid]["citations"],
                   "proof_hint": "Document proving the claim."}
        if line["claimed"] == ZERO:
            status = "NOT_CLAIMED"
        elif line["amount"] == ZERO:
            status = "NOT_ALLOWED"
        elif line["amount"] < line["claimed"]:
            status = "CAPPED"
        else:
            status = "ALLOWED"
        steps = [{"code": s["code"], "limit": None if s["limit"] is None else self.fmt(s["limit"]),
                  "rate": None if s["rate"] is None else self.fmt(s["rate"]),
                  "before": self.fmt(s["before"]), "after": self.fmt(s["after"])} for s in line["steps"]]
        last = line["steps"][-1] if line["steps"] else None
        hint = reg["proof_hint"]
        if lid == "80C" and line["types"]:
            hint = " | ".join("%s: %s" % (t, self.pack["item_types"][t]) for t in line["types"])
        citations = list(reg["citations"])
        if any(s["code"] == "REGIME_NOT_ALLOWED" for s in line["steps"]):
            citations += [c for c in self.pack["regimes"][regime]["citations"] if c not in citations]
        return {
            "id": lid,
            "label": reg["label"],
            "claimed": self.fmt(line["claimed"]),
            "allowed": self.fmt(line["amount"]),
            "supportable": self.fmt(supportable),
            "line_status": status,
            "cap_applied": None if last is None or last["limit"] is None else self.fmt(last["limit"]),
            "cap_reason": None if last is None else last["code"],
            "cap_reason_text": None if last is None else self.vocab["reason_codes"][last["code"]],
            "cap_steps": steps,
            "proof_status": line["proof"],
            "proof_hint": hint,
            "missing_details": dict(line["missing"]),
            "citation_ids": citations,
            "workings": self._plain(line["details"]),
        }

    def warning(self, code, regime, section=None, **extra):
        entry = self.vocab["warning_codes"][code]
        out = {"code": code, "severity": entry["severity"], "regime": regime, "section": section,
               "message": entry["message"]}
        out.update(extra)
        return out

    def regime_warnings(self, core, alts):
        regime = core["regime"]
        lines = core["lines"]
        out = []
        lost = self.total(lines[k]["claimed"] for k in core["order"]
                          if any(s["code"] == "REGIME_NOT_ALLOWED" for s in lines[k]["steps"]))
        if lost > ZERO:
            out.append(self.warning("REGIME_CLAIMS_NOT_ALLOWED", regime, claimed_amount=self.fmt(lost)))
        for key in core["order"]:
            line = lines[key]
            if line["claimed"] == ZERO:
                continue
            if any(s["code"] == "REGIME_NOT_ALLOWED" for s in line["steps"]):
                continue
            if line["proof"] == "MISSING":
                out.append(self.warning("PROOF_MISSING", regime, key))
            elif line["proof"] == "UNKNOWN":
                out.append(self.warning("PROOF_UNKNOWN", regime, key))
            if line["missing"]:
                out.append(self.warning("DONATION_DETAILS_MISSING", regime, key, missing=dict(line["missing"])))
            if key == "80C":
                if "LIFE_INSURANCE_PREMIUM" in line["types"] or "ULIP" in line["types"]:
                    out.append(self.warning("LIFE_INSURANCE_RULE_NOT_CHECKED", regime, key))
                if "TUITION_FEES" in line["types"]:
                    out.append(self.warning("TUITION_FEES_RULE_NOT_CHECKED", regime, key))
            if key == "80G" and line["amount"] > ZERO:
                out.append(self.warning("DONEE_ELIGIBILITY_NOT_CHECKED", regime, key))
            if "MEDICAL_AND_PREMIUM" in line["flags"]:
                out.append(self.warning("MEDICAL_EXPENDITURE_INSURANCE_CHECK", regime, key))
        if lines["80CCD_1"]["amount"] > ZERO and lines["80CCD_1B"]["amount"] > ZERO:
            out.append(self.warning("NPS_SAME_RUPEE_CHECK", regime, "80CCD_1B"))
        if core["reduction"] > ZERO:
            out.append(self.warning("OVERALL_LIMIT_BINDING", regime, reduction=self.fmt(core["reduction"]),
                                    deduction_base=self.fmt(core["base"])))
        for alt in alts:
            out.append(self.warning(alt["warning_code"], regime, reading_id=alt["reading_id"],
                                    default_total=self.fmt(alt["default_total"]),
                                    alternative_total=self.fmt(alt["alternative_total"])))
        return out

    def alternatives(self, regime, body, norm, core):
        alts = []
        tab = self.P.reading_tab
        for rid in sorted(tab):
            current = self.P.reading(rid)
            other = tab[rid]["alternative"] if current == tab[rid]["default"] else tab[rid]["default"]
            merged = dict(self.P.readings)
            merged[rid] = other
            alt_core = Engine(self.pack, merged).regime_core(regime, body, norm, norm["claims"])
            if alt_core["chapter"] != core["chapter"]:
                alts.append({
                    "reading_id": rid, "name": tab[rid]["name"], "warning_code": tab[rid]["warning_code"],
                    "default": current, "alternative": other,
                    "default_total": core["chapter"], "alternative_total": alt_core["chapter"],
                    "difference": alt_core["chapter"] - core["chapter"],
                })
        return alts

    # ------------------------------------------------------------------ envelope
    def envelope(self, status, results, workings, warnings, blocked):
        return {"pack_id": self.pack["pack_id"], "pack_version": self.pack["pack_version"], "status": status,
                "results": results, "workings": workings, "warnings": warnings, "scope_blocked": blocked}

    def blocked(self, items):
        seen = sorted(set(items))
        limit = self.max_errors
        out = [{"code": code, "path": path, "message": self.vocab["scope_codes"].get(code, "")}
               for code, path in seen[:limit]]
        return self.envelope("SCOPE_BLOCKED", None, {}, [], out)

    def run(self, doc):
        if self._init_missing_param is not None:
            return self.blocked([("MISSING_PARAMETER", "$params." + self._init_missing_param)])
        try:
            with decimal.localcontext() as ctx:
                ctx.prec = self.P.policy("PP_DECIMAL_PRECISION")
                return self._run(doc)
        except _MissingParameterError as exc:
            return self.blocked([("MISSING_PARAMETER", "$params." + exc.param_id)])
        except Exception:
            return self.blocked([("INTERNAL_ERROR", "$")])

    def _run(self, doc):
        if isinstance(doc, (str, bytes, bytearray)):
            doc, errs = self.parse_json(doc)
            if errs:
                return self.blocked(errs)
        norm, errs = self.validate(doc)
        if errs:
            return self.blocked(errs)
        warnings = []
        if norm["residency"] is None:
            warnings.append(self.warning("RESIDENCY_ASSUMED_RESIDENT", None))
        if norm["kind"] is None:
            warnings.append(self.warning("KIND_ASSUMED_INDIVIDUAL", None))
        by_regime = {}
        work_regime = {}
        for regime in REGIME_ORDER:
            body = norm["bodies"].get(regime)
            if body is None:
                continue
            core = self.regime_core(regime, body, norm, norm["claims"])
            sup = self.regime_core(regime, body, norm, self.filter_claims(norm["claims"]))
            alts = self.alternatives(regime, body, norm, core)
            lines = [self.emit_line(core["lines"][k], sup["lines"][k]["amount"] if k in sup["lines"] else ZERO,
                                    regime) for k in core["order"]]
            by_regime[regime] = {
                "regime": regime,
                "gross_total_income": self.fmt(core["gti"]),
                "special_rate_income_excluded": self.fmt(core["special"]),
                "deduction_base": self.fmt(core["base"]),
                "lines": lines,
                "claimed_total": self.fmt(core["claimed_total"]),
                "sum_after_section_caps": self.fmt(core["sum"]),
                "overall_limit_reduction": self.fmt(core["reduction"]),
                "chapter_via_allowed": self.fmt(core["chapter"]),
                "supportable_sum_after_section_caps": self.fmt(sup["sum"]),
                "supportable_overall_limit_reduction": self.fmt(sup["reduction"]),
                "supportable_chapter_via": self.fmt(sup["chapter"]),
            }
            biggest = None
            for alt in alts:
                if biggest is None or abs(alt["difference"]) > abs(biggest["difference"]):
                    biggest = alt
            work_regime[regime] = {
                "readings_used": dict((rid, self.P.reading(rid)) for rid in sorted(self.P.reading_tab)),
                "alternatives": [self._plain(dict(a)) for a in alts],
                "alternative_total": None if biggest is None else self.fmt(biggest["alternative_total"]),
                "evaluation_order": core["evaluation"],
                "combined_cap_80CCE": self.fmt(core["combined_limit"]),
                "special_rate_buckets_excluded": core["excluded"],
            }
            warnings.extend(self.regime_warnings(core, alts))
        results = {"document_type": norm["doc_type"], "claim_flags": dict(self.pack["claim_flags"]),
                   "by_regime": by_regime}
        workings = {"parameter_period": "FY" + self.pack["period"]["financial_year"],
                    "by_regime": work_regime}
        if norm["doc_type"] == "SINGLE":
            only = sorted(by_regime)[0]
            results["chapter_via_allowed"] = by_regime[only]["chapter_via_allowed"]
            workings["alternative_total"] = work_regime[only]["alternative_total"]
        return self.envelope("CALCULATED_UNAPPROVED", results, workings, warnings, [])


# ----------------------------------------------------------------------------------------------
# module-level convenience
# ----------------------------------------------------------------------------------------------
def run(doc, pack=None, readings=None):
    return Engine(pack or load_pack(), readings).run(doc)


def _age_category_from_dob(dob, date_re, P):
    dob_num, err = Engine._parse_date_yyyymmdd(dob, date_re, P)
    if dob_num is None:
        raise ValueError("Invalid dob (%s): %r" % (err, dob))
    fy_end_year = P.policy("PP_FY_END_YEAR")
    cutoff_md = P.policy("PP_FY_CUTOFF_MONTH_DAY")
    super_cutoff = int(("%s-%s" % (fy_end_year - P.policy("PP_AGE_SUPER_SENIOR"), cutoff_md)).replace("-", ""))
    senior_cutoff = int(("%s-%s" % (fy_end_year - P.policy("PP_AGE_SENIOR"), cutoff_md)).replace("-", ""))
    if dob_num <= super_cutoff:
        return "SUPER_SENIOR"
    if dob_num <= senior_cutoff:
        return "SENIOR"
    return "BELOW_60"


def _fmt_plain(value, unit, rounding):
    d = Decimal(str(value)).quantize(unit, rounding=rounding)
    if d == ZERO:
        d = abs(d)
    return format(d, "f")


def _claims_from_by_section(by_sec, proof, age_cat, age_senior_needed):
    claims = {}
    for sec, amt_raw in by_sec.items():
        if amt_raw is None:
            continue
        amt = str(amt_raw)
        if Decimal(amt) == ZERO:
            continue
        if sec == "80C":
            claims["80C"] = {"items": [{"type": "OTHER_80C", "amount": amt}], "proof": proof}
        elif sec in ("80CCC", "80CCD_1B", "80CCD_2"):
            claims[sec] = {"amount": amt, "proof": proof}
        elif sec == "80CCD_1":
            claims["80CCD_1"] = {"amount": amt, "basis": "EMPLOYEE", "proof": proof}
        elif sec == "80D":
            claims["80D"] = {"self_family": {"premium": amt, "spouse_senior": age_senior_needed, "proof": proof}}
        elif sec == "80E":
            claims["80E"] = {"interest_paid": amt, "deduction_year_index": 1, "lender_eligible": True,
                             "higher_education": True, "proof": proof}
        elif sec == "80G":
            claims["80G"] = {"donations": [{"cls": "LIMIT_50", "amount": amt, "mode": "NON_CASH", "proof": proof}]}
        elif sec == "80GGC":
            claims["80GGC"] = {"contributions": [{"amount": amt, "mode": "NON_CASH", "proof": proof}]}
        elif sec in ("80TTA", "80TTB"):
            claims[sec] = {"interest_income": amt, "proof": proof}
        else:
            claims[sec] = {"amount": amt, "proof": proof}
    return claims


def _normalize_context(ctx_raw, default_sal):
    ctx = json.loads(json.dumps(ctx_raw), parse_float=Decimal) if isinstance(ctx_raw, dict) else {}
    if "employer_type" in ctx and ctx["employer_type"] == "PRIVATE":
        ctx["employer_type"] = "OTHER"
    if "salary_basic_da" not in ctx and default_sal is not None:
        ctx["salary_basic_da"] = default_sal
    if "employer_type" not in ctx and "salary_basic_da" in ctx:
        ctx["employer_type"] = "OTHER"
    return ctx


def _ici_block_to_body(block, unit, rounding, cg_buckets):
    heads = block["heads"]
    cg = dict((b, _fmt_plain(ZERO, unit, rounding)) for b in cg_buckets)
    for entry in heads["capital_gains"]["special"]:
        b = entry["bucket"]
        amt = entry["amount"]
        if b in cg:
            cg[b] = _fmt_plain(Decimal(cg[b]) + Decimal(amt), unit, rounding)
        else:
            cg[b] = amt
    ord_other = Decimal(heads["other_sources"]["normal_rate"]) + Decimal(heads["capital_gains"]["normal_rate"])
    os_special = {WINNINGS_KEY: _fmt_plain(ZERO, unit, rounding)}
    for entry in heads["other_sources"]["special"]:
        b = entry["bucket"]
        amt = entry["amount"]
        if b in os_special:
            os_special[b] = _fmt_plain(Decimal(os_special[b]) + Decimal(amt), unit, rounding)
        else:
            os_special[b] = amt
    return {
        "salary": {"net": heads["salary"]["net"]},
        "house_property": {"net": heads["house_property"]["net"]},
        "business_profession": dict(heads["business_profession"]),
        "capital_gains": cg,
        "other_sources": {"ordinary": _fmt_plain(ord_other, unit, rounding), "special": os_special},
    }


def _map_residency(val):
    if val in ("ROR", "RNOR"):
        return "RESIDENT"
    if val == "NR":
        return "NON_RESIDENT"
    return val


def _return_input_to_bodies_and_claims(doc, age_cat, eng, P):
    unit = eng.unit
    rounding = eng.rounding
    sal_total = sum((Decimal(emp.get("gross_salary_before_standard_deduction") or "0.00")
                     for emp in doc.get("salary_by_employer", [])), ZERO)
    sal_str = _fmt_plain(sal_total, unit, rounding)
    inter = doc.get("interest", {})
    os_in = doc.get("other_sources", {})
    sav = max(Decimal(inter.get("eligible_savings") or "0.00"), Decimal(os_in.get("interest_savings") or "0.00"))
    dep_a = Decimal(inter.get("eligible_bank_fd") or "0.00") + Decimal(inter.get("nonqualifying_deposit") or "0.00")
    dep_b = Decimal(os_in.get("interest_deposits") or "0.00")
    ord_os = (sav + max(dep_a, dep_b) + Decimal(os_in.get("interest_refund") or "0.00")
              + Decimal(os_in.get("dividends") or "0.00") + Decimal(os_in.get("family_pension") or "0.00")
              + Decimal(os_in.get("gifts_non_relative_total") or "0.00"))
    cg_zero = dict((b, _fmt_plain(ZERO, unit, rounding)) for b in CG_BUCKETS)
    body = {
        "salary": {"net": sal_str},
        "house_property": {"net": _fmt_plain(ZERO, unit, rounding)},
        "business_profession": {"net": _fmt_plain(ZERO, unit, rounding), "speculative_net": _fmt_plain(ZERO, unit, rounding)},
        "capital_gains": cg_zero,
        "other_sources": {
            "ordinary": _fmt_plain(ord_os, unit, rounding),
            "special": {WINNINGS_KEY: _fmt_plain(os_in.get("winnings") or "0.00", unit, rounding)},
        },
    }
    ded = doc.get("deductions") or {}
    cvia = ded.get("chapter_via") or {}
    proof = "HAVE" if (doc.get("fact_status") or {}).get("deductions") == "CONFIRMED" else "UNKNOWN"
    flat = dict((k, v) for k, v in ded.items() if k != "chapter_via" and v is not None)
    claims = _claims_from_by_section(flat, proof, age_cat, age_cat != "BELOW_60")
    if isinstance(cvia.get("claims"), dict):
        claims.update(json.loads(json.dumps(cvia["claims"]), parse_float=Decimal))
    context = _normalize_context(cvia.get("context"), sal_str if ("80CCD_1" in claims or "80CCD_2" in claims) else None)
    return body, claims, context


def from_return_input(return_input, pack=None):
    """Adapt RETURN_INPUT_V1 or frozen ICI_0_1 dict to DEDVIA_FY2526 input shape (pure, no file write)."""
    if not isinstance(return_input, dict):
        raise ValueError("INPUT_NOT_OBJECT: expected dict")
    cfg = pack or load_pack()
    eng = Engine(cfg)
    P = eng.P
    if return_input.get("ici_version") == cfg["ici_version"]:
        return json.loads(json.dumps(return_input), parse_float=Decimal)
    if return_input.get("ici_version") == "0.1":
        period = return_input["period"]
        tp = return_input["taxpayer"]
        age_cat = tp.get("age_category") or _age_category_from_dob(tp["dob"], eng.date_re, P)
        cg_buckets = CG_BUCKETS
        ay = period.get("assessment_year") if period.get("act") == "ITA_1961" else (period.get("tax_year") or "UNMAPPED")
        out = {
            "ici_version": cfg["ici_version"],
            "assessment_year": ay,
            "taxpayer": {
                "age_category": age_cat,
                "residency": _map_residency(tp.get("residency")),
                "kind": tp.get("type"),
            },
        }
        cvia_opt = return_input.get("chapter_via")
        if "by_regime" in return_input and "regime" not in return_input:
            out["document_type"] = "DUAL"
            out["by_regime"] = {}
            merged_sec = {}
            max_sal = None
            for reg in REGIME_ORDER:
                blk = return_input["by_regime"][reg]
                out["by_regime"][reg] = _ici_block_to_body(blk, eng.unit, eng.rounding, cg_buckets)
                sal_val = out["by_regime"][reg]["salary"]["net"]
                if max_sal is None or Decimal(sal_val) > Decimal(max_sal):
                    max_sal = sal_val
                for sk, sv in blk.get("deductions", {}).get("by_section", {}).items():
                    if sk not in merged_sec or Decimal(sv) > Decimal(merged_sec[sk]):
                        merged_sec[sk] = sv
            claims = _claims_from_by_section(merged_sec, "UNKNOWN", age_cat, age_cat != "BELOW_60")
            ctx_raw = cvia_opt.get("context") if isinstance(cvia_opt, dict) else None
            if isinstance(cvia_opt, dict) and isinstance(cvia_opt.get("claims"), dict):
                claims.update(json.loads(json.dumps(cvia_opt["claims"]), parse_float=Decimal))
            out["chapter_via"] = {"claims": claims, "context": _normalize_context(ctx_raw, max_sal)}
        else:
            out["document_type"] = "SINGLE"
            out["regime"] = return_input["regime"]
            body = _ici_block_to_body(return_input, eng.unit, eng.rounding, cg_buckets)
            out.update(body)
            by_sec = return_input.get("deductions", {}).get("by_section", {})
            claims = _claims_from_by_section(by_sec, "UNKNOWN", age_cat, age_cat != "BELOW_60")
            ctx_raw = cvia_opt.get("context") if isinstance(cvia_opt, dict) else None
            if isinstance(cvia_opt, dict) and isinstance(cvia_opt.get("claims"), dict):
                claims.update(json.loads(json.dumps(cvia_opt["claims"]), parse_float=Decimal))
            out["chapter_via"] = {"claims": claims, "context": _normalize_context(ctx_raw, body["salary"]["net"])}
        return out
    if "return_input_version" in return_input:
        period = return_input["period"]
        tp = return_input["taxpayer"]
        age_cat = _age_category_from_dob(tp["dob"], eng.date_re, P)
        body, claims, context = _return_input_to_bodies_and_claims(return_input, age_cat, eng, P)
        ay = period.get("assessment_year") if period.get("act") == "ITA_1961" else (period.get("tax_year") or "UNMAPPED")
        reg_raw = return_input["regime"]
        out = {
            "ici_version": cfg["ici_version"],
            "assessment_year": ay,
            "taxpayer": {
                "age_category": age_cat,
                "residency": _map_residency(tp.get("residency")),
                "kind": tp.get("type"),
            },
            "chapter_via": {"claims": claims, "context": context},
        }
        if reg_raw == "BOTH":
            out["document_type"] = "DUAL"
            out["by_regime"] = dict((r, json.loads(json.dumps(body), parse_float=Decimal)) for r in REGIME_ORDER)
        else:
            out["document_type"] = "SINGLE"
            out["regime"] = reg_raw
            out.update(body)
        return out
    raise ValueError("INPUT_UNSUPPORTED_CONTRACT: expected RETURN_INPUT_V1 or ICI_0_1")


def _ici_deductions_from_regime(reg_res):
    by_section = {}
    d80_sum = ZERO
    for line in reg_res["lines"]:
        lid = line["id"]
        amt = Decimal(line["allowed"])
        if amt <= ZERO:
            continue
        if lid in ("80D_SELF_FAMILY", "80D_PARENTS"):
            d80_sum += amt
        else:
            by_section[lid] = line["allowed"]
    if d80_sum > ZERO:
        by_section["80D"] = format(d80_sum, "f")
    return {
        "chapter_via_allowed": reg_res["chapter_via_allowed"],
        "by_section": by_section,
    }


def to_ici_part(result, template_ici=None, pack=None):
    """Convert a CALCULATED_UNAPPROVED DEDVIA result into a frozen ICI 0.1.0 deductions fragment or updated ICI doc."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise ValueError("RESULT_NOT_CALCULATED: cannot convert non-calculated DEDVIA result to ICI 0.1")
    by_reg = result["results"]["by_regime"]
    doc_type = result["results"]["document_type"]
    if template_ici is None:
        if doc_type == "SINGLE":
            only = sorted(by_reg)[0]
            return {"regime": only, "deductions": _ici_deductions_from_regime(by_reg[only])}
        return {
            "by_regime": dict((r, {"deductions": _ici_deductions_from_regime(by_reg[r])})
                              for r in REGIME_ORDER if r in by_reg)
        }
    if not isinstance(template_ici, dict):
        raise ValueError("INPUT_NOT_OBJECT: expected template_ici dict")
    if template_ici.get("ici_version") == "0.1":
        out = json.loads(json.dumps(template_ici), parse_float=Decimal)
        if "by_regime" in out:
            for r in REGIME_ORDER:
                if r in out["by_regime"] and r in by_reg:
                    out["by_regime"][r]["deductions"] = _ici_deductions_from_regime(by_reg[r])
        else:
            only = out.get("regime") or sorted(by_reg)[0]
            if only in by_reg:
                out["deductions"] = _ici_deductions_from_regime(by_reg[only])
        return out
    if "return_input_version" in template_ici:
        cfg = pack or load_pack()
        eng = Engine(cfg)
        tp = template_ici["taxpayer"]
        age_cat = _age_category_from_dob(tp["dob"], eng.date_re, eng.P)
        body, _c, _ctx = _return_input_to_bodies_and_claims(template_ici, age_cat, eng, eng.P)
        cr = template_ici["credits"]
        ag = (template_ici.get("exempt_income_for_rate") or {}).get("agricultural") or _fmt_plain(ZERO, eng.unit, eng.rounding)
        heads = {
            "salary": body["salary"],
            "house_property": body["house_property"],
            "business_profession": body["business_profession"],
            "capital_gains": {"normal_rate": _fmt_plain(ZERO, eng.unit, eng.rounding), "special": []},
            "other_sources": {
                "normal_rate": body["other_sources"]["ordinary"],
                "special": [] if Decimal(body["other_sources"]["special"][WINNINGS_KEY]) == ZERO
                else [{"bucket": WINNINGS_KEY, "amount": body["other_sources"]["special"][WINNINGS_KEY]}],
            },
        }
        out = {
            "ici_version": "0.1",
            "period": dict(template_ici["period"]),
            "taxpayer": {
                "type": tp["type"],
                "residency": tp["residency"],
                "dob": tp["dob"],
                "age_category": age_cat,
            },
            "credits": {
                "tds": cr["tds"] or "0.00",
                "tcs": cr["tcs"] or "0.00",
                "advance_tax": cr["advance_tax"] or "0.00",
                "self_assessment_tax": cr["self_assessment_tax"] or "0.00",
            },
        }
        set_off = {"applied": {}, "carry_forward_out": {}}
        ex = {"agricultural": ag}
        if doc_type == "SINGLE":
            only = sorted(by_reg)[0]
            out["regime"] = only
            out["heads"] = json.loads(json.dumps(heads), parse_float=Decimal)
            out["set_off"] = set_off
            out["deductions"] = _ici_deductions_from_regime(by_reg[only])
            out["exempt_income_for_rate"] = ex
        else:
            out["by_regime"] = {}
            for r in REGIME_ORDER:
                out["by_regime"][r] = {
                    "heads": json.loads(json.dumps(heads), parse_float=Decimal),
                    "set_off": json.loads(json.dumps(set_off), parse_float=Decimal),
                    "deductions": _ici_deductions_from_regime(by_reg[r]),
                    "exempt_income_for_rate": json.loads(json.dumps(ex), parse_float=Decimal),
                }
        return out
    raise ValueError("INPUT_UNSUPPORTED_CONTRACT: expected ICI_0_1 or RETURN_INPUT_V1 template")


def canonical(envelope):
    return json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def main(argv):
    args = argv[1:]
    if len(args) != 1:
        print("usage: python3 -I reference_model.py <input.json>")
        return 1
    with open(args[0], "rb") as fh:
        data = fh.read()
    print(json.dumps(run(data), indent="  ", sort_keys=False))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv))
