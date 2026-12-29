"""Self-contained XSS-escaped A4 printable computation sheet & CA Handoff Packet exporter."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import html
import re
from typing import Any

RE_MONEY = re.compile(r"^-?[0-9]+\.[0-9]{2}$")
EXPORT_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)


def _e(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def fmt_inr(raw: Any) -> str:
    s = str(raw if raw is not None else "0.00").strip()
    if not RE_MONEY.fullmatch(s):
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
    return f"{'-₹' if neg else '₹'}{grouped}.{frac}"


def _is_nonzero_money(val: Any) -> bool:
    if val is None or val == "":
        return False
    try:
        return Decimal(str(val)) != 0
    except InvalidOperation:
        return True


def render_a4_report(record: dict[str, Any]) -> str:
    eng = record.get("engine_result", {})
    opt = record.get("optimizer", {})
    esc = record.get("ca_escalation", {})
    by_reg = eng.get("by_regime", {})
    rn = by_reg.get("NEW") or {}
    ro = by_reg.get("OLD") or {}

    rows_spec = [
        ("Net Salary (s.15–17)", "salary_net"),
        ("House Property Taxable (s.22–24)", "hp_taxable"),
        ("Business / 44AD / 44ADA / F&O", "biz_taxable"),
        ("STCG Normal", "cg_stcg_normal"),
        ("STCG Equity u/s 111A (20%)", "cg_stcg_111a"),
        ("LTCG Equity u/s 112A Taxable (>₹1.25L)", "cg_ltcg_112a_taxable"),
        ("LTCG Other u/s 112 (12.5%)", "cg_ltcg_112_no_index"),
        ("LTCG Property Indexed u/s 112 (20%)", "cg_ltcg_112_indexed"),
        ("Crypto / VDA u/s 115BBH (30%)", "cg_vda_115bbh"),
        ("Other Sources (Normal)", "os_normal"),
        ("Gross Total Income", "gross_total_income"),
        ("Chapter VI-A Deductions", "chapter_via_deductions"),
        ("Rounded Total Income (s.288A)", "total_income_rounded"),
        ("Slab Tax", "slab_tax"),
        ("Special-Rate Tax", "special_rate_tax"),
        ("Rebate u/s 87A", "rebate_87a"),
        ("Marginal Relief (87A)", "marginal_relief_87a"),
        ("Surcharge (Net of Relief & 15% Cap)", "surcharge"),
        ("Health & Education Cess (4%)", "cess"),
        ("Total Tax Liability (s.288B)", "total_tax"),
        ("Interest s.234A", "interest_234a"),
        ("Interest s.234B", "interest_234b"),
        ("Interest s.234C", "interest_234c"),
        ("Late Fee s.234F", "fee_234f"),
        ("Taxes Paid (TDS + TCS + Adv + SAT)", "taxes_paid"),
        ("Net Tax Payable", "net_tax_payable"),
        ("Refund Due", "refund_due"),
    ]
    tr_html = "\n".join(
        f"<tr><td>{_e(lbl)}</td><td class='num'>{_e(fmt_inr(rn.get(k, '0.00')))}</td>"
        f"<td class='num'>{_e(fmt_inr(ro.get(k, '0.00')))}</td></tr>"
        for lbl, k in rows_spec
        if _is_nonzero_money(rn.get(k)) or _is_nonzero_money(ro.get(k)) or k in ("gross_total_income", "total_income_rounded", "total_tax", "net_tax_payable", "refund_due")
    )

    opps_html = "".join(
        f"<li><strong>{_e(o.get('title'))}</strong> — Est. save {_e(fmt_inr(o.get('estimated_saving')))} ({_e(o.get('section'))}): {_e(o.get('detail'))}</li>"
        for o in opt.get("opportunities", [])
    ) or "<li>No additional automated tax-saving levers detected.</li>"

    esc_html = "".join(
        f"<li><strong>{_e(r.get('code', 'TRIGGER'))}</strong>: {_e(r.get('message', r))}</li>"
        for r in esc.get("reasons", [])
    ) or "<li>No mandatory CA escalation triggers detected.</li>"

    rec_reg = "OLD" if eng.get("comparison", {}).get("cheaper_regime") == "OLD" and ro else "NEW"
    ref_wk = (ro if rec_reg == "OLD" else (rn if rn else ro)).get("workings", [])
    wk_html = "".join(
        f"<tr><td>{_e(w.get('step'))}</td><td>{_e(w.get('section_1961'))}</td><td>{_e(w.get('section_2025'))}</td>"
        f"<td>{_e(w.get('label'))}</td><td class='num'>{_e(fmt_inr(w.get('amount')))}</td></tr>"
        for w in ref_wk
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{_e(EXPORT_CSP)}">
<title>ReduceTaxPe (AutoCA v9) Computation Sheet — {_e(record.get('id', 'DRAFT'))}</title>
<style>
  @page {{ size: A4; margin: 14mm; }}
  body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; color: #111827; line-height: 1.4; font-size: 12px; }}
  .banner {{ background: #fff8e6; border: 1.5px solid #b45309; padding: 8px 12px; border-radius: 6px; font-weight: 700; margin-bottom: 12px; }}
  h1 {{ color: #0b4f4a; margin: 0 0 4px; font-size: 20px; }}
  h2 {{ color: #0b4f4a; border-bottom: 1px solid #d1d5db; padding-bottom: 3px; margin: 14px 0 6px; font-size: 14px; }}
  .meta {{ color: #4b5563; margin-bottom: 10px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 4px; }}
  th, td {{ border: 1px solid #d1d5db; padding: 5px 7px; text-align: left; }}
  th {{ background: #e6f2f0; }}
  .num {{ text-align: right; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }}
  .pill {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-weight: 700; background: #e6f2f0; color: #0b4f4a; }}
  ul {{ margin: 4px 0; padding-left: 18px; }}
  .foot {{ margin-top: 16px; font-size: 10px; color: #6b7280; border-top: 1px solid #e5e7eb; padding-top: 6px; }}
</style>
</head>
<body>
  <div class="banner">DRAFT — CALCULATED_UNAPPROVED — Not reviewed by a CA — Not for electronic filing (approved=false, filing_ready=false)</div>
  <h1>ReduceTaxPe Income-Tax Computation &amp; CA Handoff Packet</h1>
  <div class="meta">
    ID: <strong>{_e(record.get('id'))}</strong> &nbsp;|&nbsp;
    Label: <strong>{_e(record.get('label', 'Untitled Return'))}</strong> &nbsp;|&nbsp;
    Period: <strong>{_e(eng.get('period'))} ({_e(eng.get('assessment_year'))})</strong> &nbsp;|&nbsp;
    ITR Form: <span class="pill">{_e(eng.get('itr_form'))}</span> &nbsp;|&nbsp;
    Routing: <span class="pill">{_e(esc.get('tier'))}</span>
  </div>
  <h2>1. Regime Comparison (Exact C++20 __int128 Paise Engine)</h2>
  <table>
    <thead><tr><th>Component</th><th class="num">NEW Regime (s.115BAC / s.202)</th><th class="num">OLD Regime</th></tr></thead>
    <tbody>{tr_html}</tbody>
  </table>
  <h2>2. Auto-CA Tax-Saving Opportunities</h2>
  <ul>{opps_html}</ul>
  <h2>3. CA Escalation Assessment (0.001% Boundary)</h2>
  <p>Complexity Score: <strong>{_e(esc.get('complexity_score'))}/100</strong> &nbsp;|&nbsp; Tier: <strong>{_e(esc.get('tier'))}</strong> &nbsp;|&nbsp; Summary: {_e(esc.get('summary'))}</p>
  <ul>{esc_html}</ul>
  <h2>4. Audit Trail &amp; Dual-Act Section Mapping (ITA 1961 → ITA 2025 — {rec_reg} Regime)</h2>
  <table>
    <thead><tr><th>Step</th><th>ITA 1961</th><th>ITA 2025</th><th>Description</th><th class="num">Amount ({rec_reg})</th></tr></thead>
    <tbody>{wk_html}</tbody>
  </table>
  <div class="foot">
    Generated deterministically by ReduceTaxPe (AutoCA v9, {_e(eng.get('engine'))}). Zero floating-point math.
    Official ITD ITR JSON utility schemas are not embedded in this draft worksheet; verify statutory readings with a practicing CA before filing.
  </div>
</body>
</html>"""
