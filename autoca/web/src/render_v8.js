/** AutoCA v8 XSS-safe renderers: GSTIN, GSTR-1, GSTR-2B/3B Rule 88A, TDS, Compliance Calendar, Tasks & Jobs. */

import { formatInr } from "./format.js";

function el(tag, className = "", text = null) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== null && text !== undefined) node.textContent = String(text);
  return node;
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

function maskPanDisplay(pan) {
  const s = String(pan || "").trim();
  if (s.length < 5) return "****";
  return `${s.slice(0, 2)}*****${s.slice(-2)}`;
}

export function renderGstinResult(container, info) {
  clear(container);
  if (!info.valid) {
    container.appendChild(el("div", "alert alert-risk", `INVALID GSTIN: ${info.error}`));
    return;
  }
  container.appendChild(
    el(
      "div",
      "alert alert-ok mono",
      `VALID GSTIN · State: ${info.state_code} (${info.state_name}) · Embedded PAN: ${maskPanDisplay(info.pan_embedded)} (${info.entity_type}) · Mod-36 Check: ${info.check_digit}`,
    ),
  );
}

export function renderGstSuiteResult(container, res) {
  clear(container);
  const g1 = res.gstr1 || {};
  const g3 = res.gstr3b_recon || {};
  const so = g3.gstr3b_setoff || {};
  const tot = g1.totals || {};
  const cash = so.cash_payable || {};
  const close = so.closing_itc_balance || {};

  container.appendChild(
    el(
      "div",
      "alert alert-info",
      `${g1.status} · B2CL Threshold: ${formatInr(g1.b2cl_threshold_inr)} (Notif 12/2024) · GSTN Filed: false`,
    ),
  );

  const grid = el("div", "kpi-grid mt-sm");
  for (const [k, v] of [
    ["Output IGST / CGST / SGST", `${formatInr(tot.output_igst)} / ${formatInr(tot.output_cgst)} / ${formatInr(tot.output_sgst)}`],
    ["GSTR-1 Tables (B2B/B2CL/CDNR)", `${g1.tables?.b2b_count ?? 0} / ${g1.tables?.b2cl_count ?? 0} / ${g1.tables?.cdnr_count ?? 0}`],
    ["Eligible ITC (2B Matched)", formatInr(g3.eligible_itc?.total || "0.00")],
    ["Held ITC at Risk (s.16(2)(aa))", formatInr(g3.held_itc_at_risk || "0.00")],
    ["Net Cash Payable (Rule 88A)", formatInr(cash.total || "0.00")],
    ["Closing ITC Balance", formatInr(close.total || "0.00")],
  ]) {
    const b = el("div", "kpi-box");
    b.appendChild(el("div", "kpi-label", k));
    b.appendChild(el("div", "kpi-val", v));
    grid.appendChild(b);
  }
  container.appendChild(grid);

  if ((so.setoff_trace || []).length > 0) {
    container.appendChild(el("h3", "mt-sm", "Rule 88A ITC Utilization Trace"));
    const ul = el("ul", "list-tight");
    for (const st of so.setoff_trace) {
      ul.appendChild(el("li", "mono", `${st.credit} Credit → Output ${st.against}: ${formatInr(st.amount)}`));
    }
    container.appendChild(ul);
  }

  const rows = g3.rows_preview || [];
  if (rows.length > 0) {
    container.appendChild(el("h3", "mt-sm", "GSTR-2B vs Purchase Books Reconciliation"));
    const wrap = el("div", "table-wrap");
    const tbl = el("table");
    const thead = el("thead");
    const htr = el("tr");
    for (const h of ["Supplier GSTIN", "Invoice", "Status", "Books Tax", "2B Tax", "Diff", "Action"]) {
      htr.appendChild(el("th", h.includes("Tax") || h === "Diff" ? "money" : "", h));
    }
    thead.appendChild(htr);
    tbl.appendChild(thead);
    const tbody = el("tbody");
    for (const r of rows) {
      const tr = el("tr");
      tr.appendChild(el("td", "mono", r.supplier_gstin));
      tr.appendChild(el("td", "mono", r.invoice_no));
      const std = el("td");
      const cls = r.status === "EXACT_MATCH" ? "pill pill-mint" : (r.status === "MISSING_IN_BOOKS" ? "pill pill-info" : "pill pill-risk");
      std.appendChild(el("span", cls, r.status));
      tr.appendChild(std);
      tr.appendChild(el("td", "money", formatInr(r.books_tax)));
      tr.appendChild(el("td", "money", formatInr(r.gstr2b_tax)));
      tr.appendChild(el("td", "money", formatInr(r.diff)));
      tr.appendChild(el("td", "muted", r.action));
      tbody.appendChild(tr);
    }
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    container.appendChild(wrap);
  }
}

export function renderTdsResult(container, r) {
  clear(container);
  const cls = r.applicable ? (r.pan_206aa_triggered ? "alert alert-risk" : "alert alert-ok") : "alert alert-info";
  container.appendChild(
    el(
      "div",
      cls,
      `${r.section} (${r.label}) · Rate: ${r.effective_rate_pct}%${r.pan_206aa_triggered ? " (s.206AA no-PAN 20%)" : ""} · TDS: ${formatInr(r.tds_payable)} · Total Challan (incl. 201(1A)/234E): ${formatInr(r.total_challan_estimate)}`,
    ),
  );
  container.appendChild(el("p", "muted mt-sm", `${r.rule_note} · Threshold: ${formatInr(r.threshold)} · Status: ${r.status}`));
}

export function renderComplianceCalendar(container, items) {
  clear(container);
  const wrap = el("div", "table-wrap");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  for (const h of ["Due Date", "Category", "Compliance Obligation", "Applies To"]) {
    htr.appendChild(el("th", "", h));
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const it of items || []) {
    const tr = el("tr");
    tr.appendChild(el("td", "mono", it.due_date));
    const ctd = el("td");
    ctd.appendChild(el("span", "pill pill-info", it.category));
    tr.appendChild(ctd);
    tr.appendChild(el("td", "", it.title));
    tr.appendChild(el("td", "muted", it.applies_to));
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  container.appendChild(wrap);
}

export function renderTasksList(container, items, onStatus) {
  clear(container);
  if (!items || items.length === 0) {
    container.appendChild(el("div", "alert alert-info", "No tasks or document requests yet."));
    return;
  }
  const wrap = el("div", "table-wrap");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  for (const h of ["Task / Doc Request", "Type", "Due", "Priority", "Status"]) {
    htr.appendChild(el("th", "", h));
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const t of items) {
    const tr = el("tr");
    tr.appendChild(el("td", "", t.title));
    tr.appendChild(el("td", "mono", t.task_type));
    tr.appendChild(el("td", "mono", t.due_date || "-"));
    tr.appendChild(el("td", "", t.priority));
    const std = el("td");
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", `Status for ${t.title}`);
    for (const st of ["OPEN", "IN_PROGRESS", "BLOCKED", "DONE"]) {
      const opt = document.createElement("option");
      opt.value = st;
      opt.textContent = st;
      if (st === t.status) opt.selected = true;
      sel.appendChild(opt);
    }
    sel.addEventListener("change", () => onStatus(t.id, sel.value));
    std.appendChild(sel);
    tr.appendChild(std);
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  container.appendChild(wrap);
}

export function renderVerifierMetrics(container, m) {
  clear(container);
  if (!m) {
    container.appendChild(el("div", "muted", "No live telemetry yet."));
    return;
  }
  const denom = m.total_eligible_processed_cases ?? 0;
  const num = m.cases_requiring_ca_review ?? 0;
  const rateText = m.ca_escalation_rate_pct != null ? `${m.ca_escalation_rate_pct}% (${num}/${denom})` : `N/A (${num}/${denom})`;
  const grid = el("div", "kpi-grid");
  for (const [k, v] of [
    ["Processed (Live)", String(denom)],
    ["Dual-Engine Matched", String(m.dual_engine_verified_count ?? 0)],
    ["Verification Failed", String(m.verification_failed_count ?? 0)],
    ["CA Review Rate", rateText],
  ]) {
    const box = el("div", "kpi-box");
    box.appendChild(el("div", "kpi-label", k));
    box.appendChild(el("div", "kpi-val", v));
    grid.appendChild(box);
  }
  container.appendChild(grid);
  container.appendChild(
    el(
      "p",
      "muted mt-sm",
      `Target: ${m.aspirational_target_pct || "0.001"}% (aspirational; measured live) · independent_ca_approved=false · human_signoff_required=true`,
    ),
  );
}

export function renderVerifierResult(container, pillNode, res) {
  clear(container);
  const ver = res?.verification || {};
  const cs = res?.case_state || "DRAFT_UNAPPROVED";
  if (pillNode) {
    pillNode.textContent = cs;
    pillNode.className = cs === "VERIFIED_AUTOMATED"
      ? "pill pill-mint"
      : (cs === "VERIFICATION_FAILED" ? "pill pill-risk" : "pill pill-warn");
  }
  const matched = Boolean(ver.dual_engine_matched);
  const alertCls = cs === "VERIFICATION_FAILED" ? "alert alert-risk" : (matched ? "alert alert-ok" : "alert alert-info");
  container.appendChild(
    el(
      "div",
      alertCls,
      `${ver.status || cs} · Path B: ${ver.path_b_engine || "NONE"} · Fields checked: ${ver.fields_checked ?? 0} · independent_ca_approved=${String(Boolean(res?.claims?.independent_ca_approved))}`,
    ),
  );
  const diffs = ver.discrepancies || [];
  if (diffs.length > 0) {
    const wrap = el("div", "table-wrap mt-sm");
    const tbl = el("table");
    const thead = el("thead");
    const htr = el("tr");
    for (const h of ["Field", "Path A (C++20)", "Path B (Python)", "Delta"]) {
      htr.appendChild(el("th", h === "Field" ? "" : "money", h));
    }
    thead.appendChild(htr);
    tbl.appendChild(thead);
    const tbody = el("tbody");
    for (const d of diffs) {
      const tr = el("tr");
      tr.appendChild(el("td", "mono", d.field));
      tr.appendChild(el("td", "money mono", d.path_a_cpp20));
      tr.appendChild(el("td", "money mono", d.path_b_python_rulepacks));
      tr.appendChild(el("td", "money mono", d.delta));
      tbody.appendChild(tr);
    }
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    container.appendChild(wrap);
  }
}
