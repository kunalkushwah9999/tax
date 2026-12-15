"""Generate deterministic CA review packets (CSV, A4 printable HTML, summary) for TaxDesk."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import html
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable

CA_REVIEW_DIR = Path(__file__).resolve().parent
DEFAULT_REPO_ROOT = CA_REVIEW_DIR.parent.parent

READING_LEVELS = (
    "PRIMARY_TEXT_READ",
    "EXCERPT",
    "SECONDARY_SOURCE",
    "OFFICIAL_SUMMARY_READ",
    "MEMORY_ONLY",
    "NEEDS_VERIFICATION",
)
PRIORITY_REVIEW_LEVELS = frozenset({"MEMORY_ONLY", "NEEDS_VERIFICATION"})

CSV_COLUMNS = [
    "case_id",
    "plain_description",
    "inputs_summary",
    "engine_status",
    "our_new_regime_tax",
    "our_old_regime_tax",
    "workings_steps",
    "order_dependent",
    "alternative_total",
    "scope_blocked_reasons",
    "parameters_used",
    "ca_verdict",
    "ca_number",
    "ca_name",
    "ca_membership_number",
    "ca_date",
    "ca_comment",
]

SIGNED_DECIMAL_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")
DATE_ISO_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
PACK_ORDER = (
    "HPOS_FY2526",
    "SALEXEMP_FY2526",
    "SETOFF_FY2526",
    "DEDVIA_FY2526",
    "LIABILITY_FY2526",
    "ASSEMBLER_FY2526",
)

# Canonical ADR-011 static inventory extracted directly from repo OPEN_QUESTIONS specs.
STATIC_ADR011_ITEMS: tuple[dict[str, str], ...] = (
    {
        "id": "DEDVIA-RD-01",
        "pack_id": "DEDVIA_FY2526",
        "question": "Can Chapter VI-A deductions be claimed against VDA income taxed under s.115BBH?",
        "default_label": "VDA_EXCLUDED: Rs 1,00,000.00 (DV-RDG-01-01)",
        "alternative_label": "VDA_IN_BASE: Rs 1,50,000.00 (DV-RDG-01-01; diff Rs 50,000.00)",
        "reading_level": "NEEDS_VERIFICATION",
    },
    {
        "id": "DEDVIA-RD-02",
        "pack_id": "DEDVIA_FY2526",
        "question": "Mutual base reduction order between s.80G and s.80GG deductions.",
        "default_label": "80GG_FIRST: Rs 94,000.00 (DV-RDG-02-01)",
        "alternative_label": "80G_FIRST: Rs 1,00,000.00 (DV-RDG-02-01; diff Rs 6,000.00)",
        "reading_level": "NEEDS_VERIFICATION",
    },
    {
        "id": "DEDVIA-RD-03",
        "pack_id": "DEDVIA_FY2526",
        "question": "Qualifying 10% limit allocation order between 100% and 50% s.80G donations.",
        "default_label": "HUNDRED_FIRST: Rs 1,10,000.00 (DV-RDG-03-01)",
        "alternative_label": "FIFTY_FIRST: Rs 70,000.00 (DV-RDG-03-01; diff Rs 40,000.00)",
        "reading_level": "NEEDS_VERIFICATION",
    },
    {
        "id": "DEDVIA-RD-04",
        "pack_id": "DEDVIA_FY2526",
        "question": "Preventive health check-up Rs 5,000.00 aggregate cap split (s.80D(2A)).",
        "default_label": "OPTIMAL: Rs 40,000.00 (DV-RDG-04-01)",
        "alternative_label": "SELF_FAMILY_FIRST: Rs 35,000.00 (DV-RDG-04-01; diff Rs 5,000.00)",
        "reading_level": "NEEDS_VERIFICATION",
    },
    {
        "id": "DEDVIA-RD-05",
        "pack_id": "DEDVIA_FY2526",
        "question": "Non-employee s.80CCD(1) 20% limit base: GTI vs GTI minus special-rate income.",
        "default_label": "GTI: full GTI cap base (DV-RDG-05-01)",
        "alternative_label": "DEDUCTION_BASE: special-rate excluded (DV-RDG-05-01)",
        "reading_level": "NEEDS_VERIFICATION",
    },
    {
        "id": "SETOFF-Q1",
        "pack_id": "SETOFF_FY2526",
        "question": "Inter-head loss absorption order between normal slab income and special-rate buckets (s.71).",
        "default_label": "NORMAL_RATE_FIRST: E1 Old Rs 1,92,500.00 / E2 New Rs 1,10,000.00",
        "alternative_label": "SPECIAL_RATE_FIRST: E1 Old Rs 2,02,500.00 / E2 New Rs 1,05,000.00",
        "reading_level": "NEEDS_VERIFICATION",
    },
    {
        "id": "SETOFF-Q2",
        "pack_id": "SETOFF_FY2526",
        "question": "Whether unabsorbed new-regime house property loss carries forward u/s 71B.",
        "default_label": "HP_LOSS_CF_ALLOWED.NEW=true: Rs 2,50,000.00 carried forward (S02)",
        "alternative_label": "HP_LOSS_CF_ALLOWED.NEW=false: Rs 0.00 carried forward / lapses (S02)",
        "reading_level": "NEEDS_VERIFICATION",
    },
    {
        "id": "ASSEMBLER-G30",
        "pack_id": "ASSEMBLER_FY2526",
        "question": "Whether incomplete deduction inventory (G30) should yield provisional tax or SCOPE_BLOCKED.",
        "default_label": "Provisional CALCULATED_UNAPPROVED with recommendation suppressed",
        "alternative_label": "Fail closed to SCOPE_BLOCKED:INCOMPLETE_DEDUCTION_INVENTORY",
        "reading_level": "NEEDS_VERIFICATION",
    },
)


def to_ascii(value: Any) -> str:
    """Convert any scalar to clean single-line pure 7-bit ASCII without CR/LF breaks."""
    raw = "" if value is None else str(value)
    collapsed = raw.replace("\r", " ").replace("\n", " ")
    return collapsed.encode("ascii", errors="backslashreplace").decode("ascii")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula triggers while preserving valid signed Decimal numbers."""
    text = to_ascii(value)
    if not text:
        return ""
    if SIGNED_DECIMAL_RE.fullmatch(text):
        return text
    if text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def sanitize_html(value: Any) -> str:
    """Strictly HTML-escape text for safe rendering inside offline printable A4 documents."""
    return html.escape(to_ascii(value), quote=True)


def validate_iso_date(date_text: str) -> str:
    """Validate explicit YYYY-MM-DD packet date (or UNSET) without reading wall clock."""
    if date_text == "UNSET":
        return "UNSET"
    if not DATE_ISO_RE.fullmatch(date_text):
        raise ValueError(f"Invalid ISO date {date_text!r}; expected YYYY-MM-DD")
    date.fromisoformat(date_text)
    return date_text


def _load_module(mod_name: str, file_path: Path, sys_path_dir: Path | None = None) -> Any:
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    added: str | None = None
    if sys_path_dir is not None:
        s = str(sys_path_dir)
        if s not in sys.path:
            sys.path.insert(0, s)
            added = s
    try:
        spec = importlib.util.spec_from_file_location(mod_name, file_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load module from {file_path}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        if added is not None and added in sys.path:
            sys.path.remove(added)


def _format_money(val: Any) -> str:
    if val is None or val == "":
        return "N/A"
    s = str(val).strip()
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError):
        return to_ascii(val)
    return f"{d.quantize(Decimal('0.01'))}"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)


def _sources_reading_map(pack_dir: Path) -> dict[str, tuple[str, str]]:
    """Return {source_id: (reading_level, citation_text)} from sources.json."""
    spath = pack_dir / "sources.json"
    out: dict[str, tuple[str, str]] = {}
    if not spath.is_file():
        return out
    doc = _read_json(spath)

    def _add(item: dict[str, Any], key_hint: str = "") -> None:
        sid = str(item.get("id") or item.get("source_id") or key_hint or "")
        rl = str(item.get("reading_level") or item.get("reading") or "NEEDS_VERIFICATION")
        if rl not in READING_LEVELS:
            rl = "NEEDS_VERIFICATION"
        cit = str(item.get("citation") or item.get("title") or item.get("url") or sid)
        if sid:
            out[sid] = (rl, cit)

    if isinstance(doc, list):
        for idx, it in enumerate(doc):
            if isinstance(it, dict):
                _add(it, f"SRC_{idx}")
    elif isinstance(doc, dict):
        container = doc.get("sources") if isinstance(doc.get("sources"), (dict, list)) else doc
        if isinstance(container, dict):
            for k, v in container.items():
                if isinstance(v, dict):
                    _add(v, str(k))
        elif isinstance(container, list):
            for idx, it in enumerate(container):
                if isinstance(it, dict):
                    _add(it, f"SRC_{idx}")
    return out


def extract_rulepack_catalog(repo_root: Path) -> list[dict[str, str]]:
    """Extract sorted list of legal/reading parameters across active repo rulepacks."""
    rp_dir = repo_root / "rulepacks"
    if not rp_dir.is_dir():
        return []
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for pack_id in PACK_ORDER:
        pdir = rp_dir / pack_id
        if not pdir.is_dir():
            continue
        src_map = _sources_reading_map(pdir)
        ppath = pdir / "pack.json"
        rpath = pdir / "rules.json"
        pdoc = _read_json(ppath) if ppath.is_file() else {}
        rdoc = _read_json(rpath) if rpath.is_file() else None

        def _add_param(
            pid: str,
            val: Any,
            cit_1961: str,
            cit_2025: str,
            rl: str,
            src_ref: str,
        ) -> None:
            k = (pack_id, pid)
            if k in seen:
                return
            seen.add(k)
            rl_clean = rl if rl in READING_LEVELS else "NEEDS_VERIFICATION"
            val_s = json.dumps(val, ensure_ascii=True, default=str) if isinstance(val, (dict, list)) else str(val)
            rows.append(
                {
                    "pack_id": pack_id,
                    "param_id": to_ascii(pid),
                    "value": to_ascii(val_s),
                    "citation_1961": to_ascii(cit_1961 or "UNMAPPED"),
                    "citation_2025": to_ascii(cit_2025 or "UNMAPPED"),
                    "reading_level": rl_clean,
                    "source_ref": to_ascii(src_ref or "UNSPECIFIED"),
                }
            )

        # Pattern 1: rules.json list (HPOS, SALEXEMP, LIABILITY, ASSEMBLER)
        if isinstance(rdoc, list):
            for rule in rdoc:
                if not isinstance(rule, dict):
                    continue
                lb = rule.get("legal_basis") if isinstance(rule.get("legal_basis"), dict) else {}
                c1961 = ", ".join(str(x) for x in lb.get("ita_1961", [])) if isinstance(lb.get("ita_1961"), list) else str(lb.get("ita_1961") or "UNMAPPED")
                c2025 = ", ".join(str(x) for x in lb.get("ita_2025", [])) if isinstance(lb.get("ita_2025"), list) else str(lb.get("ita_2025") or "UNMAPPED")
                params = rule.get("parameters")
                if not isinstance(params, dict):
                    continue
                for pname, pspec in params.items():
                    if not isinstance(pspec, dict):
                        continue
                    src = str(pspec.get("source") or "")
                    rl = str(pspec.get("reading_level") or "")
                    cit1 = c1961
                    if src in src_map:
                        if not rl:
                            rl = src_map[src][0]
                        src_cit = src_map[src][1]
                        if cit1 in ("UNMAPPED", "", src):
                            cit1 = src_cit
                        elif src_cit and src_cit not in cit1:
                            cit1 = f"{src}: {src_cit}"
                    if not rl and isinstance(lb.get("ita_1961"), list):
                        for sid in lb["ita_1961"]:
                            if str(sid) in src_map:
                                rl = src_map[str(sid)][0]
                                break
                    if not rl:
                        rl = str(rule.get("reading_level") or rule.get("status") or "NEEDS_VERIFICATION")
                    _add_param(pname, pspec.get("value"), cit1, c2025, rl, src)

        # Pattern 2: DEDVIA parameters.legal + parameters.reading
        if isinstance(pdoc, dict) and isinstance(pdoc.get("parameters"), dict):
            params_top = pdoc["parameters"]
            for sect in ("legal", "reading"):
                sec_obj = params_top.get(sect)
                if not isinstance(sec_obj, dict):
                    continue
                for pname, pspec in sec_obj.items():
                    if not isinstance(pspec, dict):
                        continue
                    cits = pspec.get("citations") or []
                    c1961 = ", ".join(str(x) for x in cits) if isinstance(cits, list) else str(cits)
                    val = pspec.get("value") if sect == "legal" else f"{pspec.get('default')} (alt: {pspec.get('alternative')})"
                    _add_param(
                        pname,
                        val,
                        c1961 or "UNMAPPED",
                        "Chapter VIII (ITA 2025 map: SECONDARY_SOURCE / NEEDS_VERIFICATION)",
                        str(pspec.get("reading_level") or "NEEDS_VERIFICATION"),
                        ",".join(str(x) for x in cits) if isinstance(cits, list) else str(cits),
                    )

        # Pattern 3: SETOFF legal_parameters + reading_parameters
        if isinstance(pdoc, dict):
            for sect in ("legal_parameters", "reading_parameters"):
                sec_obj = pdoc.get(sect)
                if not isinstance(sec_obj, dict):
                    continue
                for pname, pspec in sec_obj.items():
                    if not isinstance(pspec, dict):
                        continue
                    cits = pspec.get("citations") if isinstance(pspec.get("citations"), dict) else {}
                    c61_obj = cits.get("IT_ACT_1961") or {}
                    c25_obj = cits.get("IT_ACT_2025") or {}
                    rl = str(c61_obj.get("reading_level") or "NEEDS_VERIFICATION")
                    val = pspec.get("value") if sect == "legal_parameters" else f"{pspec.get('default')} (alt: {pspec.get('alternative')})"
                    _add_param(
                        pname,
                        val,
                        str(c61_obj.get("ref") or "UNMAPPED"),
                        str(c25_obj.get("ref") or "UNMAPPED"),
                        rl,
                        f"{pack_id}.pack.json",
                    )

    rows.sort(key=lambda r: (r["pack_id"], r["param_id"]))
    return rows


def _summarize_golden_inputs(case: dict[str, Any]) -> str:
    salaries = case.get("salary_by_employer") or []
    sal_known = True
    sal_total = Decimal("0.00")
    for e in salaries:
        raw_g = e.get("gross_salary_before_standard_deduction")
        if raw_g is None:
            sal_known = False
        else:
            sal_total += Decimal(str(raw_g))
    intr = case.get("interest") or {}
    int_sav = _format_money(intr.get("eligible_savings")) if intr.get("eligible_savings") is not None else "UNKNOWN"
    int_fd = _format_money(intr.get("eligible_bank_fd")) if intr.get("eligible_bank_fd") is not None else "UNKNOWN"
    ded = case.get("deductions") or {}
    d_parts = []
    for k in sorted(ded):
        v = ded[k]
        if v is None:
            d_parts.append(f"{k}=UNKNOWN")
        else:
            try:
                if Decimal(str(v)) > Decimal("0.00"):
                    d_parts.append(f"{k}={_format_money(v)}")
            except (InvalidOperation, ValueError):
                d_parts.append(f"{k}={to_ascii(v)}")
    scr = [k for k, v in sorted((case.get("screening") or {}).items()) if v is True]
    sal_disp = _format_money(sal_total) if sal_known else "UNKNOWN"
    parts = [
        f"residency={case.get('residency')}",
        f"dob={case.get('dob')}",
        f"regime={case.get('regime')}",
        f"gross_salary={sal_disp} ({len(salaries)} emp)",
        f"interest_sav={int_sav}",
        f"interest_fd={int_fd}",
        f"ded_complete={case.get('deduction_inventory_complete')}",
    ]
    if d_parts:
        parts.append("deductions=[" + ", ".join(d_parts) + "]")
    if scr:
        parts.append("screening_true=" + ",".join(scr))
    return "; ".join(parts)


def _summarize_itr_inputs(case: dict[str, Any]) -> str:
    facts = case.get("facts") or {}
    non_base = [f"{k}={facts[k]}" for k in sorted(facts) if facts[k] not in ("NO", "NONE", "YES", "ROR") or k in ("director", "unlisted_equity", "esop_deferred_tax", "tds_194n")]
    return "; ".join(non_base) if non_base else "; ".join(f"{k}={facts[k]}" for k in sorted(facts))


def _format_workings(workings: list[dict[str, Any]]) -> str:
    items = []
    for w in workings:
        sid = w.get("step_id") or w.get("pack_id") or "STEP"
        lbl = w.get("description") or w.get("rule_id") or w.get("title") or w.get("summary") or ""
        reg = w.get("regime") or ""
        amt = w.get("amount") or w.get("value") or ""
        tag = f"{sid}[{reg}]" if reg else str(sid)
        items.append(f"{tag}: {lbl} = {amt}".strip(" ="))
    return " | ".join(items)


def _params_for_packs(pack_ids: list[str], catalog: list[dict[str, str]]) -> str:
    pid_set = set(pack_ids)
    relevant = [p for p in catalog if p["pack_id"] in pid_set]
    if not relevant:
        relevant = [p for p in catalog if p["pack_id"] == "ASSEMBLER_FY2526"]
    rendered = []
    for p in relevant:
        rendered.append(
            f"{p['pack_id']}.{p['param_id']}={p['value']} "
            f"[1961: {p['citation_1961']} | 2025: {p['citation_2025']} | {p['reading_level']}]"
        )
    return " ; ".join(rendered)


def _render_html_table(
    *,
    title: str,
    subtitle: str,
    packet_date: str,
    rows: list[dict[str, str]],
    landscape: bool = True,
) -> str:
    page_size = "A4 landscape" if landscape else "A4 portrait"
    head_cells = "".join(f"<th>{sanitize_html(col)}</th>" for col in CSV_COLUMNS)
    body_rows = []
    for row in rows:
        cells = "".join(
            f"<td class=\"col-{sanitize_html(col)}\">{sanitize_html(row.get(col, ''))}</td>"
            for col in CSV_COLUMNS
        )
        body_rows.append(f"<tr>{cells}</tr>")
    return "\n".join(
        [
            "<!DOCTYPE html>",
            "<html lang=\"en\">",
            "<head>",
            "<meta charset=\"utf-8\">",
            f"<title>{sanitize_html(title)}</title>",
            "<style>",
            f"@page {{ size: {page_size}; margin: 10mm; }}",
            "body { font-family: Arial, Helvetica, sans-serif; font-size: 9pt; color: #111; margin: 12px; }",
            ".banner { border: 2px solid #900; background: #fff4f4; padding: 8px 10px; margin-bottom: 10px; font-weight: bold; }",
            ".meta { font-size: 8.5pt; color: #333; margin-bottom: 10px; }",
            "table { width: 100%; border-collapse: collapse; table-layout: auto; page-break-inside: auto; }",
            "tr { page-break-inside: avoid; }",
            "th, td { border: 1px solid #444; padding: 4px 5px; vertical-align: top; text-align: left; word-break: break-word; font-size: 7.5pt; }",
            "th { background: #eaeaea; }",
            ".col-ca_verdict, .col-ca_number, .col-ca_name, .col-ca_membership_number, .col-ca_date, .col-ca_comment { min-width: 65px; background: #fafafa; }",
            "</style>",
            "</head>",
            "<body>",
            "<div class=\"banner\">DRAFT - NOT REVIEWED BY A CA - NOT FOR FILING. Synthetic inputs only. Claims: approved=false, filing_ready=false, ca_reviewed=false.</div>",
            f"<h1>{sanitize_html(title)}</h1>",
            f"<div class=\"meta\">{sanitize_html(subtitle)} | Packet Date: {sanitize_html(packet_date)} | Rows: {len(rows)}</div>",
            f"<table><thead><tr>{head_cells}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>",
            "</body>",
            "</html>",
            "",
        ]
    )


def _render_summary_html(summary: dict[str, Any]) -> str:
    hist_rows = "".join(
        f"<tr><td>{sanitize_html(lvl)}</td><td>{summary['reading_level_counts'].get(lvl, 0)}</td></tr>"
        for lvl in READING_LEVELS
    )
    priority_rows = "".join(
        "<tr>"
        f"<td>{sanitize_html(p['pack_id'])}</td>"
        f"<td>{sanitize_html(p['param_id'])}</td>"
        f"<td>{sanitize_html(p['value'])}</td>"
        f"<td>{sanitize_html(p['citation_1961'])}</td>"
        f"<td>{sanitize_html(p['citation_2025'])}</td>"
        f"<td><strong>{sanitize_html(p['reading_level'])}</strong></td>"
        "</tr>"
        for p in summary["priority_check_parameters"]
    )
    adr_rows = "".join(
        "<tr>"
        f"<td>{sanitize_html(q['id'])}</td>"
        f"<td>{sanitize_html(q['pack_id'])}</td>"
        f"<td>{sanitize_html(q['question'])}</td>"
        f"<td>{sanitize_html(q['default_label'])}</td>"
        f"<td>{sanitize_html(q['alternative_label'])}</td>"
        f"<td>{sanitize_html(q['reading_level'])}</td>"
        "</tr>"
        for q in summary["adr011_open_questions"]
    )
    rt_rows = "".join(
        "<tr>"
        f"<td>{sanitize_html(item['case_id'])}</td>"
        f"<td>{sanitize_html(item['regime'])}</td>"
        f"<td>{sanitize_html(item['question_id'])}</td>"
        f"<td>{sanitize_html(item['amount_used'])}</td>"
        f"<td>{sanitize_html(item['alternative_amount'])}</td>"
        "</tr>"
        for item in summary["runtime_order_dependent_cases"]
    ) or "<tr><td colspan=\"5\">None triggered across the 30 golden inputs (ADR-011 static table above still applies).</td></tr>"

    return "\n".join(
        [
            "<!DOCTYPE html>",
            "<html lang=\"en\">",
            "<head>",
            "<meta charset=\"utf-8\">",
            "<title>TaxDesk CA Review Summary (DRAFT_UNAPPROVED)</title>",
            "<style>",
            "@page { size: A4 portrait; margin: 12mm; }",
            "body { font-family: Arial, Helvetica, sans-serif; font-size: 9.5pt; color: #111; margin: 14px; }",
            ".banner { border: 2px solid #900; background: #fff4f4; padding: 8px 10px; margin-bottom: 12px; font-weight: bold; }",
            "table { width: 100%; border-collapse: collapse; margin-bottom: 16px; }",
            "th, td { border: 1px solid #444; padding: 5px; text-align: left; vertical-align: top; font-size: 8.5pt; }",
            "th { background: #eaeaea; }",
            "</style>",
            "</head>",
            "<body>",
            "<div class=\"banner\">DRAFT - NOT REVIEWED BY A CA - NOT FOR FILING. Approvals: 0/30 golden cases, 0/12 ITR-form cases.</div>",
            "<h1>TaxDesk Independent CA Review Summary</h1>",
            f"<p>Packet Date: {sanitize_html(summary['packet_date'])} | Priority Unverified Parameters (MEMORY_ONLY + NEEDS_VERIFICATION): <strong>{summary['priority_check_count']}</strong> / {summary['total_parameters']}</p>",
            "<h2>1. Parameter Reading Level Distribution</h2>",
            f"<table><thead><tr><th>Reading Level</th><th>Count</th></tr></thead><tbody>{hist_rows}</tbody></table>",
            "<h2>2. Priority Review Table (MEMORY_ONLY and NEEDS_VERIFICATION - Verify First)</h2>",
            f"<table><thead><tr><th>Pack</th><th>Parameter</th><th>Value</th><th>ITA 1961 Citation</th><th>ITA 2025 Citation</th><th>Reading Level</th></tr></thead><tbody>{priority_rows}</tbody></table>",
            "<h2>3. Open ADR-011 Statutory Questions (Both Rupee Numbers)</h2>",
            f"<table><thead><tr><th>ID</th><th>Pack</th><th>Question for CA</th><th>Default Reading</th><th>Alternative Reading</th><th>Reading</th></tr></thead><tbody>{adr_rows}</tbody></table>",
            "<h2>4. Runtime ORDER_DEPENDENT Findings Observed in Golden Run</h2>",
            f"<table><thead><tr><th>Case ID</th><th>Regime</th><th>Question ID</th><th>Default Tax Used</th><th>Alternative Total</th></tr></thead><tbody>{rt_rows}</tbody></table>",
            "</body>",
            "</html>",
            "",
        ]
    )


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        for row in rows:
            writer.writerow([sanitize_csv_cell(row.get(col, "")) for col in CSV_COLUMNS])


def generate_ca_packet(
    *,
    repo_root: Path = DEFAULT_REPO_ROOT,
    out_dir: Path,
    packet_date: str | None = None,
    golden_doc: dict[str, Any] | None = None,
    itr_doc: dict[str, Any] | None = None,
    assembler_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    itr_eval_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    param_catalog: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Generate deterministic CA review artifacts into out_dir without touching repo files."""
    if packet_date is not None:
        resolved_date = validate_iso_date(packet_date)
    elif golden_doc is not None and isinstance(golden_doc.get("prepared_on"), str):
        resolved_date = validate_iso_date(golden_doc["prepared_on"])
    elif (repo_root / "taxdesk" / "golden_cases_v0.json").is_file():
        g_meta = _read_json(repo_root / "taxdesk" / "golden_cases_v0.json")
        resolved_date = validate_iso_date(str(g_meta.get("prepared_on") or "UNSET"))
    else:
        resolved_date = "UNSET"

    if golden_doc is None:
        gpath = repo_root / "taxdesk" / "golden_cases_v0.json"
        golden_doc = _read_json(gpath)
    if itr_doc is None:
        ipath = repo_root / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json"
        itr_doc = _read_json(ipath)

    if assembler_fn is None:
        asm_mod = _load_module("taxdesk_ca_asm", repo_root / "rulepacks" / "ASSEMBLER_FY2526" / "reference_model.py")
        assembler_fn = asm_mod.run_golden_case
    if itr_eval_fn is None:
        ver_mod = _load_module(
            "taxdesk_ca_itr_verifier",
            repo_root / "taxdesk" / "itr_forms" / "verifier.py",
            sys_path_dir=repo_root / "taxdesk" / "itr_forms",
        )
        itr_eval_fn = ver_mod.evaluate

    catalog = extract_rulepack_catalog(repo_root) if param_catalog is None else sorted(
        list(param_catalog), key=lambda r: (r["pack_id"], r["param_id"])
    )

    golden_rows: list[dict[str, str]] = []
    runtime_od: list[dict[str, str]] = []

    for case in sorted(golden_doc["cases"], key=lambda c: str(c["case_id"])):
        cid = str(case["case_id"])
        res = assembler_fn(case)
        by_reg = res.get("by_regime") or {}
        new_obj = by_reg.get("NEW")
        old_obj = by_reg.get("OLD")
        new_tax = _format_money(new_obj.get("total_tax")) if isinstance(new_obj, dict) else "N/A"
        old_tax = _format_money(old_obj.get("total_tax")) if isinstance(old_obj, dict) else "N/A"
        if res.get("status") == "SCOPE_BLOCKED":
            if not isinstance(new_obj, dict):
                new_tax = "SCOPE_BLOCKED"
            if not isinstance(old_obj, dict):
                old_tax = "SCOPE_BLOCKED"

        warnings = res.get("warnings") or []
        oqs = res.get("open_questions") or []
        od_flag = "true" if any(w.get("code") == "ORDER_DEPENDENT" for w in warnings) or bool(oqs) else "false"
        alt_parts = []
        for q in oqs:
            q_id = to_ascii(q.get("question_id") or q.get("id") or "OQ")
            reg = to_ascii(q.get("regime") or "")
            u_amt = _format_money(q.get("amount_used"))
            a_amt = _format_money(q.get("alternative_amount"))
            alt_parts.append(f"{q_id}[{reg}]: used={u_amt} alt={a_amt}")
            runtime_od.append(
                {
                    "case_id": cid,
                    "regime": reg,
                    "question_id": q_id,
                    "amount_used": u_amt,
                    "alternative_amount": a_amt,
                }
            )
        alt_str = "; ".join(alt_parts) if alt_parts else "NONE"
        sb_str = "; ".join(f"{b.get('code')}: {b.get('reason')}" for b in (res.get("scope_blocked") or [])) or "NONE"
        pack_ids = [str(p.get("pack_id")) for p in (res.get("packs") or []) if p.get("pack_id")]

        golden_rows.append(
            {
                "case_id": cid,
                "plain_description": to_ascii(case.get("title") or case.get("notes") or cid),
                "inputs_summary": _summarize_golden_inputs(case),
                "engine_status": to_ascii(res.get("status") or "UNKNOWN"),
                "our_new_regime_tax": new_tax,
                "our_old_regime_tax": old_tax,
                "workings_steps": _format_workings(res.get("workings") or []) or "NONE",
                "order_dependent": od_flag,
                "alternative_total": alt_str,
                "scope_blocked_reasons": sb_str,
                "parameters_used": _params_for_packs(pack_ids, catalog),
                "ca_verdict": "",
                "ca_number": "",
                "ca_name": "",
                "ca_membership_number": "",
                "ca_date": "",
                "ca_comment": "",
            }
        )

    itr_rows: list[dict[str, str]] = []
    for case in sorted(itr_doc["cases"], key=lambda c: str(c["case_id"])):
        cid = str(case["case_id"])
        ev = itr_eval_fn(case["facts"])
        forms = ev.get("forms") or {}
        form_evals = " | ".join(
            f"{fn}={forms[fn].get('status')} ({','.join(forms[fn].get('reasons') or []) or 'eligible'})"
            for fn in sorted(forms)
        )
        sug = (ev.get("suggestion") or {}).get("form") or "CANNOT_DETERMINE"
        q_text = to_ascii(case.get("reviewer_question") or "")
        desc = f"{case.get('title') or cid} -- {case.get('persona') or ''}"
        if q_text:
            desc += f" [Question: {q_text}]"

        itr_rows.append(
            {
                "case_id": cid,
                "plain_description": to_ascii(desc),
                "inputs_summary": _summarize_itr_inputs(case),
                "engine_status": f"DRAFT_ITR_SUGGESTION:{to_ascii(sug)}",
                "our_new_regime_tax": "N/A (Form Eligibility)",
                "our_old_regime_tax": "N/A (Form Eligibility)",
                "workings_steps": to_ascii(form_evals),
                "order_dependent": "false",
                "alternative_total": "NONE",
                "scope_blocked_reasons": "NONE" if sug != "CANNOT_DETERMINE" else "MULTIPLE_OR_UNDETERMINED",
                "parameters_used": "ITR_FORM_APPLICABILITY_AY2026_27_V2 [Official CBDT Form Instructions; reading_level=OFFICIAL_SUMMARY_READ / NEEDS_VERIFICATION]",
                "ca_verdict": "",
                "ca_number": "",
                "ca_name": "",
                "ca_membership_number": "",
                "ca_date": "",
                "ca_comment": "",
            }
        )

    counts = Counter(p["reading_level"] for p in catalog)
    reading_hist = {lvl: counts.get(lvl, 0) for lvl in READING_LEVELS}
    priority_params = [p for p in catalog if p["reading_level"] in PRIORITY_REVIEW_LEVELS]

    summary_doc = {
        "schema_version": "1.0",
        "status": "DRAFT_UNAPPROVED",
        "packet_date": resolved_date,
        "claims": {
            "approved": False,
            "filing_ready": False,
            "ca_reviewed": False,
            "production_ready": False,
            "independent_ca_approved": False,
        },
        "golden_case_count": len(golden_rows),
        "itr_case_count": len(itr_rows),
        "approved_golden_cases": int(golden_doc.get("approved_case_count", 0)),
        "approved_itr_cases": int(itr_doc.get("approved_case_count", 0)),
        "total_parameters": len(catalog),
        "priority_check_count": len(priority_params),
        "reading_level_counts": reading_hist,
        "priority_check_parameters": priority_params,
        "adr011_open_questions": list(STATIC_ADR011_ITEMS),
        "runtime_order_dependent_cases": sorted(runtime_od, key=lambda x: (x["case_id"], x["regime"], x["question_id"])),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "ca_golden_cases.csv", golden_rows)
    (out_dir / "ca_golden_cases.html").write_text(
        _render_html_table(
            title="TaxDesk CA Review Sheet - 30 Golden Cases (FY 2025-26 / AY 2026-27)",
            subtitle="Income-tax Act, 1961; Resident Individual; Calculator Draft Outputs Only",
            packet_date=resolved_date,
            rows=golden_rows,
            landscape=True,
        ),
        encoding="utf-8",
        newline="\n",
    )
    _write_csv(out_dir / "ca_itr_cases.csv", itr_rows)
    (out_dir / "ca_itr_cases.html").write_text(
        _render_html_table(
            title="TaxDesk CA Review Sheet - 12 ITR Form Eligibility Cases (AY 2026-27)",
            subtitle="Form Applicability Verification (ITR-1, ITR-2, ITR-3, ITR-4)",
            packet_date=resolved_date,
            rows=itr_rows,
            landscape=True,
        ),
        encoding="utf-8",
        newline="\n",
    )
    (out_dir / "ca_summary.json").write_text(
        json.dumps(summary_doc, indent=2, ensure_ascii=True, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (out_dir / "ca_summary.html").write_text(
        _render_summary_html(summary_doc),
        encoding="utf-8",
        newline="\n",
    )
    note_src = CA_REVIEW_DIR / "CA_ENGAGEMENT_NOTE.md"
    if note_src.is_file():
        (out_dir / "CA_ENGAGEMENT_NOTE.md").write_text(
            note_src.read_text(encoding="utf-8"),
            encoding="utf-8",
            newline="\n",
        )
    return summary_doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic offline CA review packets (Z1).")
    parser.add_argument("--repo", type=Path, default=DEFAULT_REPO_ROOT, help="TaxDesk repository root (read-only).")
    parser.add_argument("--out", type=Path, required=True, help="Output directory outside tracked repo tree.")
    parser.add_argument("--date", default=None, help="Explicit YYYY-MM-DD packet date (deterministic; no wall clock).")
    args = parser.parse_args(argv)
    summary = generate_ca_packet(repo_root=args.repo, out_dir=args.out, packet_date=args.date)
    print(
        json.dumps(
            {
                "status": summary["status"],
                "golden_case_count": summary["golden_case_count"],
                "itr_case_count": summary["itr_case_count"],
                "priority_check_count": summary["priority_check_count"],
                "total_parameters": summary["total_parameters"],
                "claims": summary["claims"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
