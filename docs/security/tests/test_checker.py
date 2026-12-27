"""test_checker.py - tests for check_threat_model.py (DEV-07 S1).

Run through run_all.py (python3 -I).  Modules are loaded by explicit path.  The tool under test
is found through TM_TOOLS_DIR when set (the mutation check uses that), else ../tools.
Expected values are written by hand or computed by docgen.py, never by the tool.
"""

import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SEC = os.path.dirname(HERE)
TOOLS = os.environ.get("TM_TOOLS_DIR") or os.path.join(SEC, "tools")
DOC = os.path.join(SEC, "THREAT_MODEL.md")
CLAIMS = os.path.join(SEC, "claims.json")
TOOL_PATH = os.path.join(TOOLS, "check_threat_model.py")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = _load("check_threat_model_under_test", TOOL_PATH)
dg = _load("docgen_for_checker_tests", os.path.join(HERE, "docgen.py"))
BASE = dg.baseline_text()


def codes_of(findings):
    return set(f.code for f in findings)


def run_cli(args, timeout=120):
    return subprocess.run([sys.executable, "-I", "-B", TOOL_PATH] + args, capture_output=True,
                          text=True, timeout=timeout)


class A00Smoke(unittest.TestCase):
    """Fast checks that run first, so a broken tool fails in a fraction of a second."""

    def test_baseline_clean_and_one_defect_noticed(self):
        self.assertEqual(tool.check_text(BASE), [])
        self.assertIn("TM-SCORE", codes_of(tool.check_text(dg.set_meta(BASE, "T01", "score", "21"))))

    def test_real_document_clean(self):
        with open(DOC, encoding="utf-8") as f:
            self.assertEqual([str(x) for x in tool.check_text(f.read())], [])

    def test_a_few_scores_and_numbers(self):
        self.assertEqual((tool.score_of(4, 5), tool.band_of(20), tool.band_of(19), tool.band_of(9)),
                         (20, "CRITICAL", "HIGH", "LOW"))
        self.assertEqual((tool.parse_num("5"), tool.parse_num("05"), tool.parse_num("x")), (5, None, None))


# --------------------------------------------------------------------------- pure functions

SCORE_TABLE = [  # (L, I, score, band) worked out by hand
    (1, 1, 1, "LOW"), (1, 5, 5, "LOW"), (2, 4, 8, "LOW"), (3, 3, 9, "LOW"),
    (2, 5, 10, "MEDIUM"), (5, 2, 10, "MEDIUM"), (3, 4, 12, "MEDIUM"), (4, 3, 12, "MEDIUM"),
    (3, 5, 15, "HIGH"), (5, 3, 15, "HIGH"), (4, 4, 16, "HIGH"),
    (4, 5, 20, "CRITICAL"), (5, 4, 20, "CRITICAL"), (5, 5, 25, "CRITICAL"),
]
BAND_EDGES = {-1: None, 0: None, 1: "LOW", 9: "LOW", 10: "MEDIUM", 14: "MEDIUM", 15: "HIGH",
              19: "HIGH", 20: "CRITICAL", 25: "CRITICAL", 26: None}
NUM_TABLE = {
    "0": 0, "1": 1, "5": 5, "6": 6, "9": 9, "10": 10, "123456789": 123456789,
    "1234567890": None, "04": None, "00": None, "-0": None, "-1": None, "+4": None, "4.0": None,
    "NaN": None, "Infinity": None, "1e999": None, "\uff14": None, "\u0663": None, "": None,
    " 4": None, "4 ": None, "0x10": None, "4_0": None, None: None, 4: None, 4.0: None, b"4": None,  # not money: invalid type fixture
}


class PureFunctions(unittest.TestCase):
    pass


def _mk_score(l, i, s, b):
    def fn(self):
        self.assertEqual(tool.score_of(l, i), s)
        self.assertEqual(tool.band_of(tool.score_of(l, i)), b)
    return fn


for _l, _i, _s, _b in SCORE_TABLE:
    setattr(PureFunctions, "test_score_%d_x_%d" % (_l, _i), _mk_score(_l, _i, _s, _b))


def _mk_band(score, want):
    def fn(self):
        self.assertEqual(tool.band_of(score), want)
    return fn


for _k, _v in BAND_EDGES.items():
    setattr(PureFunctions, "test_band_edge_%s" % str(_k).replace("-", "minus"), _mk_band(_k, _v))


def _mk_num(tok, want):
    def fn(self):
        self.assertEqual(tool.parse_num(tok), want)
    return fn


for _n, (_tok, _want) in enumerate(sorted(NUM_TABLE.items(), key=lambda kv: repr(kv[0]))):
    setattr(PureFunctions, "test_parse_num_%02d" % _n, _mk_num(_tok, _want))


def _exhaustive_scores(self):
    seen = {}
    for l in range(1, 6):
        for i in range(1, 6):
            s = tool.score_of(l, i)
            self.assertEqual(s, sum(i for _ in range(l)))  # repeated addition, no multiplication
            self.assertTrue(1 <= s <= 25)
            seen[s] = tool.band_of(s)
    order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
    last = -1
    for s in sorted(seen):
        self.assertGreaterEqual(order[seen[s]], last, "band must not decrease as score grows")
        last = order[seen[s]]


PureFunctions.test_exhaustive_scores_and_monotone_bands = _exhaustive_scores


# --------------------------------------------------------------------------- document vectors

def _toggle_stride(t, tid="T01"):
    cur = set(dg.get_meta(t, tid, "stride").split(","))
    letter = "S" if cur != {"S"} else "D"
    new = cur ^ {letter}
    return dg.set_meta(t, tid, "stride", ",".join(x for x in "STRIDE" if x in new))


def _clear_matrix_row(t, eid):
    for col in range(2, 8):
        t = dg.set_cell(t, "MATRIX", eid, col, "-")
    return t


def _insert_in_block(t, name, line):
    lines = t.split("\n")
    i = lines.index("<!-- TM:%s:END -->" % name)
    lines.insert(i, line)
    return "\n".join(lines)


def _swap_with_ranks(t):
    t = dg.swap_cards(t, "T06", "T07")
    t = dg.set_meta(t, "T07", "rank", "6")
    return dg.set_meta(t, "T06", "rank", "7")


def _summary_row_deleted(t):
    lines = t.split("\n")
    for i, s in enumerate(lines):
        if s.startswith("| 10 | T10 |"):
            del lines[i]
            return "\n".join(lines)
    raise KeyError("summary row")


def _summary_placeholder(t):
    lines = t.split("\n")
    b = lines.index("<!-- TM:SUMMARY:BEGIN -->")
    e = lines.index("<!-- TM:SUMMARY:END -->")
    return "\n".join(lines[:b + 1] + ["(generated)"] + lines[e:])


def _too_many_cards(t):
    extra = "\n".join("### T%02d - Extra %d\n" % (n % 99 + 1, n) for n in range(45))
    return t.replace("<!-- TM:CARDS:END -->", extra + "\n<!-- TM:CARDS:END -->")


VECTORS = []


def vec(name, expect, mut, absent=()):
    VECTORS.append((name, tuple(expect), mut, tuple(absent)))


vec("score_plus_one", ["TM-SCORE"], lambda t: dg.set_meta(t, "T01", "score", "21"))
vec("score_minus_one", ["TM-SCORE", "TM-BAND"], lambda t: dg.set_meta(t, "T01", "score", "19"))
vec("band_wrong", ["TM-BAND"], lambda t: dg.set_meta(t, "T01", "band", "LOW"))
vec("L_zero", ["TM-RANGE"], lambda t: dg.set_meta(t, "T01", "L", "0"))
vec("L_six", ["TM-RANGE"], lambda t: dg.set_meta(t, "T01", "L", "6"))
vec("I_zero", ["TM-RANGE"], lambda t: dg.set_meta(t, "T01", "I", "0"))
vec("L_leading_zero", ["TM-NUM"], lambda t: dg.set_meta(t, "T01", "L", "04"))
vec("I_negative_zero", ["TM-NUM"], lambda t: dg.set_meta(t, "T01", "I", "-0"))
vec("L_nan", ["TM-NUM"], lambda t: dg.set_meta(t, "T01", "L", "NaN"))
vec("I_infinity", ["TM-NUM"], lambda t: dg.set_meta(t, "T01", "I", "Infinity"))
vec("score_1e999", ["TM-NUM"], lambda t: dg.set_meta(t, "T01", "score", "1e999"))
vec("L_fullwidth_digit", ["TM-NUM"], lambda t: dg.set_meta(t, "T01", "L", "\uff14"))
vec("score_float", ["TM-NUM"], lambda t: dg.set_meta(t, "T01", "score", "20.0"))
vec("rank_wrong", ["TM-RANK"], lambda t: dg.set_meta(t, "T02", "rank", "5"))
vec("cards_out_of_order", ["TM-RANK"], lambda t: dg.swap_cards(t, "T02", "T03"))
vec("tie_break_by_id", ["TM-RANK"], _swap_with_ranks)
vec("owner_unknown", ["TM-OWNER"], lambda t: dg.set_meta(t, "T01", "owner", "DEV-07"))
vec("owner_lowercase", ["TM-OWNER"], lambda t: dg.set_meta(t, "T01", "owner", "founder"))
vec("with_unknown", ["TM-OWNER"], lambda t: dg.set_meta(t, "T01", "with", "DEV-01"))
vec("when_unknown", ["TM-WHEN"], lambda t: dg.set_meta(t, "T20", "when", "P4"))
vec("critical_not_p0", ["TM-WHEN"], lambda t: dg.set_meta(t, "T01", "when", "P1"))
vec("high_in_p2", ["TM-WHEN"], lambda t: dg.set_meta(t, "T06", "when", "P2"))
vec("stride_bad_letter", ["TM-STRIDE"], lambda t: dg.set_meta(t, "T01", "stride", "X"))
vec("stride_vs_matrix", ["TM-STRIDE"], _toggle_stride)
vec("elements_vs_matrix", ["TM-ELEM"],
    lambda t: dg.set_meta(t, "T01", "elements", "E01,E02,E03,E04,E05,E06,E07,E08"))
vec("element_undefined", ["TM-ELEM"], lambda t: dg.set_meta(t, "T01", "elements", "E99"))
vec("asset_undefined", ["TM-ASSET"], lambda t: dg.set_meta(t, "T01", "assets", "A99"))
vec("abuse_undefined", ["TM-ABUSE"], lambda t: dg.set_meta(t, "T01", "abuse", "AC-99"))
vec("abuse_not_listed_on_card", ["TM-ABUSE"], lambda t: dg.set_meta(t, "T01", "abuse", "none"))
vec("abuse_row_missing", ["TM-ABUSE"], lambda t: dg.delete_row(t, "ABUSE", "AC-05"))
vec("abuse_maps_to_other_card", ["TM-ABUSE"], lambda t: dg.set_cell(t, "ABUSE", "AC-01", 2, "T02"))
vec("owasp_bad", ["TM-OWASP"], lambda t: dg.set_meta(t, "T01", "owasp", "API1:2019"))
vec("residual_above_current", ["TM-RESID"],
    lambda t: dg.set_meta(dg.set_meta(dg.set_meta(t, "T20", "residual_L", "5"), "T20", "residual_I", "5"),
                          "T20", "residual_score", "25"))
vec("residual_product_wrong", ["TM-RESID"],
    lambda t: dg.set_meta(t, "T01", "residual_score", str(int(dg.get_meta(t, "T01", "residual_score")) + 1)))
vec("field_missing_owner", ["TM-FIELD-MISSING"], lambda t: dg.remove_meta(t, "T01", "owner"))
vec("field_duplicate", ["TM-FIELD-DUP"], lambda t: dg.add_meta(t, "T01", "owner=DEV-06"))
vec("field_unknown", ["TM-FIELD-UNKNOWN"], lambda t: dg.add_meta(t, "T01", "extra=1"))
vec("field_token_without_equals", ["TM-FIELD-BAD"], lambda t: dg.add_meta(t, "T01", "oops"))
vec("card_deleted", ["TM-COUNT"], lambda t: dg.delete_card(t, "T20"))
vec("card_duplicated", ["TM-ID"], lambda t: dg.duplicate_card(t, "T03"))
vec("too_many_cards", ["TM-E-TOOMANY"], _too_many_cards)
vec("mitigation_unknown_test", ["TM-TEST-REF"],
    lambda t: dg.replace_in_card(t, "T01", "(tests: SEC-T01-01)", "(tests: SEC-T01-99)"))
vec("mitigation_test_of_other_threat", ["TM-TEST-REF"],
    lambda t: dg.replace_in_card(t, "T01", "(tests: SEC-T01-01)", "(tests: SEC-T02-01)"))
vec("orphan_test", ["TM-TEST-REF"],
    lambda t: dg.insert_row(t, "TESTS", ["SEC-T01-09", "T01", "UNIT", "L1", "CI",
                                         "Synthetic orphan test criterion", "NOT_WRITTEN"]))
vec("test_status_passing", ["TM-TEST-STATUS"], lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 6, "PASSING"))
vec("test_status_unknown_word", ["TM-TEST-STATUS"], lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 6, "MAYBE"))
vec("test_level_undefined", ["TM-TEST-LEVEL"], lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 3, "L11"))
vec("test_kind_unknown", ["TM-TEST-KIND"], lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 2, "MAGIC"))
vec("test_runs_in_unknown", ["TM-TEST-KIND"], lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 4, "SOMETIMES"))
vec("test_threat_column_wrong", ["TM-TEST-REF"], lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 1, "T02"))
vec("test_row_deleted", ["TM-TEST-REF", "TM-CTRL"], lambda t: dg.delete_row(t, "TESTS", "SEC-T01-01"))
vec("control_notread_but_exists", ["TM-EXISTS"], lambda t: dg.set_cell(t, "CONTROLS", "C01", 3, "EXISTS"))
vec("control_status_unknown_word", ["TM-CTRL"], lambda t: dg.set_cell(t, "CONTROLS", "C01", 3, "MAYBE"))
vec("control_evidence_unknown_word", ["TM-CTRL"], lambda t: dg.set_cell(t, "CONTROLS", "C01", 4, "HEARSAY"))
vec("control_source_read_while_not_done", ["TM-HDR-SRC"],
    lambda t: dg.set_cell(t, "CONTROLS", "C02", 4, "SOURCE_READ_5_5_0"))
vec("control_without_tests", ["TM-CTRL"], lambda t: dg.set_cell(t, "CONTROLS", "C01", 7, "-"))
vec("control_unknown_threat", ["TM-CTRL"], lambda t: dg.set_cell(t, "CONTROLS", "C01", 6, "T99"))
vec("control_lists_unknown_threat_besides_a_real_one", ["TM-CTRL"],
    lambda t: dg.set_cell(t, "CONTROLS", "C01", 6, "T01,T99"))
vec("last_abuse_case_missing_everywhere", ["TM-ABUSE"],
    lambda t: dg.set_meta(dg.delete_row(t, "ABUSE", "AC-09"), "T17", "abuse", "none"))
vec("p95_figure_without_label", ["TM-LINT-TARGET"], lambda t: t + "\nLatency p95 is 300 ms.\n")
vec("lakh_figure_without_label", ["TM-LINT-TARGET"], lambda t: t + "\nThe plan is 1 lakh users.\n")
vec("threat_without_control", ["TM-CTRL"], lambda t: dg.set_cell(t, "CONTROLS", "C20", 6, "T19"))
vec("exists_tag_mismatch", ["TM-EXISTS"],
    lambda t: dg.replace_in_card(t, "T01", "[UNKNOWN|NOT_READ]", "[EXISTS|PROMPT_FACT]"))
vec("exists_unknown_control", ["TM-EXISTS"], lambda t: dg.replace_in_card(t, "T01", "- C01 [", "- C99 ["))
vec("exists_bullet_malformed", ["TM-EXISTS"],
    lambda t: dg.replace_in_card(t, "T01", "- C01 [UNKNOWN|NOT_READ] Synthetic", "- C01 UNKNOWN Synthetic"))
vec("no_low_mitigation", ["TM-MIT"], lambda t: dg.replace_in_card(t, "T01", "M1 [LOW]", "M1 [MED]"))
vec("one_mitigation_only", ["TM-MIT"], lambda t: dg.delete_card_line(t, "T01", "- M2 ["))
vec("mitigation_bad_cost", ["TM-MIT"], lambda t: dg.replace_in_card(t, "T01", "M1 [LOW]", "M1 [CHEAP]"))
vec("mitigation_numbering_gap", ["TM-MIT"], lambda t: dg.replace_in_card(t, "T01", "- M2 [", "- M3 ["))
vec("mitigation_without_tests", ["TM-MIT"], lambda t: dg.replace_in_card(t, "T01", " (tests: SEC-T01-01)", ""))
vec("missing_section_empty", ["TM-CARD-SECTION"],
    lambda t: dg.delete_card_line(t, "T01", "- Synthetic missing item."))
vec("story_too_short", ["TM-STORY"],
    lambda t: dg.replace_in_card(t, "T01", "> Synthetic attack story for T01, written long enough to pass the sixty character minimum.", "> short"))
vec("stray_line_in_card", ["TM-CARD-LINE"],
    lambda t: dg.replace_in_card(t, "T01", "**missing:**", "stray words here\n**missing:**"))
vec("header_flag_true", ["TM-HDR-FLAG"], lambda t: t.replace("approved=false", "approved=true", 1))
vec("header_flag_missing", ["TM-HDR-FLAG"], lambda t: t.replace(", pentested=false", "", 1))
vec("header_status_approved", ["TM-HDR-STATUS"],
    lambda t: dg.replace_line(t, "status: DRAFT_UNAPPROVED", "status: APPROVED"))
vec("header_key_missing", ["TM-HDR-KEY"], lambda t: dg.delete_line(t, "source_verification: NOT_DONE"))
vec("header_source_invalid", ["TM-HDR-SRC"],
    lambda t: dg.replace_line(t, "source_verification:", "source_verification: MAYBE"))
vec("header_expected_not_a_number", ["TM-NUM"],
    lambda t: dg.replace_line(t, "expected_threats:", "expected_threats: twenty"))
vec("block_end_missing", ["TM-BLOCK"], lambda t: dg.delete_line(t, "<!-- TM:CARDS:END -->"))
vec("block_duplicated", ["TM-BLOCK"],
    lambda t: dg.insert_line_after(t, "<!-- TM:WATCH:BEGIN -->", "<!-- TM:WATCH:BEGIN -->"))
vec("matrix_unknown_threat", ["TM-MATRIX"], lambda t: dg.set_cell(t, "MATRIX", "E01", 2, "T99"))
vec("matrix_row_deleted", ["TM-MATRIX"], lambda t: dg.delete_row(t, "MATRIX", "E03"))
vec("matrix_element_empty", ["TM-MATRIX"], lambda t: _clear_matrix_row(t, "E03"))
vec("matrix_bad_token", ["TM-MATRIX"], lambda t: dg.set_cell(t, "MATRIX", "E01", 2, "T1,,"))
vec("watch_above_lowest_card", ["TM-WATCH"],
    lambda t: dg.set_cell(dg.set_cell(dg.set_cell(t, "WATCH", "W01", 2, "5"), "WATCH", "W01", 3, "5"),
                          "WATCH", "W01", 4, "25"))
vec("watch_score_wrong", ["TM-WATCH"], lambda t: dg.set_cell(t, "WATCH", "W01", 4, "4"))
vec("watch_owner_unknown", ["TM-OWNER"], lambda t: dg.set_cell(t, "WATCH", "W01", 5, "DEV-01"))
vec("summary_cell_edited", ["TM-SUMMARY"],
    lambda t: t.replace("| T04 | Synthetic threat 4 |", "| T04 | Synthetic threat four |", 1))
vec("summary_row_deleted", ["TM-SUMMARY"], _summary_row_deleted)
vec("summary_placeholder_left", ["TM-SUMMARY"], _summary_placeholder)
vec("level_missing", ["TM-LEVEL"], lambda t: dg.delete_row(t, "LEVELS", "L7"))
vec("level_duplicated", ["TM-ID"], lambda t: dg.insert_row(t, "LEVELS", ["L7", "again"]))
vec("elements_row_too_few_cells", ["TM-ROW"],
    lambda t: dg.replace_line(t, "| E01 | Element 1 | synthetic element note |", "| E01 | Element 1 |"))
vec("elements_row_too_many_cells", ["TM-ROW"],
    lambda t: dg.replace_line(t, "| E01 | Element 1 | synthetic element note |",
                              "| E01 | Element 1 | synthetic element note | extra |"))
vec("watch_table_emptied", ["TM-ROW"], lambda t: dg.delete_row(t, "WATCH", "W01"))
vec("title_with_pipe", ["TM-TITLE"],
    lambda t: t.replace("### T05 - Synthetic threat 5", "### T05 - Synthetic | threat 5", 1))
vec("story_one_character_short", ["TM-STORY"],
    lambda t: dg.replace_in_card(t, "T01", "> Synthetic attack story for T01, written long enough to pass the sixty character minimum.", "> " + "x" * 59))
vec("residual_text_nine_characters", ["TM-STORY"],
    lambda t: dg.replace_in_card(t, "T01", "**residual:** Synthetic residual text for the card.", "**residual:** " + "x" * 9))
vec("test_criterion_fourteen_characters", ["TM-TEST-REF"],
    lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 5, "x" * 14))
vec("table_garbage_line", ["TM-ROW"], lambda t: _insert_in_block(t, "ASSETS", "random words"))
vec("empty_cell", ["TM-ROW"], lambda t: dg.set_cell(t, "ASSETS", "A01", 1, ""))
vec("bad_row_id", ["TM-ID"], lambda t: dg.insert_row(t, "ASSETS", ["A1", "Short id", "note"]))
vec("pan_like_text", ["TM-LINT-PII"], lambda t: t + "\nExample " + "ABCDE" + "1234F" + " here\n")
vec("twelve_digit_number", ["TM-LINT-PII"], lambda t: t + "\nnumber " + "1234" + "5678" + "9012" + "\n")
vec("real_looking_email", ["TM-LINT-PII"], lambda t: t + "\nwrite to someone" + "@realdomain.in\n")
vec("public_ip_address", ["TM-LINT-PII"], lambda t: t + "\nhost 8.8" + ".8.8 here\n")
vec("drive_link", ["TM-LINT-PII"], lambda t: t + "\nhttps://drive.google" + ".com/file/x\n")
vec("private_key_block", ["TM-LINT-PII"], lambda t: t + "\n-----BEGIN RSA " + "PRIVATE KEY-----\n")
vec("secret_assignment", ["TM-LINT-PII"], lambda t: t + '\npassword = "hunter' + '2hunter2"\n')
vec("oci_identifier", ["TM-LINT-PII"], lambda t: t + "\nocid1" + ".instance.oc1.ap-mumbai-1.abcdefg\n")
vec("claim_100_percent_accurate", ["TM-LINT-CLAIM"], lambda t: t + "\nWe are 100% accurate.\n")
vec("claim_ca_approved", ["TM-LINT-CLAIM"], lambda t: t + "\nThis flow is CA-approved.\n")
vec("claim_cleartax_killer", ["TM-LINT-CLAIM"], lambda t: t + "\nThe ClearTax killer.\n")
vec("claim_unhackable", ["TM-LINT-CLAIM"], lambda t: t + "\nIt is unhackable.\n")
vec("claim_bank_grade", ["TM-LINT-CLAIM"], lambda t: t + "\nBank-grade security.\n")
vec("claim_production_ready", ["TM-LINT-CLAIM"], lambda t: t + "\nThe server is production-ready.\n")
vec("claim_supports_users", ["TM-LINT-CLAIM", "TM-LINT-TARGET"],
    lambda t: t + "\nThe server supports 100,000 users.\n")
vec("target_without_label", ["TM-LINT-TARGET"], lambda t: t + "\nCapacity: 30 concurrent sessions.\n")
vec("unicode_card_heading", ["TM-COUNT"], lambda t: t.replace("### T05 - ", "### \u0422%s - " % "05", 1))

CLEAN_VECTORS = [  # documents that must produce no findings
    ("story_exactly_sixty_characters", lambda t: dg.replace_in_card(
        t, "T01", "> Synthetic attack story for T01, written long enough to pass the sixty character minimum.", "> " + "x" * 60)),
    ("residual_text_exactly_ten_characters", lambda t: dg.replace_in_card(
        t, "T01", "**residual:** Synthetic residual text for the card.", "**residual:** " + "x" * 10)),
    ("test_criterion_exactly_fifteen_characters", lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 5, "x" * 15)),
    ("crlf_line_endings", lambda t: t.replace("\n", "\r\n")),
    ("utf8_bom", lambda t: "\ufeff" + t),
    ("trailing_spaces_on_headings", lambda t: t.replace("### T03 - Synthetic threat 3", "### T03 - Synthetic threat 3   ")),
    ("extra_blank_lines", lambda t: t.replace("<!-- TM:CARDS:BEGIN -->", "<!-- TM:CARDS:BEGIN -->\n\n\n")),
    ("target_with_label", lambda t: t + "\nCapacity: 30 concurrent sessions is a TARGET, NOT_MEASURED.\n"),
    ("reserved_email_domain", lambda t: t + "\nwrite to someone" + "@example.invalid\n"),
    ("documentation_ip_range", lambda t: t + "\nhost 203.0" + ".113.9 is documentation\n"),
    ("loopback_address", lambda t: t + "\nlistens on 127.0.0.1 only\n"),
    ("version_numbers_are_not_ips", lambda t: t + "\nversions 5.5.0 and 0.1.0-r1 and 3.0.0\n"),
    ("table_row_order_changed", lambda t: dg.shuffle_block_rows(t, "TESTS", random.Random(5))),
]


class DocVectors(unittest.TestCase):
    def test_baseline_is_clean(self):
        self.assertEqual([str(f) for f in tool.check_text(BASE)], [])


def _mk_vec(mut, expect, absent):
    def fn(self):
        text = mut(BASE)
        self.assertNotEqual(text, BASE, "the mutator changed nothing")
        codes = codes_of(tool.check_text(text))
        self.assertNotIn("TM-INTERNAL", codes)
        for c in expect:
            self.assertIn(c, codes, "expected %s, got %s" % (c, sorted(codes)))
        for c in absent:
            self.assertNotIn(c, codes)
    return fn


for _name, _expect, _mut, _absent in VECTORS:
    setattr(DocVectors, "test_defect_" + _name, _mk_vec(_mut, _expect, _absent))


def _mk_clean(mut):
    def fn(self):
        text = mut(BASE)
        self.assertNotEqual(text, BASE)
        self.assertEqual([str(f) for f in tool.check_text(text)], [])
    return fn


for _name, _mut in CLEAN_VECTORS:
    setattr(DocVectors, "test_clean_" + _name, _mk_clean(_mut))


def _expected_override(self):
    codes = codes_of(tool.check_text(BASE, expected=19))
    self.assertIn("TM-COUNT", codes)
    self.assertEqual(codes_of(tool.check_text(BASE, expected=20)), set())


DocVectors.test_expected_threats_override = _expected_override


def _claims_cross_check(self):
    claims_ok = {"claims": []}
    self.assertEqual(codes_of(tool.check_text(BASE, claims=claims_ok)), set())
    ctrl = dg.set_cell(BASE, "CONTROLS", "C01", 5, "CL-01")
    self.assertIn("TM-CLAIM", codes_of(tool.check_text(ctrl, claims={"claims": []})))
    good = {"claims": [{"id": "CL-01", "control": "C01"}]}
    self.assertEqual(codes_of(tool.check_text(ctrl, claims=good)), set())
    wrong_ctrl = {"claims": [{"id": "CL-01", "control": "C05"}]}
    self.assertIn("TM-CLAIM", codes_of(tool.check_text(ctrl, claims=wrong_ctrl)))
    unknown = {"claims": [{"id": "CL-01", "control": "C01"}, {"id": "CL-02", "control": "C99"}]}
    self.assertIn("TM-CLAIM", codes_of(tool.check_text(ctrl, claims=unknown)))


DocVectors.test_claims_cross_check = _claims_cross_check


# --------------------------------------------------------------------------- hostile input

class HostileInputs(unittest.TestCase):
    def assertNoCrash(self, findings):
        self.assertNotIn("TM-INTERNAL", codes_of(findings))

    def test_empty_input(self):
        f = tool.check_bytes(b"")
        self.assertNoCrash(f)
        self.assertIn("TM-BLOCK", codes_of(f))

    def test_whitespace_only(self):
        f = tool.check_bytes(b" \n\t\n  \n")
        self.assertNoCrash(f)
        self.assertTrue(f)

    def test_ten_megabytes(self):
        t0 = time.time()
        f = tool.check_bytes(b"A" * 10000000)
        self.assertEqual([x.code for x in f], ["TM-E-TOOBIG"])
        self.assertLess(time.time() - t0, 5)

    def test_nul_byte(self):
        self.assertEqual([x.code for x in tool.check_bytes(b"abc\x00def")], ["TM-E-NUL"])

    def test_invalid_utf8(self):
        self.assertEqual([x.code for x in tool.check_bytes(b"\xff\xfe\xfa abc")], ["TM-E-ENCODING"])

    def test_one_megabyte_single_line(self):
        t0 = time.time()
        f = tool.check_bytes(("A" * 1000000).encode("ascii"))
        self.assertIn("TM-E-LONGLINE", codes_of(f))
        self.assertLess(time.time() - t0, 5)

    def test_too_many_lines(self):
        f = tool.check_bytes(b"\n" * 30000)
        self.assertIn("TM-E-LINES", codes_of(f))

    def test_wrong_types_never_raise(self):
        for bad in (None, 123, 4.5, b"bytes", ["x"], {"a": 1}):  # not money: invalid type fixture
            self.assertEqual([x.code for x in tool.check_text(bad)], ["TM-E-TYPE"])
        for bad in (None, "text", 5, ["x"]):
            self.assertEqual([x.code for x in tool.check_bytes(bad)], ["TM-E-TYPE"])

    def test_very_long_table_row(self):
        t = _insert_in_block(BASE, "ASSETS", "|" * 15000)
        f = tool.check_text(t)
        self.assertNoCrash(f)
        self.assertIn("TM-ROW", codes_of(f))

    def test_very_long_cell(self):
        t = dg.set_cell(BASE, "ASSETS", "A01", 2, "x" * 15000)
        self.assertEqual(codes_of(tool.check_text(t)), set())

    def test_pathological_mitigation_line_is_fast(self):
        line = "- M1 [LOW] " + "(tests: " * 2000
        t = dg.replace_in_card(BASE, "T01", "- M1 [LOW] Synthetic first step. (tests: SEC-T01-01)", line)
        t0 = time.time()
        f = tool.check_text(t)
        self.assertLess(time.time() - t0, 3)
        self.assertNoCrash(f)
        self.assertIn("TM-MIT", codes_of(f))

    def test_random_printable_garbage(self):
        rng = random.Random(20260101)
        alphabet = list("|`#-*>[]():;=_ \n\tABCDEFGT0123456789<!->") + ["<!-- TM:CARDS:BEGIN -->\n", "### T01 - x\n",
                                                                       "**exists:**\n", "`rank=1; L=4`\n", "| E01 | a |\n"]
        for n in range(400):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 600)))
            self.assertNoCrash(tool.check_text(text))

    def test_truncated_baseline_never_crashes(self):
        rng = random.Random(77)
        cuts = [0, 1, len(BASE) - 1] + [rng.randint(0, len(BASE)) for _ in range(150)]
        for cut in cuts:
            f = tool.check_text(BASE[:cut])
            self.assertNoCrash(f)
            if BASE[cut:].strip():  # something other than trailing whitespace was lost
                self.assertTrue(f, "a truncated document must not pass (cut at %d)" % cut)

    def test_random_line_deletions_never_crash(self):
        rng = random.Random(31337)
        lines = BASE.split("\n")
        for _ in range(150):
            drop = set(rng.sample(range(len(lines)), rng.randint(1, 6)))
            text = "\n".join(s for i, s in enumerate(lines) if i not in drop)
            self.assertNoCrash(tool.check_text(text))

    def test_document_size_boundary(self):
        line = "a" * 999 + "\n"
        at_limit = (line * 2000).encode()            # exactly 2,000,000 bytes
        self.assertEqual(len(at_limit), 2000000)
        self.assertNotIn("TM-E-TOOBIG", codes_of(tool.check_bytes(at_limit)))
        self.assertNotIn("TM-E-TOOBIG", codes_of(tool.check_bytes(at_limit[:-1])))
        self.assertEqual([x.code for x in tool.check_bytes(at_limit + b"a")], ["TM-E-TOOBIG"])

    def test_line_count_boundary(self):
        self.assertNotIn("TM-E-LINES", codes_of(tool.check_text("\n" * 19999)))   # 20,000 lines
        self.assertIn("TM-E-LINES", codes_of(tool.check_text("\n" * 20000)))      # 20,001 lines

    def test_line_length_boundary(self):
        self.assertNotIn("TM-E-LONGLINE", codes_of(tool.check_text("a" * 20000)))
        self.assertIn("TM-E-LONGLINE", codes_of(tool.check_text("a" * 20001)))
        # a CR before the line feed is not part of the line (Windows line endings)
        self.assertNotIn("TM-E-LONGLINE", codes_of(tool.check_text("a" * 20000 + "\r\n")))

    def test_card_count_boundary(self):
        def with_extra(n):
            extra = "\n".join("### T99 - Extra %d\n" % k for k in range(n))
            return BASE.replace("<!-- TM:CARDS:END -->", extra + "\n<!-- TM:CARDS:END -->")
        self.assertNotIn("TM-E-TOOMANY", codes_of(tool.check_text(with_extra(40))))   # 60 cards
        self.assertIn("TM-E-TOOMANY", codes_of(tool.check_text(with_extra(41))))      # 61 cards

    def test_file_size_boundary_on_disk(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.md")
            with open(p, "wb") as f:
                f.write(b"a" * 2000000)
            data, bad = tool.read_file_bytes(p)
            self.assertIsNone(bad)
            self.assertEqual(len(data), 2000000)
            with open(p, "wb") as f:
                f.write(b"a" * 2000001)
            data, bad = tool.read_file_bytes(p)
            self.assertIsNone(data)
            self.assertEqual(bad.code, "TM-E-TOOBIG")

    def test_path_with_nul_byte(self):
        data, bad = tool.read_file_bytes("some\x00file")
        self.assertIsNone(data)
        self.assertEqual(bad.code, "TM-E-NOFILE")

    def test_directory_is_not_a_file(self):
        data, bad = tool.read_file_bytes(HERE)
        self.assertIsNone(data)
        self.assertEqual(bad.code, "TM-E-NOFILE")

    def test_claims_file_strictness(self):
        with tempfile.TemporaryDirectory() as d:
            cases = {
                "dup.json": '{"claims": [], "claims": []}',
                "nan.json": '{"claims": [], "x": NaN}',
                "huge.json": '{"claims": [], "x": 1e999}',
                "notjson.json": "not json at all",
                "nolist.json": '{"claims": 5}',
                "toplist.json": "[1, 2]",
            }
            for name, body in cases.items():
                p = os.path.join(d, name)
                with open(p, "w") as f:
                    f.write(body)
                obj, bad = tool.load_claims(p)
                self.assertIsNone(obj, name)
                self.assertEqual(bad.code, "TM-E-CLAIMS", name)
            p = os.path.join(d, "ok.json")
            with open(p, "w") as f:
                f.write('{"claims": []}')
            obj, bad = tool.load_claims(p)
            self.assertIsNone(bad)
            self.assertEqual(obj, {"claims": []})
            obj, bad = tool.load_claims(os.path.join(d, "missing.json"))
            self.assertEqual(bad.code, "TM-E-CLAIMS")


# --------------------------------------------------------------------------- properties (seeded)

class Properties(unittest.TestCase):
    def test_random_valid_documents_have_no_findings(self):
        for seed in range(60):
            text, n = dg.random_text(seed)
            self.assertEqual([str(f) for f in tool.check_text(text)], [], "seed %d (n=%d)" % (seed, n))

    def test_check_is_deterministic(self):
        for seed in range(20):
            text, _ = dg.random_text(seed)
            self.assertEqual(tool.check_text(text), tool.check_text(text))
            self.assertEqual(text, dg.random_text(seed)[0])

    def test_table_row_order_does_not_matter(self):
        rng = random.Random(4242)
        for seed in range(25):
            text, _ = dg.random_text(seed)
            for name in ("LEVELS", "ELEMENTS", "ASSETS", "CONTROLS", "MATRIX", "WATCH", "ABUSE", "TESTS"):
                text = dg.shuffle_block_rows(text, name, rng)
            self.assertEqual([str(f) for f in tool.check_text(text)], [], "seed %d" % seed)

    def test_every_single_corruption_is_noticed(self):
        rng = random.Random(99)
        corruptions = [
            lambda t, c: dg.set_meta(t, c, "score", "-1"),
            lambda t, c: dg.set_meta(t, c, "L", "-1"),
            lambda t, c: dg.set_meta(t, c, "I", "6"),
            lambda t, c: dg.set_meta(t, c, "rank", "0"),
            lambda t, c: dg.set_meta(t, c, "owner", "NOBODY"),
            lambda t, c: dg.set_meta(t, c, "when", "NEVER"),
            lambda t, c: dg.set_meta(t, c, "band", "SEVERE"),
            lambda t, c: dg.set_meta(t, c, "residual_score", "26"),
            lambda t, c: dg.remove_meta(t, c, "assets"),
            lambda t, c: dg.add_meta(t, c, "L=1"),
            lambda t, c: dg.replace_in_card(t, c, "**residual:**", "**residuel:**"),
            lambda t, c: dg.delete_card_line(t, c, "- M1 ["),
            lambda t, c: dg.replace_in_card(t, c, "(tests: SEC-%s-01)" % c, "(tests: SEC-%s-77)" % c),
        ]
        for seed in range(30):
            text, n = dg.random_text(seed)
            tid = "T%02d" % rng.randint(1, n)
            for k, corrupt in enumerate(corruptions):
                try:
                    bad = corrupt(text, tid)
                except KeyError:
                    continue
                if bad == text:
                    continue
                self.assertTrue(tool.check_text(bad), "seed %d card %s corruption %d passed" % (seed, tid, k))

    def test_no_negative_number_is_ever_accepted(self):
        for key in ("rank", "L", "I", "score", "residual_L", "residual_I", "residual_score"):
            for val in ("-1", "-5", "-0"):
                bad = dg.set_meta(BASE, "T05", key, val)
                self.assertTrue(tool.check_text(bad), "%s=%s was accepted" % (key, val))

    def test_swapping_unequal_neighbours_is_always_noticed(self):
        for seed in range(25):
            text, n = dg.random_text(seed)
            lines = text.split("\n")
            metas = {}
            cur = None
            for s in lines:
                if s.startswith("### T"):
                    cur = s[4:7]
                if cur and s.startswith("`rank="):
                    m = re.search(r"L=(\d); I=(\d); score=(\d+)", s)
                    metas[cur] = (int(m.group(3)), int(m.group(2)))
            ids = sorted(metas)
            for a, b in zip(ids, ids[1:]):
                if metas[a] != metas[b]:
                    bad = dg.swap_cards(text, a, b)
                    self.assertIn("TM-RANK", codes_of(tool.check_text(bad)), "seed %d %s/%s" % (seed, a, b))
                    break

    def test_write_summary_restores_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            for seed in range(8):
                text, _ = dg.random_text(seed)
                broken = _summary_placeholder(text)
                p = os.path.join(d, "doc%d.md" % seed)
                with open(p, "w", encoding="utf-8", newline="\n") as f:
                    f.write(broken)
                self.assertIsNone(tool.write_summary(p))
                with open(p, encoding="utf-8", newline="") as f:
                    once = f.read()
                self.assertEqual(once, text, "seed %d" % seed)
                self.assertIsNone(tool.write_summary(p))
                with open(p, encoding="utf-8", newline="") as f:
                    self.assertEqual(f.read(), once)

    def test_random_documents_with_a_planted_defect_fail(self):
        rng = random.Random(555)
        for seed in range(40):
            text, n = dg.random_text(seed)
            tid = "T%02d" % rng.randint(1, n)
            new_score = int(dg.get_meta(text, tid, "score")) + rng.randint(1, 3)
            bad = dg.set_meta(text, tid, "score", str(new_score))
            want = "TM-SCORE" if new_score <= 25 else "TM-RANGE"
            self.assertIn(want, codes_of(tool.check_text(bad)), "seed %d" % seed)


# --------------------------------------------------------------------------- the real document

def _real_text():
    with open(DOC, encoding="utf-8") as f:
        return f.read()


def _real_cards():
    """Independent re-parse of the meta lines (does not use the tool)."""
    cards = []
    cur = None
    text = _real_text()
    lines = text.split("\n")
    b = lines.index("<!-- TM:CARDS:BEGIN -->")
    e = lines.index("<!-- TM:CARDS:END -->")
    for s in lines[b + 1:e]:
        m = re.match(r"### (T\d\d) - ", s)
        if m:
            cur = {"id": m.group(1)}
            cards.append(cur)
        elif cur is not None and s.startswith("`") and s.endswith("`"):
            for tok in s[1:-1].split("; "):
                k, v = tok.split("=", 1)
                cur[k] = v
    return cards


class RealDocument(unittest.TestCase):
    def test_zero_findings_with_claims(self):
        claims, bad = tool.load_claims(CLAIMS)
        self.assertIsNone(bad)
        f = tool.check_text(_real_text(), claims=claims)
        self.assertEqual([str(x) for x in f], [])

    def test_twenty_cards_ranked_one_to_twenty(self):
        cards = _real_cards()
        self.assertEqual(len(cards), 20)
        self.assertEqual([int(c["rank"]) for c in cards], list(range(1, 21)))
        self.assertEqual([c["id"] for c in cards], ["T%02d" % n for n in range(1, 21)])

    def test_scores_bands_and_order_recomputed_independently(self):
        cards = _real_cards()
        prev = None
        for c in cards:
            l, i, s = int(c["L"]), int(c["I"]), int(c["score"])
            self.assertTrue(1 <= l <= 5 and 1 <= i <= 5)
            self.assertEqual(s, l * i, c["id"])
            want = "CRITICAL" if s >= 20 else "HIGH" if s >= 15 else "MEDIUM" if s >= 10 else "LOW"
            self.assertEqual(c["band"], want, c["id"])
            rl, ri, rs = int(c["residual_L"]), int(c["residual_I"]), int(c["residual_score"])
            self.assertEqual(rs, rl * ri, c["id"])
            self.assertLessEqual(rs, s, c["id"])
            key = (-s, -i, int(c["id"][1:]))
            if prev is not None:
                self.assertLessEqual(prev, key, c["id"])
            prev = key
            if s >= 20:
                self.assertEqual(c["when"], "P0", c["id"])
            if s >= 15:
                self.assertIn(c["when"], ("P0", "P1"), c["id"])

    def test_every_threat_has_an_allowed_owner(self):
        for c in _real_cards():
            self.assertIn(c["owner"], ("DEV-06", "DEV-08", "DEV-09", "FOUNDER"), c["id"])

    def test_nine_abuse_cases_are_present_and_mapped(self):
        text = _real_text()
        cards = _real_cards()
        mapped = {}
        for c in cards:
            for a in c["abuse"].split(","):
                if a != "none":
                    mapped[a] = c["id"]
        self.assertEqual(sorted(mapped), ["AC-%02d" % n for n in range(1, 10)])
        for phrase in ("PAN enumeration", "Credential stuffing on CA accounts", "Malicious document upload",
                       "IDOR on client returns", "Refund bank-account tampering", "Payment-webhook forgery",
                       "Insider access", "Look-alike phishing domain", "Support social engineering"):
            self.assertIn(phrase, text)

    def test_no_approval_or_verification_is_claimed(self):
        text = _real_text()
        self.assertRegex(text, r"(?m)^status: DRAFT_UNAPPROVED$")
        self.assertRegex(text, r"(?m)^source_verification: NOT_DONE$")
        self.assertRegex(text, r"(?m)^test_status_policy: ALL_NOT_WRITTEN$")
        flags = re.search(r"(?m)^flags: (.*)$", text).group(1)
        for name in ("approved", "security_reviewed", "pentested", "ca_reviewed", "filing_ready", "production_ready"):
            self.assertIn("%s=false" % name, flags)
        for s in text.split("\n"):
            if re.match(r"\| C\d\d \|", s):
                self.assertNotIn("SOURCE_READ_5_5_0", s, s[:60])

    def test_every_catalogue_test_is_not_written(self):
        rows = [s for s in _real_text().split("\n") if s.startswith("| SEC-T")]
        self.assertGreaterEqual(len(rows), 80)
        for s in rows:
            self.assertTrue(s.rstrip().endswith("| NOT_WRITTEN |"), s[:40])

    def test_capacity_figures_are_labelled_targets(self):
        for s in _real_text().split("\n"):
            if any(k in s for k in ("100,000", "30 concurrent", "p95")):
                self.assertTrue("TARGET" in s or "NOT_MEASURED" in s, s[:80])

    def test_claims_file_matches_the_document(self):
        text = _real_text()
        data = json.load(open(CLAIMS, encoding="utf-8"))
        ids = [c["id"] for c in data["claims"]]
        self.assertEqual(len(ids), len(set(ids)))
        for c in data["claims"]:
            row = re.search(r"(?m)^\| %s \|.*$" % c["control"], text)
            self.assertIsNotNone(row, c["id"])
            self.assertIn(c["id"], row.group(0), c["id"])


# --------------------------------------------------------------------------- command line

class CommandLine(unittest.TestCase):
    def test_real_document_exit_zero(self):
        r = run_cli(["--doc", DOC])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RESULT: OK (0 findings)", r.stdout)

    def test_defect_gives_exit_one_and_names_the_code(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "doc.md")
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(dg.set_meta(BASE, "T01", "score", "21"))
            r = run_cli(["--doc", p, "--no-claims"])
            self.assertEqual(r.returncode, 1)
            self.assertIn("TM-SCORE", r.stdout)

    def test_missing_file_exit_two(self):
        r = run_cli(["--doc", os.path.join(HERE, "no_such_file.md"), "--no-claims"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("TM-E-NOFILE", r.stdout)

    def test_directory_exit_two(self):
        r = run_cli(["--doc", HERE, "--no-claims"])
        self.assertEqual(r.returncode, 2)

    def test_ten_megabyte_file_exit_two_with_clear_code(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "big.md")
            with open(p, "wb") as f:
                f.write(b"A" * 10000000)
            r = run_cli(["--doc", p, "--no-claims"])
            self.assertEqual(r.returncode, 2)
            self.assertIn("TM-E-TOOBIG", r.stdout)

    def test_bad_claims_file_exit_two(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "claims.json")
            with open(c, "w") as f:
                f.write('{"claims": [], "claims": []}')
            r = run_cli(["--doc", DOC, "--claims", c])
            self.assertEqual(r.returncode, 2)
            self.assertIn("TM-E-CLAIMS", r.stdout)

    def test_json_output_parses(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "doc.md")
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(dg.set_meta(BASE, "T01", "L", "0"))
            r = run_cli(["--doc", p, "--no-claims", "--json"])
            self.assertEqual(r.returncode, 1)
            obj = json.loads(r.stdout)
            self.assertIn("TM-RANGE", [x["code"] for x in obj["findings"]])

    def test_expected_threats_override(self):
        r = run_cli(["--doc", DOC, "--expected-threats", "19"])
        self.assertEqual(r.returncode, 1)
        self.assertIn("TM-COUNT", r.stdout)

    def test_emit_summary_equals_the_block_in_the_file(self):
        r = run_cli(["--doc", DOC, "--emit-summary"])
        self.assertEqual(r.returncode, 0)
        text = _real_text().split("\n")
        b = text.index("<!-- TM:SUMMARY:BEGIN -->")
        e = text.index("<!-- TM:SUMMARY:END -->")
        self.assertEqual(r.stdout.rstrip("\n").split("\n"), text[b + 1:e])

    def test_emit_summary_handles_crlf_documents(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "doc.md")
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(BASE.replace("\n", "\r\n"))
            r = run_cli(["--doc", p, "--emit-summary"])
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertEqual(r.stdout.rstrip("\n").split("\n"), dg.render_summary(
                dg.build_spec(dg.BASE_LI, random.Random(7))))

    def test_write_summary_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "doc.md")
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(_summary_placeholder(BASE))
            self.assertEqual(run_cli(["--doc", p, "--no-claims"]).returncode, 1)
            self.assertEqual(run_cli(["--doc", p, "--write-summary"]).returncode, 0)
            self.assertEqual(run_cli(["--doc", p, "--no-claims"]).returncode, 0)
            with open(p, encoding="utf-8", newline="") as f:
                self.assertEqual(f.read(), BASE)

    def test_output_is_deterministic(self):
        a = run_cli(["--doc", DOC])
        b = run_cli(["--doc", DOC])
        self.assertEqual((a.returncode, a.stdout), (b.returncode, b.stdout))

    def test_usage_error_exit_two(self):
        r = run_cli([])
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
