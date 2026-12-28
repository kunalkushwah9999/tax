/** XSS-safe DOM rendering helpers using textContent strictly (zero innerHTML sinks). */

import { formatInr } from "./format.js";
import { diffMoneyStringsBigInt, sanitizeSummaryLineForTimeliness } from "./payload.js";

function el(tag, className = "", text = null) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== null && text !== undefined) {
    node.textContent = String(text);
  }
  return node;
}

function clearNode(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

function isBelatedRun(apiResult, summary) {
  const timeliness = String(
    summary?.filing_timeliness
    || apiResult?.filing_timeliness
    || apiResult?.filing?.return_type
    || "",
  ).toUpperCase();
  return timeliness === "BELATED";
}

function appendBreakdownTable(container, summary, activeRegs) {
  const regMap = summary.by_regime || {};
  const tblCard = el("div", "card");
  tblCard.appendChild(el("h3", "", "Tax Breakdown by Regime"));
  const scroll = el("div", "table-scroll");
  const tbl = el("table");
  const thead = el("thead");
  const hrow = el("tr");
  hrow.appendChild(el("th", "", "Component"));
  for (const reg of activeRegs) {
    hrow.appendChild(el("th", "", reg));
  }
  thead.appendChild(hrow);
  tbl.appendChild(thead);

  const rowsSpec = [
    ["Status", "status", false],
    ["Gross Total Income", "gross_total_income", true],
    ["Chapter VI-A Deductions", "chapter_via_deductions", true],
    ["Taxable Income (Pre-round)", "total_income_before_rounding", true],
    ["Taxable Income (s.288A Rounded)", "total_income_rounded", true],
    ["Slab Tax", "slab_tax", true],
    ["Rebate u/s 87A", "rebate_87a", true],
    ["Marginal Relief", "marginal_relief", true],
    ["Health & Education Cess (4%)", "cess", true],
    ["Total Tax Liability", "total_tax", true],
    ["Taxes Paid (TDS / Advance)", "taxes_paid", true],
    ["Net Tax Payable", "net_tax_payable", true],
    ["Refund Due", "refund_due", true],
  ];

  const tbody = el("tbody");
  for (const [label, key, isMoney] of rowsSpec) {
    const tr = el("tr");
    tr.appendChild(el("td", "", label));
    for (const reg of activeRegs) {
      const val = regMap[reg][key];
      const text = isMoney ? formatInr(val) : String(val);
      tr.appendChild(el("td", isMoney ? "money" : "", text));
    }
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  scroll.appendChild(tbl);
  tblCard.appendChild(scroll);
  container.appendChild(tblCard);
}

export function renderErrorBox(container, message) {
  clearNode(container);
  container.classList.remove("hidden");
  const box = el("div", "error-panel");
  box.setAttribute("role", "alert");
  box.appendChild(el("strong", "", "Request could not be completed: "));
  box.appendChild(el("span", "", message));
  container.appendChild(box);
}

/** Render calm SC09 panel when ASSEMBLER returns SCOPE_BLOCKED. */
export function renderScopeBlocked(container, summary, bundles) {
  clearNode(container);
  const panel = el("div", "scope-panel");
  const title = bundles?.scope?.heading || "SC09: Outside Starter Calculation Scope";
  panel.appendChild(el("h3", "", title));
  panel.appendChild(el("p", "", bundles?.scope?.note || "No partial tax estimate is shown for out-of-scope cases."));

  const list = el("ul");
  for (const b of summary.scope_blocked || []) {
    const li = el("li");
    li.appendChild(el("span", "badge", b.code));
    li.appendChild(el("span", "", ` (${b.pack_id}): ${b.reason}`));
    list.appendChild(li);
  }
  panel.appendChild(list);

  const nextSteps = el("div");
  nextSteps.appendChild(el("h4", "", bundles?.scope?.next_heading || "What to do next"));
  const nextList = el("ul");
  nextList.appendChild(el("li", "", bundles?.scope?.next_ca || "Ask a CA whether this item can be prepared and filed for your facts."));
  nextList.appendChild(el("li", "", bundles?.scope?.next_docs || "Keep the source documents for the blocked item with your tax records."));
  nextList.appendChild(el("li", "", bundles?.scope?.next_recheck || "Recheck TaxDesk after this scope is added; no partial number is guessed here."));
  nextSteps.appendChild(nextList);
  panel.appendChild(nextSteps);

  panel.appendChild(el("p", "mono", `Status: ${summary.status || "SCOPE_BLOCKED"} | Disclaimer: ${summary.comparison?.disclaimer || "DRAFT - not reviewed by a CA - not for filing"}`));
  container.appendChild(panel);
}

/** Render SC02 & SC06 result comparison, tables, workings, open questions (ADR-011), and manifest hashes. */
export function renderComputeResult(container, apiResult, summary, bundles, { showDetailed = true } = {}) {
  clearNode(container);
  container.classList.remove("hidden");

  if (!summary) {
    renderErrorBox(container, "Unexpected engine response shape (missing ASSEMBLER summary).");
    return;
  }

  // Always show permanent draft banner & claims gate above every result
  const draftStrip = el("div", "warn-panel");
  draftStrip.appendChild(el("strong", "", summary.comparison?.disclaimer || "DRAFT - not reviewed by a CA - not for filing"));
  const msSuffix = apiResult.duration_ms !== undefined && apiResult.duration_ms !== null ? ` | engine_ms=${apiResult.duration_ms}` : "";
  draftStrip.appendChild(el("div", "mono", `Status: ${apiResult.status} | approved=${String(apiResult.claims?.approved)} | filing_ready=${String(apiResult.claims?.filing_ready)} | ca_reviewed=${String(apiResult.claims?.ca_reviewed)}${msSuffix}`));
  container.appendChild(draftStrip);

  if (apiResult.status === "SCOPE_BLOCKED") {
    const scopeHost = el("div");
    renderScopeBlocked(scopeHost, summary, bundles);
    container.appendChild(scopeHost);
    return;
  }

  const belated = isBelatedRun(apiResult, summary);
  const cmp = summary.comparison || {};
  const regMap = summary.by_regime || {};
  const activeRegs = ["NEW", "OLD"].filter((r) => regMap[r] !== null && regMap[r] !== undefined);
  const cmpCard = el("div", "card");
  cmpCard.appendChild(el("h3", "", bundles?.calc?.result_heading || "Draft Tax Comparison"));

  const suppressedByEngine = Boolean(cmp.recommendation_suppressed);
  if (belated || suppressedByEngine) {
    const warn = el("div", "warn-panel");
    warn.appendChild(el("span", "badge badge-warn", belated ? "BELATED_CA_REVIEW" : (cmp.suppression_reason || "COMPARISON_SUPPRESSED")));
    warn.appendChild(el("p", "", belated
      ? "Belated AY 2026-27 return: TaxDesk does not show a regime recommendation, saving claim, or side-by-side comparison. Ask a CA before choosing a regime."
      : "Comparison recommendation is suppressed for this run."));
    cmpCard.appendChild(warn);
  } else if (cmp.cheaper_regime) {
    const badge = el("p");
    badge.appendChild(el("span", "badge", `Lower draft figure: ${cmp.cheaper_regime}`));
    badge.appendChild(el("span", "money", ` Difference: ${formatInr(cmp.difference_rupees)}`));
    cmpCard.appendChild(badge);
  }

  if (!belated) {
    const linesUl = el("ul");
    for (const ln of cmp.summary_lines || []) {
      linesUl.appendChild(el("li", "", sanitizeSummaryLineForTimeliness(ln, summary.filing_timeliness)));
    }
    cmpCard.appendChild(linesUl);
  }
  container.appendChild(cmpCard);

  // For a belated BOTH run, legal regime choice/switch effects are not guessed in UI.
  if (!belated || activeRegs.length === 1) {
    appendBreakdownTable(container, summary, activeRegs);
  }

  // ADR-011 Open Questions (both amounts shown clearly)
  if ((summary.open_questions || []).length > 0) {
    const oqCard = el("div", "warn-panel");
    oqCard.appendChild(el("h3", "", "Open Legal Questions (ADR-011: Order / Reading Ambiguity)"));
    for (const oq of summary.open_questions) {
      const block = el("div", "sub-item");
      block.appendChild(el("strong", "", `${oq.id} [${oq.status}]: `));
      block.appendChild(el("span", "", oq.question));
      block.appendChild(el("div", "money", `Default (${oq.reading_used}): ${formatInr(oq.amount_used)} | Alternative (${oq.alternative_reading}): ${formatInr(oq.alternative_amount)}`));
      oqCard.appendChild(block);
    }
    container.appendChild(oqCard);
  }

  // Warnings
  if ((summary.warnings || []).length > 0) {
    const wCard = el("div", "card");
    wCard.appendChild(el("h3", "", "Pipeline Warnings & Notes"));
    const ul = el("ul");
    for (const w of summary.warnings) {
      ul.appendChild(el("li", "", `[${w.severity}][${w.pack_id}][${w.regime}] ${w.code}: ${w.message}`));
    }
    wCard.appendChild(ul);
    container.appendChild(wCard);
  }

  if (showDetailed) {
    const wkCard = el("div", "card");
    wkCard.appendChild(el("h3", "", "SC06: Detailed Rulepack Workings & Pinned Manifest"));
    const det = el("details");
    det.open = true;
    det.appendChild(el("summary", "", `Step-by-step trace (${(summary.workings || []).length} steps)`));
    const wkList = el("ol");
    for (const st of summary.workings || []) {
      wkList.appendChild(el("li", "mono", `${st.step_id} [${st.pack_id} ${st.regime}] ${st.label}: ${JSON.stringify(st.values)}`));
    }
    det.appendChild(wkList);
    wkCard.appendChild(det);

    const pmUl = el("ul");
    for (const pm of summary.pack_manifest || []) {
      pmUl.appendChild(el("li", "mono", `${pm.pack_id}@${pm.pack_version} sha256=${pm.manifest_sha256}`));
    }
    wkCard.appendChild(el("h4", "", "Pinned Pack Digests"));
    wkCard.appendChild(pmUl);
    container.appendChild(wkCard);
  }
}

export function renderPrivacyStatus(container, me, consents, auditVerify) {
  clearNode(container);
  const card = el("div", "sub-item");
  card.appendChild(el("p", "mono", `User: ${me.email} (${me.user_id}) | Tenant: ${me.tenant.id} (${me.tenant.kind} / ${me.tenant.role}) | TOTP: ${me.totp_enabled}`));
  const cList = el("ul");
  for (const c of consents?.items || []) {
    cList.appendChild(el("li", "", `${c.purpose}: ${c.state} (notice ${c.notice_version}, at ${c.at})`));
  }
  card.appendChild(cList);
  if (auditVerify) {
    card.appendChild(el("p", "mono", `Audit chain verified: ok=${auditVerify.ok}, events=${auditVerify.checked}, head=${auditVerify.head_hash}`));
  }
  container.appendChild(card);
}

/** Render deterministic What-If comparison (always shows required non-advisory notice). */
export function renderWhatIfResult(container, baseSummary, candSummary, timeliness) {
  clearNode(container);
  container.classList.remove("hidden");
  container.appendChild(el("div", "advice-banner", "Suggestion only, not professional advice"));

  if (!baseSummary || !candSummary) {
    renderErrorBox(container, "Unable to extract What-If summary from engine response.");
    return;
  }
  if (baseSummary.status === "SCOPE_BLOCKED" || candSummary.status === "SCOPE_BLOCKED") {
    container.appendChild(el("p", "warn-panel", "Scenario falls outside starter scope (SCOPE_BLOCKED). No numeric difference shown."));
    return;
  }
  if (timeliness === "BELATED") {
    container.appendChild(el("p", "warn-panel", "Belated return (R16): regime/savings comparison is suppressed pending CA review."));
    return;
  }

  const card = el("div", "sub-item");
  card.appendChild(el("h3", "", "Baseline vs Hypothetical What-If (Draft, Unapproved)"));
  const tbl = el("table");
  const thead = el("thead");
  const hr = el("tr");
  for (const h of ["Regime", "Baseline Total Tax", "What-If Total Tax", "Difference (Candidate - Base)"]) {
    hr.appendChild(el("th", "", h));
  }
  thead.appendChild(hr);
  tbl.appendChild(thead);

  const tbody = el("tbody");
  for (const reg of ["NEW", "OLD"]) {
    const bVal = baseSummary.by_regime?.[reg]?.total_tax;
    const cVal = candSummary.by_regime?.[reg]?.total_tax;
    if (!bVal || !cVal) continue;
    const tr = el("tr");
    tr.appendChild(el("td", "", reg));
    tr.appendChild(el("td", "money", formatInr(bVal)));
    tr.appendChild(el("td", "money", formatInr(cVal)));
    tr.appendChild(el("td", "money", formatInr(diffMoneyStringsBigInt(cVal, bVal))));
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  const sc = el("div", "table-scroll");
  sc.appendChild(tbl);
  card.appendChild(sc);
  container.appendChild(card);
}

/** Render caller's credit balance and immutable CA Assist quote snapshots. */
export function renderQuotesList(container, data) {
  clearNode(container);
  container.appendChild(el("h3", "", "My Credit Balance & Immutable Quote History"));
  container.appendChild(el("p", "money", `Available synthetic credit: ${formatInr(data?.credit_balance || "0.00")}`));
  const items = data?.items || [];
  if (items.length === 0) {
    container.appendChild(el("p", "mono", "No CA Assist quotes recorded yet. Declining costs Rs 0.00."));
    return;
  }
  const ul = el("ul");
  for (const q of items) {
    ul.appendChild(
      el(
        "li",
        "mono",
        `${q.id} | ${q.action} | v${q.pricing_version} | CA=${formatInr(q.ca_fee)} + Platform=${formatInr(q.platform_fee)} + AI=${formatInr(q.ai_agent_fee)} - Credit=${formatInr(q.eligible_credit)} => Net=${formatInr(q.net_payable)} | Refunded=${formatInr(q.refunded_total)} | live_payment=${String(q.live_payment_released)}`
      )
    );
  }
  container.appendChild(ul);
}

/** Render PLATFORM_OPS aggregate metrics tiles (zero PII). */
export function renderAdminMetrics(container, metrics) {
  clearNode(container);
  const grid = el("div", "metric-grid");
  const tiles = [
    ["Registered Users", metrics.registered_users_total],
    ["Active Users", metrics.active_users_total],
    ["Registered Never Used", metrics.registered_never_used_total],
    ["Tenants Total", metrics.tenants_total],
    ["Pricing Version", `v${metrics.current_pricing_version}`],
    ["Engine Workers", metrics.engine_workers_alive],
    ["Requests Total", metrics.requests_total],
    ["5xx Errors", metrics.errors_5xx_total],
    ["Quotes Accepted", metrics.quotes_accepted_total],
    ["Quotes Declined", metrics.quotes_declined_total],
    ["Refunds Total", metrics.refunds_total],
    ["Live Payments", String(metrics.live_payments_released)],
  ];
  for (const [label, val] of tiles) {
    const t = el("div", "metric-tile");
    t.appendChild(el("span", "metric-label", label));
    t.appendChild(el("span", "metric-val", String(val)));
    grid.appendChild(t);
  }
  container.appendChild(grid);
}

/** Render immutable pricing version history & refunds list for PLATFORM_OPS. */
export function renderAdminHistory(container, pvs, refunds) {
  clearNode(container);
  const box = el("div", "sub-item");
  box.appendChild(el("h3", "", "Pricing Version History (Immutable, Non-Retroactive)"));
  const pUl = el("ul");
  for (const v of pvs?.items || []) {
    pUl.appendChild(
      el("li", "mono", `v${v.version}: CA=${formatInr(v.ca_fee)} + Platform=${formatInr(v.platform_fee)} + AI=${formatInr(v.ai_agent_fee)} | ${v.note || ""} (${v.created_at})`)
    );
  }
  box.appendChild(pUl);

  box.appendChild(el("h3", "", "Synthetic Refunds Ledger"));
  const rItems = refunds?.items || [];
  if (rItems.length === 0) {
    box.appendChild(el("p", "mono", "No synthetic refunds recorded."));
  } else {
    const rUl = el("ul");
    for (const r of rItems) {
      rUl.appendChild(el("li", "mono", `${r.id} | quote=${r.quote_id} | amount=${formatInr(r.amount)} | ${r.reason}`));
    }
    box.appendChild(rUl);
  }
  container.appendChild(box);
}

/** Render unverified Form 16 / Interest preview table before user confirmation. */
export function renderImportPreview(container, preview) {
  clearNode(container);
  const panel = el("div", "warn-panel");
  panel.appendChild(el("strong", "", `Preview (${preview.format.toUpperCase()}) - ${preview.source} / ${preview.confidence}`));
  panel.appendChild(el("p", "mono", `File: ${preview.fileName}. Wizard inputs are NOT changed until you click Confirm & Apply.`));
  const tbl = el("table");
  const thead = el("thead");
  const hr = el("tr");
  for (const h of ["Field", "Proposed Value", "Source", "Confidence"]) {
    hr.appendChild(el("th", "", h));
  }
  thead.appendChild(hr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const f of preview.fields) {
    const tr = el("tr");
    tr.appendChild(el("td", "", f.label));
    tr.appendChild(el("td", "money", formatInr(f.value)));
    tr.appendChild(el("td", "mono", f.source));
    tr.appendChild(el("td", "mono", f.confidence));
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  const sc = el("div", "table-scroll");
  sc.appendChild(tbl);
  panel.appendChild(sc);
  container.appendChild(panel);
}

/** Render persisted M1 document metadata checklist rows for active return. */
export function renderDocumentsList(container, items) {
  clearNode(container);
  if (!items || items.length === 0) {
    container.appendChild(el("p", "mono", "No documents recorded on this return yet."));
    return;
  }
  const ul = el("ul");
  for (const d of items) {
    ul.appendChild(
      el(
        "li",
        "mono",
        `${d.doc_type} | status=${d.status} | v${d.version}${d.file_name ? ` | file=${d.file_name}` : ""} | id=${d.id}`
      )
    );
  }
  container.appendChild(ul);
}

/** Render compute run history list with per-run HTML/JSON export buttons (zero innerHTML). */
export function renderRunHistoryList(container, runs, onExport, headingText = "Compute Run History") {
  clearNode(container);
  if (!runs || runs.length === 0) return;
  container.appendChild(el("h4", "", headingText));
  const ul = el("ul");
  for (const run of runs) {
    const li = el("li", "mono");
    li.appendChild(el("span", "", `${run.id} | ${run.status} | ${run.created_at} `));
    for (const fmt of ["html", "json"]) {
      const b = el("button", "btn btn-secondary", fmt.toUpperCase());
      b.type = "button";
      b.setAttribute("data-export-run", run.id);
      b.setAttribute("data-export-fmt", fmt);
      b.addEventListener("click", () => onExport(fmt, run.id));
      li.appendChild(b);
    }
    ul.appendChild(li);
  }
  container.appendChild(ul);
}
export function renderSavedReturnsList(container, items, onReopen) {
  clearNode(container);
  if (!items || items.length === 0) {
    container.appendChild(el("p", "mono", "No saved returns found for this workspace yet."));
    return;
  }
  const ul = el("ul");
  for (const r of items) {
    const li = el("li", "mono");
    li.appendChild(el("span", "", `${r.id} | ${r.period} | ${r.status} | v${r.version} `));
    const btn = el("button", "btn btn-secondary", "Reopen");
    btn.type = "button";
    btn.setAttribute("data-reopen-ret", r.id);
    btn.addEventListener("click", () => onReopen(r.id));
    li.appendChild(btn);
    ul.appendChild(li);
  }
  container.appendChild(ul);
}
