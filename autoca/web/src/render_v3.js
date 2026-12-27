/** AutoCA v3 XSS-safe renderers: checklist, advance tax, CTC planner, importers, and CA firm desk. */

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

export function renderChecklist(container, items) {
  clear(container);
  if (!items || items.length === 0) {
    container.classList.add("hidden");
    return;
  }
  container.classList.remove("hidden");
  const card = el("div", "card");
  card.appendChild(el("h2", "", "Dynamic Document Checklist (Auto-Generated from Your Schedules)"));
  const wrap = el("div", "table-wrap");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  for (const h of ["Document / Proof", "Section", "Priority"]) {
    htr.appendChild(el("th", "", h));
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const it of items) {
    const tr = el("tr");
    tr.appendChild(el("td", "", it.doc));
    tr.appendChild(el("td", "mono", it.section));
    const ptd = el("td");
    const cls = it.priority === "CA_MANDATORY" ? "pill pill-risk" : (it.priority === "MANDATORY" ? "pill pill-mint" : "pill pill-info");
    ptd.appendChild(el("span", cls, it.priority));
    tr.appendChild(ptd);
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  card.appendChild(wrap);
  container.appendChild(card);
}

export function renderAdvanceTax(container, adv) {
  clear(container);
  if (!adv || !adv.applicable) {
    container.appendChild(el("div", "alert alert-ok", adv?.reason || "Advance tax not applicable."));
    return;
  }
  container.appendChild(el("div", "alert alert-info", `${adv.rule} Estimated net tax after TDS: ${formatInr(adv.assessed_tax)}`));
  const wrap = el("div", "table-wrap mt-sm");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  for (const h of ["Installment", "Due Date", "Cum %", "Target (Cum)", "Paid So Far", "Balance to Pay"]) {
    htr.appendChild(el("th", h.startsWith("Target") || h.startsWith("Paid") || h.startsWith("Balance") ? "money" : "", h));
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const r of adv.installments || []) {
    const tr = el("tr");
    tr.appendChild(el("td", "", r.quarter));
    tr.appendChild(el("td", "mono", r.due_date));
    tr.appendChild(el("td", "mono", `${r.cumulative_pct}%`));
    tr.appendChild(el("td", "money", formatInr(r.target_cumulative)));
    tr.appendChild(el("td", "money", formatInr(r.paid_so_far)));
    tr.appendChild(el("td", "money", formatInr(r.balance_to_pay)));
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  container.appendChild(wrap);
}

export function renderCtcPlan(container, ctc) {
  clear(container);
  if (!ctc || !ctc.ok) {
    container.appendChild(el("div", "alert alert-warn", ctc?.reason || "Could not optimize CTC."));
    return;
  }
  container.appendChild(el("div", "alert alert-ok", `Annual Tax Saved: ${formatInr(ctc.annual_tax_saved)} · Best Regime: ${ctc.recommended_regime} · Est. Annual In-Hand (after tax & NPS): ${formatInr(ctc.est_annual_inhand_after_tax_nps)}`));
  const grid = el("div", "kpi-grid mt-sm");
  for (const [k, v] of [
    ["Suggested Basic + DA", formatInr(ctc.suggested_basic_da)],
    ["Employer NPS (14% NEW)", formatInr(ctc.suggested_employer_nps_14pct)],
    ["Suggested HRA", formatInr(ctc.suggested_hra_component)],
    ["Tax Before → After", `${formatInr(ctc.tax_before_restructuring)} → ${formatInr(ctc.tax_after_restructuring)}`],
  ]) {
    const b = el("div", "kpi-box");
    b.appendChild(el("div", "kpi-label", k));
    b.appendChild(el("div", "kpi-val", v));
    grid.appendChild(b);
  }
  container.appendChild(grid);
  container.appendChild(el("p", "muted mt-sm", ctc.note));
}

export function renderBrokerImport(container, imp) {
  clear(container);
  const cg = imp.capital_gains || {};
  const bz = imp.business || {};
  container.appendChild(el("div", "alert alert-ok", `Imported ${imp.rows_processed} row(s) (${imp.mode}) · ${imp.lots_matched} lot(s) matched · ${imp.grandfathered_112a_lots} s.112A grandfathered lot(s) · Applied to Tax Studio!`));
  const grid = el("div", "kpi-grid mt-sm");
  for (const [k, v] of [
    ["STCG 111A (20%)", formatInr(cg.stcg_111a)],
    ["LTCG 112A (12.5%)", formatInr(cg.ltcg_112a)],
    ["Crypto/VDA Gain", formatInr(cg.vda_proceeds)],
    ["F&O Profit / Loss", formatInr(bz.fno_net_profit)],
    ["F&O Turnover (ICAI)", formatInr(bz.fno_turnover)],
    ["Intraday Speculative", formatInr(bz.speculative_net_profit)],
  ]) {
    const b = el("div", "kpi-box");
    b.appendChild(el("div", "kpi-label", k));
    b.appendChild(el("div", "kpi-val", v));
    grid.appendChild(b);
  }
  container.appendChild(grid);
  if ((imp.warnings || []).length > 0) {
    const ul = el("ul", "list-tight mt-sm");
    for (const w of imp.warnings) ul.appendChild(el("li", "", w));
    container.appendChild(ul);
  }
}

export function renderFirmKpis(container, kpis) {
  clear(container);
  for (const [k, v] of [
    ["Total Clients", String(kpis.total_clients ?? 0)],
    ["Saved Returns", String(kpis.total_returns ?? 0)],
    ["Auto-Solved %", String(kpis.auto_solved_pct ?? "100%")],
    ["CA Escalations", String(kpis.ca_escalated_returns ?? 0)],
    ["Tax Savings Found", formatInr(kpis.total_savings_identified || "0.00")],
  ]) {
    const b = el("div", "kpi-box");
    b.appendChild(el("div", "kpi-label", k));
    b.appendChild(el("div", "kpi-val", v));
    container.appendChild(b);
  }
}

export function renderFirmClients(container, items, onStatus, onDelete, onReveal = null) {
  clear(container);
  if (!items || items.length === 0) {
    container.appendChild(el("div", "alert alert-info", "No clients yet. Add your first client above to track status & isolate returns."));
    return;
  }
  const wrap = el("div", "table-wrap");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  for (const h of ["Client Name", "PAN (Masked)", "Category", "Status", "Actions"]) {
    htr.appendChild(el("th", "", h));
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const c of items) {
    const tr = el("tr");
    tr.appendChild(el("td", "", c.display_name));
    const ptd = el("td", "mono");
    const panSpan = el("span", "", c.pan_masked || "-");
    panSpan.setAttribute("data-pan-masked", c.pan_masked || "-");
    ptd.appendChild(panSpan);
    if (onReveal && c.pan_masked && c.pan_masked !== "-") {
      const rbtn = el("button", "btn btn-ghost btn-sm reveal-inline-btn", "Show");
      rbtn.type = "button";
      rbtn.setAttribute("aria-label", `Reveal PAN for ${c.display_name} for 30 seconds`);
      rbtn.addEventListener("click", () => onReveal(c.id, panSpan, c.pan_masked));
      ptd.appendChild(rbtn);
    }
    tr.appendChild(ptd);
    tr.appendChild(el("td", "", c.category));
    const std = el("td");
    const sel = document.createElement("select");
    for (const st of ["INTAKE", "DOCS_PENDING", "DRAFT_COMPUTED", "NEEDS_CA_REVIEW", "DRAFT_READY_FOR_REVIEW"]) {
      const opt = document.createElement("option");
      opt.value = st;
      opt.textContent = st;
      if (st === c.status) opt.selected = true;
      sel.appendChild(opt);
    }
    sel.addEventListener("change", () => onStatus(c.id, sel.value));
    std.appendChild(sel);
    tr.appendChild(std);
    const atd = el("td");
    const del = el("button", "btn btn-danger btn-sm", "Delete");
    del.type = "button";
    del.addEventListener("click", () => onDelete(c.id));
    atd.appendChild(del);
    tr.appendChild(atd);
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  container.appendChild(wrap);
}
