"""Self-contained A4 printable HTML and diagnostic JSON exporters for TaxDesk compute runs (T5)."""
from __future__ import annotations

import html
import re
from typing import Any

from .store import OPENAPI_CLAIMS_FALSE

RE_MONEY_STR = re.compile(r"^-?[0-9]+\.[0-9]{2}$")
EXPORT_HTML_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
EXPORT_NOTICE_TEXT = (
    "DRAFT_UNAPPROVED diagnostic computation worksheet only. Official Government of India / "
    "Income Tax Department ITR JSON schemas are NOT implemented prior to official schema publication; "
    "never use this export for electronic tax filing or rely on it without independent CA review."
)

_REGIME_ROWS: tuple[tuple[str, str], ...] = (
    ("status", "Computation Status"),
    ("gross_total_income", "Gross Total Income"),
    ("chapter_via_deductions", "Chapter VI-A Deductions"),
    ("total_income_rounded", "Total Income (Rounded)"),
    ("slab_tax", "Slab Tax"),
    ("special_rate_tax", "Special Rate Tax"),
    ("rebate_87a", "Rebate u/s 87A"),
    ("marginal_relief", "Marginal Relief"),
    ("tax_after_rebate", "Tax After Rebate"),
    ("surcharge", "Surcharge"),
    ("cess", "Health & Education Cess (4%)"),
    ("total_tax", "Total Tax Liability"),
    ("taxes_paid", "Taxes Paid / TDS / Advance Tax"),
    ("net_tax_payable", "Net Tax Payable"),
    ("refund_due", "Refund Due"),
)


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def format_inr_str(raw: Any) -> str:
    """Format a two-decimal rupee string using Indian digit grouping cleanly with zero floats."""
    s = str(raw).strip()
    if not RE_MONEY_STR.fullmatch(s):
        return _e(s)
    neg = s.startswith("-")
    if neg:
        s = s[1:]
    whole, frac = s.split(".", 1)
    if len(whole) > 3:
        tail = whole[-3:]
        head = whole[:-3]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        grouped = ",".join(groups) + "," + tail
    else:
        grouped = whole
    prefix = "-Rs " if neg else "Rs "
    return f"{prefix}{grouped}.{frac}"


def _format_value_cell(val: Any) -> str:
    if isinstance(val, dict):
        parts = [f"{_e(k)}: {_format_value_cell(val[k])}" for k in sorted(val)]
        return "; ".join(parts)
    if isinstance(val, list):
        return ", ".join(_format_value_cell(x) for x in val)
    if isinstance(val, str) and RE_MONEY_STR.fullmatch(val.strip()):
        return _e(format_inr_str(val.strip()))
    return _e(val)


def _find_assembler_results(openapi_res: dict[str, Any]) -> dict[str, Any]:
    for pk in openapi_res.get("packs") or []:
        if pk.get("pack_id") == "ASSEMBLER_FY2526" and isinstance(pk.get("results"), dict):
            return dict(pk["results"])
    return {}


def _collect_all_workings(openapi_res: dict[str, Any]) -> list[dict[str, Any]]:
    asm = _find_assembler_results(openapi_res)
    packs = openapi_res.get("packs") or []
    for pk in reversed(packs):
        wk = pk.get("workings")
        if pk.get("pack_id") == "ASSEMBLER_FY2526" and isinstance(wk, list):
            return list(wk)
    merged: list[dict[str, Any]] = []
    for pk in packs:
        wk = pk.get("workings")
        if isinstance(wk, list):
            merged.extend(wk)
    if isinstance(asm.get("workings"), list):
        return list(asm["workings"])
    return merged


def build_json_export(export_ctx: dict[str, Any]) -> dict[str, Any]:
    """Build diagnostic JSON export preserving forced-false claims and masked PAN only."""
    ret = dict(export_ctx["return"])
    run = dict(export_ctx["run"])
    res = dict(run["result"])
    res["claims"] = dict(OPENAPI_CLAIMS_FALSE)
    run["result"] = res
    return {
        "export_version": "1.0-draft",
        "export_format": "json",
        "snapshot_label": "SNAPSHOT_NOT_EXPECTED_VALUE",
        "disclaimer": EXPORT_NOTICE_TEXT,
        "claims": dict(OPENAPI_CLAIMS_FALSE),
        "return": {
            "id": ret["id"],
            "period": ret["period"],
            "regime_pref": ret["regime_pref"],
            "status": ret["status"],
            "label": ret.get("label"),
            "client_id": ret.get("client_id"),
            "client_display_name": export_ctx.get("client_display_name"),
            "pan_masked": export_ctx.get("pan_masked"),
        },
        "run": run,
    }


def render_html_export(export_ctx: dict[str, Any]) -> str:
    """Render a self-contained A4 print-friendly XSS-safe HTML worksheet for one compute run."""
    ret = export_ctx["return"]
    run = export_ctx["run"]
    openapi_res = run["result"]
    asm_res = _find_assembler_results(openapi_res)
    by_regime = asm_res.get("by_regime") if isinstance(asm_res.get("by_regime"), dict) else {}
    new_reg = by_regime.get("NEW") if isinstance(by_regime.get("NEW"), dict) else {}
    old_reg = by_regime.get("OLD") if isinstance(by_regime.get("OLD"), dict) else {}
    comp = asm_res.get("comparison") if isinstance(asm_res.get("comparison"), dict) else {}
    workings = _collect_all_workings(openapi_res)
    packs = openapi_res.get("packs") if isinstance(openapi_res.get("packs"), list) else []

    regime_rows_html: list[str] = []
    for key, title in _REGIME_ROWS:
        nv = new_reg.get(key)
        ov = old_reg.get(key)
        if nv is None and ov is None:
            continue
        nv_disp = _e(format_inr_str(nv)) if (nv is not None and RE_MONEY_STR.fullmatch(str(nv))) else _e(nv if nv is not None else "-")
        ov_disp = _e(format_inr_str(ov)) if (ov is not None and RE_MONEY_STR.fullmatch(str(ov))) else _e(ov if ov is not None else "-")
        regime_rows_html.append(
            f"<tr><td>{_e(title)}</td><td class='num'>{nv_disp}</td><td class='num'>{ov_disp}</td></tr>"
        )

    scope_items: list[str] = []
    for pk in packs:
        pid = _e(pk.get("pack_id", "unknown"))
        for sb in pk.get("scope_blocked") or []:
            if isinstance(sb, dict):
                code = _e(sb.get("reason_code") or sb.get("code") or "SCOPE_BLOCKED")
                msg = _e(sb.get("message") or sb.get("detail") or sb)
                scope_items.append(f"<li><strong>{pid} [{code}]</strong>: {msg}</li>")
            else:
                scope_items.append(f"<li><strong>{pid}</strong>: {_e(sb)}</li>")
        for wn in pk.get("warnings") or []:
            scope_items.append(f"<li><strong>{pid} [WARNING]</strong>: {_e(wn)}</li>")

    working_rows: list[str] = []
    for wk in workings:
        vals = wk.get("values") if isinstance(wk.get("values"), dict) else {}
        in_str = _format_value_cell(vals.get("inputs", "-")) if "inputs" in vals else "-"
        out_str = _format_value_cell(vals.get("outputs", vals)) if "outputs" in vals else _format_value_cell(vals)
        param_parts: list[str] = []
        for pm in vals.get("parameters") or []:
            if isinstance(pm, dict):
                cites = ", ".join(_e(c) for c in (pm.get("citations") or []))
                lvl = _e(pm.get("reading_level", ""))
                pid_s = _e(pm.get("id", ""))
                pval_s = _format_value_cell(pm.get("value", ""))
                param_parts.append(f"<div><strong>{pid_s}</strong>={pval_s} [{lvl}] <em>{cites}</em></div>")
        params_html = "".join(param_parts) if param_parts else "-"
        working_rows.append(
            "<tr>"
            f"<td>{_e(wk.get('step_id', ''))}</td>"
            f"<td>{_e(wk.get('pack_id', ''))}<br><small>{_e(wk.get('regime', ''))} / {_e(wk.get('rule_id', ''))}</small></td>"
            f"<td>{_e(wk.get('label', ''))}</td>"
            f"<td>{in_str}</td>"
            f"<td>{out_str}</td>"
            f"<td>{params_html}</td>"
            "</tr>"
        )

    manifest_rows: list[str] = []
    for pm in run.get("pack_manifest") or []:
        manifest_rows.append(
            f"<tr><td>{_e(pm.get('pack_id', ''))}</td><td>{_e(pm.get('version', ''))}</td>"
            f"<td class='mono'>{_e(pm.get('sha256', ''))}</td></tr>"
        )

    summary_lines_html = "".join(f"<li>{_e(ln)}</li>" for ln in (comp.get("summary_lines") or []))
    claims_html = " | ".join(
        f"<strong>{_e(k)}</strong>: false" for k in sorted(OPENAPI_CLAIMS_FALSE)
    )
    cheaper_txt = _e(comp.get("cheaper_regime", "N/A"))
    diff_txt = _e(format_inr_str(comp["difference_rupees"])) if comp.get("difference_rupees") is not None else "N/A"
    client_line = _e(export_ctx.get("client_display_name") or "Individual / Unlinked")
    pan_line = _e(export_ctx.get("pan_masked") or "N/A")

    return (
        "<!DOCTYPE html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<title>TaxDesk Computation Worksheet - " + _e(run["id"]) + "</title>\n"
        "<style>\n"
        "@page { size: A4; margin: 14mm; }\n"
        "* { box-sizing: border-box; }\n"
        "body { font-family: system-ui, -apple-system, 'Segoe UI', Arial, sans-serif; color: #1a202c; margin: 0; padding: 16px; font-size: 11px; line-height: 1.45; }\n"
        ".banner { background: #fff5f5; border: 2px solid #c53030; padding: 10px 12px; margin-bottom: 12px; }\n"
        ".banner h1 { margin: 0 0 4px 0; font-size: 14px; color: #9b2c2c; }\n"
        ".badge { display: inline-block; background: #edf2f7; border: 1px solid #cbd5e0; padding: 1px 6px; font-size: 10px; font-weight: 600; }\n"
        "h2 { font-size: 13px; border-bottom: 1px solid #cbd5e0; padding-bottom: 3px; margin: 14px 0 6px 0; }\n"
        "table { width: 100%; border-collapse: collapse; margin-bottom: 10px; }\n"
        "th, td { border: 1px solid #cbd5e0; padding: 4px 6px; text-align: left; vertical-align: top; word-break: break-word; }\n"
        "th { background: #f7fafc; font-weight: 600; }\n"
        "td.num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }\n"
        ".mono { font-family: ui-monospace, Consolas, monospace; font-size: 10px; }\n"
        "ul { margin: 4px 0 8px 18px; padding: 0; }\n"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        "<div class=\"banner\">\n"
        "  <h1>DRAFT_UNAPPROVED — DIAGNOSTIC WORKSHEET ONLY</h1>\n"
        "  <div><span class=\"badge\">SNAPSHOT_NOT_EXPECTED_VALUE</span> "
        f"<span class=\"badge\">{_e(run['status'])}</span></div>\n"
        f"  <p style=\"margin:6px 0 4px 0\">{_e(EXPORT_NOTICE_TEXT)}</p>\n"
        f"  <div>Claims: {claims_html}</div>\n"
        "</div>\n"
        "<h2>1. Return &amp; Run Metadata</h2>\n"
        "<table>\n"
        f"  <tr><th>Return ID</th><td class=\"mono\">{_e(ret['id'])}</td><th>Run ID</th><td class=\"mono\">{_e(run['id'])}</td></tr>\n"
        f"  <tr><th>Assessment Year</th><td>{_e(ret['period'])}</td><th>Regime Pref</th><td>{_e(ret['regime_pref'])}</td></tr>\n"
        f"  <tr><th>Return Label</th><td>{_e(ret.get('label') or '-')}</td><th>Created At</th><td>{_e(run['created_at'])}</td></tr>\n"
        f"  <tr><th>Taxpayer / Client</th><td>{client_line}</td><th>Masked PAN</th><td class=\"mono\">{pan_line}</td></tr>\n"
        f"  <tr><th>Input SHA-256</th><td colspan=\"3\" class=\"mono\">{_e(run['input_sha256'])}</td></tr>\n"
        "</table>\n"
        "<h2>2. Regime Comparison &amp; Summary</h2>\n"
        f"<p><strong>Cheaper Regime (Unapproved Draft):</strong> {cheaper_txt} | "
        f"<strong>Difference:</strong> {diff_txt}</p>\n"
        + (f"<ul>{summary_lines_html}</ul>\n" if summary_lines_html else "")
        + "<table>\n"
        "  <tr><th>Component</th><th>NEW Regime</th><th>OLD Regime</th></tr>\n"
        + ("".join(regime_rows_html) if regime_rows_html else "<tr><td colspan=\"3\">No regime numeric breakdown emitted (check scope status).</td></tr>")
        + "\n</table>\n"
        + ("<h2>3. Scope Blockers &amp; Warnings</h2>\n<ul>" + "".join(scope_items) + "</ul>\n" if scope_items else "")
        + "<h2>4. Computation Workings &amp; Cited Parameters</h2>\n"
        "<table>\n"
        "  <tr><th>Step</th><th>Pack / Rule</th><th>Description</th><th>Inputs</th><th>Outputs</th><th>Parameters &amp; Citations</th></tr>\n"
        + ("".join(working_rows) if working_rows else "<tr><td colspan=\"6\">Workings omitted or empty.</td></tr>")
        + "\n</table>\n"
        "<h2>5. Rulepack Manifest Provenance</h2>\n"
        "<table>\n"
        "  <tr><th>Pack ID</th><th>Version</th><th>SHA-256</th></tr>\n"
        + ("".join(manifest_rows) if manifest_rows else "<tr><td colspan=\"3\">None</td></tr>")
        + "\n</table>\n"
        "</body>\n"
        "</html>\n"
    )
