"""docgen.py - builds synthetic, valid threat-model documents for the tests (DEV-07 S1).

It is written independently of check_threat_model.py: it never imports the tool, and its
scoring, band and summary code is separate, so that one bug cannot hide in both places.
All content is synthetic.  Python 3 standard library only.
"""

import random

STRIDE = "STRIDE"
OWNERS = ["DEV-06", "DEV-08", "DEV-09", "FOUNDER"]
KINDS = ["UNIT", "API_AUTHZ", "API_SECURITY", "API_HOSTILE", "CONFIG_SCAN", "SCRIPT",
         "INTEGRATION", "BROWSER", "DNS_SCAN", "DRILL", "PROCESS", "PENTEST"]
RUNS = ["CI", "PRE_RELEASE", "DRILL_MONTHLY", "DRILL_QUARTERLY", "MANUAL", "PENTEST"]
BASE_LI = [(4, 5), (4, 5), (4, 4), (4, 4), (4, 4), (3, 5), (3, 5), (5, 3), (3, 4), (3, 4),
           (3, 4), (3, 4), (3, 4), (4, 3), (4, 3), (4, 3), (4, 3), (2, 5), (2, 5), (3, 3)]
N_ELEMENTS = 8
N_ASSETS = 5
FLAGS = ("approved=false, security_reviewed=false, pentested=false, ca_reviewed=false, "
         "filing_ready=false, production_ready=false")


def band(score):
    """Independent band function (hand-written thresholds)."""
    if score >= 20:
        return "CRITICAL"
    if score >= 15:
        return "HIGH"
    if score >= 10:
        return "MEDIUM"
    return "LOW"


def build_spec(li, rng):
    n = len(li)
    order = sorted(range(n), key=lambda k: (-(li[k][0] * li[k][1]), -li[k][1], k))
    threats = []
    for pos, k in enumerate(order, 1):
        l, i = li[k]
        score = l * i
        tid = "T%02d" % pos
        rl = rng.randint(1, l)
        ri = rng.randint(1, i)
        stride = "".join(sorted(rng.sample(STRIDE, rng.randint(1, 3)), key=STRIDE.index))
        elements = sorted(set([(pos - 1) % N_ELEMENTS + 1, (pos + 2) % N_ELEMENTS + 1]))
        if score >= 20:
            when = "P0"
        elif score >= 15:
            when = rng.choice(["P0", "P1"])
        else:
            when = rng.choice(["P0", "P1", "P2", "P3"])
        tests = []
        for j in range(1, rng.randint(2, 4) + 1):
            tests.append({"id": "SEC-%s-%02d" % (tid, j), "kind": rng.choice(KINDS),
                          "level": "L%d" % rng.randint(1, 10), "runs": rng.choice(RUNS),
                          "status": "NOT_WRITTEN"})
        threats.append({
            "id": tid, "rank": pos, "title": "Synthetic threat %d" % pos, "L": l, "I": i,
            "rl": rl, "ri": ri, "owner": rng.choice(OWNERS),
            "with": rng.choice(["none", "DEV-09", "DEV-06,DEV-08"]), "when": when,
            "stride": stride, "elements": elements,
            "assets": sorted(set([(pos - 1) % N_ASSETS + 1, (pos + 1) % N_ASSETS + 1])),
            "mit2_cost": rng.choice(["MED", "HIGH"]), "tests": tests,
            "ctrl_exists": (pos % 2 == 0),
        })
    abuse = {}
    for k in range(9):
        abuse["AC-%02d" % (k + 1)] = "T%02d" % (((k * 2) % n) + 1)
    return {"threats": threats, "abuse": abuse, "n": n}


def _row(cells):
    return "| " + " | ".join(str(c) for c in cells) + " |"


def render_summary(spec):
    out = ["| Rank | ID | Threat | L | I | Score | Band | Residual | Owner | When | Tests |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in spec["threats"]:
        tl = ", ".join("%s (%s)" % (x["id"], x["level"]) for x in sorted(t["tests"], key=lambda z: z["id"]))
        out.append(_row([t["rank"], t["id"], t["title"], t["L"], t["I"], t["L"] * t["I"],
                         band(t["L"] * t["I"]), t["rl"] * t["ri"], t["owner"], t["when"], tl]))
    return out


def render(spec):
    n = spec["n"]
    th = spec["threats"]
    min_score = min(t["L"] * t["I"] for t in th)
    L = []
    L.append("# Synthetic threat model")
    L.append("")
    L.append("<!-- TM:HEADER:BEGIN -->")
    L += ["doc_id: TM-TEST", "doc_version: 0.0.1", "status: DRAFT_UNAPPROVED", "scope: synthetic fixture",
          "source_verification: NOT_DONE", "test_status_policy: ALL_NOT_WRITTEN",
          "expected_threats: %d" % n, "flags: " + FLAGS]
    L.append("<!-- TM:HEADER:END -->")
    L.append("")
    L.append("<!-- TM:LEVELS:BEGIN -->")
    for k in range(1, 11):
        L.append(_row(["L%d" % k, "assumed meaning %d" % k]))
    L.append("<!-- TM:LEVELS:END -->")
    L.append("")
    L.append("<!-- TM:ELEMENTS:BEGIN -->")
    for k in range(1, N_ELEMENTS + 1):
        L.append(_row(["E%02d" % k, "Element %d" % k, "synthetic element note"]))
    L.append("<!-- TM:ELEMENTS:END -->")
    L.append("")
    L.append("<!-- TM:ASSETS:BEGIN -->")
    for k in range(1, N_ASSETS + 1):
        L.append(_row(["A%02d" % k, "Asset %d" % k, "synthetic asset note"]))
    L.append("<!-- TM:ASSETS:END -->")
    L.append("")
    L.append("<!-- TM:CONTROLS:BEGIN -->")
    for t in th:
        status, ev = ("EXISTS", "PROMPT_FACT") if t["ctrl_exists"] else ("UNKNOWN", "NOT_READ")
        L.append(_row(["C%02d" % t["rank"], "Synthetic control %d" % t["rank"], "Server", status, ev, "-",
                       t["id"], t["tests"][0]["id"]]))
    L.append("<!-- TM:CONTROLS:END -->")
    L.append("")
    L.append("<!-- TM:MATRIX:BEGIN -->")
    for e in range(1, N_ELEMENTS + 1):
        cells = ["E%02d" % e, "Element %d" % e]
        for letter in STRIDE:
            ids = [t["id"] for t in th if e in t["elements"] and letter in t["stride"]]
            cells.append(",".join(ids) if ids else "-")
        L.append(_row(cells))
    L.append("<!-- TM:MATRIX:END -->")
    L.append("")
    L.append("<!-- TM:SUMMARY:BEGIN -->")
    L += render_summary(spec)
    L.append("<!-- TM:SUMMARY:END -->")
    L.append("")
    L.append("<!-- TM:CARDS:BEGIN -->")
    abuse_of = {}
    for a, tid in spec["abuse"].items():
        abuse_of.setdefault(tid, []).append(a)
    for t in th:
        score = t["L"] * t["I"]
        L.append("")
        L.append("### %s - %s" % (t["id"], t["title"]))
        L.append("")
        L.append("> Synthetic attack story for %s, written long enough to pass the sixty character minimum." % t["id"])
        L.append("")
        L.append("`rank=%d; L=%d; I=%d; score=%d; band=%s; stride=%s`" % (
            t["rank"], t["L"], t["I"], score, band(score), ",".join(t["stride"])))
        L.append("`owner=%s; with=%s; when=%s`" % (t["owner"], t["with"], t["when"]))
        L.append("`elements=%s; assets=%s; abuse=%s; owasp=none`" % (
            ",".join("E%02d" % e for e in t["elements"]), ",".join("A%02d" % a for a in t["assets"]),
            ",".join(abuse_of.get(t["id"], [])) or "none"))
        L.append("`residual_L=%d; residual_I=%d; residual_score=%d`" % (t["rl"], t["ri"], t["rl"] * t["ri"]))
        L.append("")
        L.append("**exists:**")
        status, ev = ("EXISTS", "PROMPT_FACT") if t["ctrl_exists"] else ("UNKNOWN", "NOT_READ")
        L.append("- C%02d [%s|%s] Synthetic note about the control." % (t["rank"], status, ev))
        L.append("")
        L.append("**missing:**")
        L.append("- Synthetic missing item.")
        L.append("")
        L.append("**mitigations:**")
        L.append("- M1 [LOW] Synthetic first step. (tests: %s)" % t["tests"][0]["id"])
        rest = ", ".join(x["id"] for x in t["tests"][1:])
        L.append("- M2 [%s] Synthetic second step. (tests: %s)" % (t["mit2_cost"], rest))
        L.append("")
        L.append("**residual:** Synthetic residual text for the card.")
    L.append("")
    L.append("<!-- TM:CARDS:END -->")
    L.append("")
    L.append("<!-- TM:WATCH:BEGIN -->")
    ws = min(5, min_score)
    L.append(_row(["W01", "Synthetic watch item", 1, ws, ws, "FOUNDER", "synthetic note"]))
    L.append("<!-- TM:WATCH:END -->")
    L.append("")
    L.append("<!-- TM:ABUSE:BEGIN -->")
    for a in sorted(spec["abuse"]):
        L.append(_row([a, "Synthetic abuse case %s" % a, spec["abuse"][a], "synthetic place", "synthetic control"]))
    L.append("<!-- TM:ABUSE:END -->")
    L.append("")
    L.append("<!-- TM:TESTS:BEGIN -->")
    for t in th:
        for x in t["tests"]:
            L.append(_row([x["id"], t["id"], x["kind"], x["level"], x["runs"],
                           "Synthetic pass criterion for %s" % x["id"], x["status"]]))
    L.append("<!-- TM:TESTS:END -->")
    L.append("")
    return "\n".join(L)


def baseline_text(seed=7):
    return render(build_spec(BASE_LI, random.Random(seed)))


def random_text(seed):
    rng = random.Random(seed)
    n = rng.randint(9, 30)
    li = [(rng.randint(1, 5), rng.randint(1, 5)) for _ in range(n)]
    return render(build_spec(li, rng)), n


# --------------------------------------------------------------------------- text manipulators

def _find_card(lines, tid):
    start = None
    for i, s in enumerate(lines):
        if s.startswith("### %s - " % tid):
            start = i
            break
    if start is None:
        raise KeyError(tid)
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("### T") or lines[j].strip() == "<!-- TM:CARDS:END -->":
            end = j
            break
    return start, end


def set_meta(text, tid, key, value):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    for i in range(s, e):
        if lines[i].startswith("`"):
            toks = lines[i][1:-1].split("; ")
            for k, tok in enumerate(toks):
                if tok.startswith(key + "="):
                    toks[k] = "%s=%s" % (key, value)
                    lines[i] = "`" + "; ".join(toks) + "`"
                    return "\n".join(lines)
    raise KeyError(key)


def get_meta(text, tid, key):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    for i in range(s, e):
        if lines[i].startswith("`"):
            for tok in lines[i][1:-1].split("; "):
                if tok.startswith(key + "="):
                    return tok[len(key) + 1:]
    raise KeyError(key)


def remove_meta(text, tid, key):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    for i in range(s, e):
        if lines[i].startswith("`"):
            toks = lines[i][1:-1].split("; ")
            for k, tok in enumerate(toks):
                if tok.startswith(key + "="):
                    del toks[k]
                    lines[i] = "`" + "; ".join(toks) + "`"
                    return "\n".join(lines)
    raise KeyError(key)


def add_meta(text, tid, token):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    last = None
    for i in range(s, e):
        if lines[i].startswith("`"):
            last = i
    if last is None:
        raise KeyError(tid)
    lines[last] = lines[last][:-1] + "; " + token + "`"
    return "\n".join(lines)


def replace_in_card(text, tid, old, new):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    seg = "\n".join(lines[s:e])
    if old not in seg:
        raise KeyError(old)
    seg = seg.replace(old, new, 1)
    return "\n".join(lines[:s] + seg.split("\n") + lines[e:])


def delete_card(text, tid):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    return "\n".join(lines[:s] + lines[e:])


def duplicate_card(text, tid):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    return "\n".join(lines[:e] + lines[s:e] + lines[e:])


def swap_cards(text, a, b):
    lines = text.split("\n")
    sa, ea = _find_card(lines, a)
    sb, eb = _find_card(lines, b)
    if sa > sb:
        sa, ea, sb, eb = sb, eb, sa, ea
    seg_a, seg_b = lines[sa:ea], lines[sb:eb]
    return "\n".join(lines[:sa] + seg_b + lines[ea:sb] + seg_a + lines[eb:])


def _block(lines, name):
    b = lines.index("<!-- TM:%s:BEGIN -->" % name)
    e = lines.index("<!-- TM:%s:END -->" % name)
    return b, e


def row_index(lines, name, rowid):
    b, e = _block(lines, name)
    for i in range(b + 1, e):
        if lines[i].startswith("| %s |" % rowid):
            return i
    raise KeyError(rowid)


def get_cells(text, name, rowid):
    lines = text.split("\n")
    i = row_index(lines, name, rowid)
    return [c.strip() for c in lines[i].strip()[1:-1].split("|")]


def set_cell(text, name, rowid, col, value):
    lines = text.split("\n")
    i = row_index(lines, name, rowid)
    cells = [c.strip() for c in lines[i].strip()[1:-1].split("|")]
    cells[col] = value
    lines[i] = _row(cells)
    return "\n".join(lines)


def delete_row(text, name, rowid):
    lines = text.split("\n")
    i = row_index(lines, name, rowid)
    del lines[i]
    return "\n".join(lines)


def insert_row(text, name, cells):
    lines = text.split("\n")
    b, e = _block(lines, name)
    lines.insert(e, _row(cells))
    return "\n".join(lines)


def replace_line(text, old_prefix, new_line):
    lines = text.split("\n")
    for i, s in enumerate(lines):
        if s.startswith(old_prefix):
            lines[i] = new_line
            return "\n".join(lines)
    raise KeyError(old_prefix)


def delete_line(text, exact):
    lines = text.split("\n")
    i = lines.index(exact)
    del lines[i]
    return "\n".join(lines)


def shuffle_block_rows(text, name, rng):
    lines = text.split("\n")
    b, e = _block(lines, name)
    rows = lines[b + 1:e]
    rng.shuffle(rows)
    return "\n".join(lines[:b + 1] + rows + lines[e:])


def delete_card_line(text, tid, prefix):
    lines = text.split("\n")
    s, e = _find_card(lines, tid)
    for i in range(s, e):
        if lines[i].startswith(prefix):
            del lines[i]
            return "\n".join(lines)
    raise KeyError(prefix)


def insert_line_after(text, exact, new_line):
    lines = text.split("\n")
    i = lines.index(exact)
    lines.insert(i + 1, new_line)
    return "\n".join(lines)
