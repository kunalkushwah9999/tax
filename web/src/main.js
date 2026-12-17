/** Main UI controller wiring SC01..SC09, EN/HI switching, auth, guided wizard, and privacy actions. */

import { ApiClient } from "./api.js";
import { normalizeMoneyInput } from "./format.js";
import { applyTranslations, getLang, loadMessages } from "./i18n.js";
import { BASE_SCREENING_KEYS, buildQuickCalcPayload, extractAssemblerSummary } from "./payload.js";
import { renderComputeResult, renderErrorBox, renderPrivacyStatus } from "./render.js";

const api = new ApiClient();
let msgBundle = null;
let currentView = "calc";
let activeReturnId = null;
let activeInputsVersion = 1;
let refreshInFlight = null;
let dynamicControlSeq = 0;

const $ = (id) => document.getElementById(id);

function nextControlId(prefix) {
  dynamicControlSeq += 1;
  return `${prefix}-${dynamicControlSeq}`;
}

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

function makeEmployerRow(data = { gross: "1200000.00", basic: "600000.00", hra: "0.00", rent: "0.00", pt: "0.00", nps2: "0.00", metro: false }) {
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
    const l = document.createElement("label");
    l.textContent = lbl;
    const inp = document.createElement("input");
    const inputId = nextControlId(cls);
    inp.type = "text";
    inp.id = inputId;
    inp.className = cls;
    inp.value = val;
    l.htmlFor = inputId;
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
  const row = document.createElement("div");
  row.className = "sub-item wiz-hp-row";
  const grid = document.createElement("div");
  grid.className = "grid-2";

  const tf = document.createElement("div");
  tf.className = "field";
  const tl = document.createElement("label");
  tl.textContent = "Property Type";
  const sel = document.createElement("select");
  const selectId = nextControlId("hp-type");
  sel.id = selectId;
  sel.className = "hp-type";
  tl.htmlFor = selectId;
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
    const l = document.createElement("label");
    l.textContent = lbl;
    const inp = document.createElement("input");
    const inputId = nextControlId(cls);
    inp.type = "text";
    inp.id = inputId;
    inp.className = cls;
    inp.value = val;
    l.htmlFor = inputId;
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

  const dedComplete = $("wiz-ded-complete").checked;
  const screening = {};
  for (const k of BASE_SCREENING_KEYS) screening[k] = false;
  screening.house_property_income = hpRows.length > 0;
  screening.family_pension = fp !== "0.00";
  screening.salary_exemptions_or_professional_tax = hasSalEx;
  screening.employer_nps_deduction = hasNps2;
  if ($("wiz-screen-cg").checked) screening.capital_gains = true;
  if ($("wiz-screen-director").checked) screening.company_director = true;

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
      deductions: dedComplete ? "CONFIRMED" : "UNKNOWN",
      credits: "CONFIRMED",
    },
    completeness: {
      income_completeness: "CONFIRMED",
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
          activeInputsVersion = 1;
        }
        const putR = await api.request("PUT", `/api/v1/returns/${activeReturnId}/income-inputs`, { ifMatch: activeInputsVersion, body: { ici: ri } });
        activeInputsVersion = putR.data.version;
        const runR = await api.request("POST", `/api/v1/returns/${activeReturnId}/compute`, { idempotent: true, body: { include_workings: true } });
        $("wiz-return-status").textContent = `Saved Return ${activeReturnId} (v${activeInputsVersion}) | Status: ${runR.data.status}`;
        const ex = extractAssemblerSummary(runR.data.result);
        renderComputeResult(outEl, ex.apiResult, ex.assembler, msgBundle, { showDetailed: true });
      } else {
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
      const [me, cons, aud] = await Promise.all([
        api.request("GET", "/api/v1/me"),
        api.request("GET", "/api/v1/consents"),
        api.request("GET", "/api/v1/audit-events/verify"),
      ]);
      pill.textContent = `Signed in: ${me.data.email} (${me.data.tenant.role})`;
      if (!activeReturnId) {
        $("wiz-return-status").textContent = "Signed in - inputs save as versioned returns when you run.";
      }
      renderPrivacyStatus(privOut, me.data, cons.data, aud.data);
    } catch (err) {
      pill.textContent = "Session expired";
      renderErrorBox(privOut, err.message);
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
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
      }
    });
  }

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
        activeReturnId = null;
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
        activeReturnId = null;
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
      activeReturnId = null;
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
        msgEl.textContent = `Erasure Request ${res.data.id}: ${res.data.state} (runs after ${res.data.run_after})`;
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
  });

  fillQuickPreset("dual");
  showSection("calc");
}

init().catch((err) => {
  const errEl = $("qc-result");
  if (errEl) renderErrorBox(errEl, err.message);
});
