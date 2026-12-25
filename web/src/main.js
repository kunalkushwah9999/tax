/** Main UI controller wiring SC01..SC09, EN/HI switching, auth, guided wizard, and privacy actions. */

import { ApiClient } from "./api.js";
import { normalizeMoneyInput } from "./format.js";
import { applyTranslations, getLang, loadMessages } from "./i18n.js";
import {
  BASE_SCREENING_KEYS,
  addMoneyStringsBigInt,
  buildQuickCalcPayload,
  extractAssemblerSummary,
  triStateToWizardFlags,
} from "./payload.js";
import { parseImportPreview } from "./importer.js";
import {
  renderAdminHistory,
  renderAdminMetrics,
  renderComputeResult,
  renderDocumentsList,
  renderErrorBox,
  renderImportPreview,
  renderPrivacyStatus,
  renderQuotesList,
  renderRunHistoryList,
  renderSavedReturnsList,
  renderWhatIfResult,
} from "./render.js";

const api = new ApiClient();
let msgBundle = null;
let currentView = "calc";
let activeReturnId = null;
let activeReturnVersion = 1;
let activeRunId = null;
let activeInputsVersion = 1;
let pendingImportPreview = null;
let docRowsByType = new Map();
let refreshInFlight = null;
const triState = {
  ded_complete: "HAAN",
  capital_gains: "NAHI",
  company_director: "NAHI",
  other_unmodelled: "NAHI",
};

const $ = (id) => document.getElementById(id);

async function withBusy(btn, busyLabel, fn) {
  if (!btn) {
    return fn();
  }
  const origText = btn.textContent;
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
  btn.textContent = busyLabel;
  try {
    return await fn();
  } finally {
    btn.disabled = false;
    btn.removeAttribute("aria-busy");
    btn.textContent = origText;
  }
}

function showSection(viewName) {
  currentView = viewName;
  for (const btn of document.querySelectorAll("[data-nav]")) {
    const active = btn.getAttribute("data-nav") === viewName;
    btn.setAttribute("aria-current", active ? "page" : "false");
  }
  for (const sec of document.querySelectorAll("[data-view]")) {
    sec.classList.toggle("hidden", sec.getAttribute("data-view") !== viewName);
  }
}

function focusSection(viewName) {
  const section = document.querySelector(`[data-view="${viewName}"]`);
  if (!section) {
    return;
  }
  if (!section.hasAttribute("tabindex")) {
    section.setAttribute("tabindex", "-1");
  }
  section.focus({ preventScroll: false });
}

async function switchLang(lang) {
  msgBundle = await loadMessages(lang);
  applyTranslations(document, msgBundle);
  const toggleBtn = $("lang-toggle-btn");
  if (toggleBtn) {
    toggleBtn.textContent = lang === "hi" ? "Switch to English" : "Hindi (Draft)";
  }
  for (const k of Object.keys(triState)) {
    updateTriHintText(k, triState[k]);
  }
}

function fillQuickPreset(kind) {
  if (kind === "dual") {
    $("qc-dob").value = "1995-06-15";
    $("qc-residency").value = "ROR";
    $("qc-regime").value = "BOTH";
    $("qc-timeliness").value = "ORIGINAL";
    $("qc-salary").value = "1500000.00";
    $("qc-savings").value = "15000.00";
    $("qc-fd").value = "25000.00";
    $("qc-80c").value = "150000.00";
    $("qc-80d").value = "25000.00";
    $("qc-80ccd1b").value = "50000.00";
    $("qc-paid").value = "50000.00";
  } else if (kind === "belated") {
    fillQuickPreset("dual");
    $("qc-timeliness").value = "BELATED";
  } else if (kind === "scope") {
    fillQuickPreset("dual");
    $("qc-salary").value = "5075010.00";
    $("qc-regime").value = "NEW";
    $("qc-timeliness").value = "ORIGINAL";
    $("qc-80c").value = "0.00";
    $("qc-80d").value = "0.00";
    $("qc-80ccd1b").value = "0.00";
    $("qc-paid").value = "";
  }
}

async function runQuickCalculator(ev) {
  ev.preventDefault();
  const outEl = $("qc-result");
  const btn = $("qc-submit-btn");
  await withBusy(btn, "Calculating...", async () => {
    try {
      const ri = buildQuickCalcPayload({
        dob: $("qc-dob").value,
        residency: $("qc-residency").value,
        regime: $("qc-regime").value,
        timeliness: $("qc-timeliness").value,
        salary: $("qc-salary").value,
        savings: $("qc-savings").value,
        fd: $("qc-fd").value,
        ded80c: $("qc-80c").value,
        ded80d: $("qc-80d").value,
        ded80ccd1b: $("qc-80ccd1b").value,
        taxes_paid: $("qc-paid").value,
      });
      const resp = await api.request("POST", "/api/v1/compute", { body: { ici: ri, include_workings: true } });
      const extracted = extractAssemblerSummary(resp.data);
      renderComputeResult(outEl, extracted.apiResult, extracted.assembler, msgBundle, { showDetailed: true });
    } catch (err) {
      renderErrorBox(outEl, err.message);
    }
    outEl.scrollIntoView({ behavior: "auto", block: "nearest" });
  });
}

function updateEmployerRemoveButtons() {
  const rows = Array.from(document.querySelectorAll(".wiz-emp-row"));
  const disabled = rows.length <= 1;
  for (const row of rows) {
    const btn = row.querySelector("button");
    if (btn) {
      btn.disabled = disabled;
      btn.setAttribute("aria-disabled", String(disabled));
    }
  }
}
let dynRowSeq = 0;

function makeEmployerRow(data = { gross: "1200000.00", basic: "600000.00", hra: "0.00", rent: "0.00", pt: "0.00", nps2: "0.00", metro: false }) {
  const rowSeq = ++dynRowSeq;
  const row = document.createElement("div");
  row.className = "sub-item wiz-emp-row";
  const grid = document.createElement("div");
  grid.className = "grid-2";

  const fields = [
    ["Gross Salary", "emp-gross", data.gross],
    ["Basic + DA", "emp-basic", data.basic],
    ["HRA Received", "emp-hra", data.hra],
    ["Rent Paid", "emp-rent", data.rent],
    ["Professional Tax", "emp-pt", data.pt],
    ["Employer NPS 80CCD(2)", "emp-nps2", data.nps2],
  ];
  for (const [lbl, cls, val] of fields) {
    const f = document.createElement("div");
    f.className = "field";
    const fid = `wiz-emp-${rowSeq}-${cls}`;
    const l = document.createElement("label");
    l.htmlFor = fid;
    l.textContent = lbl;
    const inp = document.createElement("input");
    inp.id = fid;
    inp.type = "text";
    inp.className = cls;
    inp.value = val;
    f.append(l, inp);
    grid.appendChild(f);
  }
  const chkLbl = document.createElement("label");
  chkLbl.className = "checkbox-label";
  const chk = document.createElement("input");
  chk.type = "checkbox";
  chk.className = "emp-metro";
  chk.checked = Boolean(data.metro);
  const span = document.createElement("span");
  span.textContent = "Metro city (50% HRA cap)";
  chkLbl.append(chk, span);

  const rmBtn = document.createElement("button");
  rmBtn.type = "button";
  rmBtn.className = "btn btn-secondary";
  rmBtn.textContent = "Remove Employer";
  rmBtn.addEventListener("click", () => {
    if (document.querySelectorAll(".wiz-emp-row").length > 1) {
      row.remove();
      updateEmployerRemoveButtons();
    }
  });

  row.append(grid, chkLbl, rmBtn);
  return row;
}

function makeHpRow(data = { type: "LET_OUT", rent: "100000.00", munTax: "0.00", interest: "420000.00" }) {
  const rowSeq = ++dynRowSeq;
  const row = document.createElement("div");
  row.className = "sub-item wiz-hp-row";
  const grid = document.createElement("div");
  grid.className = "grid-2";

  const tf = document.createElement("div");
  tf.className = "field";
  const tid = `wiz-hp-${rowSeq}-type`;
  const tl = document.createElement("label");
  tl.htmlFor = tid;
  tl.textContent = "Property Type";
  const sel = document.createElement("select");
  sel.id = tid;
  sel.className = "hp-type";
  for (const opt of ["SELF_OCCUPIED", "LET_OUT", "DEEMED_LET_OUT"]) {
    const o = document.createElement("option");
    o.value = opt;
    o.textContent = opt;
    if (opt === data.type) o.selected = true;
    sel.appendChild(o);
  }
  tf.append(tl, sel);
  grid.appendChild(tf);

  for (const [lbl, cls, val] of [
    ["Annual Rent Received", "hp-rent", data.rent],
    ["Municipal Taxes Paid", "hp-muntax", data.munTax],
    ["Home Loan Interest Paid", "hp-interest", data.interest],
  ]) {
    const f = document.createElement("div");
    f.className = "field";
    const fid = `wiz-hp-${rowSeq}-${cls}`;
    const l = document.createElement("label");
    l.htmlFor = fid;
    l.textContent = lbl;
    const inp = document.createElement("input");
    inp.id = fid;
    inp.type = "text";
    inp.className = cls;
    inp.value = val;
    f.append(l, inp);
    grid.appendChild(f);
  }

  const rmBtn = document.createElement("button");
  rmBtn.type = "button";
  rmBtn.className = "btn btn-secondary";
  rmBtn.textContent = "Remove Property";
  rmBtn.addEventListener("click", () => row.remove());

  row.append(grid, rmBtn);
  return row;
}

function buildWizardPayload() {
  const empRows = [];
  let idx = 1;
  let hasSalEx = false;
  let hasNps2 = false;
  for (const rowEl of document.querySelectorAll(".wiz-emp-row")) {
    const gross = normalizeMoneyInput(rowEl.querySelector(".emp-gross").value);
    const basic = normalizeMoneyInput(rowEl.querySelector(".emp-basic").value);
    const hra = normalizeMoneyInput(rowEl.querySelector(".emp-hra").value);
    const rent = normalizeMoneyInput(rowEl.querySelector(".emp-rent").value);
    const pt = normalizeMoneyInput(rowEl.querySelector(".emp-pt").value);
    const nps2 = normalizeMoneyInput(rowEl.querySelector(".emp-nps2").value);
    const metro = Boolean(rowEl.querySelector(".emp-metro").checked);
    if ([gross, basic, hra, rent, pt, nps2].some((x) => x === null)) {
      throw new Error("Invalid money amount in salary schedule.");
    }
    if (hra !== "0.00" || pt !== "0.00") hasSalEx = true;
    if (nps2 !== "0.00") hasNps2 = true;
    empRows.push({
      id: `EMPLOYER_${idx++}`,
      gross_salary_before_standard_deduction: gross,
      basic_plus_da: basic,
      hra_received: hra,
      rent_paid: rent,
      metro_city: metro,
      professional_tax: pt,
      employer_nps_80ccd2: nps2,
    });
  }

  const hpRows = [];
  let hpIdx = 1;
  for (const hpEl of document.querySelectorAll(".wiz-hp-row")) {
    const rent = normalizeMoneyInput(hpEl.querySelector(".hp-rent").value);
    const mt = normalizeMoneyInput(hpEl.querySelector(".hp-muntax").value);
    const intr = normalizeMoneyInput(hpEl.querySelector(".hp-interest").value);
    if ([rent, mt, intr].some((x) => x === null)) {
      throw new Error("Invalid money amount in house property schedule.");
    }
    hpRows.push({
      property_id: `HP_${hpIdx++}`,
      type: hpEl.querySelector(".hp-type").value,
      ownership_share_percent: "100",
      rent_received_or_receivable: rent,
      municipal_value: "0.00",
      fair_rent: "0.00",
      standard_rent: "0.00",
      vacancy_months: 0,
      municipal_taxes_paid: mt,
      unrealised_rent: "0.00",
      arrears_received: "0.00",
      interest_paid_current_year: intr,
      pre_construction_interest_total: "0.00",
      construction_year_end: "2023-24",
    });
  }

  const sav = normalizeMoneyInput($("wiz-savings").value);
  const fd = normalizeMoneyInput($("wiz-fd").value);
  const div = normalizeMoneyInput($("wiz-dividends").value);
  const fp = normalizeMoneyInput($("wiz-family-pension").value);
  const c80 = normalizeMoneyInput($("wiz-80c").value);
  const d80 = normalizeMoneyInput($("wiz-80d").value);
  const nps1b = normalizeMoneyInput($("wiz-80ccd1b").value);
  const tds = normalizeMoneyInput($("wiz-tds").value);
  if ([sav, fd, div, fp, c80, d80, nps1b, tds].some((x) => x === null)) {
    throw new Error("Invalid money value in wizard inputs.");
  }

  const tri = triStateToWizardFlags(triState);
  const dedComplete = tri.deductionInventoryComplete;
  const screening = {};
  for (const k of BASE_SCREENING_KEYS) screening[k] = false;
  screening.house_property_income = hpRows.length > 0;
  screening.family_pension = fp !== "0.00";
  screening.salary_exemptions_or_professional_tax = hasSalEx;
  screening.employer_nps_deduction = hasNps2;
  screening.capital_gains = tri.capitalGains;
  screening.company_director = tri.companyDirector;
  screening.other_unmodelled_income_or_deduction = tri.otherUnmodelled;

  return {
    return_input_version: "1.0",
    period: { act: "ITA_1961", income_fy: "2025-26", assessment_year: "2026-27", tax_year: null },
    taxpayer: { type: "INDIVIDUAL", residency: $("wiz-residency").value, dob: $("wiz-dob").value },
    regime: $("wiz-regime").value,
    filing: { return_type: $("wiz-timeliness").value, filing_date: null, due_date: null },
    salary_by_employer: empRows,
    interest: { eligible_savings: sav, eligible_bank_fd: fd, nonqualifying_deposit: "0.00" },
    house_properties: hpRows,
    other_sources: {
      interest_savings: sav,
      interest_deposits: fd,
      interest_refund: "0.00",
      dividends: div,
      family_pension: fp,
      gifts_non_relative_total: "0.00",
      winnings: "0.00",
    },
    deductions: {
      "80C": dedComplete ? c80 : null,
      "80D": dedComplete ? d80 : null,
      "80CCD_1B": dedComplete ? nps1b : null,
    },
    exempt_income_for_rate: { agricultural: "0.00" },
    credits: { tds, tcs: "0.00", advance_tax: "0.00", self_assessment_tax: "0.00" },
    fact_status: {
      salary: "CONFIRMED",
      interest: "CONFIRMED",
      house_property: "CONFIRMED",
      other_sources: "CONFIRMED",
      deductions: tri.deductionsFactStatus,
      credits: "CONFIRMED",
    },
    completeness: {
      income_completeness: tri.incomeCompleteness,
      deduction_inventory_complete: dedComplete,
    },
    screening,
  };
}

async function saveAndRunWizard() {
  const outEl = $("wiz-result");
  const btn = $("wiz-run-btn");
  await withBusy(btn, "Saving & Calculating...", async () => {
    try {
      const ri = buildWizardPayload();
      if (api.token) {
        if (!activeReturnId) {
          const ret = await api.request("POST", "/api/v1/returns", { idempotent: true, body: { period: "AY2026-27", regime_pref: "COMPARE", label: "Wizard Return" } });
          activeReturnId = ret.data.id;
          activeReturnVersion = ret.data.version || 1;
          activeInputsVersion = 1;
        }
        const putR = await api.request("PUT", `/api/v1/returns/${activeReturnId}/income-inputs`, { ifMatch: activeInputsVersion, body: { ici: ri } });
        activeInputsVersion = putR.data.version;
        const runR = await api.request("POST", `/api/v1/returns/${activeReturnId}/compute`, { idempotent: true, body: { include_workings: true } });
        activeRunId = runR.data.id;
        $("wiz-return-status").textContent = `Saved Return ${activeReturnId} (v${activeInputsVersion}) | Run ${activeRunId} | Status: ${runR.data.status}`;
        $("wiz-export-row").classList.remove("hidden");
        $("wiz-archive-btn").classList.remove("hidden");
        const ex = extractAssemblerSummary(runR.data.result);
        renderComputeResult(outEl, ex.apiResult, ex.assembler, msgBundle, { showDetailed: true });
        await Promise.all([refreshDocuments(), refreshRunHistory()]);
      } else {
        activeRunId = null;
        $("wiz-export-row").classList.add("hidden");
        const resp = await api.request("POST", "/api/v1/compute", { body: { ici: ri, include_workings: true } });
        $("wiz-return-status").textContent = "Computed in stateless draft mode (sign in to persist return history).";
        const ex = extractAssemblerSummary(resp.data);
        renderComputeResult(outEl, ex.apiResult, ex.assembler, msgBundle, { showDetailed: true });
      }
    } catch (err) {
      renderErrorBox(outEl, err.message);
    }
    outEl.scrollIntoView({ behavior: "auto", block: "nearest" });
  });
}

function clearUserScopedUi() {
  activeReturnId = null;
  activeReturnVersion = 1;
  activeRunId = null;
  activeInputsVersion = 1;
  pendingImportPreview = null;
  docRowsByType = new Map();
  const textResetIds = ["ca-quote-msg", "priv-action-msg", "admin-action-msg", "docs-msg", "wiz-export-msg", "totp-secret-msg", "sec-action-msg"];
  for (const id of textResetIds) {
    const node = $(id);
    if (node) node.textContent = "";
  }
  const cancelInp = $("priv-cancel-id");
  if (cancelInp) cancelInp.value = "";
  for (const pwdId of ["login-email", "login-password", "login-totp", "reg-password", "pw-cur", "pw-new", "totp-verify-code"]) {
    const inp = $(pwdId);
    if (inp) inp.value = "";
  }
  const savedHost = $("wiz-saved-returns-host");
  if (savedHost) savedHost.replaceChildren();
  const runsHost = $("wiz-runs-host");
  if (runsHost) runsHost.replaceChildren();
  const archBtn = $("wiz-archive-btn");
  if (archBtn) archBtn.classList.add("hidden");
  const archConfBtn = $("wiz-archive-confirm-btn");
  if (archConfBtn) archConfBtn.classList.add("hidden");
  const expRow = $("wiz-export-row");
  if (expRow) expRow.classList.add("hidden");
  const docsHost = $("docs-list-host");
  if (docsHost) docsHost.replaceChildren();
  const impHost = $("imp-preview-host");
  if (impHost) impHost.replaceChildren();
  const cBtn = $("imp-confirm-btn");
  if (cBtn) cBtn.classList.add("hidden");
  const dBtn = $("imp-clear-btn");
  if (dBtn) dBtn.classList.add("hidden");
  const metHost = $("admin-metrics-host");
  if (metHost) metHost.replaceChildren();
  const histHost = $("admin-history-host");
  if (histHost) histHost.replaceChildren();
  const admStatus = $("admin-status");
  if (admStatus) admStatus.textContent = "Sign in as a PLATFORM_OPS operator to access live metrics and pricing controls.";
  const qHost = $("ca-quotes-host");
  if (qHost) {
    qHost.replaceChildren();
    const h = document.createElement("h3");
    h.textContent = "My Credit Balance & Immutable Quote History";
    const p = document.createElement("p");
    p.className = "mono";
    p.textContent = "Sign in under Sign In & Account to view credits and save CA Assist quotes. Historical quotes never change when admin updates pricing versions.";
    qHost.append(h, p);
  }
}

async function refreshAccountAndPrivacy() {
  if (refreshInFlight) {
    return refreshInFlight;
  }
  const pill = $("session-pill");
  const privOut = $("privacy-status");
  if (!api.token) {
    pill.textContent = "Anonymous Session";
    if (!activeReturnId) {
      $("wiz-return-status").textContent = "Draft ready (sign in to persist return versions)";
    }
    privOut.textContent = "Sign in or register under Sign In & Account to view live DPDP consents, exports, erasure controls, and audit verification.";
    return;
  }
  refreshInFlight = (async () => {
    try {
      const [me, cons] = await Promise.all([
        api.request("GET", "/api/v1/me"),
        api.request("GET", "/api/v1/consents"),
      ]);
      pill.textContent = `Signed in: ${me.data.email} (${me.data.tenant.role})`;
      if (!activeReturnId) {
        $("wiz-return-status").textContent = "Signed in - inputs save as versioned returns when you run.";
      }
      let audData = null;
      if (["INDIVIDUAL", "FIRM_OWNER", "FIRM_ADMIN"].includes(me.data.tenant.role)) {
        try {
          const aud = await api.request("GET", "/api/v1/audit-events/verify");
          audData = aud.data;
        } catch (audErr) {
          if (audErr.status === 403) {
            audData = { ok: false, checked: 0, head_hash: `not_permitted_for_${me.data.tenant.role}` };
          } else {
            throw audErr;
          }
        }
      } else {
        audData = { ok: false, checked: 0, head_hash: `not_permitted_for_${me.data.tenant.role}` };
      }
      renderPrivacyStatus(privOut, me.data, cons.data, audData);
    } catch (err) {
      pill.textContent = "Session expired";
      renderErrorBox(privOut, err.message);
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

function updateTriHintText(targetKey, val) {
  const hintEl = $(`tri-hint-${targetKey}`);
  if (!hintEl) return;
  hintEl.classList.toggle("tri-hint-warn", val === "PATA_NAHI" || (targetKey === "ded_complete" && val === "NAHI"));
  const w = msgBundle?.wizard || {};
  if (targetKey === "ded_complete") {
    hintEl.textContent = val === "HAAN"
      ? (w.tri_hint_ded_haan || "Haan: entered amounts used as confirmed (never silently changed).")
      : val === "NAHI"
        ? (w.tri_hint_ded_nahi || "Nahi: deduction_inventory_complete=false & fact_status.deductions=UNKNOWN (never silently zeroed).")
        : (w.tri_hint_ded_pata || "Pata nahi: deduction_inventory_complete=false & fact_status.deductions=UNKNOWN (never silently zeroed).");
  } else {
    hintEl.textContent = val === "HAAN"
      ? (w.tri_hint_oth_haan || "Haan: flagged true - engine will apply scope block if outside starter ITR-1 draft.")
      : val === "NAHI"
        ? (w.tri_hint_oth_nahi || "Nahi: not reported for starter draft.")
        : (w.tri_hint_oth_pata || "Pata nahi: income_completeness marked UNKNOWN - please verify AIS / 26AS before finalizing.");
  }
}

function setTriChoice(targetKey, val) {
  triState[targetKey] = val;
  for (const btn of document.querySelectorAll(`.tri-btn[data-tri-target="${targetKey}"]`)) {
    btn.setAttribute("aria-pressed", btn.getAttribute("data-val") === val ? "true" : "false");
  }
  updateTriHintText(targetKey, val);
}

async function runWhatIf() {
  const outEl = $("wi-result");
  const btn = $("wi-run-btn");
  await withBusy(btn, "Simulating...", async () => {
    try {
      const baseRi = buildQuickCalcPayload({
        dob: $("qc-dob").value,
        residency: $("qc-residency").value,
        regime: $("qc-regime").value,
        timeliness: $("qc-timeliness").value,
        salary: $("qc-salary").value,
        savings: $("qc-savings").value,
        fd: $("qc-fd").value,
        ded80c: $("qc-80c").value,
        ded80d: $("qc-80d").value,
        ded80ccd1b: $("qc-80ccd1b").value,
        taxes_paid: $("qc-paid").value,
      });
      const candRi = buildQuickCalcPayload({
        dob: $("qc-dob").value,
        residency: $("qc-residency").value,
        regime: $("qc-regime").value,
        timeliness: $("qc-timeliness").value,
        salary: $("qc-salary").value,
        savings: $("qc-savings").value,
        fd: $("qc-fd").value,
        ded80c: addMoneyStringsBigInt($("qc-80c").value, $("wi-extra-80c").value),
        ded80d: $("qc-80d").value,
        ded80ccd1b: addMoneyStringsBigInt($("qc-80ccd1b").value, $("wi-extra-nps").value),
        taxes_paid: $("qc-paid").value,
      });
      const [baseResp, candResp] = await Promise.all([
        api.request("POST", "/api/v1/compute", { body: { ici: baseRi, include_workings: false } }),
        api.request("POST", "/api/v1/compute", { body: { ici: candRi, include_workings: false } }),
      ]);
      const baseEx = extractAssemblerSummary(baseResp.data);
      const candEx = extractAssemblerSummary(candResp.data);
      renderWhatIfResult(outEl, baseEx?.assembler, candEx?.assembler, $("qc-timeliness").value);
    } catch (err) {
      renderErrorBox(outEl, err.message);
    }
  });
}

async function refreshPricingAndQuotes() {
  const feeEl = $("ca-fee-summary");
  try {
    const pr = await api.request("GET", "/api/v1/pricing/current");
    const d = pr.data;
    if (feeEl) {
      feeEl.textContent = `v${d.version}: CA Rs ${d.ca_fee} + Platform Rs ${d.platform_fee} - eligible credit (AI fee: Rs ${d.ai_agent_fee})`;
    }
  } catch {
    if (feeEl) feeEl.textContent = "CA fee + platform fee - eligible credit (live pricing unavailable)";
  }
  const host = $("ca-quotes-host");
  if (!host) return;
  if (!api.token) return;
  try {
    const qr = await api.request("GET", "/api/v1/ca-assist/quotes");
    renderQuotesList(host, qr.data);
  } catch (err) {
    renderErrorBox(host, err.message);
  }
}

async function submitCaAssistQuote(action) {
  const msgEl = $("ca-quote-msg");
  if (!api.token) {
    msgEl.textContent = "Sign in under Sign In & Account to save a CA Assist quote (declining always costs Rs 0.00).";
    return;
  }
  const btn = action === "ACCEPT" ? $("ca-accept-btn") : $("ca-decline-btn");
  await withBusy(btn, "Saving...", async () => {
    try {
      const body = activeReturnId ? { action, return_id: activeReturnId } : { action };
      const r = await api.request("POST", "/api/v1/ca-assist/quotes", { idempotent: true, body });
      const q = r.data;
      msgEl.textContent = `Saved quote ${q.id} (${q.action}): net_payable=Rs ${q.net_payable}, ai_agent_fee=Rs ${q.ai_agent_fee}, live_payment=${String(q.live_payment_released)}.`;
      await refreshPricingAndQuotes();
    } catch (err) {
      msgEl.textContent = err.message;
    }
  });
}

async function loadSavedReturns() {
  const host = $("wiz-saved-returns-host");
  if (!host) return;
  if (!api.token) {
    host.textContent = "Sign in under Sign In & Account to view saved draft returns.";
    return;
  }
  try {
    const res = await api.request("GET", "/api/v1/returns?limit=25");
    renderSavedReturnsList(host, res.data.items || [], reopenSavedReturn);
  } catch (err) {
    renderErrorBox(host, err.message);
  }
}

async function refreshRunHistory() {
  const host = $("wiz-runs-host");
  if (!host || !api.token || !activeReturnId) return;
  try {
    const runsR = await api.request("GET", `/api/v1/returns/${activeReturnId}/results?limit=10`);
    renderRunHistoryList(host, runsR.data.items || [], downloadResultExport, msgBundle?.wizard?.runs_heading || "Compute Run History");
  } catch (err) {
    renderErrorBox(host, err.message);
  }
}

async function archiveActiveReturn() {
  if (!api.token || !activeReturnId) return;
  const statusEl = $("wiz-return-status");
  await withBusy($("wiz-archive-confirm-btn"), "Archiving...", async () => {
    try {
      await api.request("DELETE", `/api/v1/returns/${activeReturnId}`, { ifMatch: activeReturnVersion });
      const oldId = activeReturnId;
      activeReturnId = null;
      activeReturnVersion = 1;
      activeRunId = null;
      activeInputsVersion = 1;
      docRowsByType = new Map();
      $("wiz-export-row").classList.add("hidden");
      $("wiz-archive-btn").classList.add("hidden");
      $("wiz-archive-confirm-btn").classList.add("hidden");
      $("wiz-runs-host").replaceChildren();
      $("docs-list-host").replaceChildren();
      statusEl.textContent = `Archived return ${oldId}.`;
      await loadSavedReturns();
    } catch (err) {
      renderErrorBox($("wiz-saved-returns-host"), err.message);
    }
  });
}

async function reopenSavedReturn(retId) {
  const statusEl = $("wiz-return-status");
  try {
    const [retR, inpR, runsR] = await Promise.all([
      api.request("GET", `/api/v1/returns/${retId}`),
      api.request("GET", `/api/v1/returns/${retId}/income-inputs`),
      api.request("GET", `/api/v1/returns/${retId}/results?limit=10`),
    ]);
    activeReturnId = retId;
    activeReturnVersion = retR.data.version;
    activeInputsVersion = inpR.data.version;
    const ici = inpR.data.ici || {};
    const emp0 = (ici.salary_by_employer || [])[0] || {};
    const firstRow = document.querySelector(".wiz-emp-row");
    if (firstRow) {
      if (emp0.gross_salary_before_standard_deduction != null) firstRow.querySelector(".emp-gross").value = emp0.gross_salary_before_standard_deduction;
      if (emp0.basic_plus_da != null) firstRow.querySelector(".emp-basic").value = emp0.basic_plus_da;
      if (emp0.hra_received != null) firstRow.querySelector(".emp-hra").value = emp0.hra_received;
      if (emp0.rent_paid != null) firstRow.querySelector(".emp-rent").value = emp0.rent_paid;
      if (emp0.professional_tax != null) firstRow.querySelector(".emp-pt").value = emp0.professional_tax;
      if (emp0.employer_nps_80ccd2 != null) firstRow.querySelector(".emp-nps2").value = emp0.employer_nps_80ccd2;
    }
    if (ici.interest?.eligible_savings != null) $("wiz-savings").value = ici.interest.eligible_savings;
    if (ici.interest?.eligible_bank_fd != null) $("wiz-fd").value = ici.interest.eligible_bank_fd;
    if (ici.credits?.tds != null) $("wiz-tds").value = ici.credits.tds;
    if (ici.completeness?.deduction_inventory_complete === false) {
      setTriChoice("ded_complete", "PATA_NAHI");
    } else {
      setTriChoice("ded_complete", "HAAN");
      if (ici.deductions?.["80C"] != null) $("wiz-80c").value = ici.deductions["80C"];
      if (ici.deductions?.["80D"] != null) $("wiz-80d").value = ici.deductions["80D"];
      if (ici.deductions?.["80CCD_1B"] != null) $("wiz-80ccd1b").value = ici.deductions["80CCD_1B"];
    }
    setTriChoice("capital_gains", ici.screening?.capital_gains ? "HAAN" : (ici.completeness?.income_completeness === "UNKNOWN" ? "PATA_NAHI" : "NAHI"));
    setTriChoice("company_director", ici.screening?.company_director ? "HAAN" : "NAHI");
    setTriChoice("other_unmodelled", ici.screening?.other_unmodelled_income_or_deduction ? "HAAN" : "NAHI");

    const runs = runsR.data.items || [];
    if (runs.length > 0) {
      activeRunId = runs[0].id;
      $("wiz-export-row").classList.remove("hidden");
    } else {
      activeRunId = null;
      $("wiz-export-row").classList.add("hidden");
    }
    $("wiz-archive-btn").classList.remove("hidden");
    $("wiz-archive-confirm-btn").classList.add("hidden");
    renderRunHistoryList($("wiz-runs-host"), runs, downloadResultExport, msgBundle?.wizard?.runs_heading || "Compute Run History");
    statusEl.textContent = `Reopened Return ${activeReturnId} (return v${activeReturnVersion} | inputs v${activeInputsVersion}${activeRunId ? ` | latest run ${activeRunId}` : ""})`;
    await refreshDocuments();
  } catch (err) {
    renderErrorBox($("wiz-saved-returns-host"), err.message);
  }
}

async function refreshDocuments() {
  const host = $("docs-list-host");
  if (!host || !api.token || !activeReturnId) return;
  try {
    const res = await api.request("GET", `/api/v1/returns/${activeReturnId}/documents`);
    docRowsByType = new Map();
    for (const d of res.data.items || []) {
      docRowsByType.set(d.doc_type, d);
    }
    renderDocumentsList(host, res.data.items || []);
  } catch (err) {
    renderErrorBox(host, err.message);
  }
}

async function saveDocumentChecklistItem() {
  const msgEl = $("docs-msg");
  if (!api.token) {
    msgEl.textContent = "Sign in under Sign In & Account first to persist document checklist metadata.";
    return;
  }
  await withBusy($("docs-save-btn"), "Saving...", async () => {
    try {
      if (!activeReturnId) {
        const ret = await api.request("POST", "/api/v1/returns", { idempotent: true, body: { period: "AY2026-27", regime_pref: "COMPARE", label: "Wizard Return" } });
        activeReturnId = ret.data.id;
        activeReturnVersion = ret.data.version || 1;
        activeInputsVersion = 1;
        $("wiz-archive-btn").classList.remove("hidden");
      }
      const docType = $("docs-type").value;
      const status = $("docs-status").value;
      const fname = $("docs-fname").value.trim();
      const existing = docRowsByType.get(docType);
      if (existing) {
        const patch = { status };
        if (fname) patch.file_name = fname;
        await api.request("PATCH", `/api/v1/documents/${existing.id}`, { ifMatch: existing.version, body: patch });
        msgEl.textContent = `Updated ${docType} -> ${status} (metadata only).`;
      } else {
        const body = { doc_type: docType, status };
        if (fname) body.file_name = fname;
        await api.request("POST", `/api/v1/returns/${activeReturnId}/documents`, { idempotent: true, body });
        msgEl.textContent = `Recorded ${docType} -> ${status} (metadata only).`;
      }
      await refreshDocuments();
    } catch (err) {
      msgEl.textContent = err.message;
    }
  });
}

async function downloadResultExport(fmt, overrideRunId = null) {
  const msgEl = $("wiz-export-msg");
  const targetRunId = overrideRunId || activeRunId;
  if (!api.token || !activeReturnId || !targetRunId) {
    msgEl.textContent = "Sign in and run the Guided Wizard first to export a saved compute run.";
    return;
  }
  const btn = overrideRunId ? null : (fmt === "html" ? $("wiz-export-html-btn") : $("wiz-export-json-btn"));
  await withBusy(btn, "Exporting...", async () => {
    try {
      const path = `/api/v1/returns/${activeReturnId}/results/${targetRunId}/export?format=${fmt}`;
      const dl = await api.downloadBlob(path);
      const url = URL.createObjectURL(dl.blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `taxdesk_result_${targetRunId}.${fmt}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      msgEl.textContent = `Exported ${fmt.toUpperCase()} worksheet (${targetRunId}, DRAFT_UNAPPROVED).`;
    } catch (err) {
      msgEl.textContent = err.message;
    }
  });
}

function discardImportPreview() {
  pendingImportPreview = null;
  $("imp-preview-host").replaceChildren();
  $("imp-confirm-btn").classList.add("hidden");
  $("imp-clear-btn").classList.add("hidden");
}

function runImportPreview() {
  const host = $("imp-preview-host");
  try {
    const raw = $("imp-text").value;
    const fInput = $("imp-file");
    const fname = fInput?.files?.[0]?.name || "pasted_input";
    const preview = parseImportPreview(raw, fname);
    pendingImportPreview = preview;
    renderImportPreview(host, preview);
    $("imp-confirm-btn").classList.remove("hidden");
    $("imp-clear-btn").classList.remove("hidden");
  } catch (err) {
    pendingImportPreview = null;
    $("imp-confirm-btn").classList.add("hidden");
    $("imp-clear-btn").classList.add("hidden");
    renderErrorBox(host, err.message);
  }
}

function confirmApplyImportPreview() {
  if (!pendingImportPreview) return;
  const firstEmp = document.querySelector(".wiz-emp-row");
  const empMap = {
    gross_salary: ".emp-gross",
    basic_plus_da: ".emp-basic",
    hra_received: ".emp-hra",
    rent_paid: ".emp-rent",
    professional_tax: ".emp-pt",
    employer_nps_80ccd2: ".emp-nps2",
  };
  const topMap = {
    tds: "wiz-tds",
    savings_interest: "wiz-savings",
    fd_interest: "wiz-fd",
  };
  for (const f of pendingImportPreview.fields) {
    if (empMap[f.key] && firstEmp) {
      firstEmp.querySelector(empMap[f.key]).value = f.value;
    } else if (topMap[f.key] && $(topMap[f.key])) {
      $(topMap[f.key]).value = f.value;
    }
  }
  const appliedCount = pendingImportPreview.fields.length;
  discardImportPreview();
  const note = document.createElement("p");
  note.className = "mono";
  note.textContent = `Applied ${appliedCount} reviewed field(s) to wizard inputs (still DRAFT - verify before running).`;
  $("imp-preview-host").appendChild(note);
}

async function refreshAdminOps() {
  const statusEl = $("admin-status");
  const metHost = $("admin-metrics-host");
  const histHost = $("admin-history-host");
  if (!api.token) {
    statusEl.textContent = "Sign in as a PLATFORM_OPS operator to access live metrics and pricing controls.";
    return;
  }
  try {
    const [m, pvs, refs] = await Promise.all([
      api.request("GET", "/api/v1/ops/metrics"),
      api.request("GET", "/api/v1/ops/pricing-versions"),
      api.request("GET", "/api/v1/ops/refunds"),
    ]);
    statusEl.textContent = "PLATFORM_OPS connected - live aggregate metrics loaded (zero PII).";
    renderAdminMetrics(metHost, m.data);
    renderAdminHistory(histHost, pvs.data, refs.data);
  } catch (err) {
    statusEl.textContent = "Operator access required (PLATFORM_OPS).";
    renderErrorBox(metHost, err.message);
  }
}

async function init() {
  await switchLang("en");

  for (const btn of document.querySelectorAll("[data-nav]")) {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-nav");
      showSection(target);
      focusSection(target);
      if (target === "privacy") {
        refreshAccountAndPrivacy();
      } else if (nav === "pricing") {
        refreshPricingAndQuotes();
      } else if (nav === "admin") {
        refreshAdminOps();
      }
    });
  }

  for (const tbtn of document.querySelectorAll(".tri-btn")) {
    tbtn.addEventListener("click", () => {
      setTriChoice(tbtn.getAttribute("data-tri-target"), tbtn.getAttribute("data-val"));
    });
  }

  $("wi-run-btn").addEventListener("click", runWhatIf);
  $("ca-accept-btn").addEventListener("click", () => submitCaAssistQuote("ACCEPT"));
  $("ca-decline-btn").addEventListener("click", () => submitCaAssistQuote("DECLINE"));
  $("admin-refresh-btn").addEventListener("click", refreshAdminOps);
  $("admin-pricing-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("admin-action-msg");
    await withBusy($("adm-pv-submit"), "Publishing...", async () => {
      try {
        const res = await api.request("POST", "/api/v1/ops/pricing-versions", {
          idempotent: true,
          body: {
            ca_fee: $("adm-ca-fee").value.trim(),
            platform_fee: $("adm-plat-fee").value.trim(),
            note: $("adm-pv-note").value.trim() || "Revision",
          },
        });
        msg.textContent = `Published pricing v${res.data.version} (AI fee locked Rs 0.00).`;
        await refreshAdminOps();
      } catch (err) {
        msg.textContent = err.message;
      }
    });
  });
  $("admin-credit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("admin-action-msg");
    await withBusy($("adm-cr-submit"), "Granting...", async () => {
      try {
        const res = await api.request("POST", "/api/v1/ops/credits", {
          idempotent: true,
          body: {
            user_id: $("adm-cr-uid").value.trim(),
            amount: $("adm-cr-amt").value.trim(),
            reason: $("adm-cr-rsn").value.trim(),
          },
        });
        msg.textContent = `Granted Rs ${res.data.amount}; new balance Rs ${res.data.balance}.`;
      } catch (err) {
        msg.textContent = err.message;
      }
    });
  });
  $("admin-refund-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("admin-action-msg");
    await withBusy($("adm-rf-submit"), "Recording...", async () => {
      try {
        const res = await api.request("POST", "/api/v1/ops/refunds", {
          idempotent: true,
          body: {
            quote_id: $("adm-rf-qid").value.trim(),
            amount: $("adm-rf-amt").value.trim(),
            reason: $("adm-rf-rsn").value.trim(),
          },
        });
        msg.textContent = `Refund ${res.data.id} recorded (Rs ${res.data.amount}; remaining Rs ${res.data.remaining_refundable}).`;
        await refreshAdminOps();
      } catch (err) {
        msg.textContent = err.message;
      }
    });
  });

  $("lang-toggle-btn").addEventListener("click", () => {
    switchLang(getLang() === "en" ? "hi" : "en");
  });

  $("qc-form").addEventListener("submit", runQuickCalculator);
  $("preset-dual-btn").addEventListener("click", () => fillQuickPreset("dual"));
  $("preset-belated-btn").addEventListener("click", () => fillQuickPreset("belated"));
  $("preset-scope-btn").addEventListener("click", () => fillQuickPreset("scope"));

  $("wiz-employers").appendChild(makeEmployerRow());
  updateEmployerRemoveButtons();
  $("wiz-add-emp-btn").addEventListener("click", () => {
    $("wiz-employers").appendChild(makeEmployerRow({ gross: "250000.00", basic: "120000.00", hra: "0.00", rent: "0.00", pt: "0.00", nps2: "0.00", metro: false }));
    updateEmployerRemoveButtons();
  });
  $("wiz-add-hp-btn").addEventListener("click", () => {
    $("wiz-hps").appendChild(makeHpRow());
  });
  $("wiz-run-btn").addEventListener("click", saveAndRunWizard);
  $("wiz-load-returns-btn").addEventListener("click", loadSavedReturns);
  $("wiz-archive-btn").addEventListener("click", () => {
    $("wiz-archive-confirm-btn").classList.remove("hidden");
  });
  $("wiz-archive-confirm-btn").addEventListener("click", archiveActiveReturn);
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      const conf = $("wiz-archive-confirm-btn");
      if (conf && !conf.classList.contains("hidden")) {
        conf.classList.add("hidden");
      }
    }
  });
  $("totp-enroll-btn").addEventListener("click", async () => {
    const secMsg = $("sec-action-msg");
    const uriEl = $("totp-secret-msg");
    if (!api.token) {
      secMsg.textContent = "Sign in first to enroll TOTP 2FA.";
      return;
    }
    await withBusy($("totp-enroll-btn"), "Enrolling...", async () => {
      try {
        const res = await api.request("POST", "/api/v1/auth/totp/enroll");
        uriEl.textContent = res.data.otpauth_uri;
        secMsg.textContent = "TOTP secret generated - enter 6-digit code and click Verify & Enable.";
      } catch (err) {
        secMsg.textContent = err.message;
      }
    });
  });
  $("totp-verify-btn").addEventListener("click", async () => {
    const secMsg = $("sec-action-msg");
    if (!api.token) {
      secMsg.textContent = "Sign in first to verify TOTP.";
      return;
    }
    await withBusy($("totp-verify-btn"), "Verifying...", async () => {
      try {
        await api.request("POST", "/api/v1/auth/totp/verify", { body: { code: $("totp-verify-code").value.trim() } });
        $("totp-secret-msg").textContent = "";
        secMsg.textContent = "TOTP 2FA enabled on your account.";
        await refreshAccountAndPrivacy();
      } catch (err) {
        secMsg.textContent = err.message;
      }
    });
  });
  $("pw-change-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const secMsg = $("sec-action-msg");
    if (!api.token) {
      secMsg.textContent = "Sign in first to change password.";
      return;
    }
    await withBusy($("pw-change-btn"), "Updating...", async () => {
      try {
        await api.request("POST", "/api/v1/auth/password/change", {
          body: { current_password: $("pw-cur").value, new_password: $("pw-new").value },
        });
        $("pw-cur").value = "";
        $("pw-new").value = "";
        secMsg.textContent = "Password changed; other sessions revoked.";
      } catch (err) {
        secMsg.textContent = err.message;
      }
    });
  });
  $("imp-file").addEventListener("change", (ev) => {
    const f = ev.target?.files?.[0];
    if (!f) return;
    if (f.size > 65536) {
      renderErrorBox($("imp-preview-host"), "Selected file exceeds 64 KiB safety limit.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      $("imp-text").value = String(reader.result || "");
      runImportPreview();
    };
    reader.onerror = () => renderErrorBox($("imp-preview-host"), "Could not read selected file.");
    reader.readAsText(f, "utf-8");
  });
  $("imp-preview-btn").addEventListener("click", runImportPreview);
  $("imp-confirm-btn").addEventListener("click", confirmApplyImportPreview);
  $("imp-clear-btn").addEventListener("click", discardImportPreview);
  $("docs-save-btn").addEventListener("click", saveDocumentChecklistItem);
  $("wiz-export-html-btn").addEventListener("click", () => downloadResultExport("html"));
  $("wiz-export-json-btn").addEventListener("click", () => downloadResultExport("json"));

  $("auth-reg-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("auth-msg");
    await withBusy($("reg-submit-btn"), "Creating Account...", async () => {
      try {
        if (!$("reg-consent-check").checked) {
          throw new Error("Please accept the DPDP privacy notice to register.");
        }
        const res = await api.request("POST", "/api/v1/auth/register", {
          body: {
            email: $("reg-email").value.trim(),
            password: $("reg-password").value,
            display_name: $("reg-name").value.trim() || "TaxDesk User",
            accepts_notice_version: "2026-12-v1",
          },
        });
        api.setToken(res.data.access_token);
        clearUserScopedUi();
        msg.textContent = `Registered and signed into workspace ${res.data.tenant.id}.`;
        await refreshAccountAndPrivacy();
      } catch (err) {
        msg.textContent = err.message;
      }
    });
  });

  $("auth-login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("auth-msg");
    await withBusy($("login-submit-btn"), "Signing In...", async () => {
      try {
        const body = { email: $("login-email").value.trim(), password: $("login-password").value };
        const totp = $("login-totp").value.trim();
        if (totp) body.totp_code = totp;
        const res = await api.request("POST", "/api/v1/auth/login", { body });
        api.setToken(res.data.access_token);
        clearUserScopedUi();
        msg.textContent = `Signed into workspace ${res.data.tenant.id}.`;
        await refreshAccountAndPrivacy();
      } catch (err) {
        msg.textContent = err.message;
      }
    });
  });

  $("auth-logout-btn").addEventListener("click", async () => {
    if (!api.token) return;
    try {
      await api.request("POST", "/api/v1/auth/logout");
    } finally {
      api.setToken(null);
      clearUserScopedUi();
      $("auth-msg").textContent = "Signed out.";
      await refreshAccountAndPrivacy();
    }
  });

  $("priv-grant-btn").addEventListener("click", async () => {
    const msgEl = $("priv-action-msg");
    if (!api.token) {
      msgEl.textContent = "Sign in under Sign In & Account first to update consents.";
      return;
    }
    await withBusy($("priv-grant-btn"), "Updating...", async () => {
      try {
        await api.request("POST", "/api/v1/consents", { idempotent: true, body: { purpose: "PRODUCT_ANALYTICS", notice_version: "2026-12-v1" } });
        msgEl.textContent = "PRODUCT_ANALYTICS consent granted (Notice 2026-12-v1).";
        await refreshAccountAndPrivacy();
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
  });
  $("priv-withdraw-btn").addEventListener("click", async () => {
    const msgEl = $("priv-action-msg");
    if (!api.token) {
      msgEl.textContent = "Sign in under Sign In & Account first to update consents.";
      return;
    }
    await withBusy($("priv-withdraw-btn"), "Updating...", async () => {
      try {
        await api.request("POST", "/api/v1/consents/PRODUCT_ANALYTICS/withdraw", { idempotent: true });
        msgEl.textContent = "PRODUCT_ANALYTICS consent withdrawn.";
        await refreshAccountAndPrivacy();
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
  });
  $("priv-export-btn").addEventListener("click", async () => {
    const msgEl = $("priv-action-msg");
    if (!api.token) {
      msgEl.textContent = "Sign in under Sign In & Account first to request DPDP export.";
      return;
    }
    await withBusy($("priv-export-btn"), "Preparing Export...", async () => {
      try {
        const res = await api.request("POST", "/api/v1/me/export-requests", { idempotent: true, body: {} });
        msgEl.textContent = `Export Request ${res.data.id}: ${res.data.state}`;
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
  });
  $("priv-erasure-btn").addEventListener("click", async () => {
    const msgEl = $("priv-action-msg");
    if (!api.token) {
      msgEl.textContent = "Sign in under Sign In & Account first to request erasure.";
      return;
    }
    await withBusy($("priv-erasure-btn"), "Submitting Erasure...", async () => {
      try {
        const res = await api.request("POST", "/api/v1/me/erasure-requests", { idempotent: true, body: { confirm: true, reason: "User DPDP request" } });
        $("priv-cancel-id").value = res.data.id;
        msgEl.textContent = `Erasure Request ${res.data.id}: ${res.data.state} (runs after ${res.data.run_after})`;
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
  });
  $("priv-cancel-erasure-btn").addEventListener("click", async () => {
    const msgEl = $("priv-action-msg");
    const drqId = $("priv-cancel-id").value.trim();
    if (!api.token) {
      msgEl.textContent = "Sign in under Sign In & Account first to cancel erasure.";
      return;
    }
    if (!drqId) {
      msgEl.textContent = "Enter the erasure request ID (drq_...) to cancel.";
      return;
    }
    await withBusy($("priv-cancel-erasure-btn"), "Cancelling...", async () => {
      try {
        const res = await api.request("POST", `/api/v1/me/data-requests/${drqId}/cancel`, { idempotent: true });
        msgEl.textContent = `Erasure Request ${res.data.id}: ${res.data.state}`;
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
  });

  fillQuickPreset("dual");
  refreshPricingAndQuotes();
  showSection("calc");
}

init().catch((err) => {
  const errEl = $("qc-result");
  if (errEl) renderErrorBox(errEl, err.message);
});
