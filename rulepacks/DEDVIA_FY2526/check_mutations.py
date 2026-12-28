"""Mutation check for DEDVIA_FY2526.   Run:  python3 -I check_mutations.py            (all mutations)
                                          python3 -I check_mutations.py --check    (only verify each patch applies once)
                                          python3 -I check_mutations.py M07 M21    (selected ids)

Each mutation is a deliberate bug (off-by-one, wrong rate, swapped regime, missing rounding, float, flipped sign,
dropped warning, ...).  The pack is copied to a temporary folder, ONE patch is applied (it must match exactly once),
and `python3 -I test_pack.py -f` runs there.  A mutation is KILLED when the suite fails (or times out).
Survivors are printed honestly with the reason, never hidden.  Exit code 0 only if every mutation was killed
and the baseline (unmutated copy) passes.
"""
import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "reference_model.py"
PACK = "pack.json"
SOURCES = "sources.json"

# (id, kind, file, old, new)
MUTATIONS = [
    # ---- strict input parsing --------------------------------------------------------------
    ("M01", "accept duplicate JSON keys", MODEL, "        if key in out:\n            raise _ParseError(\"INPUT_DUPLICATE_KEY\")",
     "        if False:\n            raise _ParseError(\"INPUT_DUPLICATE_KEY\")"),
    ("M02", "accept NaN / Infinity", MODEL, "    raise _ParseError(\"INPUT_NONFINITE_NUMBER\")", "    return None"),
    ("M03", "accept floats", MODEL, "    raise _ParseError(\"INPUT_FLOAT_NOT_ALLOWED\")", "    return 0"),
    ("M04", "money regex not anchored (match instead of fullmatch)", MODEL, "if not self.money_re.fullmatch(value):",
     "if not self.money_re.match(value):"),
    ("M05", "negative zero accepted", MODEL, "if negative and number == ZERO:", "if False:"),
    ("M06", "money digit limit off by one (>= instead of >)", MODEL,
     "if len(int_part) > self.P.policy(\"PP_MAX_MONEY_INT_DIGITS\"):", "if len(int_part) >= self.P.policy(\"PP_MAX_MONEY_INT_DIGITS\"):"),
    ("M07", "bool accepted as int", MODEL, "            if type(value) is not int:", "            if not isinstance(value, int):"),
    ("M08", "unknown claim fields ignored", MODEL, "                if key not in fields:", "                if False:"),
    ("M09", "claims block no longer strict", MODEL, "\"claims\": REQ(S_obj(self._claims_schema())),",
     "\"claims\": REQ(S_obj(self._claims_schema(), extra=True)),"),
    ("M10", "negative heads not refused (SET_OFF_REQUIRED dropped)", MODEL, "                if body[key] < ZERO:", "                if False:"),
    ("M11", "period not checked", MODEL, "        elif year != self.pack[\"period\"][\"assessment_year\"]:", "        elif False:"),
    ("M12", "list limit off by one (>= instead of >)", MODEL,
     "if len(value) > self.P.policy(\"PP_MAX_LIST_ITEMS\"):", "if len(value) >= self.P.policy(\"PP_MAX_LIST_ITEMS\"):"),
    ("M13", "by_regime in a SINGLE document tolerated", MODEL, "            if \"by_regime\" in doc:", "            if False:"),
    ("M14", "missing employer type not detected", MODEL,
     "if ccd2 is not None and ccd2[\"amount\"] > ZERO and context.get(\"employer_type\") is None:", "if False:"),
    ("M15", "unsupported sections never block", MODEL,
     "                if key in self.pack[\"regimes\"][regime][\"allowed_sections\"]:\n                    errs.append((\"SECTION_NOT_SUPPORTED_M1\"",
     "                if False:\n                    errs.append((\"SECTION_NOT_SUPPORTED_M1\""),
    ("M16", "error list not truncated", MODEL, "for code, path in seen[:limit]]", "for code, path in seen]"),
    ("M17", "unexpected exception escapes run()", MODEL, "        except Exception:\n            return self.blocked([(\"INTERNAL_ERROR\", \"$\")])",
     "        except KeyboardInterrupt:\n            return self.blocked([(\"INTERNAL_ERROR\", \"$\")])"),
    # ---- regime handling ---------------------------------------------------------------------
    ("M18", "regime tables swapped", MODEL, "\"allowed\": set(self.pack[\"regimes\"][regime][\"allowed_sections\"]),",
     "\"allowed\": set(self.pack[\"regimes\"][\"OLD\" if regime == \"NEW\" else \"NEW\"][\"allowed_sections\"]),"),
    ("M19", "regime gate flipped", MODEL, "        if key in env[\"allowed\"]:\n            return True", "        if key not in env[\"allowed\"]:\n            return True"),
    ("M20", "80CCD(2) rate ignores employer type", MODEL, "[\"rate_80CCD2\"][env[\"emp\"]]", "[\"rate_80CCD2\"][\"OTHER\"]"),
    # ---- 80C / 80CCE / 80CCD -------------------------------------------------------------------
    ("M21", "combined cap not consumed (no decrement)", MODEL, "            left -= line[\"amount\"]\n        return limit",
     "            left -= ZERO\n        return limit"),
    ("M22", "combined cap allocated in reverse order", MODEL, "for lid in (\"80C\", \"80CCC\", \"80CCD_1\"):", "for lid in (\"80CCD_1\", \"80CCC\", \"80C\"):"),
    ("M23", "combined cap sign flipped", MODEL, "            left -= line[\"amount\"]\n        return limit", "            left += line[\"amount\"]\n        return limit"),
    ("M24", "80CCD(1) basis test inverted", MODEL, "if c[\"basis\"] == \"EMPLOYEE\":", "if c[\"basis\"] != \"EMPLOYEE\":"),
    ("M25", "80CCD(1) self-employed base reading inverted", MODEL, "basis = env[\"gti\"] if self.P.reading(\"RD-05\") == \"GTI\" else env[\"base\"]",
     "basis = env[\"gti\"] if self.P.reading(\"RD-05\") != \"GTI\" else env[\"base\"]"),
    # ---- 80D -------------------------------------------------------------------------------------
    ("M26", "80D self-family senior needs age AND spouse flag", MODEL, "senior = (env[\"age\"] in SENIOR_CATEGORIES or b[flag]) if tag",
     "senior = (env[\"age\"] in SENIOR_CATEGORIES and b[flag]) if tag"),
    ("M27", "80D limit base/senior swapped", MODEL, "\"SENIOR\" if senior else \"BASE\"", "\"BASE\" if senior else \"SENIOR\""),
    ("M28", "80D cash premium kept", MODEL, "            if b[\"premium_cash\"] > ZERO:", "            if False:"),
    ("M29", "80D medical expenditure allowed for non-seniors", MODEL, "            if med > ZERO and not senior:", "            if med > ZERO and senior:"),
    ("M30", "80D preventive aggregate never applied", MODEL, "            dropped = b[\"preventive_checkup\"] - surv[index]", "            dropped = ZERO"),
    ("M31", "80D optimal allocation uses limit + subtotal", MODEL, "head = [max(ZERO, lim - sub) for _prev, sub, lim in rows]",
     "head = [max(ZERO, lim + sub) for _prev, sub, lim in rows]"),
    ("M32", "80D fixed-order allocation reversed", MODEL, "order = (0, 1) if mode == \"SELF_FAMILY_FIRST\" else (1, 0)",
     "order = (1, 0) if mode == \"SELF_FAMILY_FIRST\" else (0, 1)"),
    # ---- 80DD / 80DDB / 80E / 80GGC / 80TT --------------------------------------------------------------
    ("M33", "80DD allowed although the dependant claims 80U", MODEL, "            elif c[\"dependant_claims_80U\"]:", "            elif False:"),
    ("M34", "80DDB reimbursement added instead of deducted", MODEL, "max(ZERO, c[\"expenditure\"] - c[\"reimbursement\"])",
     "max(ZERO, c[\"expenditure\"] + c[\"reimbursement\"])"),
    ("M35", "80DDB senior / non-senior caps swapped", MODEL, "\"L_80DDB_SENIOR\" if c[\"patient_senior\"] else \"L_80DDB_BELOW_SENIOR\"",
     "\"L_80DDB_BELOW_SENIOR\" if c[\"patient_senior\"] else \"L_80DDB_SENIOR\""),
    ("M36", "80E window off by one (>= instead of >)", MODEL, "c[\"deduction_year_index\"] > self.P.integer(\"L_80E_MAX_ASSESSMENT_YEARS\")",
     "c[\"deduction_year_index\"] >= self.P.integer(\"L_80E_MAX_ASSESSMENT_YEARS\")"),
    ("M37", "80GGC cash contributions allowed", MODEL, "if not (e[\"mode\"] == \"CASH\" and e[\"amount\"] > limit))", "if not (e[\"mode\"] == \"NON_CASH\" and e[\"amount\"] > limit))"),
    ("M38", "80TTA/80TTB age rule inverted", MODEL, "            if env[\"age\"] not in rule[\"allowed_age_categories\"]:", "            if env[\"age\"] in rule[\"allowed_age_categories\"]:"),
    # ---- 80GG / 80G -----------------------------------------------------------------------------------
    ("M39", "80GG monthly limit ignores months rented", MODEL, "self.P.money(\"L_80GG_MONTHLY_CAP\") * c[\"months_rented\"]",
     "self.P.money(\"L_80GG_MONTHLY_CAP\") * Decimal(1)"),
    ("M40", "80GG rent minus 10% becomes rent plus 10%", MODEL, "max(ZERO, c[\"rent_paid\"] - self.q(self.P.rate(\"L_80GG_RENT_LESS_RATE\") * income))",
     "max(ZERO, c[\"rent_paid\"] + self.q(self.P.rate(\"L_80GG_RENT_LESS_RATE\") * income))"),
    ("M41", "80GG HRA test dropped", MODEL, "            if c[\"hra_received\"]:", "            if False:"),
    ("M42", "80G cash limit off by one (>= instead of >)", MODEL, "if e[\"mode\"] == \"CASH\" and e[\"amount\"] > cash_limit:",
     "if e[\"mode\"] == \"CASH\" and e[\"amount\"] >= cash_limit:"),
    ("M43", "80G qualifying-limit allocation reversed", MODEL, "limited.sort(key=lambda k: self.P.rate(classes[k][\"rate_param\"]), reverse=full_first)",
     "limited.sort(key=lambda k: self.P.rate(classes[k][\"rate_param\"]), reverse=not full_first)"),
    ("M44", "80G income base ignores 80GG", MODEL, "lines[\"80G\"] = g_line(max(ZERO, base - others - lines[\"80GG\"][\"amount\"]))",
     "lines[\"80G\"] = g_line(max(ZERO, base - others))"),
    ("M45", "80GG income base ignores other deductions", MODEL, "lines[\"80GG\"] = gg_line(max(ZERO, base - others))\n            lines[\"80G\"]",
     "lines[\"80GG\"] = gg_line(base)\n            lines[\"80G\"]"),
    ("M46", "RD-02 order test inverted", MODEL, "if P.reading(\"RD-02\") == \"80GG_FIRST\":", "if P.reading(\"RD-02\") != \"80GG_FIRST\":"),
    ("M47", "80G half-rate step dropped", MODEL, "        self.reduce(line, \"RATE_HALF_80G\", deduction, rate=self.P.rate(\"L_80G_RATE_HALF\"))", "        pass"),
    # ---- overall limit / base ------------------------------------------------------------------------
    ("M48", "overall limit uses max instead of min", MODEL, "chapter = min(total_sum, base)", "chapter = max(total_sum, base)"),
    ("M49", "base adds special-rate income instead of removing it", MODEL, "base = max(ZERO, gti - special)", "base = max(ZERO, gti + special)"),
    ("M50", "special-rate test inverted", MODEL, "special = self.total(v for k, v in buckets.items() if k in excluded)",
     "special = self.total(v for k, v in buckets.items() if k not in excluded)"),
    ("M51", "RD-01 test inverted", MODEL, "if P.reading(\"RD-01\") == \"VDA_EXCLUDED\":", "if P.reading(\"RD-01\") != \"VDA_EXCLUDED\":"),
    ("M52", "winnings left out of GTI", MODEL, "        buckets[WINNINGS_KEY] = body[\"win\"]", "        buckets[WINNINGS_KEY] = ZERO"),
    # ---- supportable / alternatives / warnings -------------------------------------------------------
    ("M53", "supportable filter inverted (80D buckets)", MODEL, "kept[bucket] = b if (b is not None and b[\"proof\"] == \"HAVE\") else None",
     "kept[bucket] = b if (b is not None and b[\"proof\"] != \"HAVE\") else None"),
    ("M54", "supportable filter inverted (80G rows)", MODEL, "rows = [d for d in c[\"donations\"] if d[\"proof\"] == \"HAVE\"]",
     "rows = [d for d in c[\"donations\"] if d[\"proof\"] != \"HAVE\"]"),
    ("M55", "supportable run uses unfiltered claims", MODEL, "sup = self.regime_core(regime, body, norm, self.filter_claims(norm[\"claims\"]))",
     "sup = self.regime_core(regime, body, norm, norm[\"claims\"])"),
    ("M56", "alternative comparison inverted", MODEL, "            if alt_core[\"chapter\"] != core[\"chapter\"]:", "            if alt_core[\"chapter\"] == core[\"chapter\"]:"),
    ("M57", "alternative of a non-default reading is not the default", MODEL,
     "other = tab[rid][\"alternative\"] if current == tab[rid][\"default\"] else tab[rid][\"default\"]",
     "other = tab[rid][\"alternative\"]"),
    ("M58", "warning dropped: overall limit binding", MODEL, "        if core[\"reduction\"] > ZERO:", "        if False:"),
    ("M59", "warning dropped: claims lost to the regime", MODEL, "        if lost > ZERO:", "        if False:"),
    ("M60", "warning wrong: NPS same-rupee uses OR", MODEL,
     "if lines[\"80CCD_1\"][\"amount\"] > ZERO and lines[\"80CCD_1B\"][\"amount\"] > ZERO:",
     "if lines[\"80CCD_1\"][\"amount\"] > ZERO or lines[\"80CCD_1B\"][\"amount\"] > ZERO:"),
    ("M61", "warning dropped: proof missing", MODEL, "            if line[\"proof\"] == \"MISSING\":", "            if line[\"proof\"] == \"HAVE\":"),
    ("M62", "warning dropped: donation details", MODEL, "            if line[\"missing\"]:", "            if False:"),
    # ---- numbers and money format -----------------------------------------------------------------------
    ("M63", "money output loses trailing zeros", MODEL, "        return format(value, \"f\")", "        return format(value.normalize(), \"f\")"),
    ("M64", "rounding removed from quantize", MODEL, "        return value.quantize(self.unit, rounding=self.rounding)", "        return value"),
    ("M65", "float used for money", MODEL, "        number = Decimal(value)\n        if negative", "        number = Decimal(float(value))\n        if negative"),
    ("M66", "envelope key renamed", MODEL, "\"warnings\": warnings, \"scope_blocked\": blocked}", "\"warnings\": warnings, \"scope_block\": blocked}"),
    ("M67", "claim flags can become true", MODEL, "\"claim_flags\": dict(self.pack[\"claim_flags\"]),", "\"claim_flags\": dict((k, True) for k in self.pack[\"claim_flags\"]),"),
    # ---- legal parameters (wrong rate / off-by-one in pack.json) -----------------------------------------
    ("P01", "wrong 80C cap", PACK, "\"L_80C_CAP\": {\"kind\": \"money\", \"value\": \"150000.00\"", "\"L_80C_CAP\": {\"kind\": \"money\", \"value\": \"150001.00\""),
    ("P02", "wrong combined cap", PACK, "\"L_80CCE_COMBINED_CAP\": {\"kind\": \"money\", \"value\": \"150000.00\"", "\"L_80CCE_COMBINED_CAP\": {\"kind\": \"money\", \"value\": \"149999.00\""),
    ("P03", "wrong 80CCD(1) employee rate", PACK, "\"L_80CCD1_EMPLOYEE_RATE\": {\"kind\": \"rate\", \"value\": \"0.10\"", "\"L_80CCD1_EMPLOYEE_RATE\": {\"kind\": \"rate\", \"value\": \"0.11\""),
    ("P04", "wrong 80CCD(1) self-employed rate", PACK, "\"L_80CCD1_SELF_EMPLOYED_RATE\": {\"kind\": \"rate\", \"value\": \"0.20\"", "\"L_80CCD1_SELF_EMPLOYED_RATE\": {\"kind\": \"rate\", \"value\": \"0.10\""),
    ("P05", "wrong 80CCD(1B) cap", PACK, "\"L_80CCD1B_CAP\": {\"kind\": \"money\", \"value\": \"50000.00\"", "\"L_80CCD1B_CAP\": {\"kind\": \"money\", \"value\": \"50001.00\""),
    ("P06", "wrong 80CCD(2) new-regime rate", PACK, "\"L_80CCD2_RATE_NEW_ALL\": {\"kind\": \"rate\", \"value\": \"0.14\"", "\"L_80CCD2_RATE_NEW_ALL\": {\"kind\": \"rate\", \"value\": \"0.10\""),
    ("P07", "wrong 80CCD(2) government rate", PACK, "\"L_80CCD2_RATE_OLD_GOVT\": {\"kind\": \"rate\", \"value\": \"0.14\"", "\"L_80CCD2_RATE_OLD_GOVT\": {\"kind\": \"rate\", \"value\": \"0.10\""),
    ("P08", "wrong 80D senior self-family limit", PACK, "\"L_80D_SELF_FAMILY_SENIOR\": {\"kind\": \"money\", \"value\": \"50000.00\"", "\"L_80D_SELF_FAMILY_SENIOR\": {\"kind\": \"money\", \"value\": \"49999.00\""),
    ("P09", "wrong 80D parents base limit", PACK, "\"L_80D_PARENTS_BASE\": {\"kind\": \"money\", \"value\": \"25000.00\"", "\"L_80D_PARENTS_BASE\": {\"kind\": \"money\", \"value\": \"30000.00\""),
    ("P10", "wrong preventive aggregate", PACK, "\"L_80D_PREVENTIVE_AGGREGATE\": {\"kind\": \"money\", \"value\": \"5000.00\"", "\"L_80D_PREVENTIVE_AGGREGATE\": {\"kind\": \"money\", \"value\": \"5001.00\""),
    ("P11", "wrong 80DD severe amount", PACK, "\"L_80DD_SEVERE\": {\"kind\": \"money\", \"value\": \"125000.00\"", "\"L_80DD_SEVERE\": {\"kind\": \"money\", \"value\": \"100000.00\""),
    ("P12", "wrong 80DDB base cap", PACK, "\"L_80DDB_BELOW_SENIOR\": {\"kind\": \"money\", \"value\": \"40000.00\"", "\"L_80DDB_BELOW_SENIOR\": {\"kind\": \"money\", \"value\": \"40001.00\""),
    ("P13", "wrong 80E window", PACK, "\"L_80E_MAX_ASSESSMENT_YEARS\": {\"kind\": \"int\", \"value\": \"8\"", "\"L_80E_MAX_ASSESSMENT_YEARS\": {\"kind\": \"int\", \"value\": \"7\""),
    ("P14", "wrong 80G qualifying rate", PACK, "\"L_80G_QUALIFYING_RATE\": {\"kind\": \"rate\", \"value\": \"0.10\"", "\"L_80G_QUALIFYING_RATE\": {\"kind\": \"rate\", \"value\": \"0.20\""),
    ("P15", "wrong 80G cash limit", PACK, "\"L_80G_CASH_LIMIT\": {\"kind\": \"money\", \"value\": \"2000.00\"", "\"L_80G_CASH_LIMIT\": {\"kind\": \"money\", \"value\": \"2001.00\""),
    ("P16", "wrong 80G half rate", PACK, "\"L_80G_RATE_HALF\": {\"kind\": \"rate\", \"value\": \"0.50\"", "\"L_80G_RATE_HALF\": {\"kind\": \"rate\", \"value\": \"0.60\""),
    ("P17", "wrong 80GG monthly cap", PACK, "\"L_80GG_MONTHLY_CAP\": {\"kind\": \"money\", \"value\": \"5000.00\"", "\"L_80GG_MONTHLY_CAP\": {\"kind\": \"money\", \"value\": \"5001.00\""),
    ("P18", "wrong 80GG income share", PACK, "\"L_80GG_RATE_OF_ADJ_INCOME\": {\"kind\": \"rate\", \"value\": \"0.25\"", "\"L_80GG_RATE_OF_ADJ_INCOME\": {\"kind\": \"rate\", \"value\": \"0.30\""),
    ("P19", "wrong 80GG rent deduction share", PACK, "\"L_80GG_RENT_LESS_RATE\": {\"kind\": \"rate\", \"value\": \"0.10\"", "\"L_80GG_RENT_LESS_RATE\": {\"kind\": \"rate\", \"value\": \"0.05\""),
    ("P20", "wrong 80TTA cap", PACK, "\"L_80TTA_CAP\": {\"kind\": \"money\", \"value\": \"10000.00\"", "\"L_80TTA_CAP\": {\"kind\": \"money\", \"value\": \"10001.00\""),
    ("P21", "wrong 80TTB cap", PACK, "\"L_80TTB_CAP\": {\"kind\": \"money\", \"value\": \"50000.00\"", "\"L_80TTB_CAP\": {\"kind\": \"money\", \"value\": \"50001.00\""),
    ("P22", "wrong 80U normal amount", PACK, "\"L_80U_NORMAL\": {\"kind\": \"money\", \"value\": \"75000.00\"", "\"L_80U_NORMAL\": {\"kind\": \"money\", \"value\": \"70000.00\""),
    ("P23", "new regime allows 80C", PACK, "\"allowed_sections\": [\"80CCD_2\", \"80CCH_2\"", "\"allowed_sections\": [\"80C\", \"80CCD_2\", \"80CCH_2\""),
    ("P24", "new regime forgets 80CCD(2)", PACK, "\"allowed_sections\": [\"80CCD_2\", \"80CCH_2\"", "\"allowed_sections\": [\"80CCH_2\""),
    ("P25", "80TTA allowed for seniors", PACK, "\"80TTA\": {\"allowed_age_categories\": [\"BELOW_60\"]", "\"80TTA\": {\"allowed_age_categories\": [\"BELOW_60\", \"SENIOR\"]"),
    ("P26", "rounding policy changed to HALF_UP", PACK, "\"PP_ROUNDING_MODE\": {\"value\": \"ROUND_DOWN\"", "\"PP_ROUNDING_MODE\": {\"value\": \"ROUND_HALF_UP\""),
    ("P27", "ADR-011 default flipped (RD-04)", PACK, "\"default\": \"OPTIMAL\",\n        \"alternative\": \"SELF_FAMILY_FIRST\"", "\"default\": \"SELF_FAMILY_FIRST\",\n        \"alternative\": \"OPTIMAL\""),
    ("P28", "ADR-011 default flipped (RD-03)", PACK, "\"default\": \"HUNDRED_FIRST\",\n        \"alternative\": \"FIFTY_FIRST\"", "\"default\": \"FIFTY_FIRST\",\n        \"alternative\": \"HUNDRED_FIRST\""),
    ("P29", "special-rate list forgets winnings", PACK, "\"LTCG_112_INDEXED_OPTION\", \"WINNINGS_115BB\"],\n      \"citations\"", "\"LTCG_112_INDEXED_OPTION\"],\n      \"citations\""),
    ("P30", "an approval flag set to true", PACK, "\"approved\": false,", "\"approved\": true,"),
    ("P31", "a legal parameter loses its citations", PACK, "\"L_80TTA_CAP\": {\"kind\": \"money\", \"value\": \"10000.00\", \"unit\": \"INR\", \"citations\": [\"CIT_80TTA\"]",
     "\"L_80TTA_CAP\": {\"kind\": \"money\", \"value\": \"10000.00\", \"unit\": \"INR\", \"citations\": []"),
    ("P32", "a reason code loses its text", PACK, "      \"CAP_80TTB\": \"80TTB is capped.\",\n", "      \"CAP_80TTB_X\": \"80TTB is capped.\",\n"),
    ("P33", "wrong 80EEB cap", PACK, "\"L_80EEB_CAP\": {\"kind\": \"money\", \"value\": \"150000.00\"", "\"L_80EEB_CAP\": {\"kind\": \"money\", \"value\": \"149999.00\""),
    ("P34", "wrong 80EEB sanction start date", PACK, "\"L_80EEB_SANCTION_START_YYYYMMDD\": {\"kind\": \"int\", \"value\": \"20190401\"", "\"L_80EEB_SANCTION_START_YYYYMMDD\": {\"kind\": \"int\", \"value\": \"20190402\""),
    ("P35", "wrong 80EEB sanction end date", PACK, "\"L_80EEB_SANCTION_END_YYYYMMDD\": {\"kind\": \"int\", \"value\": \"20230331\"", "\"L_80EEB_SANCTION_END_YYYYMMDD\": {\"kind\": \"int\", \"value\": \"20230330\""),
    # ---- M2: 80EEB, DATE_STR, F-DED-04, F-DED-05, adapters -------------------------------------------
    ("M68", "80EEB electric vehicle check dropped", MODEL, "            if not c[\"electric_vehicle\"]:", "            if False:"),
    ("M69", "80EEB lender eligibility check dropped", MODEL, "            elif not c[\"lender_eligible\"]:", "            elif False:"),
    ("M70", "80EEB sanction start boundary strict (< instead of <= allowed)", MODEL, "elif sanction_dt < start_dt or sanction_dt > end_dt:", "elif sanction_dt <= start_dt or sanction_dt > end_dt:"),
    ("M71", "80EEB sanction end boundary strict (>= instead of >)", MODEL, "            else:\n                self.cap(line, \"CAP_80EEB\", self.P.money(\"L_80EEB_CAP\"))", "            else:\n                pass"),
    ("M72", "80EEB sanction upper check flipped", MODEL, "or sanction_dt > end_dt:", "or sanction_dt >= end_dt:"),
    ("M73", "date validator leap year mod4 check flipped", MODEL, "is_leap = (year % mod4 == 0 and year % mod100 != 0) or (year % mod400 == 0)", "is_leap = (year % mod4 != 0 and year % mod100 != 0) or (year % mod400 == 0)"),
    ("M74", "date validator Feb non-leap day clamp dropped", MODEL, "            if not is_leap:\n                max_day = P.policy(\"PP_FEB_NORMAL_DAYS\")", "            if False:\n                max_day = P.policy(\"PP_FEB_NORMAL_DAYS\")"),
    ("M75", "80D F-DED-04 preventive_kept ignores bucket cap", MODEL, "kept_prev = min(surv[index], max(ZERO, line[\"amount\"] - subtotal))", "kept_prev = surv[index]"),
    ("M76", "F-DED-05 missing legal param falls back to zero instead of MISSING_PARAMETER", MODEL, "    def money(self, pid):\n        if pid not in self.legal:\n            raise _MissingParameterError(pid)", "    def money(self, pid):\n        if pid not in self.legal:\n            return ZERO"),
    ("M77", "CBDT 28/2016 DOB senior boundary strict (< instead of <=)", MODEL, "    if dob_num <= senior_cutoff:", "    if dob_num < senior_cutoff:"),
    ("M78", "to_ici_part fails to merge 80D_SELF_FAMILY and 80D_PARENTS into 80D", MODEL, "        if lid in (\"80D_SELF_FAMILY\", \"80D_PARENTS\"):", "        if False:"),
    ("S01", "2025-Act mapping of 80C wrong", SOURCES, "\"act_2025\": {\"ref\": \"s.123 read with Schedule XV\"", "\"act_2025\": {\"ref\": \"s.124 read with Schedule XV\""),
    ("S02", "a citation loses its 2025 reference", SOURCES, "\"act_2025\": {\"ref\": \"s.153\", \"reading_level\": \"SECONDARY_SOURCE\"},\n      \"sources\": [\"SRC_TAXMANN_DEDUCTIONS\", \"SRC_TAXGURU_MAP\"]\n    },\n    \"CIT_80TTB\"",
     "\"act_2025\": {\"ref\": \"\", \"reading_level\": \"SECONDARY_SOURCE\"},\n      \"sources\": [\"SRC_TAXMANN_DEDUCTIONS\", \"SRC_TAXGURU_MAP\"]\n    },\n    \"CIT_80TTB\""),
]


def apply(folder, mutation):
    _mid, _what, filename, old, new = mutation
    path = os.path.join(folder, filename)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    count = text.count(old)
    if count != 1:
        return count
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace(old, new))
    return 1


def copy_pack(destination):
    for name in os.listdir(HERE):
        if name in ("__pycache__", "MANIFEST.sha256"):
            continue
        source = os.path.join(HERE, name)
        if os.path.isdir(source):
            shutil.copytree(source, os.path.join(destination, name), ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(source, os.path.join(destination, name))


def run_suite(folder, timeout):
    env = dict(os.environ)
    env["DEDVIA_SKIP_MANIFEST"] = "1"
    started = time.time()
    try:
        proc = subprocess.run([sys.executable, "-I", "test_pack.py", "-f"], cwd=folder, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, text=True)
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT", time.time() - started
    killer = ""
    for line in proc.stdout.splitlines():
        if line.startswith(("FAIL:", "ERROR:")):
            killer = line.split(" ")[1]
            break
    if proc.returncode != 0 and not killer:
        killer = "(suite crashed or failed to import)"
    return proc.returncode == 0, killer, time.time() - started


def main(argv):
    args = argv[1:]
    check_only = "--check" in args
    wanted = [a for a in args if not a.startswith("--")]
    chosen = [m for m in MUTATIONS if not wanted or m[0] in wanted]
    ids = [m[0] for m in MUTATIONS]
    if len(set(ids)) != len(ids):
        print("duplicate mutation ids")
        return 2
    bad_patch = 0
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "baseline")
        os.makedirs(base)
        copy_pack(base)
        if not check_only:
            ok, killer, seconds = run_suite(base, 600)
            print("baseline (unmutated copy): %s in %.1fs" % ("PASS" if ok else "FAIL " + killer, seconds))
            if not ok:
                return 2
        def run_one(mutation):
            work = os.path.join(tmp, mutation[0])
            os.makedirs(work)
            copy_pack(work)
            count = apply(work, mutation)
            if count != 1:
                shutil.rmtree(work, ignore_errors=True)
                return ("bad_patch", mutation, count, "", 0.0)  # not money: elapsed seconds
            if check_only:
                shutil.rmtree(work, ignore_errors=True)
                return ("patch_ok", mutation, 1, "", 0.0)  # not money: elapsed seconds
            ok, killer, seconds = run_suite(work, 300)
            shutil.rmtree(work, ignore_errors=True)
            return ("survived" if ok else "killed", mutation, 1, killer, seconds)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(run_one, chosen))

        killed, survivors = [], []
        for kind, mutation, count, killer, _sec in results:
            if kind == "bad_patch":
                print("%-4s PATCH DOES NOT APPLY ONCE (found %d): %s" % (mutation[0], count, mutation[1]))
                bad_patch += 1
            elif kind == "patch_ok":
                print("%-4s patch ok: %s" % (mutation[0], mutation[1]))
            elif kind == "survived":
                survivors.append(mutation)
                print("%-4s SURVIVED  %s" % (mutation[0], mutation[1]))
            else:
                killed.append(mutation)
                print("%-4s killed by %-62s %s" % (mutation[0], killer, mutation[1]))
    if check_only:
        return 1 if bad_patch else 0
    print("\nplanted %d, killed %d, survived %d, patch errors %d" % (len(chosen), len(killed), len(survivors), bad_patch))
    print("mutants planted: %d, killed: %d" % (len(chosen), len(killed)))
    for mutation in survivors:
        print("SURVIVOR %s: %s" % (mutation[0], mutation[1]))
    return 0 if not survivors and not bad_patch else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
