/** AutoCA v6 main controller: Multi-Act, Job Switcher, BFLA, What-If Sim, AIS Auto-Fix, ITR-U, Notice Draft Sync & Vault Reload. */

import { cleanMoney, formatInr, toPaiseBigInt } from "./format.js";
import { getLangStrings, toggleLang } from "./i18n.js";
import {
  renderAisReport,
  renderChartCard,
  renderComplianceCard,
  renderDetailSection,
  renderError,
  renderEscalationCard,
  renderHeroCard,
  renderNoticeReport,
  renderOptimizer,
  renderVaultList,
} from "./render.js";
import {
  renderAdvanceTax,
  renderBrokerImport,
  renderChecklist,
  renderCtcPlan,
  renderFirmClients,
  renderFirmKpis,
} from "./render_v3.js";
import {
  renderComplianceCalendar,
  renderGstinResult,
  renderGstSuiteResult,
  renderTasksList,
  renderTdsResult,
  renderVerifierMetrics,
  renderVerifierResult,
} from "./render_v8.js";

const $ = (id) => document.getElementById(id);

let presets = [];
let activePreset = null;
let currentUser = null;
let demoCsvs = { broker_pnl_csv: "", fifo_tradebook_csv: "" };
let lastBundle = null;
let computeSeq = 0;
let easyRole = "salaried";
let isEasyMode = true;
let isPrivacyHidden = false;
let serverDateIst = "";
let periodDeadlines = {};
let dueDateManual = false;

function safePaise(id) {
  const node = $(id);
  if (!node) return 0n;
  try {
    return toPaiseBigInt(cleanMoney(node.value) || "0.00");
  } catch {
    return 0n;
  }
}

function deriveDueDateForForm(period) {
  const pdl = periodDeadlines[period] || {};
  const adDig = safePaise("in-biz-ad-dig");
  const adCash = safePaise("in-biz-ad-cash");
  const adaGr = safePaise("in-biz-ada-gr");
  const adaCash = safePaise("in-biz-ada-cash");
  const fnoTurn = safePaise("in-biz-fno-turn");
  const fnoProf = safePaise("in-biz-fno-prof");
  const specProf = safePaise("in-biz-spec");
  const regProf = safePaise("in-biz-reg");
  const hasBiz = (adDig + adCash + adaGr + adaCash + fnoTurn) > 0n || fnoProf !== 0n || specProf !== 0n || regProf !== 0n;
  if (!hasBiz) return pdl.default_due_date_non_audit || "";
  const adTot = adDig + adCash;
  const adAudit = adTot > 3000000000n || (adTot > 2000000000n && adCash * 10000n > adTot * 500n);
  const adaAudit = adaGr > 750000000n || (adaGr > 500000000n && adaCash * 10000n > adaGr * 500n);
  const fnoAudit = fnoTurn > 10000000000n;
  if (adAudit || adaAudit || fnoAudit) return pdl.default_due_date_audit || "";
  return pdl.default_due_date_non_audit_business || pdl.default_due_date_non_audit || "";
}

function updateAutoDueDate() {
  if (dueDateManual) return;
  const dd = deriveDueDateForForm(activePeriod());
  const el = $("in-due-date");
  if (el && dd) el.value = dd;
}

function maskEmailDisplay(email) {
  const s = String(email || "").trim();
  const at = s.indexOf("@");
  if (at <= 0) return "***";
  const local = s.slice(0, at);
  const dom = s.slice(at);
  return `${local.slice(0, 1)}***${dom}`;
}

async function apiJson(method, url, body = null) {
  const opts = {
    method,
    headers: { Accept: "application/json", "X-Requested-With": "AutoCA" },
  };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json; charset=utf-8";
    opts.body = JSON.stringify(body);
  }
  const resp = await fetch(url, opts);
  const data = resp.status === 204 ? null : await resp.json();
  if (!resp.ok) {
    const msg = data?.message || data?.engine_result?.error_message || `HTTP ${resp.status}`;
    throw new Error(msg);
  }
  return data;
}

function moneyField(id) {
  const v = cleanMoney($(id).value);
  if (v === null) throw new Error(`Invalid rupee amount in ${id}.`);
  return v;
}

function activePeriod() {
  return $("period-select").value || "FY2025-26";
}

function collectPayload() {
  const gross = moneyField("in-sal-gross");
  const emps = [];
  if (gross !== "0.00" || moneyField("in-sal-perq") !== "0.00") {
    emps.push({
      gross_salary: gross,
      perquisites: moneyField("in-sal-perq"),
      basic_plus_da: moneyField("in-sal-basic"),
      hra_received: moneyField("in-sal-hra"),
      rent_paid: moneyField("in-sal-rent"),
      city: $("in-sal-city").value,
      professional_tax: moneyField("in-sal-pt"),
      employer_nps_80ccd2: moneyField("in-sal-nps2"),
      employer_type: $("in-emp-type").value,
    });
  }
  const gross2 = moneyField("in-sal2-gross");
  if (gross2 !== "0.00" || moneyField("in-sal2-perq") !== "0.00") {
    emps.push({
      gross_salary: gross2,
      perquisites: moneyField("in-sal2-perq"),
      basic_plus_da: moneyField("in-sal2-basic"),
      hra_received: moneyField("in-sal2-hra"),
      rent_paid: moneyField("in-sal2-rent"),
      city: $("in-sal2-city").value,
      professional_tax: moneyField("in-sal2-pt"),
      employer_nps_80ccd2: moneyField("in-sal2-nps2"),
      employer_type: $("in-sal2-emp-type").value,
    });
  }
  const hps = [];
  const hpType = $("in-hp-type").value;
  if (hpType !== "NONE") {
    hps.push({
      type: hpType,
      ownership_pct: 100,
      annual_rent: moneyField("in-hp-rent"),
      municipal_taxes: moneyField("in-hp-muntax"),
      interest_paid: moneyField("in-hp-interest"),
    });
  }
  const cg = {
    stcg_normal: moneyField("in-cg-stcg-norm"),
    stcg_111a: moneyField("in-cg-111a"),
    ltcg_112a: moneyField("in-cg-112a"),
    ltcg_112_no_index: moneyField("in-cg-112"),
    vda_proceeds: moneyField("in-cg-vda-proc"),
    vda_cost: moneyField("in-cg-vda-cost"),
    buyback_proceeds: moneyField("in-cg-bb-proc"),
    buyback_cost: moneyField("in-cg-bb-cost"),
    buyback_is_ltcg: Boolean($("in-cg-bb-ltcg").checked),
    exemption_54: moneyField("in-cg-ex54"),
    exemption_54ec: moneyField("in-cg-ex54ec"),
  };
  const ps = moneyField("in-prop-sale");
  const pc = moneyField("in-prop-cost");
  if (ps !== "0.00" || pc !== "0.00") {
    const rawYr = $("in-prop-year").value.trim();
    if (!/^[0-9]{4}$/.test(rawYr)) throw new Error("Property purchase FY start must be a 4-digit year (e.g. 2010).");
    const py = parseInt(rawYr, 10);
    if (py < 2001 || py > 2024) throw new Error("Pre-2024 property purchase FY start must be between 2001 and 2024.");
    cg.pre_2024_properties = [{ sale_price: ps, cost_actual: pc, purchase_fy_start: py, exemption_54_54ec: "0.00" }];
  }
  return {
    taxpayer: { dob: $("in-dob").value.trim(), residency: $("in-residency").value },
    regime: "BOTH",
    filing: {
      return_type: $("in-filing-type").value,
      filing_date: $("in-filing-date").value.trim(),
      due_date: dueDateManual ? $("in-due-date").value.trim() : "",
    },
    employers: emps,
    house_properties: hps,
    business: {
      ad_digital_turnover: moneyField("in-biz-ad-dig"),
      ad_cash_turnover: moneyField("in-biz-ad-cash"),
      ada_gross_receipts: moneyField("in-biz-ada-gr"),
      ada_cash_receipts: moneyField("in-biz-ada-cash"),
      fno_net_profit: moneyField("in-biz-fno-prof"),
      fno_turnover: moneyField("in-biz-fno-turn"),
      speculative_net_profit: moneyField("in-biz-spec"),
      regular_net_profit: moneyField("in-biz-reg"),
    },
    brought_forward_losses: {
      hp_loss: moneyField("in-bf-hp"),
      business_loss: moneyField("in-bf-biz"),
      speculative_loss: moneyField("in-bf-spec"),
      stcl: moneyField("in-bf-stcl"),
      ltcl: moneyField("in-bf-ltcl"),
      filed_within_due_date: Boolean($("in-bf-ontime").checked),
    },
    capital_gains: cg,
    other_sources: {
      interest_savings: moneyField("in-os-sav"),
      interest_deposits: moneyField("in-os-fd"),
      dividends: moneyField("in-os-div"),
      family_pension: moneyField("in-os-fp"),
      agricultural_income: moneyField("in-os-agri"),
      winnings_115bb: moneyField("in-os-win"),
    },
    deductions: {
      "80C": moneyField("in-ded-80c"),
      "80D": moneyField("in-ded-80d"),
      "80D_parents": moneyField("in-ded-80dp"),
      parents_senior: Boolean($("in-ded-par-sen").checked),
      "80CCD_1B": moneyField("in-ded-80ccd1b"),
      "80E": moneyField("in-ded-80e"),
      "80EEB": moneyField("in-ded-80eeb"),
    },
    credits: {
      tds: moneyField("in-cr-tds"),
      tcs: moneyField("in-cr-tcs"),
      self_assessment_tax: moneyField("in-cr-sat"),
      relief_89_1: moneyField("in-cr-rel89"),
      ftc_form67: moneyField("in-cr-ftc"),
      advance_q1: moneyField("in-cr-q1"),
      advance_q2: moneyField("in-cr-q2"),
      advance_q3: moneyField("in-cr-q3"),
      advance_q4: moneyField("in-cr-q4"),
    },
    complexity: {
      company_director: Boolean($("in-cx-dir").checked),
      foreign_assets_or_income: Boolean($("in-cx-fa").checked),
      search_or_reassessment_notice: Boolean($("in-cx-148").checked),
      transfer_pricing_or_pe: Boolean($("in-cx-tp").checked),
    },
  };
}

function applyPreset(preset) {
  activePreset = preset;
  for (const btn of document.querySelectorAll(".preset-chip")) {
    btn.classList.toggle("active", btn.getAttribute("data-preset") === preset.id);
  }
  applyPayloadToForm(preset.payload, preset.title);
  syncEasyFromForm();
  const fb = $("easy-feedback");
  if (fb) {
    fb.textContent = "";
    fb.className = "muted";
  }
  if (preset.demo_ais) loadDemoAis();
}

function applyPayloadToForm(p, label) {
  $("in-label").value = label || "Loaded Draft";
  $("in-dob").value = p.taxpayer?.dob || "1995-06-15";
  $("in-residency").value = p.taxpayer?.residency || "ROR";
  $("in-filing-type").value = p.filing?.return_type || "ORIGINAL";
  $("in-filing-date").value = p.filing?.filing_date || serverDateIst || "";
  dueDateManual = Boolean(p.filing?.due_date);
  $("in-due-date").value = p.filing?.due_date || "";
  const e = (p.employers || [])[0] || {};
  $("in-sal-gross").value = e.gross_salary || "0.00";
  $("in-sal-basic").value = e.basic_plus_da || "0.00";
  $("in-sal-perq").value = e.perquisites || "0.00";
  $("in-sal-hra").value = e.hra_received || "0.00";
  $("in-sal-rent").value = e.rent_paid || "0.00";
  $("in-sal-pt").value = e.professional_tax || "0.00";
  $("in-sal-nps2").value = e.employer_nps_80ccd2 || "0.00";
  $("in-emp-type").value = e.employer_type || "PRIVATE";
  $("in-sal-city").value = e.city || (e.metro_city ? "MUMBAI" : "OTHER");
  const e2 = (p.employers || [])[1] || {};
  $("in-sal2-gross").value = e2.gross_salary || "0.00";
  $("in-sal2-basic").value = e2.basic_plus_da || "0.00";
  $("in-sal2-perq").value = e2.perquisites || "0.00";
  $("in-sal2-hra").value = e2.hra_received || "0.00";
  $("in-sal2-rent").value = e2.rent_paid || "0.00";
  $("in-sal2-pt").value = e2.professional_tax || "0.00";
  $("in-sal2-nps2").value = e2.employer_nps_80ccd2 || "0.00";
  $("in-sal2-emp-type").value = e2.employer_type || "PRIVATE";
  $("in-sal2-city").value = e2.city || (e2.metro_city ? "MUMBAI" : "OTHER");
  const bf = p.brought_forward_losses || {};
  $("in-bf-hp").value = bf.hp_loss || "0.00";
  $("in-bf-biz").value = bf.business_loss || "0.00";
  $("in-bf-spec").value = bf.speculative_loss || "0.00";
  $("in-bf-stcl").value = bf.stcl || "0.00";
  $("in-bf-ltcl").value = bf.ltcl || "0.00";
  $("in-bf-ontime").checked = bf.filed_within_due_date !== false;
  const hp = (p.house_properties || [])[0];
  $("in-hp-type").value = hp ? hp.type : "NONE";
  $("in-hp-rent").value = hp?.annual_rent || "0.00";
  $("in-hp-muntax").value = hp?.municipal_taxes || "0.00";
  $("in-hp-interest").value = hp?.interest_paid || "0.00";
  const cg = p.capital_gains || {};
  $("in-cg-stcg-norm").value = cg.stcg_normal || "0.00";
  $("in-cg-111a").value = cg.stcg_111a || "0.00";
  $("in-cg-112a").value = cg.ltcg_112a || "0.00";
  $("in-cg-112").value = cg.ltcg_112_no_index || "0.00";
  $("in-cg-vda-proc").value = cg.vda_proceeds || "0.00";
  $("in-cg-vda-cost").value = cg.vda_cost || "0.00";
  $("in-cg-bb-proc").value = cg.buyback_proceeds || "0.00";
  $("in-cg-bb-cost").value = cg.buyback_cost || "0.00";
  $("in-cg-bb-ltcg").checked = Boolean(cg.buyback_is_ltcg);
  $("in-cg-ex54").value = cg.exemption_54 || "0.00";
  $("in-cg-ex54ec").value = cg.exemption_54ec || "0.00";
  const pr = (cg.pre_2024_properties || [])[0];
  $("in-prop-sale").value = pr?.sale_price || "0.00";
  $("in-prop-cost").value = pr?.cost_actual || "0.00";
  $("in-prop-year").value = pr ? String(pr.purchase_fy_start) : "2010";
  const b = p.business || {};
  $("in-biz-ad-dig").value = b.ad_digital_turnover || "0.00";
  $("in-biz-ad-cash").value = b.ad_cash_turnover || "0.00";
  $("in-biz-ada-gr").value = b.ada_gross_receipts || "0.00";
  $("in-biz-ada-cash").value = b.ada_cash_receipts || "0.00";
  $("in-biz-fno-prof").value = b.fno_net_profit || "0.00";
  $("in-biz-fno-turn").value = b.fno_turnover || "0.00";
  $("in-biz-spec").value = b.speculative_net_profit || "0.00";
  $("in-biz-reg").value = b.regular_net_profit || "0.00";
  if (!dueDateManual) updateAutoDueDate();
  const os = p.other_sources || {};
  $("in-os-sav").value = os.interest_savings || "0.00";
  $("in-os-fd").value = os.interest_deposits || "0.00";
  $("in-os-div").value = os.dividends || "0.00";
  $("in-os-fp").value = os.family_pension || "0.00";
  $("in-os-agri").value = os.agricultural_income || "0.00";
  $("in-os-win").value = os.winnings_115bb || "0.00";
  const d = p.deductions || {};
  $("in-ded-80c").value = d["80C"] || "0.00";
  $("in-ded-80d").value = d["80D"] || "0.00";
  $("in-ded-80dp").value = d["80D_parents"] || "0.00";
  $("in-ded-par-sen").checked = Boolean(d.parents_senior);
  $("in-ded-80ccd1b").value = d["80CCD_1B"] || "0.00";
  $("in-ded-80e").value = d["80E"] || "0.00";
  $("in-ded-80eeb").value = d["80EEB"] || "0.00";
  const cr = p.credits || {};
  $("in-cr-tds").value = cr.tds || "0.00";
  $("in-cr-tcs").value = cr.tcs || "0.00";
  $("in-cr-sat").value = cr.self_assessment_tax || "0.00";
  $("in-cr-rel89").value = cr.relief_89_1 || "0.00";
  $("in-cr-ftc").value = cr.ftc_form67 || "0.00";
  $("in-cr-q1").value = cr.advance_q1 || "0.00";
  $("in-cr-q2").value = cr.advance_q2 || "0.00";
  $("in-cr-q3").value = cr.advance_q3 || "0.00";
  $("in-cr-q4").value = cr.advance_q4 || "0.00";
  const cx = p.complexity || {};
  $("in-cx-dir").checked = Boolean(cx.company_director);
  $("in-cx-fa").checked = Boolean(cx.foreign_assets_or_income);
  $("in-cx-148").checked = Boolean(cx.search_or_reassessment_notice);
  $("in-cx-tp").checked = Boolean(cx.transfer_pricing_or_pe);
}

function loadDemoAis() {
  const ais = activePreset?.demo_ais || presets[0]?.demo_ais;
  if (!ais) return;
  $("ais-salary").value = ais.salary || "0.00";
  $("ais-sav").value = ais.interest_savings || "0.00";
  $("ais-fd").value = ais.interest_deposits || "0.00";
  $("ais-div").value = ais.dividends || "0.00";
  $("ais-111a").value = ais.stcg_111a || "0.00";
  $("ais-112a").value = ais.ltcg_112a || "0.00";
  $("ais-vda").value = ais.vda_proceeds || "0.00";
  $("ais-tds").value = ais.tds || "0.00";
}

const PRO_ONLY_TABS = new Set(["optimizer", "planners", "ais", "notice", "gst", "firm"]);
const revealTimers = new Map();
let pendingPdfDraft = null;
let pendingPhotoDraft = null;
let pendingRevealTarget = null;
let panRevealTimers = [];
const triState = { other: "UNSET", ded: "UNSET", special: "UNSET" };

function renderTriNeedsInfo() {
  const host = $("tri-needs-info-host");
  if (!host) return;
  while (host.firstChild) host.removeChild(host.firstChild);
  const s = getLangStrings();
  const needs = [];
  if (triState.other === "PATA_NAHI") needs.push(s.triNeedOther);
  if (triState.ded === "PATA_NAHI") needs.push(s.triNeedDed);
  if (triState.special === "PATA_NAHI") needs.push(s.triNeedSpecial);
  if (needs.length > 0) {
    const box = document.createElement("div");
    box.className = "alert alert-warn";
    const strong = document.createElement("strong");
    strong.textContent = s.triNeedsTitle;
    box.appendChild(strong);
    const ul = document.createElement("ul");
    ul.className = "list-tight";
    for (const item of needs) {
      const li = document.createElement("li");
      li.textContent = item;
      ul.appendChild(li);
    }
    box.appendChild(ul);
    host.appendChild(box);
  }
  if (triState.special === "HAAN") {
    const flag = document.createElement("div");
    flag.className = "alert alert-warn mt-sm";
    flag.textContent = s.triSpecialFlag;
    host.appendChild(flag);
  }
}

function hideAllRevealedSecrets() {
  const s = getLangStrings();
  for (const tbtn of document.querySelectorAll("[data-reveal-for]")) {
    const id = tbtn.getAttribute("data-reveal-for");
    const target = $(id);
    if (target) target.type = "password";
    tbtn.setAttribute("aria-pressed", "false");
    tbtn.textContent = s.secretShow;
    if (revealTimers.has(id)) {
      clearTimeout(revealTimers.get(id));
      revealTimers.delete(id);
    }
  }
  for (const timerId of panRevealTimers) clearTimeout(timerId);
  panRevealTimers = [];
  for (const sp of document.querySelectorAll("[data-pan-masked]")) {
    sp.textContent = sp.getAttribute("data-pan-masked") || "-";
  }
  closeRevealModal();
}

function closeRevealModal() {
  pendingRevealTarget = null;
  const modal = $("reveal-modal");
  if (modal) modal.classList.add("hidden");
  const pw = $("reveal-modal-pass");
  if (pw) pw.value = "";
  const err = $("reveal-modal-err");
  if (err) err.textContent = "";
}

function openRevealModal(cid, panSpan, maskedVal) {
  pendingRevealTarget = { cid, panSpan, maskedVal };
  const err = $("reveal-modal-err");
  if (err) err.textContent = "";
  const pw = $("reveal-modal-pass");
  if (pw) pw.value = "";
  const modal = $("reveal-modal");
  if (modal) modal.classList.remove("hidden");
  if (pw) pw.focus();
}

async function submitRevealPan() {
  if (!pendingRevealTarget) return;
  const { cid, panSpan, maskedVal } = pendingRevealTarget;
  const pw = $("reveal-modal-pass")?.value || "";
  if (!pw) {
    if ($("reveal-modal-err")) $("reveal-modal-err").textContent = "Enter your password to confirm reveal.";
    return;
  }
  try {
    const res = await apiJson("POST", "/api/v2/reveal", {
      field_class: "pan",
      record_id: cid,
      password: pw,
    });
    if (res && res.value) {
      panSpan.textContent = res.value;
      const t = setTimeout(() => {
        panSpan.textContent = maskedVal;
      }, 30000);
      panRevealTimers.push(t);
    }
    closeRevealModal();
  } catch (err) {
    if ($("reveal-modal-err")) $("reveal-modal-err").textContent = err.message || "Reveal denied.";
  }
}

function switchTab(name) {
  if (isEasyMode && PRO_ONLY_TABS.has(name)) {
    const fb = $("easy-feedback");
    if (fb) {
      fb.className = "muted";
      fb.textContent = "Switch to CA Pro mode to open advanced tools.";
    }
    return false;
  }
  hideAllRevealedSecrets();
  for (const btn of document.querySelectorAll("[data-tab]")) {
    btn.setAttribute("aria-current", btn.getAttribute("data-tab") === name ? "page" : "false");
  }
  for (const sec of document.querySelectorAll("[data-panel]")) {
    sec.classList.toggle("hidden", sec.getAttribute("data-panel") !== name);
  }
  if (name === "vault") refreshVault();
  if (name === "firm") refreshFirm();
  return true;
}

async function runCompute() {
  const seq = ++computeSeq;
  const btn = $("btn-compute");
  btn.disabled = true;
  try {
    const payload = collectPayload();
    const bundle = await apiJson("POST", "/api/v2/compute", { period: activePeriod(), return_data: payload });
    if (seq !== computeSeq) return; // Discard stale slower response
    lastBundle = bundle;
    if (!dueDateManual && bundle.engine_result?.due_date && $("in-due-date")) {
      $("in-due-date").value = bundle.engine_result.due_date;
    }
    renderHeroCard($("hero-card"), bundle);
    const hc = $("hero-card");
    if (hc) {
      hc.classList.remove("hero-updated");
      void hc.offsetWidth;
      hc.classList.add("hero-updated");
    }
    renderChartCard($("chart-card"), bundle);
    renderEscalationCard($("escalation-card"), bundle);
    renderComplianceCard($("compliance-card"), bundle);
    renderDetailSection($("detail-section"), bundle);
    renderChecklist($("checklist-section"), bundle.document_checklist || []);
    renderOptimizer($("optimizer-host"), bundle);
    renderAdvanceTax($("adv-tax-host"), bundle.advance_tax_schedule);
    $("engine-pill").textContent = `${bundle.engine_result.act} · ${bundle.engine_result.engine_compute_us ?? 0}µs`;
  } catch (err) {
    if (seq === computeSeq) renderError($("hero-card"), err.message);
  } finally {
    if (seq === computeSeq) btn.disabled = false;
  }
}

function downloadBlob(content, filename, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function runSave() {
  try {
    const payload = collectPayload();
    await apiJson("POST", "/api/v2/returns", {
      period: activePeriod(),
      label: $("in-label").value.trim() || "Draft Return",
      return_data: payload,
    });
    await refreshVault();
    switchTab("vault");
  } catch (err) {
    renderError($("hero-card"), err.message);
  }
}

async function downloadA4Preview() {
  try {
    const payload = collectPayload();
    const resp = await fetch("/api/v2/export/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json; charset=utf-8", "X-Requested-With": "AutoCA" },
      body: JSON.stringify({ period: activePeriod(), label: $("in-label").value.trim() || "Draft Return", return_data: payload }),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    downloadBlob(await resp.text(), `autoca-${activePeriod().toLowerCase()}-a4.html`, "text/html;charset=utf-8");
  } catch (err) {
    renderError($("hero-card"), err.message);
  }
}

async function downloadItrDraft() {
  try {
    const payload = collectPayload();
    const data = await apiJson("POST", "/api/v2/export/itr-draft", { period: activePeriod(), return_data: payload });
    downloadBlob(JSON.stringify(data, null, 2), `autoca-${activePeriod().toLowerCase()}-itr-draft.json`, "application/json");
  } catch (err) {
    renderError($("hero-card"), err.message);
  }
}

async function runBrokerImport() {
  try {
    const res = await apiJson("POST", "/api/v2/import/broker-csv", { csv_text: $("imp-broker-text").value });
    const imp = res.imported;
    renderBrokerImport($("imp-broker-result"), imp);
    $("in-cg-stcg-norm").value = imp.capital_gains.stcg_normal;
    $("in-cg-111a").value = imp.capital_gains.stcg_111a;
    $("in-cg-112a").value = imp.capital_gains.ltcg_112a;
    $("in-cg-112").value = imp.capital_gains.ltcg_112_no_index;
    $("in-cg-vda-proc").value = imp.capital_gains.vda_proceeds;
    $("in-cg-vda-cost").value = imp.capital_gains.vda_cost;
    $("in-biz-fno-prof").value = imp.business.fno_net_profit;
    $("in-biz-fno-turn").value = imp.business.fno_turnover;
    $("in-biz-spec").value = imp.business.speculative_net_profit;
    await runCompute();
  } catch (err) {
    renderError($("imp-broker-result"), err.message);
  }
}

async function runForm16Import() {
  try {
    const res = await apiJson("POST", "/api/v2/import/form16", { raw_text: $("imp-f16-text").value });
    const imp = res.imported;
    const e = imp.employer;
    $("in-sal-gross").value = e.gross_salary;
    $("in-sal-perq").value = e.perquisites;
    $("in-sal-basic").value = e.basic_plus_da;
    $("in-sal-hra").value = e.hra_received;
    $("in-sal-rent").value = e.rent_paid;
    $("in-sal-city").value = e.city || (e.metro_city ? "MUMBAI" : "OTHER");
    $("in-sal-pt").value = e.professional_tax;
    $("in-sal-nps2").value = e.employer_nps_80ccd2;
    $("in-ded-80c").value = imp.deductions["80C"];
    $("in-ded-80d").value = imp.deductions["80D"];
    $("in-ded-80ccd1b").value = imp.deductions["80CCD_1B"];
    $("in-cr-tds").value = imp.credits.tds;
    $("imp-f16-result").textContent = "Form 16 imported and applied to Tax Studio!";
    $("imp-f16-result").className = "alert alert-ok";
    await runCompute();
  } catch (err) {
    renderError($("imp-f16-result"), err.message);
  }
}

async function runBankImport() {
  try {
    const res = await apiJson("POST", "/api/v2/import/bank-interest", { csv_text: $("imp-bank-text").value });
    const imp = res.imported;
    $("in-os-sav").value = imp.interest_savings;
    $("in-os-fd").value = imp.interest_deposits;
    $("imp-bank-result").textContent = `Scanned ${imp.rows_scanned} row(s): Savings ₹${imp.interest_savings}, FD ₹${imp.interest_deposits}, TDS ₹${imp.tds_detected} applied!`;
    $("imp-bank-result").className = "alert alert-ok";
    await runCompute();
  } catch (err) {
    renderError($("imp-bank-result"), err.message);
  }
}

async function runCtc() {
  try {
    const res = await apiJson("POST", "/api/v2/plan/ctc", {
      period: activePeriod(),
      gross_ctc: moneyField("ctc-gross"),
      rent_paid_annual: moneyField("ctc-rent"),
      metro_city: Boolean($("ctc-metro").checked),
    });
    renderCtcPlan($("ctc-result"), res);
  } catch (err) {
    renderError($("ctc-result"), err.message);
  }
}

async function runAis() {
  try {
    const res = await apiJson("POST", "/api/v2/ais/reconcile", {
      return_data: collectPayload(),
      ais: {
        salary: moneyField("ais-salary"),
        interest_savings: moneyField("ais-sav"),
        interest_deposits: moneyField("ais-fd"),
        dividends: moneyField("ais-div"),
        stcg_111a: moneyField("ais-111a"),
        ltcg_112a: moneyField("ais-112a"),
        vda_proceeds: moneyField("ais-vda"),
        tds: moneyField("ais-tds"),
      },
    });
    renderAisReport($("ais-result"), res.ais_report);
  } catch (err) {
    renderError($("ais-result"), err.message);
  }
}

async function runNotice() {
  try {
    const res = await apiJson("POST", "/api/v2/notice/triage", {
      notice_type: $("not-type").value,
      demand_amount: moneyField("not-demand"),
    });
    renderNoticeReport($("notice-result"), res.notice_report);
  } catch (err) {
    renderError($("notice-result"), err.message);
  }
}

function safeCsvCell(val) {
  const s = String(val ?? "");
  const clean = /^[=+\-@\t\r]/.test(s) ? "'" + s : s;
  return `"${clean.replaceAll('"', '""')}"`;
}

function downloadComparisonCsv() {
  if (!lastBundle?.engine_result) {
    renderError($("hero-card"), "Compute a return first before exporting CSV.");
    return;
  }
  const eng = lastBundle.engine_result;
  const rn = eng.by_regime?.NEW || {};
  const ro = eng.by_regime?.OLD || {};
  const keys = [
    "gross_salary", "hra_exempt", "standard_deduction", "salary_net",
    "hp_taxable", "biz_taxable", "cg_stcg_111a", "cg_ltcg_112a_taxable",
    "cg_ltcg_112_no_index", "cg_ltcg_112_indexed", "cg_vda_115bbh",
    "os_normal", "gross_total_income", "chapter_via_deductions",
    "total_income_rounded", "slab_tax", "special_rate_tax", "rebate_87a",
    "marginal_relief_87a", "surcharge", "cess", "total_tax",
    "interest_234a", "interest_234b", "interest_234c", "fee_234f",
    "taxes_paid", "net_tax_payable", "refund_due",
  ];
  const lines = [["Metric", `NEW (${eng.period})`, `OLD (${eng.period})`].map(safeCsvCell).join(",")];
  for (const k of keys) {
    lines.push([k, rn[k] || "0.00", ro[k] || "0.00"].map(safeCsvCell).join(","));
  }
  downloadBlob(lines.join("\n") + "\n", `autoca-${activePeriod().toLowerCase()}-comparison.csv`, "text/csv;charset=utf-8");
}

async function runWhatIfSim() {
  try {
    const base = lastBundle || await apiJson("POST", "/api/v2/compute", { period: activePeriod(), return_data: collectPayload() });
    const sim = collectPayload();
    sim.deductions["80C"] = moneyField("sim-80c");
    sim.deductions["80D"] = moneyField("sim-80d");
    sim.deductions["80CCD_1B"] = moneyField("sim-80ccd1b");
    if (sim.employers.length > 0) sim.employers[0].employer_nps_80ccd2 = moneyField("sim-nps2");
    const hpInt = moneyField("sim-hp-int");
    if (hpInt !== "0.00") {
      if (sim.house_properties.length === 0) {
        sim.house_properties.push({ type: "SELF_OCCUPIED", ownership_pct: 100, annual_rent: "0.00", municipal_taxes: "0.00", interest_paid: hpInt });
      } else {
        sim.house_properties[0].interest_paid = hpInt;
      }
    }
    const sRes = await apiJson("POST", "/api/v2/compute", { period: activePeriod(), return_data: sim });
    const bestBase = toPaiseBigInt(base.engine_result.comparison?.cheaper_regime === "OLD" ? base.engine_result.by_regime.OLD.total_tax : base.engine_result.by_regime.NEW.total_tax);
    const bestSimReg = sRes.engine_result.comparison?.cheaper_regime === "OLD" ? "OLD" : "NEW";
    const bestSim = toPaiseBigInt(sRes.engine_result.by_regime[bestSimReg].total_tax);
    const diff = bestBase - bestSim;
    const fmtPaise = (p) => {
      const neg = p < 0n;
      const a = neg ? -p : p;
      return `${neg ? "-" : ""}${(a / 100n).toString()}.${(a % 100n).toString().padStart(2, "0")}`;
    };
    const msg = diff >= 0n
      ? `Simulated Tax: ${formatInr(fmtPaise(bestSim))} (${bestSimReg}) vs Current: ${formatInr(fmtPaise(bestBase))} → Extra Saving: ${formatInr(fmtPaise(diff))}`
      : `Simulated Tax: ${formatInr(fmtPaise(bestSim))} (${bestSimReg}) vs Current: ${formatInr(fmtPaise(bestBase))} → Higher by ${formatInr(fmtPaise(-diff))}`;
    $("sim-result").textContent = msg;
    $("sim-result").className = diff >= 0n ? "alert alert-ok" : "alert alert-warn";
  } catch (err) {
    renderError($("sim-result"), err.message);
  }
}

async function applyWhatIfSim() {
  try {
    $("in-ded-80c").value = moneyField("sim-80c");
    $("in-ded-80d").value = moneyField("sim-80d");
    $("in-ded-80ccd1b").value = moneyField("sim-80ccd1b");
    $("in-sal-nps2").value = moneyField("sim-nps2");
    const hpInt = moneyField("sim-hp-int");
    if (hpInt !== "0.00") {
      if ($("in-hp-type").value === "NONE") $("in-hp-type").value = "SELF_OCCUPIED";
      $("in-hp-interest").value = hpInt;
    }
    await runCompute();
    $("sim-result").textContent = "Applied to Tax Studio and recomputed!";
    $("sim-result").className = "alert alert-ok";
  } catch (err) {
    renderError($("sim-result"), err.message);
  }
}

async function autoFixAis() {
  try {
    const raiseIfLower = (studioId, aisId) => {
      const a = toPaiseBigInt(moneyField(aisId));
      const d = toPaiseBigInt(moneyField(studioId));
      if (a > d) $(studioId).value = moneyField(aisId);
    };
    raiseIfLower("in-os-sav", "ais-sav");
    raiseIfLower("in-os-fd", "ais-fd");
    raiseIfLower("in-os-div", "ais-div");
    raiseIfLower("in-cg-111a", "ais-111a");
    raiseIfLower("in-cg-112a", "ais-112a");
    raiseIfLower("in-cg-vda-proc", "ais-vda");
    $("in-cr-tds").value = moneyField("ais-tds");
    await runCompute();
    await runAis();
  } catch (err) {
    renderError($("ais-result"), err.message);
  }
}

async function runItru() {
  try {
    const rawM = $("itru-months").value.trim();
    if (!/^[0-9]+$/.test(rawM)) throw new Error("Enter a valid non-negative integer for months after AY end.");
    const months = parseInt(rawM, 10);
    const res = await apiJson("POST", "/api/v2/plan/itru", {
      additional_tax_payable: moneyField("itru-tax"),
      additional_interest: moneyField("itru-int"),
      months_after_ay_end: months,
      is_reducing_liability_or_refund: Boolean($("itru-reduce").checked),
    });
    if (!res.eligible) {
      $("itru-result").textContent = `Not eligible: ${res.reason}`;
      $("itru-result").className = "alert alert-risk";
    } else {
      $("itru-result").textContent = `Eligible (${res.window_band}) · Additional Tax u/s 140B: ${res.additional_tax_pct}% (${formatInr(res.additional_tax_140b)}) · Total Payable Before Filing: ${formatInr(res.total_payable)}`;
      $("itru-result").className = "alert alert-ok";
    }
  } catch (err) {
    renderError($("itru-result"), err.message);
  }
}

async function runNoticeDraftReply() {
  try {
    // Keep Action Plan header strictly synced with current dropdown & demand!
    await runNotice();
    const res = await apiJson("POST", "/api/v2/notice/draft-reply", {
      notice_type: $("not-type").value,
      demand_amount: moneyField("not-demand"),
      din: $("not-din").value.trim(),
      taxpayer_label: $("in-label").value.trim() || "Taxpayer",
      period: activePeriod(),
    });
    const d = res.draft;
    $("notice-draft-wrap").classList.remove("hidden");
    $("notice-draft-preview").value = d.content_text;
    downloadBlob(d.content_text, d.filename, "text/plain;charset=utf-8");
  } catch (err) {
    renderError($("notice-result"), err.message);
  }
}

async function runAisImport() {
  try {
    const res = await apiJson("POST", "/api/v2/import/ais", { raw_text: $("imp-ais-text").value });
    const a = res.ais || {};
    if (a.salary !== undefined) $("ais-salary").value = a.salary;
    if (a.interest_savings !== undefined) $("ais-sav").value = a.interest_savings;
    if (a.interest_deposits !== undefined) $("ais-fd").value = a.interest_deposits;
    if (a.dividends !== undefined) $("ais-div").value = a.dividends;
    if (a.stcg_111a !== undefined) $("ais-111a").value = a.stcg_111a;
    if (a.ltcg_112a !== undefined) $("ais-112a").value = a.ltcg_112a;
    if (a.vda_proceeds !== undefined) $("ais-vda").value = a.vda_proceeds;
    if (a.tds !== undefined) $("ais-tds").value = a.tds;
    $("imp-ais-result").textContent = "AIS / 26AS statement parsed locally and reconciled above!";
    $("imp-ais-result").className = "alert alert-ok";
    await runAis();
  } catch (err) {
    renderError($("imp-ais-result"), err.message);
  }
}

function bindLocalFileInput(fileId, textId, onLoaded) {
  const el = $(fileId);
  if (!el) return;
  el.addEventListener("change", () => {
    const f = el.files && el.files[0];
    if (!f) return;
    if (f.size > 1_048_576) {
      renderError($(textId).parentElement, "File exceeds 1 MB client-side safety limit.");
      el.value = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      $(textId).value = String(reader.result || "");
      if (onLoaded) onLoaded();
    };
    reader.readAsText(f, "utf-8");
  });
}

const PHOTO_MONEY_RX = /^\d+(?:\.\d{1,2})?$/;

function _resetPhotoCanvasState() {
  pendingPhotoDraft = null;
}

function clearPendingPhotoDraft(resetFile = false) {
  _resetPhotoCanvasState();
  const gate = $("photo-review-gate");
  if (gate) gate.classList.add("hidden");
  const chk = $("photo-confirm-chk");
  if (chk) chk.checked = false;
  const btn = $("btn-photo-confirm-apply");
  if (btn) btn.disabled = true;
  const enh = $("btn-photo-enhance");
  if (enh) {
    enh.setAttribute("aria-pressed", "false");
    const s = getLangStrings();
    enh.textContent = s.photoEnhanceBtn || "Enhance Contrast";
  }
  const img = $("photo-preview-img");
  if (img) {
    img.removeAttribute("src");
    img.classList.add("hidden");
  }
  const meta = $("photo-preview-meta");
  if (meta) meta.textContent = "";
  const stats = $("photo-field-stats");
  if (stats) stats.textContent = "";
  const lc = $("photo-low-conf-bar");
  if (lc) {
    while (lc.firstChild) lc.removeChild(lc.firstChild);
    lc.classList.add("hidden");
  }
  const grid = $("photo-fields-grid");
  if (grid) {
    while (grid.firstChild) grid.removeChild(grid.firstChild);
  }
  if (resetFile) {
    const fEl = $("file-photo");
    if (fEl) fEl.value = "";
  }
}

const PHOTO_FORM16_FIELDS = [
  { key: "gross_salary", i18nKey: "pfGrossSalary", fallback: "Gross Salary (₹)", target: "in-sal-gross", src: ["employer", "gross_salary"] },
  { key: "perquisites", i18nKey: "pfPerquisites", fallback: "Perquisites (₹)", target: "in-sal-perq", src: ["employer", "perquisites"] },
  { key: "basic_plus_da", i18nKey: "pfBasicDa", fallback: "Basic + DA (₹)", target: "in-sal-basic", src: ["employer", "basic_plus_da"] },
  { key: "hra_received", i18nKey: "pfHraReceived", fallback: "HRA Received (₹)", target: "in-sal-hra", src: ["employer", "hra_received"] },
  { key: "rent_paid", i18nKey: "pfRentPaid", fallback: "Rent Paid (₹)", target: "in-sal-rent", src: ["employer", "rent_paid"] },
  { key: "professional_tax", i18nKey: "pfProfTax", fallback: "Professional Tax (₹)", target: "in-sal-pt", src: ["employer", "professional_tax"] },
  { key: "employer_nps_80ccd2", i18nKey: "pfEmpNps2", fallback: "Employer NPS 80CCD(2) (₹)", target: "in-sal-nps2", src: ["employer", "employer_nps_80ccd2"] },
  { key: "ded_80c", i18nKey: "pfDed80c", fallback: "80C / EPF Investments (₹)", target: "in-ded-80c", src: ["deductions", "80C"] },
  { key: "ded_80d", i18nKey: "pfDed80d", fallback: "80D Health Insurance (₹)", target: "in-ded-80d", src: ["deductions", "80D"] },
  { key: "ded_80ccd1b", i18nKey: "pfDed80ccd1b", fallback: "80CCD(1B) NPS (₹)", target: "in-ded-80ccd1b", src: ["deductions", "80CCD_1B"] },
  { key: "tds", i18nKey: "pfTds", fallback: "TDS Deducted (₹)", target: "in-cr-tds", src: ["credits", "tds"] },
];

const PHOTO_CAS_FIELDS = [
  { key: "stcg_111a", i18nKey: "pfStcg111a", fallback: "STCG Equity 111A (₹)", target: "in-cg-111a", src: ["capital_gains", "stcg_111a"] },
  { key: "ltcg_112a", i18nKey: "pfLtcg112a", fallback: "LTCG Equity 112A (₹)", target: "in-cg-112a", src: ["capital_gains", "ltcg_112a"] },
  { key: "ltcg_112_no_index", i18nKey: "pfLtcg112", fallback: "LTCG Debt / Other 112 (₹)", target: "in-cg-112", src: ["capital_gains", "ltcg_112_no_index"] },
  { key: "dividends", i18nKey: "pfDividends", fallback: "Dividends / IDCW (₹)", target: "in-os-div", src: ["other_sources", "dividends"] },
  { key: "tds", i18nKey: "pfTds", fallback: "TDS Deducted (₹)", target: "in-cr-tds", src: ["credits", "tds"] },
];

function _updatePhotoStats() {
  const stats = $("photo-field-stats");
  const grid = $("photo-fields-grid");
  if (!stats || !grid) return;
  const s = getLangStrings();
  const inputs = grid.querySelectorAll("input[data-photo-target]");
  let filled = 0;
  for (const inp of inputs) {
    const raw = inp.value.trim().replaceAll(",", "");
    if (raw && PHOTO_MONEY_RX.test(raw)) filled += 1;
  }
  const missing = Math.max(0, inputs.length - filled);
  stats.textContent = `${filled}/${inputs.length} ${s.photoBadgeOk || "Extracted"} · ${missing} ${s.photoBadgeMiss || "Missing"}`;
  stats.className = missing === 0 ? "pill pill-mint" : "pill pill-info";
}

function _syncPhotoFieldBadgeAndHint(inp, badge, hint) {
  const s = getLangStrings();
  const raw = inp.value.trim().replaceAll(",", "");
  if (!raw) {
    inp.classList.remove("input-invalid");
    inp.setAttribute("aria-invalid", "false");
    badge.textContent = s.photoBadgeMiss || "Missing";
    badge.className = "field-badge is-miss";
    hint.textContent = "";
    hint.className = "photo-unit-hint";
    return;
  }
  if (!PHOTO_MONEY_RX.test(raw)) {
    inp.classList.add("input-invalid");
    inp.setAttribute("aria-invalid", "true");
    badge.textContent = s.photoBadgeBad || "Invalid";
    badge.className = "field-badge is-bad";
    hint.textContent = s.photoInvalidHint || "Use numbers only (max 2 decimals)";
    hint.className = "photo-unit-hint is-error";
    return;
  }
  inp.classList.remove("input-invalid");
  inp.setAttribute("aria-invalid", "false");
  badge.textContent = s.photoBadgeOk || "Extracted";
  badge.className = "field-badge is-ok";
  hint.textContent = typeof formatIndianUnitHint === "function" ? formatIndianUnitHint(raw, s) : "";
  hint.className = "photo-unit-hint";
}

function renderLowConfidenceChips(tokens) {
  const bar = $("photo-low-conf-bar");
  if (!bar) return;
  while (bar.firstChild) bar.removeChild(bar.firstChild);
  if (!Array.isArray(tokens) || tokens.length === 0) {
    bar.classList.add("hidden");
    return;
  }
  const s = getLangStrings();
  const head = document.createElement("strong");
  head.textContent = s.photoLowConfHead || "Check these unclear words closely:";
  bar.appendChild(head);
  for (const tok of tokens.slice(0, 12)) {
    const chip = document.createElement("span");
    chip.className = "low-conf-chip";
    chip.textContent = `${String(tok.word || "").slice(0, 32)} (${tok.confidence ?? "?"}%)`;
    bar.appendChild(chip);
  }
  bar.classList.remove("hidden");
}

function renderPhotoReviewFields(kind, imp) {
  const grid = $("photo-fields-grid");
  if (!grid) return;
  while (grid.firstChild) grid.removeChild(grid.firstChild);
  const s = getLangStrings();
  const specs = kind === "CAS" ? PHOTO_CAS_FIELDS : PHOTO_FORM16_FIELDS;
  for (const sp of specs) {
    const wrap = document.createElement("div");
    wrap.className = "field";
    const head = document.createElement("div");
    head.className = "photo-field-head";
    const lbl = document.createElement("label");
    lbl.setAttribute("for", `photo-fld-${sp.key}`);
    lbl.dataset.photoI18n = sp.i18nKey;
    lbl.textContent = s[sp.i18nKey] || sp.fallback;
    const badge = document.createElement("span");
    badge.className = "field-badge is-miss";
    head.appendChild(lbl);
    head.appendChild(badge);
    const inp = document.createElement("input");
    inp.id = `photo-fld-${sp.key}`;
    inp.type = "text";
    inp.inputMode = "decimal";
    inp.autocomplete = "off";
    inp.dataset.photoTarget = sp.target;
    const hint = document.createElement("div");
    hint.id = `photo-hint-${sp.key}`;
    hint.className = "photo-unit-hint";
    inp.setAttribute("aria-describedby", hint.id);
    const val = imp && imp[sp.src[0]] ? imp[sp.src[0]][sp.src[1]] : null;
    if (val != null && String(val).trim() !== "") {
      inp.value = String(val).trim();
    } else {
      inp.value = "";
      inp.placeholder = s.photoMissingHint || "Missing — verify photo";
    }
    _syncPhotoFieldBadgeAndHint(inp, badge, hint);
    inp.addEventListener("input", () => {
      _syncPhotoFieldBadgeAndHint(inp, badge, hint);
      _updatePhotoStats();
    });
    wrap.appendChild(head);
    wrap.appendChild(inp);
    wrap.appendChild(hint);
    grid.appendChild(wrap);
  }
  _updatePhotoStats();
}

function refreshPhotoReviewLang() {
  if (!pendingPhotoDraft) return;
  const s = getLangStrings();
  const grid = $("photo-fields-grid");
  if (grid) {
    for (const lbl of grid.querySelectorAll("label[data-photo-i18n]")) {
      const k = lbl.dataset.photoI18n;
      if (s[k]) lbl.textContent = s[k];
    }
    for (const wrap of grid.querySelectorAll(".field")) {
      const inp = wrap.querySelector("input[data-photo-target]");
      const badge = wrap.querySelector(".field-badge");
      const hint = wrap.querySelector(".photo-unit-hint");
      if (inp) inp.placeholder = s.photoMissingHint || "Missing — verify photo";
      if (inp && badge && hint) _syncPhotoFieldBadgeAndHint(inp, badge, hint);
    }
  }
  if (Array.isArray(pendingPhotoDraft.lowTokens)) {
    renderLowConfidenceChips(pendingPhotoDraft.lowTokens);
  }
  const enh = $("btn-photo-enhance");
  if (enh) {
    enh.textContent = pendingPhotoDraft.enhance ? (s.photoEnhanceOn || "Enhanced ✓") : (s.photoEnhanceBtn || "Enhance Contrast");
  }
  _updatePhotoStats();
}

async function preparePhotoDataUrl(sourceDataUrl, { rotateDeg = 0, enhance = false, maxDim = 2200, preferJpeg = false } = {}) {
  const needsCanvas = rotateDeg % 360 !== 0 || enhance || preferJpeg || sourceDataUrl.length > 5_242_880 * 1.3;
  if (!needsCanvas) return sourceDataUrl;
  try {
    const imgEl = await new Promise((resolve, reject) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = () => reject(new Error("Image decode failed"));
      im.src = sourceDataUrl;
    });
    const natW = imgEl.naturalWidth || imgEl.width;
    const natH = imgEl.naturalHeight || imgEl.height;
    if (!natW || !natH) return sourceDataUrl;
    if (rotateDeg % 360 === 0 && !enhance && Math.max(natW, natH) <= maxDim && sourceDataUrl.length <= 5_242_880 * 1.3) {
      return sourceDataUrl;
    }
    const scale = Math.min(1, maxDim / Math.max(natW, natH));
    const sw = Math.max(1, Math.round(natW * scale));
    const sh = Math.max(1, Math.round(natH * scale));
    const swapped = (Math.abs(rotateDeg) % 180) === 90;
    const canvas = document.createElement("canvas");
    canvas.width = swapped ? sh : sw;
    canvas.height = swapped ? sw : sh;
    const ctx = canvas.getContext("2d");
    if (!ctx) return sourceDataUrl;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.translate(canvas.width / 2, canvas.height / 2);
    ctx.rotate((rotateDeg * Math.PI) / 180);
    ctx.drawImage(imgEl, -sw / 2, -sh / 2, sw, sh);
    if (enhance) {
      // High-contrast grayscale improves Tesseract accuracy on dim/shadowed phone photos (pure local pixels).
      const id = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const d = id.data;
      for (let i = 0; i < d.length; i += 4) {
        const lum = Math.round((d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000);
        const boosted = Math.max(0, Math.min(255, Math.round((lum - 128) * 1.45 + 142)));
        d[i] = boosted;
        d[i + 1] = boosted;
        d[i + 2] = boosted;
      }
      ctx.putImageData(id, 0, 0);
    }
    return canvas.toDataURL("image/jpeg", 0.9);
  } catch {
    return sourceDataUrl;
  }
}

function applyConfirmedPhotoDraft() {
  if (!pendingPhotoDraft || !$("photo-confirm-chk")?.checked) return;
  const grid = $("photo-fields-grid");
  if (!grid) return;
  const updates = [];
  const inputs = grid.querySelectorAll("input[data-photo-target]");
  for (const inp of inputs) {
    const raw = inp.value.trim().replaceAll(",", "");
    if (!raw) continue;
    if (!PHOTO_MONEY_RX.test(raw)) {
      renderError($("photo-result"), `Invalid amount format: ${raw}. Use non-negative numbers (max 2 decimals).`);
      inp.focus();
      return;
    }
    updates.push({ target: inp.dataset.photoTarget, value: raw });
  }
  if (updates.length === 0) {
    renderError($("photo-result"), "Enter or extract at least one value before confirming.");
    return;
  }
  for (const u of updates) {
    const el = $(u.target);
    if (el) el.value = u.value;
    if (u.target === "in-sal-gross" && $("easy-income")) $("easy-income").value = u.value;
    if (u.target === "in-ded-80c" && $("easy-invest")) $("easy-invest").value = u.value;
    if (u.target === "in-cr-tds" && $("easy-tds")) $("easy-tds").value = u.value;
  }
  clearPendingPhotoDraft(true);
  const resEl = $("photo-result");
  if (resEl) {
    resEl.textContent = `Confirmed & applied ${updates.length} field(s) to Tax Studio. Calculating updated draft...`;
    resEl.className = "alert alert-ok";
  }
  if (typeof runCompute === "function") runCompute();
}

async function _sendPhotoToServer(dataUrl, kind, sourceSizeKb, { rotateDeg = 0, enhance = false, rawSource = dataUrl } = {}) {
  const res = await apiJson("POST", "/api/v2/import/document-image", {
    doc_kind: kind,
    image_base64: dataUrl,
  });
  const lowTokens = Array.isArray(res.low_confidence_tokens) ? res.low_confidence_tokens : [];
  pendingPhotoDraft = {
    kind,
    method: res.extract_method,
    ocrAvailable: Boolean(res.ocr_available),
    rawSource,
    rotateDeg,
    enhance,
    sourceSizeKb,
    lowTokens,
  };
  const img = $("photo-preview-img");
  if (img) {
    img.src = dataUrl;
    img.classList.remove("hidden");
  }
  const meta = $("photo-preview-meta");
  if (meta) {
    const outKb = Math.max(1, Math.round((dataUrl.length * 0.75) / 1024));
    const rotTag = rotateDeg % 360 ? ` · ${rotateDeg % 360}°` : "";
    const enhTag = enhance ? " · B&W+" : "";
    meta.textContent = `${res.image_format ? String(res.image_format).toUpperCase() : "IMG"} · ${outKb} KB${rotTag}${enhTag} · ${res.extract_method}`;
  }
  renderLowConfidenceChips(lowTokens);
  renderPhotoReviewFields(kind, res.imported || {});
  const enhBtn = $("btn-photo-enhance");
  if (enhBtn) {
    const s = getLangStrings();
    enhBtn.setAttribute("aria-pressed", enhance ? "true" : "false");
    enhBtn.textContent = enhance ? (s.photoEnhanceOn || "Enhanced ✓") : (s.photoEnhanceBtn || "Enhance Contrast");
  }
  const resEl = $("photo-result");
  if (res.extract_method === "tesseract_local_ocr") {
    const conf = res.ocr_avg_confidence ?? "?";
    const low = res.low_confidence_count ?? 0;
    if (resEl) {
      resEl.textContent = `Pre-filled from local OCR (avg confidence ${conf}%, low-confidence tokens: ${low}). Verify every field below and tick Confirm.`;
      resEl.className = "alert alert-warn";
    }
  } else if (resEl) {
    resEl.textContent = res.message || "Local OCR is not enabled on this server. Your photo stays private — verify & enter values below, then click Confirm.";
    resEl.className = "alert alert-warn";
  }
  if ($("photo-review-gate")) $("photo-review-gate").classList.remove("hidden");
}

async function runPhotoTransform({ deltaRotate = 0, toggleEnhance = false } = {}) {
  if (!pendingPhotoDraft || !pendingPhotoDraft.rawSource) return;
  try {
    const nextRot = (pendingPhotoDraft.rotateDeg + deltaRotate) % 360;
    const nextEnh = toggleEnhance ? !pendingPhotoDraft.enhance : pendingPhotoDraft.enhance;
    const processed = await preparePhotoDataUrl(pendingPhotoDraft.rawSource, {
      rotateDeg: nextRot,
      enhance: nextEnh,
      preferJpeg: true,
    });
    await _sendPhotoToServer(processed, pendingPhotoDraft.kind, pendingPhotoDraft.sourceSizeKb, {
      rotateDeg: nextRot,
      enhance: nextEnh,
      rawSource: pendingPhotoDraft.rawSource,
    });
  } catch (err) {
    renderError($("photo-result"), err.message);
  }
}

async function runPhotoExtract() {
  try {
    clearPendingPhotoDraft();
    const kind = $("photo-kind").value;
    const fEl = $("file-photo");
    if (!fEl || !fEl.files || !fEl.files[0]) {
      throw new Error("Take a photo or choose a JPG/PNG file first.");
    }
    const f = fEl.files[0];
    if (f.size > 20_971_520) throw new Error("Photo exceeds 20 MB browser limit.");
    const okMime = f.type === "image/jpeg" || f.type === "image/png" || /\.(jpe?g|png)$/i.test(f.name || "");
    if (!okMime) throw new Error("Only JPG/JPEG or PNG photos are supported.");
    const rawDataUrl = await new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(String(r.result || ""));
      r.onerror = () => reject(new Error("Could not read photo file."));
      r.readAsDataURL(f);
    });
    const prepared = await preparePhotoDataUrl(rawDataUrl, { preferJpeg: f.size > 4_800_000 });
    const approxBytes = Math.round(prepared.length * 0.75);
    if (approxBytes > 5_242_880) throw new Error("Photo still exceeds 5 MB after resizing. Retake closer or crop margins.");
    await _sendPhotoToServer(prepared, kind, Math.max(1, Math.round(f.size / 1024)), {
      rotateDeg: 0,
      enhance: false,
      rawSource: rawDataUrl,
    });
  } catch (err) {
    renderError($("photo-result"), err.message);
  }
}

function clearPendingPdfDraft() {
  pendingPdfDraft = null;
  const gate = $("pdf-review-gate");
  if (gate) gate.classList.add("hidden");
  const chk = $("pdf-confirm-chk");
  if (chk) chk.checked = false;
  const btn = $("btn-pdf-confirm-apply");
  if (btn) btn.disabled = true;
  const sum = $("pdf-review-summary");
  if (sum) sum.textContent = "";
}

function applyConfirmedPdfDraft() {
  if (!pendingPdfDraft || !$("pdf-confirm-chk")?.checked) return;
  const { kind, imp } = pendingPdfDraft;
  if (kind === "FORM16") {
    if (imp.employer.gross_salary != null && imp.employer.gross_salary !== "0.00") $("in-sal-gross").value = imp.employer.gross_salary;
    if (imp.employer.basic_plus_da != null && imp.employer.basic_plus_da !== "0.00") $("in-sal-basic").value = imp.employer.basic_plus_da;
    if (imp.employer.perquisites != null && imp.employer.perquisites !== "0.00") $("in-sal-perq").value = imp.employer.perquisites;
    if (imp.employer.hra_received != null && imp.employer.hra_received !== "0.00") $("in-sal-hra").value = imp.employer.hra_received;
    if (imp.employer.professional_tax != null && imp.employer.professional_tax !== "0.00") $("in-sal-pt").value = imp.employer.professional_tax;
    if (imp.employer.employer_nps_80ccd2 != null && imp.employer.employer_nps_80ccd2 !== "0.00") $("in-sal-nps2").value = imp.employer.employer_nps_80ccd2;
    if (imp.deductions["80C"] != null && imp.deductions["80C"] !== "0.00") $("in-ded-80c").value = imp.deductions["80C"];
    if (imp.deductions["80D"] != null && imp.deductions["80D"] !== "0.00") $("in-ded-80d").value = imp.deductions["80D"];
    if (imp.deductions["80CCD_1B"] != null && imp.deductions["80CCD_1B"] !== "0.00") $("in-ded-80ccd1b").value = imp.deductions["80CCD_1B"];
    if (imp.credits.tds != null && imp.credits.tds !== "0.00") $("in-cr-tds").value = imp.credits.tds;
  } else {
    if (imp.capital_gains.stcg_111a != null && imp.capital_gains.stcg_111a !== "0.00") $("in-cg-111a").value = imp.capital_gains.stcg_111a;
    if (imp.capital_gains.ltcg_112a != null && imp.capital_gains.ltcg_112a !== "0.00") $("in-cg-112a").value = imp.capital_gains.ltcg_112a;
    if (imp.capital_gains.ltcg_112_no_index != null && imp.capital_gains.ltcg_112_no_index !== "0.00") $("in-cg-112").value = imp.capital_gains.ltcg_112_no_index;
    if (imp.other_sources.dividends != null && imp.other_sources.dividends !== "0.00") $("in-os-div").value = imp.other_sources.dividends;
  }
  clearPendingPdfDraft();
  $("pdf-result").textContent = "Draft values applied after your confirmation. Review inside Tax Studio before saving.";
  $("pdf-result").className = "alert alert-ok";
}

async function runPdfExtract() {
  try {
    clearPendingPdfDraft();
    const kind = $("pdf-kind").value;
    const paste = $("pdf-text-paste").value.trim();
    const fEl = $("file-pdf");
    let payload = { doc_kind: kind };
    if (paste) {
      payload.raw_text = paste;
    } else if (fEl.files && fEl.files[0]) {
      const f = fEl.files[0];
      if (f.size > 5_242_880) throw new Error("PDF exceeds 5 MB safety limit.");
      const dataUrl = await new Promise((resolve, reject) => {
        const r = new FileReader();
        r.onload = () => resolve(String(r.result || ""));
        r.onerror = () => reject(new Error("Could not read PDF file"));
        r.readAsDataURL(f);
      });
      payload.pdf_base64 = dataUrl;
    } else {
      throw new Error("Choose a local PDF file or paste extracted Form 16 / CAS text.");
    }
    const res = await apiJson("POST", "/api/v2/import/document-pdf", payload);
    const imp = res.imported;
    // WP D12: Never write extracted PDF values into Tax Studio inputs before explicit human confirmation.
    pendingPdfDraft = { kind, imp, method: res.extract_method };
    let summaryText = "";
    const ocrTag = res.extract_method === "tesseract_local_ocr"
      ? ` · OCR avg=${res.ocr_avg_confidence ?? "?"}% · low_conf_tokens=${res.low_confidence_count ?? 0}`
      : "";
    if (kind === "FORM16") {
      const gDisp = imp.employer.gross_salary != null ? `₹${imp.employer.gross_salary}` : "MISSING (confirm manually)";
      const tDisp = imp.credits.tds != null ? `₹${imp.credits.tds}` : "MISSING (confirm manually)";
      const mCnt = Array.isArray(imp.missing_fields) ? imp.missing_fields.length : 0;
      summaryText = `UNVERIFIED Form 16 (${res.extract_method}, confidence=${imp.extraction_confidence || "LOW"}, missing=${mCnt}${ocrTag}): Gross ${gDisp}, TDS ${tDisp}`;
    } else {
      const sDisp = imp.capital_gains.stcg_111a != null ? `₹${imp.capital_gains.stcg_111a}` : "MISSING";
      const lDisp = imp.capital_gains.ltcg_112a != null ? `₹${imp.capital_gains.ltcg_112a}` : "MISSING";
      const dDisp = imp.other_sources.dividends != null ? `₹${imp.other_sources.dividends}` : "MISSING";
      summaryText = `UNVERIFIED CAS (${res.extract_method}, confidence=${imp.extraction_confidence || "LOW"}${ocrTag}): STCG ${sDisp}, LTCG ${lDisp}, Div ${dDisp}`;
    }
    $("pdf-result").textContent = summaryText + " — awaiting your confirmation below.";
    $("pdf-result").className = "alert alert-warn";
    if ($("pdf-review-summary")) $("pdf-review-summary").textContent = summaryText;
    if ($("pdf-review-gate")) $("pdf-review-gate").classList.remove("hidden");
  } catch (err) {
    renderError($("pdf-result"), err.message);
  }
}

async function runEriPreflight() {
  try {
    const res = await apiJson("POST", "/api/v2/eri/preflight", {
      period: activePeriod(),
      return_data: collectPayload(),
      filing_meta: {
        pan: $("pf-pan").value.trim().toUpperCase(),
        bank_ifsc: $("pf-ifsc").value.trim().toUpperCase(),
        bank_account: $("pf-acct").value.trim(),
        aadhaar_linked: Boolean($("pf-aadhaar").checked),
        form_10e_filed: Boolean($("pf-10e").checked),
        form_67_filed: Boolean($("pf-67").checked),
        form_3cd_filed: Boolean($("pf-3cd").checked),
        form_10iea_filed: Boolean($("pf-10iea").checked),
      },
      sandbox_submit: true,
    });
    const pf = res.preflight;
    const rc = res.sandbox_receipt;
    if (pf.preflight_ok_for_sandbox) {
      $("preflight-result").textContent = `PREFLIGHT_OK_FOR_SANDBOX (${pf.itr_form} · ${pf.regime_mapped}) · Receipt: ${rc.ack_ref} (SANDBOX_NOT_OFFICIAL_CBDT, official_filing=false)`;
      $("preflight-result").className = "alert alert-ok mono";
    } else {
      const codes = (pf.blockers || []).map((b) => b.code).join(", ");
      $("preflight-result").textContent = `PREFLIGHT_BLOCKED: ${codes}`;
      $("preflight-result").className = "alert alert-risk";
    }
  } catch (err) {
    renderError($("preflight-result"), err.message);
  }
}

async function loadCaSignoffPacket() {
  try {
    const res = await apiJson("GET", `/api/v2/ca/signoff-packet?period=${encodeURIComponent(activePeriod())}`);
    const pkt = res.packet;
    const calcCnt = (pkt.cases || []).filter((c) => c.output_sha256).length;
    $("signoff-result").textContent = `Status: ${pkt.status} · Total: ${pkt.total_cases} cases · Hashable: ${calcCnt} · CA Signed: ${pkt.ca_signed_off_count}/${pkt.total_cases} (ca_verified=${pkt.claims.ca_verified})`;
    $("signoff-result").className = "alert alert-info mono";
  } catch (err) {
    renderError($("signoff-result"), err.message);
  }
}

async function refreshAuth() {
  const data = await apiJson("GET", "/api/v2/auth/me");
  currentUser = data.authenticated ? data.user : null;
  if (currentUser) {
    $("auth-pill").textContent = `${currentUser.workspace_name} (${currentUser.role})`;
    $("auth-pill").className = "pill pill-mint pro-only-hdr";
    $("auth-msg").textContent = `Signed in as ${currentUser.email_masked || maskEmailDisplay(currentUser.email)} — Private tenant vault active.`;
  } else {
    $("auth-pill").textContent = "Demo Mode";
    $("auth-pill").className = "pill pill-info pro-only-hdr";
    $("auth-msg").textContent = "Anonymous free-preview mode active. Sign in for private tenant isolation.";
  }
}

async function refreshVault() {
  try {
    const res = await apiJson("GET", "/api/v2/returns");
    renderVaultList(
      $("vault-list"),
      res.items || [],
      async (id) => {
        await apiJson("DELETE", `/api/v2/returns/${encodeURIComponent(id)}`);
        await refreshVault();
      },
      async (id) => {
        const doc = await apiJson("GET", `/api/v2/returns/${encodeURIComponent(id)}`);
        if (doc.period) $("period-select").value = doc.period;
        if (doc.return_data && Object.keys(doc.return_data).length > 0) {
          applyPayloadToForm(doc.return_data, doc.label);
        }
        switchTab("studio");
        await runCompute();
      },
    );
  } catch (err) {
    renderError($("vault-list"), err.message);
  }
}

async function runValidateGstin() {
  try {
    const res = await apiJson("POST", "/api/v2/gst/validate-gstin", { gstin: $("gst-in-val").value.trim().toUpperCase() });
    renderGstinResult($("gstin-result"), res.result);
  } catch (err) {
    renderError($("gstin-result"), err.message);
  }
}

async function loadDemoGst() {
  try {
    const res = await apiJson("GET", "/api/v2/gst/demo");
    $("gst-in-val").value = res.demo.supplier_gstin;
    $("gst-json-input").value = JSON.stringify(res.demo, null, 2);
    await runValidateGstin();
    await runGstSuite();
  } catch (err) {
    renderError($("gst-suite-result"), err.message);
  }
}

async function runGstSuite() {
  try {
    const body = JSON.parse($("gst-json-input").value || "{}");
    const res = await apiJson("POST", "/api/v2/gst/prepare-and-reconcile", body);
    renderGstSuiteResult($("gst-suite-result"), res);
  } catch (err) {
    renderError($("gst-suite-result"), err.message);
  }
}

async function withButtonLock(btnId, fn) {
  const btn = btnId ? $(btnId) : null;
  if (btn && btn.disabled) return;
  if (btn) btn.disabled = true;
  try {
    await fn();
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function runJsonTool(url, inputId, outId, summarize, btnId = "") {
  await withButtonLock(btnId, async () => {
    try {
      const body = JSON.parse($(inputId).value || "{}");
      const res = await apiJson("POST", url, body);
      $(outId).textContent = summarize(res);
      $(outId).className = "alert alert-ok mono";
    } catch (err) {
      renderError($(outId), err.message);
    }
  });
}

async function runAdvisorCheck() {
  await withButtonLock("btn-run-advisor", async () => {
    try {
      const raw = $("advisor-json-input").value.trim();
      if (!raw) throw new Error("Load Advisor Demo or paste advisor JSON.");
      const r = await apiJson("POST", "/api/v2/advisor/critical-check", JSON.parse(raw));
      const rf = r.red_flag_audit || {};
      const hv = r.harvesting || {};
      const pl = r.regime_3yr_plan || {};
      const gf = r.gifts_56_2_x || {};
      $("advisor-result").textContent = `Risk: ${rf.risk_score_0_100}/100 (${rf.risk_band}, ${rf.flag_count} flags) · 3yr Best: ${pl.recommended_path || "N/A"} (save ${formatInr(pl.estimated_3y_savings_vs_stay_new || "0.00")}) · 112A Free Harvest: ${formatInr(hv.tax_free_112a_gain_harvested || "0.00")} · Loss Harvest Save: ${formatInr(hv.estimated_tax_saved_loss_harvest || "0.00")} · Taxable Gifts: ${formatInr(gf.taxable_gift_income || "0.00")} · ai_llm_used=${r.claims.ai_llm_used} · approved=${r.claims.independent_ca_approved}`;
      $("advisor-result").className = rf.risk_band === "CRITICAL" || rf.risk_band === "HIGH" ? "alert alert-warn mono" : "alert alert-ok mono";
    } catch (err) {
      renderError($("advisor-result"), err.message);
    }
  });
}

async function runComplexSolve() {
  await withButtonLock("btn-run-complex", async () => {
    try {
      const raw = $("complex-json-input").value.trim();
      if (!raw) throw new Error("Load the demo payload or paste a complex case JSON.");
      const res = await apiJson("POST", "/api/v2/complex/solve", JSON.parse(raw));
      const rel = res.draft_adjustments && res.draft_adjustments.relief_89_1_rule21a ? res.draft_adjustments.relief_89_1_rule21a.relief_89_1 : "0.00";
      const ex = res.draft_adjustments && res.draft_adjustments.cg_exemptions ? res.draft_adjustments.cg_exemptions.total_exemption : "0.00";
      const ll = res.dag_result && res.dag_result.loss_ledger_plan ? res.dag_result.loss_ledger_plan.total_utilized_preview : "0.00";
      const regNew = (((res.dag_result || {}).engine_result || {}).by_regime || {}).NEW || {};
      $("complex-result").textContent = `${res.resolution_tier} · Stages (${res.stages_executed.length}): ${res.stages_executed.join(", ")} · NEW Tax: ${formatInr(regNew.total_tax || "0.00")} · s.89(1) Relief: ${formatInr(rel)} · s.54/54EC Exemp: ${formatInr(ex)} · Loss Used: ${formatInr(ll)} · ca_required=${res.ca_required} · approved=${res.claims.independent_ca_approved}`;
      $("complex-result").className = res.ca_required ? "alert alert-warn mono" : "alert alert-ok mono";
    } catch (err) {
      renderError($("complex-result"), err.message);
    }
  });
}

async function runTdsCalc() {
  try {
    const res = await apiJson("POST", "/api/v2/tds/compute", {
      section: $("tds-sec").value,
      amount: moneyField("tds-amt"),
      pan_available: Boolean($("tds-pan-ok").checked),
      months_late_deposit: parseInt($("tds-late-dep").value || "0", 10) || 0,
      days_late_return_234e: parseInt($("tds-late-234e").value || "0", 10) || 0,
    });
    renderTdsResult($("tds-result"), res.tds);
  } catch (err) {
    renderError($("tds-result"), err.message);
  }
}

async function refreshCalendar() {
  try {
    const res = await apiJson("GET", `/api/v2/compliance/calendar?period=${encodeURIComponent(activePeriod())}`);
    renderComplianceCalendar($("compliance-calendar-host"), res.items);
  } catch (err) {
    renderError($("compliance-calendar-host"), err.message);
  }
}

function clearTenantDom() {
  for (const id of [
    "firm-kpis", "firm-clients-list", "firm-tasks-list", "vault-list",
    "loss-ledger-list", "audit-status", "bulk-job-status", "bulk-cli-msg",
    "staff-status", "preflight-result", "signoff-result",
  ]) {
    const el = $(id);
    if (el) {
      el.replaceChildren();
      if (["audit-status", "bulk-job-status", "bulk-cli-msg", "staff-status", "preflight-result", "signoff-result"].includes(id)) {
        el.className = "mt-sm";
      }
    }
  }
  for (const tbtn of document.querySelectorAll("[data-reveal-for]")) {
    const target = $(tbtn.getAttribute("data-reveal-for"));
    if (target) target.type = "password";
    tbtn.setAttribute("aria-pressed", "false");
    tbtn.textContent = getLangStrings().secretShow;
  }
  for (const id of [
    "log-email", "log-pass", "reg-pass", "staff-pass",
    "cli-name", "cli-search", "bulk-cli-ids", "tsk-title", "staff-name", "staff-email",
  ]) {
    const el = $(id);
    if (el) el.value = "";
  }
}

async function refreshFirm() {
  await refreshCalendar();
  if (!currentUser) {
    clearTenantDom();
    const bHost = $("budget-status-result");
    if (bHost) {
      bHost.replaceChildren();
      bHost.classList.add("hidden");
    }
    $("firm-gate-msg").classList.remove("hidden");
    $("firm-workspace").classList.add("hidden");
    return;
  }
  $("firm-gate-msg").classList.add("hidden");
  $("firm-workspace").classList.remove("hidden");
  const q = encodeURIComponent(($("cli-search")?.value || "").trim());
  const stf = encodeURIComponent(($("cli-filter-status")?.value || "").trim());
  const [kpiR, cliR, tskR] = await Promise.all([
    apiJson("GET", "/api/v2/firm/dashboard"),
    apiJson("GET", `/api/v2/clients?q=${q}&status=${stf}&limit=50&offset=0`),
    apiJson("GET", "/api/v2/tasks"),
  ]);
  renderFirmKpis($("firm-kpis"), kpiR.kpis);
  renderFirmClients(
    $("firm-clients-list"),
    cliR.items,
    async (cid, st) => {
      await apiJson("PATCH", `/api/v2/clients/${encodeURIComponent(cid)}`, { status: st });
      await refreshFirm();
    },
    async (cid) => {
      await apiJson("DELETE", `/api/v2/clients/${encodeURIComponent(cid)}`);
      await refreshFirm();
    },
    openRevealModal,
  );
  renderTasksList($("firm-tasks-list"), tskR.items, async (tid, st) => {
    await apiJson("PATCH", `/api/v2/tasks/${encodeURIComponent(tid)}`, { status: st });
    await refreshFirm();
  });
  if (currentUser && currentUser.role === "FIRM_OWNER") {
    loadBudgetStatus().catch(() => {});
  }
}

async function loadBudgetStatus() {
  const host = $("budget-status-result");
  if (!host) return;
  const r = await apiJson("GET", "/api/v2/admin/budget-status");
  const bs = r.budget_status || {};
  const cur = bs.current || {};
  const nxt = bs.upcoming || {};
  const cl = bs.claims || {};
  host.replaceChildren();
  host.className = "card mt-sm";
  const banner = document.createElement("div");
  banner.className = `alert ${bs.alert_needed ? "alert-warn" : "alert-info"} mono`;
  banner.textContent = bs.alert_needed
    ? `BUDGET ALERT: ${nxt.alert_needed ? nxt.expected_period : cur.expected_period} parameter file missing (${nxt.alert_needed ? nxt.expected_file : cur.expected_file}) — awaiting enacted Finance Act + CA review`
    : `Current ${cur.expected_period} & upcoming ${nxt.expected_period} files present (draft status; CA sign-off required)`;
  host.appendChild(banner);
  const meta = document.createElement("p");
  meta.className = "muted mono mt-sm";
  meta.textContent = `auto_scrape=${Boolean(cl.auto_scrape_enabled)} · auto_deploy=${Boolean(cl.auto_deploy_enabled)} · production_ready=${Boolean(cl.production_ready)}`;
  host.appendChild(meta);
  const wrap = document.createElement("div");
  wrap.className = "table-wrap mt-sm";
  const tbl = document.createElement("table");
  tbl.className = "billing-orders-table";
  const thead = document.createElement("thead");
  const htr = document.createElement("tr");
  for (const h of ["Period", "AY / Tax Year", "Status", "File", "SHA-256"]) {
    const th = document.createElement("th");
    th.textContent = h;
    htr.appendChild(th);
  }
  thead.appendChild(htr);
  tbl.appendChild(thead);
  const tbody = document.createElement("tbody");
  for (const p of (bs.loaded_packs || [])) {
    const tr = document.createElement("tr");
    const vals = [p.period, p.assessment_year, p.status, p.file, String(p.ruleset_sha256 || "").slice(0, 12)];
    for (const v of vals) {
      const td = document.createElement("td");
      td.className = "mono";
      td.textContent = v;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  host.appendChild(wrap);
  const links = document.createElement("div");
  links.className = "action-bar mt-sm";
  for (const [label, url] of [
    ["Open Email Alert Guard", bs.email_alert_workflow_url],
    ["Open 1-Click Approval PR", bs.approval_pr_workflow_url],
  ]) {
    let safeHref = "";
    try {
      const parsed = new URL(String(url || ""));
      if (parsed.protocol === "https:" && parsed.hostname === "github.com") {
        safeHref = parsed.href;
      }
    } catch (_e) {
      safeHref = "";
    }
    if (safeHref) {
      const a = document.createElement("a");
      a.className = "btn btn-ghost btn-sm";
      a.href = safeHref;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = label;
      links.appendChild(a);
    }
  }
  host.appendChild(links);
}

function updateEasyRoleLabels(s) {
  const incLbl = $("easy-income-label");
  if (incLbl) {
    incLbl.textContent = easyRole === "shop" ? s.easyIncomeShop : (easyRole === "freelancer" ? s.easyIncomeFree : s.easyIncomeSal);
  }
  const cashWrap = $("easy-cash-wrap");
  if (cashWrap) cashWrap.classList.toggle("hidden", easyRole !== "shop");
  const fg = $("easy-fields-grid");
  if (fg) fg.classList.toggle("easy-fields-3", easyRole !== "shop");
  for (const btn of document.querySelectorAll("[data-easy-role]")) {
    btn.setAttribute("aria-pressed", btn.getAttribute("data-easy-role") === easyRole ? "true" : "false");
  }
}

function setEasyRole(role) {
  easyRole = ["salaried", "shop", "freelancer", "investor"].includes(role) ? role : "salaried";
  updateEasyRoleLabels(getLangStrings());
  const fb = $("easy-feedback");
  if (fb) {
    fb.textContent = "";
    fb.className = "muted";
  }
}

function clearActivePresetChips() {
  activePreset = null;
  for (const chip of document.querySelectorAll(".preset-chip")) {
    chip.classList.remove("active");
  }
}

function stripLeadingZerosMoney(raw) {
  const s = String(raw ?? "").trim().replaceAll(",", "");
  if (s === "") return "";
  const neg = s.startsWith("-");
  const body = neg ? s.slice(1) : s;
  const parts = body.split(".");
  if (parts.length > 2) return s;
  const whole = (parts[0] || "0").replace(/^0+(?=[0-9])/, "");
  return `${neg ? "-" : ""}${whole}${parts.length === 2 ? "." + parts[1] : ""}`;
}

function formatIndianUnitHint(raw) {
  const clean = cleanMoney(stripLeadingZerosMoney(raw));
  if (clean === null) return "Invalid amount";
  const p = toPaiseBigInt(clean);
  if (p <= 0n) return "";
  const s = getLangStrings();
  const rupees = p / 100n;
  if (rupees >= 10000000n) {
    const crHund = (p + 5000000n) / 10000000n; // rounded to 2 dec Crore (BigInt only)
    const crTxt = `${(crHund / 100n).toString()}.${(crHund % 100n).toString().padStart(2, "0")}`;
    return `${formatInr(clean)} · ${crTxt} ${s.unitCrore}`;
  }
  if (rupees >= 100000n) {
    const lHund = (p + 50000n) / 100000n; // rounded to 2 dec Lakh (BigInt only)
    const lTxt = `${(lHund / 100n).toString()}.${(lHund % 100n).toString().padStart(2, "0")}`;
    return `${formatInr(clean)} · ${lTxt} ${s.unitLakh}`;
  }
  return formatInr(clean);
}

function updateAllEasyHints() {
  for (const [inpId, hintId] of [
    ["easy-income", "easy-income-hint"],
    ["easy-cash-income", "easy-cash-hint"],
    ["easy-invest", "easy-invest-hint"],
    ["easy-tds", "easy-tds-hint"],
  ]) {
    const inp = $(inpId);
    const hint = $(hintId);
    if (inp && hint) hint.textContent = formatIndianUnitHint(inp.value);
  }
}

function formatEasyInputOnBlur(inp) {
  if (inp.value.trim() === "") {
    updateAllEasyHints();
    return;
  }
  const clean = cleanMoney(stripLeadingZerosMoney(inp.value));
  if (clean === null) return;
  const formatted = formatInr(clean).replace(/^₹/, "").replace(/\.00$/, "");
  inp.value = formatted;
  updateAllEasyHints();
}

function syncEasyFromForm() {
  const adDig = toPaiseBigInt($("in-biz-ad-dig").value);
  const adCash = toPaiseBigInt($("in-biz-ad-cash").value);
  const adaGr = toPaiseBigInt($("in-biz-ada-gr").value);
  const salGr = toPaiseBigInt($("in-sal-gross").value);
  const cgAny = toPaiseBigInt($("in-cg-111a").value) + toPaiseBigInt($("in-cg-112a").value) + toPaiseBigInt($("in-cg-vda-proc").value);
  if (adDig + adCash > 0n && salGr === 0n) {
    setEasyRole("shop");
    $("easy-income").value = $("in-biz-ad-dig").value || "0.00";
    $("easy-cash-income").value = $("in-biz-ad-cash").value || "0.00";
  } else if (adaGr > 0n && salGr === 0n) {
    setEasyRole("freelancer");
    $("easy-income").value = $("in-biz-ada-gr").value || "0.00";
    $("easy-cash-income").value = "0.00";
  } else if (cgAny > 0n) {
    setEasyRole("investor");
    $("easy-income").value = $("in-sal-gross").value || "0.00";
    $("easy-cash-income").value = "0.00";
  } else {
    setEasyRole("salaried");
    $("easy-income").value = $("in-sal-gross").value || "0.00";
    $("easy-cash-income").value = "0.00";
  }
  $("easy-invest").value = $("in-ded-80c").value || "0.00";
  $("easy-tds").value = $("in-cr-tds").value || "0.00";
  for (const id of ["easy-income", "easy-cash-income", "easy-invest", "easy-tds"]) {
    const inp = $(id);
    if (inp) formatEasyInputOnBlur(inp);
  }
  updateAllEasyHints();
}

function setPrivacyMode(hidden) {
  isPrivacyHidden = Boolean(hidden);
  document.body.classList.toggle("privacy-hidden", isPrivacyHidden);
  const btn = $("privacy-btn");
  const lbl = $("privacy-btn-lbl");
  const s = getLangStrings();
  if (btn) btn.setAttribute("aria-pressed", isPrivacyHidden ? "true" : "false");
  if (lbl) lbl.textContent = isPrivacyHidden ? s.privacyShow : s.privacyHide;
}

function setComplexityMode(easy) {
  isEasyMode = Boolean(easy);
  document.body.classList.toggle("easy-mode", isEasyMode);
  $("mode-simple-btn").setAttribute("aria-pressed", isEasyMode ? "true" : "false");
  $("mode-pro-btn").setAttribute("aria-pressed", isEasyMode ? "false" : "true");
  const s = getLangStrings();
  $("brand-sub").textContent = isEasyMode ? s.brandSub : s.brandSubPro;
  if (isEasyMode) {
    const activeBtn = document.querySelector("[data-tab][aria-current='page']");
    if (activeBtn && PRO_ONLY_TABS.has(activeBtn.getAttribute("data-tab"))) {
      switchTab("studio");
    }
  }
}

async function applyEasyAndCompute() {
  const btn = $("easy-calc-btn");
  const fb = $("easy-feedback");
  btn.disabled = true;
  fb.className = "muted";
  fb.textContent = "Calculating in background…";
  try {
    const normEasy = (id) => {
      const v = cleanMoney(stripLeadingZerosMoney($(id).value));
      if (v === null) throw new Error(`Invalid rupee amount in ${id}.`);
      return v;
    };
    const inc = normEasy("easy-income");
    const cash = easyRole === "shop" ? normEasy("easy-cash-income") : "0.00";
    const inv = normEasy("easy-invest");
    const tds = normEasy("easy-tds");
    // Reset ALL conflicting / preset heads cleanly so typing 3 numbers in Simple Mode
    // never silently mixes hidden FD/dividend/HRA/80D/capital-gains from a prior preset.
    clearActivePresetChips();
    for (const id of [
      "in-sal-gross", "in-sal-basic", "in-sal-perq", "in-sal-hra", "in-sal-rent", "in-sal-pt", "in-sal-nps2",
      "in-sal2-gross", "in-sal2-basic", "in-sal2-perq", "in-sal2-hra", "in-sal2-rent", "in-sal2-pt", "in-sal2-nps2",
      "in-biz-ad-dig", "in-biz-ad-cash", "in-biz-ada-gr", "in-biz-ada-cash",
      "in-biz-reg", "in-biz-fno-turn", "in-biz-fno-prof", "in-biz-spec",
      "in-hp-rent", "in-hp-muntax", "in-hp-interest",
      "in-os-sav", "in-os-fd", "in-os-div", "in-os-fp", "in-os-win", "in-os-agri",
      "in-cg-stcg-norm", "in-cg-111a", "in-cg-112a", "in-cg-112",
      "in-cg-vda-proc", "in-cg-vda-cost", "in-cg-bb-proc", "in-cg-bb-cost", "in-cg-bb-ltcg",
      "in-cg-ex54", "in-cg-ex54ec", "in-prop-sale", "in-prop-cost",
      "in-bf-hp", "in-bf-biz", "in-bf-spec", "in-bf-stcl", "in-bf-ltcl",
      "in-ded-80c", "in-ded-80d", "in-ded-80dp", "in-ded-80ccd1b", "in-ded-80e", "in-ded-80eeb",
      "in-cr-tcs", "in-cr-q1", "in-cr-q2", "in-cr-q3", "in-cr-q4", "in-cr-sat", "in-cr-rel89", "in-cr-ftc",
    ]) {
      if ($(id)) $(id).value = "0.00";
    }
    if ($("in-hp-type")) $("in-hp-type").value = "NONE";
    if ($("in-ded-par-sen")) $("in-ded-par-sen").checked = false;
    for (const cid of ["in-cx-fa", "in-cx-dir", "in-cx-tp", "in-cx-148"]) {
      if ($(cid)) $(cid).checked = false;
    }
    if (easyRole === "shop") {
      $("in-biz-ad-dig").value = inc;
      $("in-biz-ad-cash").value = cash;
      $("in-label").value = "Shopkeeper / Dukaandaar (44AD)";
    } else if (easyRole === "freelancer") {
      $("in-biz-ada-gr").value = inc;
      $("in-label").value = "Freelancer / Consultant (44ADA)";
    } else {
      $("in-sal-gross").value = inc;
      const halfPaise = toPaiseBigInt(inc) / 2n;
      $("in-sal-basic").value = `${(halfPaise / 100n).toString()}.${(halfPaise % 100n).toString().padStart(2, "0")}`;
      $("in-label").value = easyRole === "investor" ? "Salaried Investor" : "Quick Tax Check (Salaried)";
    }
    $("in-ded-80c").value = inv;
    $("in-cr-tds").value = tds;
    await runCompute();
    const cmp = lastBundle?.engine_result?.comparison || {};
    const best = cmp.cheaper_regime || "NEW";
    const s = getLangStrings();
    const hasNeedsInfo = triState.other === "PATA_NAHI" || triState.ded === "PATA_NAHI" || triState.special === "PATA_NAHI";
    const isBelated = cmp.recommendation_suppressed === true || $("in-ret-type")?.value === "BELATED";
    fb.className = (hasNeedsInfo || isBelated || triState.special === "HAAN") ? "alert alert-warn" : "muted";
    if (isBelated) {
      fb.textContent = s.triBelatedNote;
    } else if (hasNeedsInfo) {
      fb.textContent = `${s.triNeedsTitle} (${best} preview only — verify items below)`;
    } else if (triState.special === "HAAN") {
      fb.textContent = s.triSpecialFlag;
    } else {
      fb.textContent = easyRole === "shop"
        ? `${s.easyDoneShop} ${best}.`
        : (easyRole === "freelancer"
          ? `${s.easyDoneFree} ${best}.`
          : `${s.easyDoneSal} ${best}.`);
    }
    renderTriNeedsInfo();
    if (window.matchMedia && window.matchMedia("(max-width: 960px)").matches) {
      $("hero-card").scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (err) {
    fb.className = "alert alert-risk";
    fb.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
}

function applyLang(s) {
  $("lang-btn").textContent = s.langBtn;
  $("brand-sub").textContent = isEasyMode ? s.brandSub : s.brandSubPro;
  $("draft-banner-text").textContent = s.draftBanner;
  $("tab-lbl-studio").textContent = s.tabStudio;
  $("tab-lbl-import").textContent = s.tabImport;
  $("tab-lbl-optimizer").textContent = s.tabOptimizer;
  $("tab-lbl-planners").textContent = s.tabPlanners;
  $("tab-lbl-ais").textContent = s.tabAis;
  $("tab-lbl-notice").textContent = s.tabNotice;
  $("tab-lbl-gst").textContent = s.tabGst;
  $("tab-lbl-firm").textContent = s.tabFirm;
  $("tab-lbl-vault").textContent = s.tabVault;
  $("preset-strip-label").textContent = s.presetLabel;
  if ($("privacy-btn-lbl")) $("privacy-btn-lbl").textContent = isPrivacyHidden ? s.privacyShow : s.privacyHide;
  for (const tbtn of document.querySelectorAll("[data-reveal-for]")) {
    const shown = tbtn.getAttribute("aria-pressed") === "true";
    tbtn.textContent = shown ? s.secretHide : s.secretShow;
  }
  if ($("mode-simple-btn")) $("mode-simple-btn").textContent = s.modeSimple;
  if ($("mode-pro-btn")) $("mode-pro-btn").textContent = s.modePro;
  if ($("easy-title")) $("easy-title").textContent = s.easyTitle;
  if ($("easy-sub")) $("easy-sub").textContent = s.easySub;
  if ($("easy-badge")) $("easy-badge").textContent = s.easyBadge;
  if ($("easy-local-badge")) $("easy-local-badge").textContent = s.easyLocalBadge;
  if ($("easy-role-sal-name")) $("easy-role-sal-name").textContent = s.easyRoleSalaried;
  if ($("easy-role-sal-desc")) $("easy-role-sal-desc").textContent = s.easyRoleSalariedDesc;
  if ($("easy-role-shop-name")) $("easy-role-shop-name").textContent = s.easyRoleShop;
  if ($("easy-role-shop-desc")) $("easy-role-shop-desc").textContent = s.easyRoleShopDesc;
  if ($("easy-role-free-name")) $("easy-role-free-name").textContent = s.easyRoleFreelancer;
  if ($("easy-role-free-desc")) $("easy-role-free-desc").textContent = s.easyRoleFreelancerDesc;
  if ($("easy-role-inv-name")) $("easy-role-inv-name").textContent = s.easyRoleInvestor;
  if ($("easy-role-inv-desc")) $("easy-role-inv-desc").textContent = s.easyRoleInvestorDesc;
  if ($("easy-cash-label")) $("easy-cash-label").textContent = s.easyCashLabel;
  if ($("easy-invest-label")) $("easy-invest-label").textContent = s.easyInvestLabel;
  if ($("easy-tds-label")) $("easy-tds-label").textContent = s.easyTdsLabel;
  if ($("easy-calc-btn")) $("easy-calc-btn").textContent = s.easyCalcBtn;
  if ($("deep-check-btn")) $("deep-check-btn").textContent = s.deepCheckBtn;
  if ($("btn-dukaan-gst")) $("btn-dukaan-gst").textContent = s.dukaanGstBtn;
  if ($("easy-trust-1")) $("easy-trust-1").textContent = s.easyTrust1;
  if ($("easy-trust-2")) $("easy-trust-2").textContent = s.easyTrust2;
  if ($("easy-trust-3")) $("easy-trust-3").textContent = s.easyTrust3;
  if ($("easy-divider")) $("easy-divider").textContent = s.easyDivider;
  if ($("tri-heading")) $("tri-heading").textContent = s.triHeading;
  if ($("tri-q-other")) $("tri-q-other").textContent = s.triQOther;
  if ($("tri-q-ded")) $("tri-q-ded").textContent = s.triQDed;
  if ($("tri-q-special")) $("tri-q-special").textContent = s.triQSpecial;
  for (const tb of document.querySelectorAll(".tri-btn")) {
    const v = tb.getAttribute("data-tri-val");
    tb.textContent = v === "HAAN" ? s.triHaan : (v === "NAHI" ? s.triNahi : s.triPata);
  }
  renderTriNeedsInfo();
  const fb = $("easy-feedback");
  if (fb) {
    fb.textContent = "";
    fb.className = "muted";
  }
  updateEasyRoleLabels(s);
  updateAllEasyHints();
  if ($("verifier-title") && s.verifierTitle) $("verifier-title").textContent = s.verifierTitle;
  if ($("btn-dual-verify") && s.verifierBtn) $("btn-dual-verify").textContent = s.verifierBtn;
  if ($("btn-refresh-verifier") && s.verifierRefresh) $("btn-refresh-verifier").textContent = s.verifierRefresh;
  if ($("pdf-review-banner") && s.pdfReviewBanner) $("pdf-review-banner").textContent = s.pdfReviewBanner;
  if ($("pdf-confirm-lbl") && s.pdfConfirmLbl) $("pdf-confirm-lbl").textContent = s.pdfConfirmLbl;
  if ($("btn-pdf-confirm-apply") && s.pdfConfirmBtn) $("btn-pdf-confirm-apply").textContent = s.pdfConfirmBtn;
  if ($("btn-pdf-discard") && s.pdfDiscardBtn) $("btn-pdf-discard").textContent = s.pdfDiscardBtn;
  if ($("photo-import-title") && s.photoImportTitle) $("photo-import-title").textContent = s.photoImportTitle;
  if ($("photo-import-sub") && s.photoImportSub) $("photo-import-sub").textContent = s.photoImportSub;
  if ($("photo-file-lbl") && s.photoFileLbl) $("photo-file-lbl").textContent = s.photoFileLbl;
  if ($("photo-kind-lbl") && s.photoKindLbl) $("photo-kind-lbl").textContent = s.photoKindLbl;
  if ($("btn-extract-photo") && s.photoExtractBtn) $("btn-extract-photo").textContent = s.photoExtractBtn;
  if ($("photo-review-banner") && s.photoReviewBanner) $("photo-review-banner").textContent = s.photoReviewBanner;
  if ($("photo-confirm-lbl") && s.photoConfirmLbl) $("photo-confirm-lbl").textContent = s.photoConfirmLbl;
  if ($("btn-photo-confirm-apply") && s.photoConfirmBtn) $("btn-photo-confirm-apply").textContent = s.photoConfirmBtn;
  if ($("btn-photo-discard") && s.photoDiscardBtn) $("btn-photo-discard").textContent = s.photoDiscardBtn;
  if ($("btn-photo-rotate") && s.photoRotateBtn) $("btn-photo-rotate").textContent = s.photoRotateBtn;
  if ($("btn-photo-enhance") && s.photoEnhanceBtn) {
    $("btn-photo-enhance").textContent = (pendingPhotoDraft && pendingPhotoDraft.enhance)
      ? (s.photoEnhanceOn || "Enhanced ✓")
      : s.photoEnhanceBtn;
  }
  refreshPhotoReviewLang();
  if ($("privacy-facts-title") && s.privacyFactsTitle) $("privacy-facts-title").textContent = s.privacyFactsTitle;
  if ($("privacy-facts-sub") && s.privacyFactsSub) $("privacy-facts-sub").textContent = s.privacyFactsSub;
  if ($("pf-lbl-storage") && s.pfStorage) $("pf-lbl-storage").textContent = s.pfStorage;
  if ($("pf-val-storage") && s.pfStorageVal) $("pf-val-storage").textContent = s.pfStorageVal;
  if ($("pf-lbl-session") && s.pfSession) $("pf-lbl-session").textContent = s.pfSession;
  if ($("pf-val-session") && s.pfSessionVal) $("pf-val-session").textContent = s.pfSessionVal;
  if ($("pf-lbl-mask") && s.pfMask) $("pf-lbl-mask").textContent = s.pfMask;
  if ($("pf-val-mask") && s.pfMaskVal) $("pf-val-mask").textContent = s.pfMaskVal;
  if ($("pf-lbl-rights") && s.pfRights) $("pf-lbl-rights").textContent = s.pfRights;
  if ($("pf-val-rights") && s.pfRightsVal) $("pf-val-rights").textContent = s.pfRightsVal;
  if ($("help-title") && s.helpTitle) $("help-title").textContent = s.helpTitle;
  if ($("reveal-modal-title") && s.revealTitle) $("reveal-modal-title").textContent = s.revealTitle;
  if ($("btn-reveal-cancel") && s.revealCancel) $("btn-reveal-cancel").textContent = s.revealCancel;
  if ($("btn-reveal-confirm") && s.revealConfirm) $("btn-reveal-confirm").textContent = s.revealConfirm;
}

async function refreshVerifierMetrics() {
  try {
    const m = await apiJson("GET", "/api/v2/verifier/metrics");
    renderVerifierMetrics($("verifier-metrics-host"), m);
  } catch (err) {
    renderError($("verifier-metrics-host"), err.message);
  }
}

async function runDualEngineCheck() {
  const btn = $("btn-dual-verify");
  btn.disabled = true;
  try {
    const payload = collectPayload();
    const res = await apiJson("POST", "/api/v2/compute/verified", { period: activePeriod(), return_data: payload });
    renderVerifierResult($("verifier-result"), $("verifier-state-pill"), res);
    await refreshVerifierMetrics();
  } catch (err) {
    renderError($("verifier-result"), err.message);
  } finally {
    btn.disabled = false;
  }
}

async function runDagTrace() {
  const btn = $("btn-run-dag");
  btn.disabled = true;
  try {
    const res = await apiJson("POST", "/api/v2/dag/execute", { period: activePeriod(), return_data: collectPayload() });
    const host = $("dag-rules-host");
    const st = res.dag_stats || {};
    const names = (res.node_trace || []).map((n) => `${n.node_id}:${n.status}`).join(", ");
    host.className = "alert alert-info mono mt-sm";
    host.textContent = `DAG ${res.case_state} · ${st.nodes_total ?? (res.node_trace || []).length} nodes · Hits: ${st.cache_hits ?? 0} · Misses: ${st.cache_misses ?? 0} · Skipped: ${st.skipped_optional ?? 0} · ${res.elapsed_us ?? 0}µs · Ruleset: ${String(res.ruleset?.ruleset_sha256 || "").slice(0, 12)}… · [${names}]`;
  } catch (err) {
    renderError($("dag-rules-host"), err.message);
  } finally {
    btn.disabled = false;
  }
}

async function runTcsCalc() {
  try {
    const res = await apiJson("POST", "/api/v2/tcs/compute", {
      section: $("tcs-sec").value,
      amount: $("tcs-amt").value.trim(),
      period: activePeriod(),
      pan_available: $("tcs-pan-ok").checked,
    });
    const t = res.tcs;
    const host = $("tcs-result");
    host.className = "alert alert-info mono";
    host.textContent = `${t.section} (${t.period}) · Applicable: ${t.applicable} · Abolished: ${Boolean(t.abolished)} · Threshold: ₹${t.threshold} · Rate: ${t.effective_rate_pct}% · TCS Payable: ₹${t.tcs_payable} · ${t.rule_note} (traces_filed=false)`;
  } catch (err) {
    renderError($("tcs-result"), err.message);
  }
}

async function refreshLosses() {
  try {
    const res = await apiJson("GET", "/api/v2/losses");
    const host = $("loss-ledger-list");
    const sumEl = $("loss-ledger-summary");
    const items = res.items || [];
    host.textContent = "";
    if (!items.length) {
      if (sumEl) { sumEl.classList.add("hidden"); sumEl.textContent = ""; }
      host.className = "muted";
      host.textContent = "No carried-forward loss lots recorded yet.";
      return;
    }
    if (sumEl) {
      const totalRem = items.reduce((acc, it) => acc + Number(String(it.remaining || "0").replace(/,/g, "")), 0);
      const expiringSoon = items.filter((it) => it.expiry_fy !== "INDEFINITE" && Number(it.expiry_fy_start) <= 2025).length;
      const belatedLocked = items.filter((it) => it.filed_within_due_date === false && it.loss_type !== "HP" && it.loss_type !== "UNABSORBED_DEPRECIATION").length;
      sumEl.classList.remove("hidden");
      sumEl.textContent = `Active Lots: ${items.length} · Total Remaining: ${formatInr(totalRem.toFixed(2))} · Expiring ≤ FY2025-26: ${expiringSoon} · Belated s.80 Locked: ${belatedLocked}`;
    }
    host.className = "";
    for (const it of items) {
      const row = document.createElement("div");
      row.className = "alert alert-info mono mt-sm row-between";
      const expTxt = (it.expiry_fy === "INDEFINITE" || Number(it.expiry_fy_start) >= 9999)
        ? "INDEFINITE"
        : `FY${it.expiry_fy_start}-${String(it.expiry_fy_start + 1).slice(-2)}`;
      const txt = document.createElement("span");
      txt.textContent = `${it.lot_id} · ${it.loss_type} (${it.origin_fy} -> exp ${expTxt}) · Orig ₹${it.original} · Rem ₹${it.remaining} · ${it.rule_section} · OnTime=${it.filed_within_due_date}`;
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn btn-ghost btn-sm";
      del.textContent = "Delete";
      del.setAttribute("aria-label", `Delete loss lot ${it.lot_id}`);
      del.addEventListener("click", async () => {
        del.disabled = true;
        try {
          await apiJson("DELETE", `/api/v2/losses/${encodeURIComponent(it.lot_id)}`);
          await refreshLosses();
        } catch (err) {
          del.disabled = false;
          renderError($("loss-ledger-list"), err.message);
        }
      });
      row.appendChild(txt);
      row.appendChild(del);
      host.appendChild(row);
    }
  } catch (err) {
    renderError($("loss-ledger-list"), err.message);
  }
}

async function addLossLot() {
  try {
    await apiJson("POST", "/api/v2/losses", {
      origin_fy: $("loss-fy").value.trim(),
      loss_type: $("loss-type").value,
      amount: $("loss-amt").value.trim(),
      filed_within_due_date: $("loss-ontime").checked,
    });
    await refreshLosses();
  } catch (err) {
    renderError($("loss-ledger-list"), err.message);
  }
}

async function runBulkClientStatus() {
  try {
    const ids = $("bulk-cli-ids").value.split(",").map((s) => s.trim()).filter(Boolean);
    const res = await apiJson("POST", "/api/v2/clients/bulk-status", {
      client_ids: ids,
      status: $("bulk-cli-status").value,
    });
    const host = $("bulk-cli-msg");
    host.className = "alert alert-ok mono";
    host.textContent = `Updated ${res.updated ?? 0} client(s) to ${$("bulk-cli-status").value}.`;
    await refreshFirm();
  } catch (err) {
    renderError($("bulk-cli-msg"), err.message);
  }
}

async function loadRuleCatalog() {
  const btn = $("btn-load-rules");
  btn.disabled = true;
  try {
    const per = activePeriod();
    const res = await apiJson("GET", `/api/v2/rules/catalog?period=${encodeURIComponent(per)}`);
    const host = $("dag-rules-host");
    const rs = (res.rulesets || {})[per] || {};
    host.className = "alert alert-info mono mt-sm";
    host.textContent = `RuleCatalog ${per} (${rs.act || "N/A"}) · Period rules: ${rs.rule_count ?? 0} · Total rules: ${res.total_rules ?? 0} · Production-eligible: ${res.production_eligible_rules ?? 0} · SHA-256: ${String(rs.ruleset_sha256 || "").slice(0, 16)}… (0/30 CA sign-offs pending)`;
  } catch (err) {
    renderError($("dag-rules-host"), err.message);
  } finally {
    btn.disabled = false;
  }
}

async function init() {
  for (const btn of document.querySelectorAll("[data-tab]")) {
    btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab")));
  }
  $("mode-simple-btn").addEventListener("click", () => setComplexityMode(true));
  $("mode-pro-btn").addEventListener("click", () => setComplexityMode(false));
  if ($("privacy-btn")) {
    $("privacy-btn").addEventListener("click", () => setPrivacyMode(!isPrivacyHidden));
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) hideAllRevealedSecrets();
  });
  window.addEventListener("pagehide", hideAllRevealedSecrets);
  for (const tbtn of document.querySelectorAll("[data-reveal-for]")) {
    tbtn.addEventListener("click", () => {
      const id = tbtn.getAttribute("data-reveal-for");
      const target = $(id);
      if (!target) return;
      const reveal = target.type === "password";
      hideAllRevealedSecrets();
      if (reveal) {
        target.type = "text";
        tbtn.setAttribute("aria-pressed", "true");
        tbtn.textContent = getLangStrings().secretHide;
        revealTimers.set(id, setTimeout(hideAllRevealedSecrets, 30000));
      }
    });
  }
  for (const btn of document.querySelectorAll("[data-easy-role]")) {
    btn.addEventListener("click", () => {
      clearActivePresetChips();
      setEasyRole(btn.getAttribute("data-easy-role"));
    });
  }
  $("easy-calc-btn").addEventListener("click", applyEasyAndCompute);
  for (const tb of document.querySelectorAll(".tri-btn")) {
    tb.addEventListener("click", () => {
      const k = tb.getAttribute("data-tri-key");
      const v = tb.getAttribute("data-tri-val");
      triState[k] = v;
      for (const peer of document.querySelectorAll(`.tri-btn[data-tri-key="${k}"]`)) {
        peer.setAttribute("aria-pressed", peer.getAttribute("data-tri-val") === v ? "true" : "false");
      }
      renderTriNeedsInfo();
    });
  }
  for (const id of ["easy-income", "easy-cash-income", "easy-invest", "easy-tds"]) {
    const el = $(id);
    if (!el) continue;
    el.addEventListener("input", updateAllEasyHints);
    el.addEventListener("blur", () => formatEasyInputOnBlur(el));
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        applyEasyAndCompute();
      }
    });
  }
  updateAllEasyHints();
  $("lang-btn").addEventListener("click", () => applyLang(toggleLang()));
  $("period-select").addEventListener("change", () => {
    dueDateManual = false;
    updateAutoDueDate();
    runCompute();
    runCtc();
  });
  $("in-due-date")?.addEventListener("input", () => {
    dueDateManual = Boolean($("in-due-date").value.trim());
  });
  for (const bid of [
    "in-biz-ad-dig", "in-biz-ad-cash", "in-biz-ada-gr", "in-biz-ada-cash",
    "in-biz-fno-prof", "in-biz-fno-turn", "in-biz-spec", "in-biz-reg",
  ]) {
    $(bid)?.addEventListener("input", updateAutoDueDate);
  }
  $("tax-form").addEventListener("submit", (e) => { e.preventDefault(); runCompute(); });
  $("btn-dual-verify").addEventListener("click", runDualEngineCheck);
  $("btn-run-dag").addEventListener("click", runDagTrace);
  $("btn-load-rules").addEventListener("click", loadRuleCatalog);
  $("btn-refresh-verifier").addEventListener("click", refreshVerifierMetrics);
  $("btn-save").addEventListener("click", runSave);
  $("btn-export-preview").addEventListener("click", downloadA4Preview);
  $("btn-export-itr").addEventListener("click", downloadItrDraft);
  $("btn-export-csv").addEventListener("click", downloadComparisonCsv);
  $("btn-run-sim").addEventListener("click", runWhatIfSim);
  $("btn-apply-sim").addEventListener("click", applyWhatIfSim);
  $("btn-autofix-ais").addEventListener("click", autoFixAis);
  $("btn-run-itru").addEventListener("click", runItru);
  $("btn-demo-pnl").addEventListener("click", () => {
    $("imp-broker-text").value = demoCsvs.broker_pnl_csv;
    const res = $("imp-broker-result");
    if (res) {
      res.className = "alert alert-info mt-md";
      res.textContent = "Demo P&L CSV loaded — click 'Parse & Apply to Tax Studio' to import.";
    }
  });
  $("btn-demo-fifo").addEventListener("click", () => {
    $("imp-broker-text").value = demoCsvs.fifo_tradebook_csv;
    const res = $("imp-broker-result");
    if (res) {
      res.className = "alert alert-info mt-md";
      res.textContent = "Demo FIFO Tradebook loaded — click 'Parse & Apply to Tax Studio' to import.";
    }
  });
  $("btn-parse-broker").addEventListener("click", runBrokerImport);
  $("btn-parse-f16").addEventListener("click", runForm16Import);
  $("btn-parse-bank").addEventListener("click", runBankImport);
  $("btn-run-ctc").addEventListener("click", runCtc);
  $("btn-load-demo-ais").addEventListener("click", () => { loadDemoAis(); runAis(); });
  $("btn-run-ais").addEventListener("click", runAis);
  $("not-type").addEventListener("change", runNotice);
  $("not-demand").addEventListener("change", runNotice);
  $("btn-run-notice").addEventListener("click", runNotice);
  $("btn-draft-reply").addEventListener("click", runNoticeDraftReply);
  $("btn-import-ais").addEventListener("click", runAisImport);
  if ($("btn-extract-photo")) $("btn-extract-photo").addEventListener("click", runPhotoExtract);
  if ($("btn-photo-rotate")) $("btn-photo-rotate").addEventListener("click", () => runPhotoTransform({ deltaRotate: 90 }));
  if ($("btn-photo-enhance")) $("btn-photo-enhance").addEventListener("click", () => runPhotoTransform({ toggleEnhance: true }));
  const dz = $("photo-dropzone");
  if (dz) {
    dz.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      dz.classList.add("is-dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("is-dragover"));
    dz.addEventListener("drop", (ev) => {
      ev.preventDefault();
      dz.classList.remove("is-dragover");
      const file = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
      if (file && $("file-photo")) {
        const dt = new DataTransfer();
        dt.items.add(file);
        $("file-photo").files = dt.files;
        runPhotoExtract();
      }
    });
  }
  const photoCard = $("photo-import-card");
  if (photoCard) {
    photoCard.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && pendingPhotoDraft) {
        clearPendingPhotoDraft(true);
      }
    });
  }
  if ($("photo-confirm-chk")) {
    $("photo-confirm-chk").addEventListener("change", () => {
      if ($("btn-photo-confirm-apply")) $("btn-photo-confirm-apply").disabled = !$("photo-confirm-chk").checked;
    });
  }
  if ($("btn-photo-confirm-apply")) $("btn-photo-confirm-apply").addEventListener("click", applyConfirmedPhotoDraft);
  if ($("btn-photo-discard")) $("btn-photo-discard").addEventListener("click", () => clearPendingPhotoDraft(true));
  window.addEventListener("pagehide", () => clearPendingPhotoDraft(true));
  $("btn-extract-pdf").addEventListener("click", runPdfExtract);
  if ($("pdf-confirm-chk")) {
    $("pdf-confirm-chk").addEventListener("change", () => {
      if ($("btn-pdf-confirm-apply")) $("btn-pdf-confirm-apply").disabled = !$("pdf-confirm-chk").checked;
    });
  }
  if ($("btn-pdf-confirm-apply")) $("btn-pdf-confirm-apply").addEventListener("click", applyConfirmedPdfDraft);
  if ($("btn-pdf-discard")) $("btn-pdf-discard").addEventListener("click", clearPendingPdfDraft);
  if ($("btn-reveal-confirm")) $("btn-reveal-confirm").addEventListener("click", submitRevealPan);
  if ($("btn-reveal-cancel")) $("btn-reveal-cancel").addEventListener("click", closeRevealModal);
  if ($("reveal-modal")) {
    $("reveal-modal").addEventListener("click", (ev) => {
      if (ev.target === $("reveal-modal")) closeRevealModal();
    });
  }
  if ($("reveal-modal-pass")) {
    $("reveal-modal-pass").addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        submitRevealPan();
      }
    });
  }
  document.addEventListener("keydown", (ev) => {
    const modal = $("reveal-modal");
    if (ev.key === "Escape" && modal && !modal.classList.contains("hidden")) {
      closeRevealModal();
    }
  });
  $("btn-run-preflight").addEventListener("click", runEriPreflight);
  $("btn-load-signoff").addEventListener("click", loadCaSignoffPacket);
  $("btn-val-gstin").addEventListener("click", runValidateGstin);
  $("btn-load-demo-gst").addEventListener("click", loadDemoGst);
  $("btn-run-gst").addEventListener("click", runGstSuite);
  $("btn-run-tds").addEventListener("click", runTdsCalc);
  $("btn-run-tcs").addEventListener("click", runTcsCalc);
  $("btn-filter-clients").addEventListener("click", refreshFirm);
  $("btn-bulk-status").addEventListener("click", runBulkClientStatus);
  $("btn-add-loss").addEventListener("click", addLossLot);
  $("btn-refresh-losses").addEventListener("click", refreshLosses);
  $("btn-complex-demo").addEventListener("click", async () => {
    try {
      const r = await apiJson("GET", "/api/v2/complex/demo");
      $("complex-json-input").value = JSON.stringify(r.demo, null, 2);
      await runComplexSolve();
    } catch (err) {
      renderError($("complex-result"), err.message);
    }
  });
  $("btn-run-complex").addEventListener("click", runComplexSolve);
  $("btn-run-corp-act").addEventListener("click", () => runJsonTool("/api/v2/import/corporate-actions", "corp-act-input", "corp-act-result", (r) => `Lots: ${r.result.lot_count} · Adjusted Cost: ${formatInr(r.result.total_adjusted_cost)} · approved=${r.result.claims.approved}`, "btn-run-corp-act"));
  $("btn-run-rsu-ttbr").addEventListener("click", () => runJsonTool("/api/v2/import/foreign-rsu-ttbr", "rsu-ttbr-input", "rsu-ttbr-result", (r) => `Perq: ${formatInr(r.result.totals_inr.salary_perquisite_inr)} · Div: ${formatInr(r.result.totals_inr.dividend_inr)} · Form 67: ${r.result.form_67_required_for_ftc} · live_fx=${r.result.claims.fx_rate_fetched_live}`, "btn-run-rsu-ttbr"));
  $("btn-run-gstr9").addEventListener("click", () => runJsonTool("/api/v2/gst/gstr9-draft", "gstr9-input", "gstr9-result", (r) => `Table 4 Taxable: ${formatInr(r.summary.table4_outward_gstr1.taxable_value)} · Mismatch: ${r.summary.table9_tax_declared_diff_gstr1_minus_3b.reconciliation_mismatch} · gstn_filed=${r.summary.claims.gstn_filed}`, "btn-run-gstr9"));
  $("btn-run-einvoice").addEventListener("click", () => runJsonTool("/api/v2/gst/einvoice-validate", "einvoice-input", "einvoice-result", (r) => `Valid: ${r.validation.valid} · Errors: ${r.validation.errors.length} · irp_signed=${r.validation.claims.irp_signed}`, "btn-run-einvoice"));
  $("btn-run-fvu").addEventListener("click", () => runJsonTool("/api/v2/tds/fvu-precheck", "fvu-input", "fvu-result", (r) => `Valid: ${r.precheck.valid} · Challan: ${formatInr(r.precheck.total_challan_deposited)} · Deductee: ${formatInr(r.precheck.total_deductee_tax)} · Warnings: ${r.precheck.warnings.length} · fvu_validated=${r.precheck.claims.fvu_validated}`, "btn-run-fvu"));
  $("btn-dl-tds-draft")?.addEventListener("click", async () => {
    await withButtonLock("btn-dl-tds-draft", async () => {
      const host = $("fvu-result");
      try {
        const parsed = JSON.parse(($("fvu-input")?.value || "").trim());
        const r = await apiJson("POST", "/api/v2/tds/draft-statement-text", parsed);
        const blob = new Blob([r.statement_text], { type: "text/plain;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = r.filename || "draft_tds_workpaper.txt";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        if (host) {
          host.className = "alert alert-info mono mt-sm";
          host.textContent = `Downloaded ${r.filename} (${r.line_count} lines, sha256=${String(r.sha256 || "").slice(0, 12)}…) · official_fvu_file=${r.claims.official_fvu_file} · traces_filed=${r.claims.traces_filed}`;
        }
      } catch (err) {
        if (host) renderError(host, err.message);
      }
    });
  });
  $("btn-run-tds-qtr")?.addEventListener("click", () => runJsonTool("/api/v2/tds/quarterly-draft", "tds-qtr-input", "tds-qtr-result", (r) => `${r.summary.form_type} ${r.summary.quarter} (${r.summary.period}) · Rows: ${r.summary.entry_count} · Gross: ${formatInr(r.summary.total_gross_amount)} · Tax: ${formatInr(r.summary.total_tax_deducted_or_collected)} · traces_filed=${r.summary.claims.traces_filed}`, "btn-run-tds-qtr"));
  $("btn-saas-preview")?.addEventListener("click", async () => {
    await withButtonLock("btn-saas-preview", async () => {
      const host = $("saas-preview-result");
      if (!host) return;
      try {
        const r = await apiJson("POST", "/api/v2/saas/invoice-preview", {
          plan_id: $("saas-plan-select")?.value || "PRO_ANNUAL",
          billing_cycle: $("saas-cycle-select")?.value || "ANNUAL",
        });
        const inv = r.invoice;
        host.className = "alert alert-info mono mt-sm";
        host.textContent = `DRAFT INVOICE (${inv.plan_name}, ${inv.billing_cycle}) · Base: ${formatInr(inv.taxable_value)} · GST ${inv.gst_rate_pct}% (${inv.gst_rate_status}): ${formatInr(inv.gst_amount)} · Total: ${formatInr(inv.total_inr)} · live_payments_enabled=${inv.live_payments_enabled}`;
      } catch (err) {
        renderError(host, err.message);
      }
    });
  });
  let razorpayScriptPromise = null;
  function loadCheckoutScriptOnce(scriptUrl) {
    if (typeof window.Razorpay === "function") return Promise.resolve();
    let parsed;
    try {
      parsed = new URL(String(scriptUrl || ""));
    } catch {
      return Promise.reject(new Error("Invalid checkout script URL"));
    }
    if (parsed.protocol !== "https:" || parsed.hostname !== "checkout.razorpay.com" || parsed.pathname !== "/v1/checkout.js") {
      return Promise.reject(new Error("Blocked untrusted checkout script host"));
    }
    if (razorpayScriptPromise) return razorpayScriptPromise;
    razorpayScriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = parsed.href;
      s.async = true;
      s.crossOrigin = "anonymous";
      s.onload = () => (typeof window.Razorpay === "function" ? resolve() : reject(new Error("Checkout SDK did not initialize")));
      s.onerror = () => {
        razorpayScriptPromise = null;
        reject(new Error("Could not load Razorpay Checkout SDK (check network/CSP)"));
      };
      document.head.appendChild(s);
    });
    return razorpayScriptPromise;
  }
  async function refreshBillingOrders(targetEl) {
    const host = targetEl || $("saas-orders-result");
    if (!host) return;
    host.classList.remove("hidden");
    host.replaceChildren();
    const r = await apiJson("GET", "/api/v2/saas/orders");
    const hdr = document.createElement("div");
    hdr.className = "alert alert-info mono";
    hdr.textContent = `checkout_ui_enabled=${Boolean(r.checkout_ui_enabled)} · mode=${String(r.checkout_mode || "disabled")} · orders=${(r.orders || []).length}`;
    host.appendChild(hdr);
    const orders = Array.isArray(r.orders) ? r.orders : [];
    if (!orders.length) return;
    const wrap = document.createElement("div");
    wrap.className = "table-wrap mt-sm";
    const tbl = document.createElement("table");
    tbl.className = "billing-orders-table";
    const thead = document.createElement("thead");
    const hr = document.createElement("tr");
    ["Order", "Plan", "Total", "Status", "Gateway ID"].forEach((lbl) => {
      const th = document.createElement("th");
      th.textContent = lbl;
      hr.appendChild(th);
    });
    thead.appendChild(hr);
    tbl.appendChild(thead);
    const tbody = document.createElement("tbody");
    orders.forEach((o) => {
      const tr = document.createElement("tr");
      const totalInr = (Number(o.total_paise || 0) / 100).toFixed(2);
      [o.order_id, `${o.plan_id} (${o.billing_cycle})`, formatInr(totalInr), o.status, o.pg_order_id || "-"].forEach((val) => {
        const td = document.createElement("td");
        td.textContent = String(val ?? "");
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    host.appendChild(wrap);
  }
  $("btn-saas-orders")?.addEventListener("click", async () => {
    await withButtonLock("btn-saas-orders", async () => {
      const host = $("saas-orders-result");
      if (!host) return;
      try {
        await refreshBillingOrders(host);
      } catch (err) {
        host.classList.remove("hidden");
        host.replaceChildren();
        const e = document.createElement("div");
        renderError(e, err.message);
        host.appendChild(e);
      }
    });
  });
  $("btn-saas-checkout")?.addEventListener("click", async () => {
    await withButtonLock("btn-saas-checkout", async () => {
      const host = $("saas-checkout-result");
      if (!host) return;
      const planId = $("saas-plan-select")?.value || "PRO_ANNUAL";
      const cycle = $("saas-cycle-select")?.value || "ANNUAL";
      if (planId === "FREE") {
        host.className = "alert alert-info mono mt-sm";
        host.textContent = "FREE tier requires no payment. Select a paid plan to test Razorpay checkout.";
        return;
      }
      try {
        const resp = await fetch("/api/v2/saas/orders", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Requested-With": "AutoCA" },
          credentials: "same-origin",
          body: JSON.stringify({ plan_id: planId, billing_cycle: cycle }),
        });
        let data = {};
        try { data = await resp.json(); } catch { data = {}; }
        if (resp.status === 503) {
          const code = String(data.code || "PAYMENT_GATEWAY_UNAVAILABLE");
          const miss = Array.isArray(data.missing_env_vars) && data.missing_env_vars.length ? ` · missing=${data.missing_env_vars.join(",")}` : "";
          host.className = "alert alert-warn mono mt-sm";
          host.textContent = `Payments OFF (fail-closed ${code}${miss}). Add Razorpay keys in /etc/autoca/autoca.env & set LIVE_PAYMENTS_ENABLED=true on server.`;
          return;
        }
        if (resp.status === 401) {
          renderError(host, "Please sign in first to create a billing order.");
          return;
        }
        if (!resp.ok || !data.ok || !data.checkout) {
          renderError(host, String(data?.error?.message || data?.code || `Order failed (${resp.status})`));
          return;
        }
        const ck = data.checkout;
        if (!ck.script_url && typeof window.Razorpay !== "function") {
          host.className = "alert alert-warn mono mt-sm";
          host.textContent = "Order created, but checkout UI is disabled (check PG_KEY_ID starts with rzp_test_ or rzp_live_).";
          return;
        }
        host.className = "alert alert-info mono mt-sm";
        host.textContent = `Opening Razorpay (${ck.mode || "live"}) checkout for ${ck.order_id} · ${(Number(ck.amount_paise || 0) / 100).toFixed(2)} INR...`;
        await loadCheckoutScriptOnce(ck.script_url);
        const rzp = new window.Razorpay({
          key: ck.key_id,
          amount: ck.amount_paise,
          currency: ck.currency || "INR",
          order_id: ck.order_id,
          name: ck.name || "ReduceTaxPe",
          description: ck.description || `${planId} (${cycle})`,
          theme: { color: "#4f46e5" },
          modal: {
            ondismiss: () => {
              host.className = "alert alert-info mono mt-sm";
              host.textContent = `Checkout cancelled for ${ck.order_id}. No payment verified.`;
            },
          },
          handler: async (payResp) => {
            try {
              const v = await apiJson("POST", "/api/v2/saas/verify-payment", {
                pg_order_id: String(payResp?.razorpay_order_id || ck.order_id),
                pg_payment_id: String(payResp?.razorpay_payment_id || ""),
                signature: String(payResp?.razorpay_signature || ""),
              });
              host.className = "alert alert-ok mono mt-sm";
              host.textContent = `Payment verified: status=${v.order?.status} · order=${v.order?.order_id} · payment=${v.order?.pg_payment_id} · card_data_stored=${Boolean(v.card_data_stored)}`;
              refreshBillingOrders().catch(() => {});
            } catch (verErr) {
              renderError(host, `Payment verification failed: ${verErr.message}`);
            }
          },
        });
        if (typeof rzp.on === "function") {
          rzp.on("payment.failed", (failEvt) => {
            const msg = String(failEvt?.error?.description || failEvt?.error?.code || "Payment failed");
            host.className = "alert alert-warn mono mt-sm";
            host.textContent = `Payment failed (not charged/verified): ${msg}`;
          });
        }
        rzp.open();
      } catch (err) {
        renderError(host, err.message);
      }
    });
  });
  $("btn-saas-entitlement")?.addEventListener("click", async () => {
    await withButtonLock("btn-saas-entitlement", async () => {
      const host = $("saas-entitlement-result");
      if (!host) return;
      try {
        const feat = $("saas-feature-select")?.value || "BULK_TRIAGE";
        const usage = feat === "RETURNS_QUOTA" ? 2 : 0;
        const r = await apiJson("POST", "/api/v2/saas/entitlement-check", {
          plan_id: $("saas-plan-select")?.value || "FREE",
          feature: feat,
          current_usage: usage,
        });
        const e = r.entitlement;
        host.className = `alert ${e.allowed ? "alert-ok" : "alert-warn"} mono mt-sm`;
        host.textContent = `${e.plan_id} · ${e.feature} -> allowed=${e.allowed} (${e.reason})${e.upgrade_to ? ` · upgrade_to=${e.upgrade_to}` : ""}`;
      } catch (err) {
        renderError(host, err.message);
      }
    });
  });
  $("btn-saas-metrics")?.addEventListener("click", async () => {
    await withButtonLock("btn-saas-metrics", async () => {
      const host = $("saas-metrics-result");
      if (!host) return;
      try {
        const r = await apiJson("GET", "/api/v2/saas/metrics");
        const m = r.metrics;
        host.className = "alert alert-info mono mt-sm";
        host.textContent = `source=${m.data_source} · projected=${m.projected} · active=${m.active_accounts} · MRR=${formatInr(m.mrr_inr)} · ARR=${formatInr(m.arr_inr)} · refunded=${formatInr(m.refunded_inr)} · live_payments_enabled=${m.live_payments_enabled}`;
      } catch (err) {
        renderError(host, err.message);
      }
    });
  });
  $("btn-int-readiness")?.addEventListener("click", async () => {
    await withButtonLock("btn-int-readiness", async () => {
      const host = $("int-readiness-result");
      if (!host) return;
      try {
        const r = await apiJson("GET", "/api/v2/integrations/readiness");
        const rd = r.readiness;
        host.replaceChildren();
        host.className = "card mt-sm";
        const summary = document.createElement("div");
        summary.className = "alert alert-info mono";
        summary.textContent = `configured=${rd.credentials_configured}/${rd.total_adapters} · missing=${rd.credentials_missing} · production_verified=${rd.production_verified} · live_filing_verified=${rd.claims.live_filing_verified}`;
        host.appendChild(summary);
        const wrap = document.createElement("div");
        wrap.className = "table-wrap mt-sm";
        const tbl = document.createElement("table");
        const thead = document.createElement("thead");
        const htr = document.createElement("tr");
        for (const h of ["Adapter", "Gate", "Status", "Live Flag", "Missing Env Vars"]) {
          const th = document.createElement("th");
          th.textContent = h;
          htr.appendChild(th);
        }
        thead.appendChild(htr);
        tbl.appendChild(thead);
        const tbody = document.createElement("tbody");
        for (const a of (rd.adapters || [])) {
          const tr = document.createElement("tr");
          const vals = [a.name, a.external_gate, a.status, `${a.live_flag}=${a.live_enabled}`, (a.missing_env_vars || []).join(", ") || "none"];
          for (const v of vals) {
            const td = document.createElement("td");
            td.className = "mono";
            td.textContent = v;
            tr.appendChild(td);
          }
          tbody.appendChild(tr);
        }
        tbl.appendChild(tbody);
        wrap.appendChild(tbl);
        host.appendChild(wrap);
      } catch (err) {
        host.className = "mt-sm";
        renderError(host, err.message);
      }
    });
  });
  $("btn-budget-status")?.addEventListener("click", async () => {
    await withButtonLock("btn-budget-status", async () => {
      const host = $("budget-status-result");
      if (!host) return;
      try {
        await loadBudgetStatus();
      } catch (err) {
        host.className = "mt-sm";
        renderError(host, err.message);
      }
    });
  });
  $("btn-validate-signoff")?.addEventListener("click", () => runJsonTool("/api/v2/ca/signoff-validate", "signoff-val-input", "signoff-val-result", (r) => `Format/Hash Valid: ${r.validation.format_and_hash_valid} · ICAI Verified: ${r.validation.icai_portal_udin_verified} · approved=${r.validation.claims.approved} · Issues: ${(r.validation.issues || []).join("; ") || "none"}`, "btn-validate-signoff"));
  $("btn-advisor-demo").addEventListener("click", async () => {
    try {
      const r = await apiJson("GET", "/api/v2/advisor/demo");
      $("advisor-json-input").value = JSON.stringify(r.demo, null, 2);
      await runAdvisorCheck();
    } catch (err) {
      renderError($("advisor-result"), err.message);
    }
  });
  $("btn-run-advisor").addEventListener("click", runAdvisorCheck);
  $("btn-add-task").addEventListener("click", async () => {
    try {
      await apiJson("POST", "/api/v2/tasks", {
        title: $("tsk-title").value.trim(),
        task_type: $("tsk-type").value,
        due_date: $("tsk-due").value.trim(),
        priority: "HIGH",
      });
      $("tsk-title").value = "";
      await refreshFirm();
    } catch (err) {
      renderError($("firm-tasks-list"), err.message);
    }
  });
  $("btn-add-staff").addEventListener("click", async () => {
    try {
      const r = await apiJson("POST", "/api/v2/firm/staff", {
        display_name: $("staff-name").value.trim(),
        email: $("staff-email").value.trim(),
        password: $("staff-pass").value,
      });
      $("staff-name").value = "";
      $("staff-email").value = "";
      $("staff-pass").value = "";
      $("staff-status").textContent = `STAFF account created: ${r.staff.email_masked || maskEmailDisplay(r.staff.email)} (cannot export/erase full firm tenant).`;
      $("staff-status").className = "alert alert-ok";
    } catch (err) {
      renderError($("staff-status"), err.message);
    }
  });
  $("btn-bulk-recompute").addEventListener("click", async () => {
    try {
      const enq = await apiJson("POST", "/api/v2/firm/bulk-recompute", {});
      const jid = enq.job.id;
      $("bulk-job-status").textContent = `Queued background job ${jid} (${enq.job.status})...`;
      $("bulk-job-status").className = "alert alert-info mono";
      setTimeout(async () => {
        try {
          const st = await apiJson("GET", `/api/v2/jobs/${encodeURIComponent(jid)}`);
          const j = st.job;
          $("bulk-job-status").textContent = `Job ${j.id}: ${j.status} · attempts=${j.attempts} · result=${JSON.stringify(j.result || {})}`;
          $("bulk-job-status").className = j.status === "SUCCEEDED" ? "alert alert-ok mono" : "alert alert-warn mono";
        } catch (err) {
          renderError($("bulk-job-status"), err.message);
        }
      }, 400);
    } catch (err) {
      renderError($("bulk-job-status"), err.message);
    }
  });
  bindLocalFileInput("file-broker-csv", "imp-broker-text", runBrokerImport);
  bindLocalFileInput("file-f16", "imp-f16-text", runForm16Import);
  bindLocalFileInput("file-bank-csv", "imp-bank-text", runBankImport);
  bindLocalFileInput("file-ais", "imp-ais-text", runAisImport);
  $("btn-refresh-vault").addEventListener("click", refreshVault);

  $("auth-reg-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiJson("POST", "/api/v2/auth/register", {
        display_name: $("reg-name").value.trim(),
        email: $("reg-email").value.trim(),
        password: $("reg-pass").value,
        account_kind: $("reg-kind").value,
      });
      await refreshAuth();
      if ($("reg-pass")) $("reg-pass").value = "";
      await refreshVault();
      await refreshFirm();
    } catch (err) {
      $("auth-msg").textContent = err.message;
    }
  });
  $("auth-login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const loginBody = { email: $("log-email").value.trim(), password: $("log-pass").value };
      const totpVal = ($("log-totp")?.value || "").trim();
      if (totpVal) loginBody.totp_code = totpVal;
      await apiJson("POST", "/api/v2/auth/login", loginBody);
      await refreshAuth();
      if ($("log-pass")) $("log-pass").value = "";
      if ($("log-totp")) $("log-totp").value = "";
      await refreshVault();
      await refreshFirm();
    } catch (err) {
      $("auth-msg").textContent = err.message;
    }
  });
  $("btn-totp-status")?.addEventListener("click", async () => {
    const host = $("totp-result");
    if (!host) return;
    try {
      const r = await apiJson("GET", "/api/v2/auth/totp/status");
      host.className = `alert ${r.enabled ? "alert-ok" : "alert-info"} mono mt-sm`;
      host.textContent = `2FA enabled=${Boolean(r.enabled)} · backup_codes_remaining=${Number(r.backup_codes_remaining || 0)}`;
    } catch (err) {
      renderError(host, err.message);
    }
  });
  $("btn-totp-setup")?.addEventListener("click", async () => {
    const host = $("totp-result");
    if (!host) return;
    try {
      const r = await apiJson("POST", "/api/v2/auth/totp/setup", {});
      host.className = "alert alert-info mono mt-sm";
      host.textContent = `Add secret to authenticator app: ${r.secret_b32} · Enter passphrase + 6-digit code below and click Enable 2FA.`;
    } catch (err) {
      renderError(host, err.message);
    }
  });
  $("btn-totp-enable")?.addEventListener("click", async () => {
    const host = $("totp-result");
    if (!host) return;
    try {
      const r = await apiJson("POST", "/api/v2/auth/totp/enable", {
        password: $("totp-pass")?.value || "",
        code: ($("totp-code")?.value || "").trim(),
      });
      if ($("totp-pass")) $("totp-pass").value = "";
      if ($("totp-code")) $("totp-code").value = "";
      host.className = "alert alert-ok mono mt-sm";
      host.textContent = `2FA ENABLED. Save single-use backup codes safely now (shown once): ${(r.backup_codes || []).join(", ")}`;
    } catch (err) {
      renderError(host, err.message);
    }
  });
  $("btn-totp-disable")?.addEventListener("click", async () => {
    const host = $("totp-result");
    if (!host) return;
    try {
      await apiJson("POST", "/api/v2/auth/totp/disable", {
        password: $("totp-pass")?.value || "",
        code: ($("totp-code")?.value || "").trim(),
      });
      if ($("totp-pass")) $("totp-pass").value = "";
      if ($("totp-code")) $("totp-code").value = "";
      host.className = "alert alert-warn mono mt-sm";
      host.textContent = "2FA disabled for this account.";
    } catch (err) {
      renderError(host, err.message);
    }
  });
  $("btn-logout").addEventListener("click", async () => {
    try {
      await apiJson("POST", "/api/v2/auth/logout", {});
    } finally {
      hideAllRevealedSecrets();
      clearTenantDom();
      await refreshAuth();
      await refreshVault();
      await refreshFirm();
    }
  });
  $("btn-dpdp-export").addEventListener("click", async () => {
    try {
      const data = await apiJson("GET", "/api/v2/me/export");
      downloadBlob(JSON.stringify(data, null, 2), "autoca-dpdp-export.json", "application/json");
    } catch (err) {
      $("auth-msg").textContent = err.message;
    }
  });
  $("btn-dpdp-erase").addEventListener("click", async () => {
    try {
      await apiJson("DELETE", "/api/v2/me/erase");
      clearTenantDom();
      await refreshAuth();
      await refreshVault();
      await refreshFirm();
      $("auth-msg").textContent = "Account and all tenant data permanently erased.";
    } catch (err) {
      $("auth-msg").textContent = err.message;
    }
  });
  $("btn-add-client").addEventListener("click", async () => {
    try {
      await apiJson("POST", "/api/v2/clients", {
        display_name: $("cli-name").value.trim() || "New Synthetic Client",
        pan: $("cli-pan").value.trim(),
        category: $("cli-cat").value,
      });
      $("cli-name").value = "";
      await refreshFirm();
    } catch (err) {
      $("audit-status").textContent = err.message;
    }
  });
async function runOrchestrateDeepCheck() {
  await withButtonLock("deep-check-btn", async () => {
    const outEl = $("deep-check-result");
    if (!outEl) return;
    try {
      const invRaw = String($("easy-invest")?.value || "0").replace(/,/g, "").trim() || "0";
      const invNum = /^\d+(\.\d{1,2})?$/.test(invRaw) ? invRaw : "0.00";
      const payload = {
        period: "FY2025-26",
        filing_type: "ORIGINAL",
        deductions_claimed: { "80C": invNum.includes(".") ? invNum : `${invNum}.00` },
      };
      const r = await apiJson("POST", "/api/v2/orchestrate/deep-check", payload);
      const opts = (r.tax_optimizer && r.tax_optimizer.opportunities) || [];
      const optSummary = opts.slice(0, 3).map((o) => `${o.id}: ${o.headroom_inr === "0.00" ? o.section : formatInr(o.headroom_inr)}`).join(" | ");
      const flags = (r.risk_flags || []).join(", ") || "none";
      outEl.textContent = `DRAFT ROUTE: ${r.route} · stages=${r.stage_count} · opportunities=${opts.length} (${optSummary || "none"}) · flags=${flags} · plan_hash=${String(r.plan_hash || "").slice(0, 12)}... · CA signed=0/30`;
      outEl.className = r.route === "CA_REQUIRED_BY_LAW" ? "alert alert-warn mt-sm mono" : "alert alert-ok mt-sm mono";
    } catch (err) {
      outEl.className = "alert alert-warn mt-sm mono";
      renderError(outEl, err.message);
    }
  });
}

async function runDukaanMonthly() {
  await withButtonLock("btn-dukaan-gst", async () => {
    const outEl = $("dukaan-gst-result");
    if (!outEl) return;
    try {
      const norm = (id) => {
        const s = String($(id)?.value || "0").replace(/,/g, "").trim() || "0";
        return s.includes(".") ? s : `${s}.00`;
      };
      const r = await apiJson("POST", "/api/v2/gst/dukaan-monthly", {
        sales_taxable: norm("dk-sales"),
        gst_rate_pct: String($("dk-rate")?.value || "18"),
        itc_books_total: norm("dk-itc-books"),
        itc_in_2b: norm("dk-itc-2b"),
        inter_state: Boolean($("dk-interstate")?.checked),
        is_qrmp: Boolean($("dk-qrmp")?.checked),
      });
      const lang = (window.__taxdeskLang || "en");
      const msg = lang === "hi" ? r.summary_hi : r.summary_en;
      outEl.textContent = `${msg} · Credit c/f: ${formatInr(r.rule_88a_setoff.closing_itc_balance.total)} · ${r.due_date_note} · [DRAFT - not filed with GSTN]`;
      outEl.className = Number(r.itc_cash_at_risk) > 0 ? "alert alert-warn mt-sm mono" : "alert alert-ok mt-sm mono";
    } catch (err) {
      outEl.className = "alert alert-warn mt-sm mono";
      renderError(outEl, err.message);
    }
  });
}

const DEMO_TRIAGE_BATCH = {
  cases: [
    { case_ref: "SYNTH-SAL-01", case: { period: "FY2025-26", filing_type: "ORIGINAL", deductions_claimed: { "80C": "50000.00" } } },
    { case_ref: "SYNTH-AIS-02", case: { period: "FY2025-26", recon_ais_input: { period: "FY2025-26", act: "ITA_1961", ais_entries: [{ key: "TDS_1", amount: "10000.00" }], return_entries: [] } } },
    { case_ref: "SYNTH-44AB-03", case: { period: "FY2025-26", business_bp_input: { period: "FY2025-26", act: "ITA_1961", net_profit_books: "2500000.00", turnover: "150000000.00" } } },
    { case_ref: "SYNTH-N148-04", case: { period: "FY2025-26", notice_input: { period: "FY2025-26", act: "ITA_1961", section: "148", as_of_date: "2026-08-10", response_due_date: "2026-08-05" } } },
  ],
};

function renderTriageBatchOutput(host, resp) {
  host.textContent = "";
  const summary = document.createElement("div");
  const bk = resp.buckets || {};
  summary.className = "alert alert-ok mono";
  summary.textContent = `[${resp.label || "DRAFT_UNAPPROVED_NOT_CA_SIGNED"}] total=${resp.total_cases} · auto=${bk.AUTO_DRAFT_VERIFIED_MATH || 0} (${resp.auto_draft_ratio_pct}%) · order_dep=${bk.ORDER_DEPENDENT_REVIEW || 0} · needs_info=${bk.NEEDS_INFO || 0} · ca_required=${bk.CA_REQUIRED_BY_LAW || 0} · approved=false`;
  host.appendChild(summary);
  const items = Array.isArray(resp.items) ? resp.items : [];
  if (items.length === 0) {
    const empty = document.createElement("p");
    empty.className = "muted mt-sm";
    empty.textContent = "No batch items returned.";
    host.appendChild(empty);
    return;
  }
  const wrap = document.createElement("div");
  wrap.className = "table-wrap mt-sm";
  const tbl = document.createElement("table");
  tbl.className = "data-table triage-table";
  const thead = document.createElement("thead");
  const hr = document.createElement("tr");
  for (const h of ["Case Ref", "Route", "Status", "Flags / Reasons", "Opps", "Plan Hash"]) {
    const th = document.createElement("th");
    th.textContent = h;
    hr.appendChild(th);
  }
  thead.appendChild(hr);
  tbl.appendChild(thead);
  const tbody = document.createElement("tbody");
  for (const it of items) {
    const tr = document.createElement("tr");
    const reasons = [].concat(it.ca_required_reasons || [], it.needs_info_reasons || [], it.risk_flags || []).join(", ") || "none";
    const vals = [it.case_ref, it.route, it.status, reasons, String(it.opportunity_count ?? 0), String(it.plan_hash || "").slice(0, 12)];
    vals.forEach((val, idx) => {
      const td = document.createElement("td");
      if (idx === 3) td.className = "triage-reasons";
      if (idx === 5) td.className = "mono";
      td.textContent = String(val);
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  }
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  host.appendChild(wrap);
}

async function runTriageBatch() {
  await withButtonLock("btn-run-triage-batch", async () => {
    const host = $("triage-batch-result");
    if (!host) return;
    const raw = String($("triage-batch-input")?.value || "").trim();
    if (!raw) {
      renderError(host, "Load the 4-case synthetic demo or paste a JSON payload with 1..200 draft cases.");
      return;
    }
    let parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (_e) {
      renderError(host, "Invalid JSON syntax. Please check commas, quotes, and brackets.");
      return;
    }
    if (!parsed || typeof parsed !== "object" || !Array.isArray(parsed.cases) || parsed.cases.length < 1 || parsed.cases.length > 200) {
      renderError(host, "Payload must be an object containing 'cases' array with 1..200 draft items.");
      return;
    }
    host.textContent = "Running bulk triage across draft cases...";
    host.className = "muted mt-sm";
    try {
      const resp = await apiJson("POST", "/api/v2/firm/triage-batch", parsed);
      host.className = "mt-sm";
      renderTriageBatchOutput(host, resp);
    } catch (err) {
      host.className = "mt-sm";
      renderError(host, err.message);
    }
  });
}

  $("deep-check-btn")?.addEventListener("click", runOrchestrateDeepCheck);
  $("btn-dukaan-gst")?.addEventListener("click", runDukaanMonthly);
  $("btn-load-triage-demo")?.addEventListener("click", () => {
    const ta = $("triage-batch-input");
    if (ta) ta.value = JSON.stringify(DEMO_TRIAGE_BATCH, null, 2);
  });
  $("btn-clear-triage-batch")?.addEventListener("click", () => {
    const ta = $("triage-batch-input");
    const out = $("triage-batch-result");
    if (ta) ta.value = "";
    if (out) { out.textContent = ""; out.className = "mt-sm"; }
  });
  $("btn-run-triage-batch")?.addEventListener("click", runTriageBatch);
  $("btn-verify-audit").addEventListener("click", async () => {
    try {
      const r = await apiJson("GET", "/api/v2/audit/verify");
      $("audit-status").textContent = `Audit hash chain OK=${r.audit.ok} · events=${r.audit.checked} · head=${String(r.audit.head_hash || "").slice(0, 16)}...`;
      $("audit-status").className = "alert alert-ok mono";
    } catch (err) {
      renderError($("audit-status"), err.message);
    }
  });

  const [pData, dData] = await Promise.all([apiJson("GET", "/api/v2/presets"), apiJson("GET", "/api/v2/import/demos")]);
  demoCsvs = dData;
  serverDateIst = pData.server_date_ist || "";
  periodDeadlines = pData.period_deadlines || {};
  presets = pData.presets || [];
  const host = $("preset-buttons");
  for (const pr of presets) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "preset-chip";
    chip.setAttribute("data-preset", pr.id);
    chip.appendChild(document.createTextNode(pr.title + " "));
    const tag = document.createElement("span");
    tag.className = "chip-tag";
    tag.textContent = pr.badge;
    chip.appendChild(tag);
    chip.addEventListener("click", () => {
      applyPreset(pr);
      switchTab("studio");
      runCompute();
    });
    host.appendChild(chip);
  }
  if (presets.length > 0) applyPreset(presets[0]);
  await refreshAuth();
  await runCompute();
  await runCtc();
  await runItru();
  await runAis();
  await runNotice();
  await runTdsCalc();
  await refreshCalendar();
  await refreshVerifierMetrics();
  if ("serviceWorker" in navigator) {
    const isLocal = location.hostname === "127.0.0.1" || location.hostname === "localhost";
    if (location.protocol === "https:" || isLocal) {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
    }
  }
}

init().catch((err) => renderError($("hero-card"), err.message));
