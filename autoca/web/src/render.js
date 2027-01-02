/** XSS-safe DOM rendering helpers & inline SVG comparison charts (zero innerHTML, zero floats). */

import { formatBpsPercent, formatInr, formatInrWhole, toPaiseBigInt } from "./format.js";

const SVG_NS = "http://www.w3.org/2000/svg";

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

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  return node;
}

function clear(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

function barWidthInt(valPaise, maxPaise, maxPx = 290n) {
  if (maxPaise <= 0n || valPaise <= 0n) {
    return 2;
  }
  const w = (valPaise * maxPx) / maxPaise;
  return w < 3n ? 3 : Number(w); // not money: SVG pixel geometry
}

export function renderHeroCard(container, bundle) {
  clear(container);
  const eng = bundle.engine_result;
  const esc = bundle.ca_escalation;
  const cmp = eng.comparison || {};
  const rn = eng.by_regime?.NEW || {};
  const ro = eng.by_regime?.OLD || {};

  const top = el("div", "hero-top");
  top.appendChild(el("span", "hero-title", "Recommended Result (Draft)"));
  const badgeWrap = el("div", "btn-group");
  badgeWrap.appendChild(el("span", "pill pill-mint", eng.itr_form || "ITR"));
  top.appendChild(badgeWrap);
  container.appendChild(top);

  if (cmp.recommendation_suppressed) {
    container.appendChild(el("div", "hero-big", "CA Check Required"));
    container.appendChild(el("div", "hero-sub", "Belated return (R16): regime savings claim suppressed. Both totals shown below."));
  } else if (cmp.cheaper_regime === "EQUAL") {
    container.appendChild(el("div", "hero-big", "Both Equal"));
    container.appendChild(el("div", "hero-sub", "NEW and OLD regimes produce identical tax liability."));
  } else {
    container.appendChild(el("div", "hero-big", `${cmp.cheaper_regime} saves ${formatInrWhole(cmp.difference_rupees)}`));
    container.appendChild(el("div", "hero-sub", `Draft ${eng.period || "FY2025-26"} comparison. Exact paise shown in workings below.`));
  }

  const metrics = el("div", "hero-metrics");
  const addTile = (k, v) => {
    const t = el("div", "metric-tile");
    t.appendChild(el("div", "metric-k", k));
    t.appendChild(el("div", "metric-v", v));
    metrics.appendChild(t);
  };
  addTile("NEW Regime Tax", formatInrWhole(rn.total_tax || "0.00"));
  addTile("OLD Regime Tax", formatInrWhole(ro.total_tax || "0.00"));
  const active = cmp.cheaper_regime === "OLD" ? ro : rn;
  const payOrRefK = toPaiseBigInt(active.refund_due) > 0n ? "Est. Refund Due" : "Net Tax Payable";
  const payOrRefV = toPaiseBigInt(active.refund_due) > 0n ? formatInrWhole(active.refund_due) : formatInrWhole(active.net_tax_payable || "0.00");
  addTile(payOrRefK, payOrRefV);
  addTile("Effective Rate", formatBpsPercent(active.effective_rate_bps || 0));
  container.appendChild(metrics);

  const actions = el("div", "hero-actions");
  const meta = el("div", "hero-meta", `engine=C++20 int128 | core=${eng.engine_compute_us ?? 0}µs | ipc=${eng.ipc_roundtrip_us ?? 0}µs | routing=${esc.tier}`);
  actions.appendChild(meta);
  const copyBtn = el("button", "hero-copy-btn", "Copy Draft Summary");
  copyBtn.type = "button";
  copyBtn.id = "btn-copy-summary";
  copyBtn.setAttribute("aria-label", "Copy safe draft tax summary without PAN or bank details");
  copyBtn.addEventListener("click", async () => {
    const lines = [
      `ReduceTaxPe Draft Summary (${eng.period || "FY2025-26"} · ${eng.itr_form || "ITR"})`,
      `NEW Regime Tax: ${formatInr(rn.total_tax || "0.00")}`,
      `OLD Regime Tax: ${formatInr(ro.total_tax || "0.00")}`,
      cmp.recommendation_suppressed
        ? "Regime Comparison: CA Check Required"
        : (cmp.cheaper_regime === "EQUAL"
          ? "Regime Comparison: Both Equal"
          : `Best Option: ${cmp.cheaper_regime} saves ${formatInr(cmp.difference_rupees)}`),
      `${payOrRefK}: ${payOrRefV} | Effective Rate: ${formatBpsPercent(active.effective_rate_bps || 0)}`,
      "Status: Draft estimate — not CA-reviewed, not for filing.",
    ];
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      copyBtn.textContent = "Copied ✓";
      setTimeout(() => { copyBtn.textContent = "Copy Draft Summary"; }, 1800);
    } catch {
      copyBtn.textContent = "Copy unavailable";
      setTimeout(() => { copyBtn.textContent = "Copy Draft Summary"; }, 1800);
    }
  });
  actions.appendChild(copyBtn);
  container.appendChild(actions);
}

export function renderChartCard(container, bundle) {
  clear(container);
  container.classList.remove("hidden");
  const eng = bundle.engine_result;
  const rn = eng.by_regime?.NEW || {};
  const ro = eng.by_regime?.OLD || {};

  container.appendChild(el("h3", "", "Visual Regime Comparison"));
  const nTotal = toPaiseBigInt(rn.total_tax);
  const oTotal = toPaiseBigInt(ro.total_tax);
  const nSpec = toPaiseBigInt(rn.special_rate_tax);
  const oSpec = toPaiseBigInt(ro.special_rate_tax);
  const maxVal = nTotal > oTotal ? nTotal : oTotal;

  const svg = svgEl("svg", { viewBox: "0 0 380 124", class: "svg-chart", role: "img", "aria-label": "New vs Old regime tax bar chart" });

  // NEW bar
  svg.appendChild(svgEl("text", { x: 0, y: 18, fill: "#e2e8f0", "font-size": 12, "font-weight": 700 })).textContent = `NEW (${formatInr(rn.total_tax || "0.00")})`;
  svg.appendChild(svgEl("rect", { x: 0, y: 26, width: 320, height: 24, rx: 7, fill: "rgba(255,255,255,0.09)" }));
  const nW = barWidthInt(nTotal, maxVal, 320n);
  const nSpecW = nTotal > 0n ? barWidthInt(nSpec, nTotal, BigInt(nW)) : 0;
  svg.appendChild(svgEl("rect", { x: 0, y: 26, width: nW, height: 24, rx: 7, fill: "#6366f1" }));
  if (nSpec > 0n && nSpecW > 3) {
    svg.appendChild(svgEl("rect", { x: Math.max(0, nW - nSpecW), y: 26, width: nSpecW, height: 24, rx: 5, fill: "#fbbf24" }));
  }

  // OLD bar
  svg.appendChild(svgEl("text", { x: 0, y: 78, fill: "#e2e8f0", "font-size": 12, "font-weight": 700 })).textContent = `OLD (${formatInr(ro.total_tax || "0.00")})`;
  svg.appendChild(svgEl("rect", { x: 0, y: 86, width: 320, height: 24, rx: 7, fill: "rgba(255,255,255,0.09)" }));
  const oW = barWidthInt(oTotal, maxVal, 320n);
  const oSpecW = oTotal > 0n ? barWidthInt(oSpec, oTotal, BigInt(oW)) : 0;
  svg.appendChild(svgEl("rect", { x: 0, y: 86, width: oW, height: 24, rx: 7, fill: "#64748b" }));
  if (oSpec > 0n && oSpecW > 3) {
    svg.appendChild(svgEl("rect", { x: Math.max(0, oW - oSpecW), y: 86, width: oSpecW, height: 24, rx: 5, fill: "#fbbf24" }));
  }

  container.appendChild(svg);
  const leg = el("div", "chart-legend");
  leg.appendChild(el("span", "", "■ Indigo/Slate: Normal Slab + Surcharge + Cess"));
  leg.appendChild(el("span", "", "■ Amber: Special-Rate Tax (CG/VDA/Win)"));
  container.appendChild(leg);

  const cmp = eng.comparison || {};
  const diffPaise = toPaiseBigInt(cmp.difference_rupees);
  if (!cmp.recommendation_suppressed && (cmp.cheaper_regime === "NEW" || cmp.cheaper_regime === "OLD") && diffPaise > 0n) {
    const moPaise = (diffPaise + 6n) / 12n;
    const moStr = `${(moPaise / 100n).toString()}.${(moPaise % 100n).toString().padStart(2, "0")}`;
    container.appendChild(
      el("div", "chart-savings-pill", `Monthly saving: ~${formatInr(moStr)}/mo with ${cmp.cheaper_regime} Regime`),
    );
  }

  // BigInt stacked "Where Your Income Goes" split bar (Take-home vs Normal Tax vs Special-Rate Tax)
  const active = cmp.cheaper_regime === "OLD" ? ro : rn;
  const gtiPaise = toPaiseBigInt(active.gross_total_income);
  const taxPaise = toPaiseBigInt(active.total_tax);
  const specPaise = toPaiseBigInt(active.special_rate_tax);
  if (gtiPaise > 0n) {
    const normTaxPaise = taxPaise > specPaise ? taxPaise - specPaise : 0n;
    const keepPaise = gtiPaise > taxPaise ? gtiPaise - taxPaise : 0n;
    const keepPct10 = Number((keepPaise * 1000n) / gtiPaise); // not money: bar width geometry
    const normPct10 = Number((normTaxPaise * 1000n) / gtiPaise); // not money: bar width geometry
    const specPct10 = Math.max(0, 1000 - keepPct10 - normPct10);
    const fmtPaise = (p) => `${(p / 100n).toString()}.${(p % 100n).toString().padStart(2, "0")}`;

    const split = el("div", "split-section");
    const sh = el("div", "split-head");
    sh.appendChild(el("span", "", `Where your income goes (${cmp.cheaper_regime === "OLD" ? "OLD" : "NEW"})`));
    sh.appendChild(el("span", "split-head-val", `${(keepPct10 / 10).toFixed(1)}% kept`));
    split.appendChild(sh);

    const splitSvg = svgEl("svg", {
      viewBox: "0 0 380 12",
      class: "svg-chart",
      role: "img",
      "aria-label": `Income split: ${(keepPct10 / 10).toFixed(1)} percent kept vs ${((normPct10 + specPct10) / 10).toFixed(1)} percent tax`,
    });
    splitSvg.appendChild(svgEl("rect", { x: 0, y: 0, width: 380, height: 12, rx: 6, fill: "rgba(255,255,255,0.09)" }));
    const kW = barWidthInt(keepPaise, gtiPaise, 380n);
    const tW = normTaxPaise > 0n ? barWidthInt(normTaxPaise, gtiPaise, 380n) : 0;
    const sW = specPaise > 0n ? Math.max(0, 380 - kW - tW) : 0;
    splitSvg.appendChild(svgEl("rect", { x: 0, y: 0, width: kW, height: 12, rx: 6, fill: "#10b981" }));
    if (tW > 0) splitSvg.appendChild(svgEl("rect", { x: kW, y: 0, width: Math.min(tW, 380 - kW), height: 12, rx: 3, fill: "#6366f1" }));
    if (sW > 0) splitSvg.appendChild(svgEl("rect", { x: Math.min(380, kW + tW), y: 0, width: sW, height: 12, rx: 3, fill: "#fbbf24" }));
    split.appendChild(splitSvg);

    const leg2 = el("div", "split-legend");
    const lKeep = el("span");
    lKeep.appendChild(el("span", "dot-keep"));
    lKeep.appendChild(document.createTextNode(`Keep: ${formatInr(fmtPaise(keepPaise))}`));
    const lTax = el("span");
    lTax.appendChild(el("span", "dot-tax"));
    lTax.appendChild(document.createTextNode(`Tax: ${formatInr(fmtPaise(taxPaise))}`));
    leg2.appendChild(lKeep);
    leg2.appendChild(lTax);
    split.appendChild(leg2);
    container.appendChild(split);
  }
}

export function renderEscalationCard(container, bundle) {
  clear(container);
  container.classList.remove("hidden");
  const esc = bundle.ca_escalation;
  const eng = bundle.engine_result;

  const head = el("div", "row-between");
  head.appendChild(el("h3", "", "Review Routing Summary"));
  const cls = esc.tier === "HUMAN_CA_REQUIRED" ? "pill pill-risk" : (esc.tier === "AUTO_SOLVED_WITH_FLAGS" ? "pill pill-warn" : "pill pill-mint");
  head.appendChild(el("span", cls, `${esc.tier} (${esc.complexity_score}/100)`));
  container.appendChild(head);
  container.appendChild(el("p", "muted", esc.summary));

  if ((esc.reasons || []).length > 0) {
    const ul = el("ul", "list-tight");
    for (const r of esc.reasons) {
      ul.appendChild(el("li", "", `${r.code}: ${r.message}`));
    }
    container.appendChild(ul);
  }

  if ((eng.itr_reasons || []).length > 0) {
    const box = el("div", "alert alert-info");
    box.appendChild(el("strong", "", `Why ${eng.itr_form}: `));
    box.appendChild(el("span", "", eng.itr_reasons.join(" • ")));
    container.appendChild(box);
  }
}

export function renderComplianceCard(container, bundle) {
  clear(container);
  const eng = bundle.engine_result;
  const r = eng.comparison?.cheaper_regime === "OLD" ? (eng.by_regime?.OLD || {}) : (eng.by_regime?.NEW || {});
  const i234a = toPaiseBigInt(r.interest_234a);
  const i234b = toPaiseBigInt(r.interest_234b);
  const i234c = toPaiseBigInt(r.interest_234c);
  const f234f = toPaiseBigInt(r.fee_234f);
  const propSave = toPaiseBigInt(r.cg_prop_savings);
  const bflaBlocked = Boolean(r.bfla_blocked_belated);
  const fws = eng.filing_window_status || "TIMELY";
  const warns = eng.warnings || [];
  if (i234a + i234b + i234c + f234f === 0n && propSave === 0n && !bflaBlocked && fws === "TIMELY" && warns.length === 0) {
    container.classList.add("hidden");
    return;
  }
  container.classList.remove("hidden");
  container.appendChild(el("h3", "", "Interest, Penalties & Alerts"));

  if (fws === "BELATED_WINDOW_CLOSED") {
    container.appendChild(el("div", "alert alert-risk", `Belated window closed (${eng.belated_deadline || "deadline passed"}). Non-filers may only file ITR-U (u/s 139(8A); additional tax, cannot claim a refund). Revised returns for already-filed returns stay open till ${eng.revised_deadline || "31 Mar"}.`));
  } else if (fws === "BELATED") {
    container.appendChild(el("div", "alert alert-warn", `Belated return (filed ${eng.filing_date || "-"} after due date ${eng.due_date || "-"}): regime recommendation suppressed per s.115BAC(6).`));
  } else if (fws === "REVISED_WINDOW_OPEN") {
    container.appendChild(el("div", "alert alert-info", `Revised return window (s.139(5)) open till ${eng.revised_deadline || "-"} only if an original return was already filed.`));
  } else if (fws === "REVISED_WINDOW_CLOSED") {
    container.appendChild(el("div", "alert alert-risk", `Revised return window closed (${eng.revised_deadline || "deadline passed"}). Only ITR-U may apply if eligible.`));
  }

  if (bflaBlocked) {
    container.appendChild(el("div", "alert alert-risk", "s.80 BFLA Guard: Brought-forward business/speculative/capital losses disallowed because prior loss return was filed belatedly. House Property loss remains allowed."));
  }

  if (i234a + i234b + i234c + f234f > 0n) {
    const box = el("div", "alert alert-warn");
    box.textContent = `s.234A: ${formatInr(r.interest_234a)} · s.234B: ${formatInr(r.interest_234b)} · s.234C: ${formatInr(r.interest_234c)} · s.234F Fee: ${formatInr(r.fee_234f)}`;
    container.appendChild(box);
  }
  if (propSave > 0n) {
    const pbox = el("div", "alert alert-ok");
    const ciiLbl = eng.period === "TY2026-27" ? "384" : "376";
    pbox.textContent = `Pre-2024 Property CII=${ciiLbl} Option (${r.cg_prop_best_mode}) saves ${formatInr(r.cg_prop_savings)} (12.5%: ${formatInr(r.cg_prop_no_index_tax)} vs 20% Indexed: ${formatInr(r.cg_prop_indexed_tax)}).`;
    container.appendChild(pbox);
  }
  if (warns.length > 0) {
    const ul = el("ul", "list-tight");
    for (const w of warns) {
      ul.appendChild(el("li", "", w));
    }
    container.appendChild(ul);
  }
}

export function renderDetailSection(container, bundle) {
  clear(container);
  container.classList.remove("hidden");
  const eng = bundle.engine_result;
  const rn = eng.by_regime?.NEW || {};
  const ro = eng.by_regime?.OLD || {};

  // Side-by-side table
  const card = el("div", "card");
  card.appendChild(el("h2", "", `Complete Side-by-Side Tax Breakdown (${eng.period || "FY2025-26"} · ${eng.act || "ITA_1961"})`));
  const wrap = el("div", "table-wrap");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  htr.appendChild(el("th", "", "Line Item"));
  htr.appendChild(el("th", "money", "NEW Regime (s.115BAC / s.202)"));
  htr.appendChild(el("th", "money", "OLD Regime"));
  thead.appendChild(htr);
  tbl.appendChild(thead);

  const rows = [
    ["Gross Salary + Perquisites", "gross_salary", false, false],
    ["HRA Exemption (s.10(13A))", "hra_exempt", false, false],
    ["Standard Deduction (s.16(ia))", "standard_deduction", false, false],
    ["Net Taxable Salary", "salary_net", false, true],
    ["House Property Taxable", "hp_taxable", false, false],
    ["Business / 44AD / 44ADA / F&O", "biz_taxable", false, false],
    ["STCG Equity u/s 111A (20%)", "cg_stcg_111a", false, false],
    ["LTCG Equity u/s 112A Taxable (>₹1.25L)", "cg_ltcg_112a_taxable", false, false],
    ["LTCG Other u/s 112 (12.5%)", "cg_ltcg_112_no_index", false, false],
    ["LTCG Property Indexed u/s 112 (20%)", "cg_ltcg_112_indexed", false, false],
    ["Crypto / VDA u/s 115BBH (30%)", "cg_vda_115bbh", false, false],
    ["Other Sources (Normal)", "os_normal", false, false],
    ["Gross Total Income", "gross_total_income", true, true],
    ["Chapter VI-A Deductions", "chapter_via_deductions", true, false],
    ["Rounded Total Income (s.288A)", "total_income_rounded", true, true],
    ["Normal Slab Tax", "slab_tax", true, false],
    ["Special-Rate Tax (CG/VDA/Win)", "special_rate_tax", false, false],
    ["Rebate u/s 87A", "rebate_87a", false, false],
    ["Marginal Relief (87A)", "marginal_relief_87a", false, false],
    ["Surcharge (Net of Relief & 15% Cap)", "surcharge", false, false],
    ["Health & Education Cess (4%)", "cess", true, false],
    ["Total Tax Liability (s.288B)", "total_tax", true, true],
    ["Interest s.234A / B / C (total)", "__234sum__", false, false],
    ["Late Fee s.234F", "fee_234f", false, false],
    ["Taxes Paid (TDS + TCS + Adv + SAT)", "taxes_paid", true, false],
    ["Net Tax Payable", "net_tax_payable", true, true],
    ["Refund Due", "refund_due", true, true],
  ];

  const tbody = el("tbody");
  for (const [label, key, always, hi] of rows) {
    let nv = rn[key] || "0.00";
    let ov = ro[key] || "0.00";
    if (key === "__234sum__") {
      const nSum = toPaiseBigInt(rn.interest_234a) + toPaiseBigInt(rn.interest_234b) + toPaiseBigInt(rn.interest_234c);
      const oSum = toPaiseBigInt(ro.interest_234a) + toPaiseBigInt(ro.interest_234b) + toPaiseBigInt(ro.interest_234c);
      if (!always && nSum === 0n && oSum === 0n) {
        continue;
      }
      nv = `${(nSum / 100n).toString()}.${(nSum % 100n).toString().padStart(2, "0")}`;
      ov = `${(oSum / 100n).toString()}.${(oSum % 100n).toString().padStart(2, "0")}`;
    } else if (!always && toPaiseBigInt(nv) === 0n && toPaiseBigInt(ov) === 0n) {
      continue;
    }
    const tr = el("tr", hi ? "row-highlight" : "");
    tr.appendChild(el("td", "", label));
    tr.appendChild(el("td", "money", formatInr(nv)));
    tr.appendChild(el("td", "money", formatInr(ov)));
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  card.appendChild(wrap);

  // Dual-act workings audit trail
  const det = el("details", "mt-md");
  det.appendChild(el("summary", "head-title", `Rule-by-Rule Dual-Act Audit Trail (ITA 1961 → ITA 2025) — ${(rn.workings || []).length} steps`));
  const wkWrap = el("div", "table-wrap mt-sm");
  const wtbl = el("table");
  const wthead = el("thead");
  const whtr = el("tr");
  for (const h of ["Step", "ITA 1961", "ITA 2025", "Calculation Description", "Amount (NEW)"]) {
    whtr.appendChild(el("th", h.startsWith("Amount") ? "money" : "", h));
  }
  wthead.appendChild(whtr);
  wtbl.appendChild(wthead);
  const wtbody = el("tbody");
  for (const w of rn.workings || []) {
    const tr = el("tr");
    tr.appendChild(el("td", "mono", w.step));
    tr.appendChild(el("td", "mono", w.section_1961));
    tr.appendChild(el("td", "mono", w.section_2025));
    tr.appendChild(el("td", "", w.label));
    tr.appendChild(el("td", "money", formatInr(w.amount)));
    wtbody.appendChild(tr);
  }
  wtbl.appendChild(wtbody);
  wkWrap.appendChild(wtbl);
  det.appendChild(wkWrap);
  card.appendChild(det);

  container.appendChild(card);
}

export function renderOptimizer(container, bundle) {
  clear(container);
  const opt = bundle.optimizer || {};
  const banner = el("div", "alert alert-ok");
  banner.appendChild(el("strong", "", `Total Legal Savings Headroom Found: ${formatInr(opt.total_identified_potential || "0.00")}`));
  if (opt.breakeven_extra_old_deduction) {
    banner.appendChild(el("span", "", ` · Break-even extra OLD deduction needed to beat NEW: ${formatInr(opt.breakeven_extra_old_deduction)}`));
  }
  container.appendChild(banner);

  if (opt.belated_warning) {
    container.appendChild(el("div", "alert alert-warn", "Belated return (u/s 139(4)): OLD-regime deduction suggestions suppressed under R16 guard."));
  }

  for (const o of opt.opportunities || []) {
    const card = el("div", "opp-card");
    const head = el("div", "opp-head");
    const left = el("div");
    left.appendChild(el("span", "pill pill-info", `${o.regime} · ${o.section}`));
    left.appendChild(el("strong", "", `  ${o.title}`));
    head.appendChild(left);
    if (toPaiseBigInt(o.estimated_saving) > 0n) {
      head.appendChild(el("span", "opp-save", `Save ~${formatInr(o.estimated_saving)}`));
    }
    card.appendChild(head);
    card.appendChild(el("p", "muted mt-sm", o.detail));
    container.appendChild(card);
  }
}

export function renderAisReport(container, report) {
  clear(container);
  const cls = report.high_risk_count > 0 ? "alert alert-risk" : "alert alert-ok";
  container.appendChild(el("div", cls, report.summary));
  const wrap = el("div", "table-wrap mt-sm");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  for (const h of ["Income / Credit Head", "Declared", "AIS / 26AS", "Diff", "Status", "Recommended Action"]) {
    htr.appendChild(el("th", (h === "Declared" || h === "AIS / 26AS" || h === "Diff") ? "money" : "", h));
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const r of report.rows || []) {
    const tr = el("tr");
    tr.appendChild(el("td", "", r.label));
    tr.appendChild(el("td", "money", formatInr(r.declared)));
    tr.appendChild(el("td", "money", formatInr(r.ais_26as)));
    tr.appendChild(el("td", "money", formatInr(r.difference)));
    const pcls = r.risk === "HIGH" ? "pill pill-risk" : (r.risk === "MEDIUM" ? "pill pill-warn" : "pill pill-mint");
    const std = el("td");
    std.appendChild(el("span", pcls, r.status));
    tr.appendChild(std);
    tr.appendChild(el("td", "muted", r.action));
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  container.appendChild(wrap);
}

export function renderNoticeReport(container, rep) {
  clear(container);
  const cls = rep.ca_required ? "alert alert-risk" : (rep.severity === "GUIDED_ACTION" ? "alert alert-warn" : "alert alert-ok");
  const head = el("div", cls);
  head.appendChild(el("strong", "", `${rep.title} — [${rep.severity}]`));
  head.appendChild(el("div", "", rep.note));
  container.appendChild(head);

  const meta = el("p", "mt-sm");
  meta.appendChild(el("strong", "", "Deadline: "));
  meta.appendChild(el("span", "", `${rep.deadline}  |  `));
  meta.appendChild(el("strong", "", "Portal: "));
  meta.appendChild(el("span", "mono", rep.portal_path));
  container.appendChild(meta);

  container.appendChild(el("h3", "mt-sm", "Step-by-Step Action Plan"));
  const ol = el("ol", "list-tight");
  for (const st of rep.steps || []) {
    ol.appendChild(el("li", "", st));
  }
  container.appendChild(ol);

  container.appendChild(el("h3", "mt-sm", "Documents to Prepare"));
  const ul = el("ul", "list-tight");
  for (const d of rep.docs || []) {
    ul.appendChild(el("li", "", d));
  }
  container.appendChild(ul);
}

export function renderVaultList(container, items, onDelete, onLoad = null) {
  clear(container);
  if (!items || items.length === 0) {
    container.appendChild(el("div", "alert alert-info", "No saved drafts yet. Click 'Save Draft' in Tax Studio to persist a return & generate an A4 CA Handoff Packet."));
    return;
  }
  const wrap = el("div", "table-wrap");
  const tbl = el("table");
  const thead = el("thead");
  const htr = el("tr");
  for (const h of ["Return Label", "Period", "ITR Form", "CA Routing", "Created", "Actions"]) {
    htr.appendChild(el("th", "", h));
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = el("tbody");
  for (const item of items) {
    const tr = el("tr");
    tr.appendChild(el("td", "", item.label));
    tr.appendChild(el("td", "mono", item.period));
    tr.appendChild(el("td", "", item.itr_form));
    const tdTier = el("td");
    tdTier.appendChild(el("span", item.ca_tier === "HUMAN_CA_REQUIRED" ? "pill pill-risk" : "pill pill-mint", item.ca_tier));
    tr.appendChild(tdTier);
    tr.appendChild(el("td", "mono", item.created_at));
    const tdAct = el("td");
    const grp = el("div", "btn-group");
    if (onLoad) {
      const loadBtn = el("button", "btn btn-primary btn-sm", "Load");
      loadBtn.type = "button";
      loadBtn.addEventListener("click", () => onLoad(item.id));
      grp.appendChild(loadBtn);
    }
    const aHtml = el("a", "btn btn-secondary btn-sm", "A4 Report");
    aHtml.href = `/api/v2/returns/${encodeURIComponent(item.id)}/export?format=html`;
    aHtml.target = "_blank";
    aHtml.rel = "noopener";
    const aJson = el("a", "btn btn-ghost btn-sm", "JSON");
    aJson.href = `/api/v2/returns/${encodeURIComponent(item.id)}/export?format=json`;
    aJson.target = "_blank";
    aJson.rel = "noopener";
    const aItr = el("a", "btn btn-ghost btn-sm", "ITR Draft");
    aItr.href = `/api/v2/returns/${encodeURIComponent(item.id)}/export?format=itr_draft`;
    aItr.target = "_blank";
    aItr.rel = "noopener";
    const delBtn = el("button", "btn btn-danger btn-sm", "Delete");
    delBtn.type = "button";
    delBtn.addEventListener("click", () => onDelete(item.id));
    grp.append(aHtml, aJson, aItr, delBtn);
    tdAct.appendChild(grp);
    tr.appendChild(tdAct);
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  container.appendChild(wrap);
}

export function renderError(container, msg) {
  clear(container);
  container.classList.remove("hidden");
  const box = el("div", "alert alert-risk");
  box.setAttribute("role", "alert");
  box.textContent = `Error: ${msg}`;
  container.appendChild(box);
}
