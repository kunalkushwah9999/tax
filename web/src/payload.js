/** Construct strict RETURN_INPUT_V1 payloads from quick calculator & guided wizard state. */

import { normalizeMoneyInput } from "./format.js";

const PERIOD_FY2526 = {
  act: "ITA_1961",
  income_fy: "2025-26",
  assessment_year: "2026-27",
  tax_year: null,
};

const BANNED_BELATED_PHRASES = ["saves", "save", "saving", "cheaper", "lower tax", "lower figure", "switch to", "opt for", "better", "recommended", "choose"];

export const BASE_SCREENING_KEYS = [
  "business_income",
  "capital_gains",
  "house_property_income",
  "family_pension",
  "foreign_income",
  "foreign_assets",
  "foreign_signing_authority",
  "company_director",
  "unlisted_equity",
  "deferred_esop_tax",
  "tds_194N",
  "brought_forward_losses",
  "carry_forward_losses",
  "vda_income",
  "lottery_or_special_rate_income",
  "agricultural_income",
  "salary_exemptions_or_professional_tax",
  "employer_nps_deduction",
  "other_unmodelled_income_or_deduction",
];

function emptyScreening() {
  const out = {};
  for (const k of BASE_SCREENING_KEYS) {
    out[k] = false;
  }
  return out;
}

/** Build validated RETURN_INPUT_V1 object from SC01 quick calculator fields. */
export function buildQuickCalcPayload(form) {
  const sal = normalizeMoneyInput(form.salary);
  const sav = normalizeMoneyInput(form.savings);
  const fd = normalizeMoneyInput(form.fd);
  const c80 = normalizeMoneyInput(form.ded80c);
  const d80 = normalizeMoneyInput(form.ded80d);
  const nps1b = normalizeMoneyInput(form.ded80ccd1b);
  const paidRaw = String(form.taxes_paid || "").trim();
  const paidNorm = paidRaw === "" ? null : normalizeMoneyInput(paidRaw, { allowBlankZero: false });

  if ([sal, sav, fd, c80, d80, nps1b].some((v) => v === null) || (paidRaw !== "" && paidNorm === null)) {
    throw new Error("All entered rupee fields must be non-negative amounts with either no decimals or exactly 2 decimals.");
  }

  const dob = String(form.dob || "").trim();
  if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(dob)) {
    throw new Error("Date of birth must match YYYY-MM-DD.");
  }

  const regime = form.regime === "NEW" || form.regime === "OLD" ? form.regime : "BOTH";
  const retType = form.timeliness === "BELATED" || form.timeliness === "REVISED" ? form.timeliness : "ORIGINAL";

  return {
    return_input_version: "1.0",
    period: PERIOD_FY2526,
    taxpayer: {
      type: "INDIVIDUAL",
      residency: form.residency || "ROR",
      dob,
    },
    regime,
    filing: {
      return_type: retType,
      filing_date: null,
      due_date: null,
    },
    salary_by_employer: [
      { id: "EMPLOYER_1", gross_salary_before_standard_deduction: sal },
    ],
    interest: {
      eligible_savings: sav,
      eligible_bank_fd: fd,
      nonqualifying_deposit: "0.00",
    },
    house_properties: [],
    other_sources: {
      interest_savings: sav,
      interest_deposits: fd,
      interest_refund: "0.00",
      dividends: "0.00",
      family_pension: "0.00",
      gifts_non_relative_total: "0.00",
      winnings: "0.00",
    },
    deductions: {
      "80C": c80,
      "80D": d80,
      "80CCD_1B": nps1b,
    },
    exempt_income_for_rate: { agricultural: "0.00" },
    credits: {
      tds: paidNorm,
      tcs: paidNorm === null ? null : "0.00",
      advance_tax: paidNorm === null ? null : "0.00",
      self_assessment_tax: paidNorm === null ? null : "0.00",
    },
    fact_status: {
      salary: "CONFIRMED",
      interest: "CONFIRMED",
      house_property: "CONFIRMED",
      other_sources: "CONFIRMED",
      deductions: "CONFIRMED",
      credits: paidNorm === null ? "UNKNOWN" : "CONFIRMED",
    },
    completeness: {
      income_completeness: "CONFIRMED",
      deduction_inventory_complete: true,
    },
    screening: emptyScreening(),
  };
}

/** Exact BigInt paise addition for normalized non-negative 2-decimal rupee strings (zero floats). */
export function addMoneyStringsBigInt(a, b) {
  const toPaise = (raw) => {
    const norm = normalizeMoneyInput(raw);
    if (norm === null) return null;
    const [w, f] = norm.split(".");
    return BigInt(w) * 100n + BigInt(f);
  };
  const pa = toPaise(a);
  const pb = toPaise(b);
  if (pa === null || pb === null) {
    throw new Error("Invalid money amount for BigInt addition.");
  }
  const sum = pa + pb;
  return `${(sum / 100n).toString()}.${(sum % 100n).toString().padStart(2, "0")}`;
}

/** Exact BigInt paise subtraction (a - b) for 2-decimal rupee strings (zero floats). */
export function diffMoneyStringsBigInt(a, b) {
  const toPaise = (raw) => {
    const [w, f] = String(raw).split(".");
    return BigInt(w) * 100n + BigInt(f);
  };
  const d = toPaise(a) - toPaise(b);
  const neg = d < 0n;
  const ad = neg ? -d : d;
  return `${neg ? "-" : ""}${(ad / 100n).toString()}.${(ad % 100n).toString().padStart(2, "0")}`;
}

/** Map PhonePe-style Haan / Nahi / Pata nahi answers safely without silently zeroing uncertain facts. */
export function triStateToWizardFlags(answers) {
  const dedAns = answers?.ded_complete || "HAAN";
  const cgAns = answers?.capital_gains || "NAHI";
  const dirAns = answers?.company_director || "NAHI";
  const othAns = answers?.other_unmodelled || "NAHI";

  const deductionInventoryComplete = dedAns === "HAAN";
  const deductionsFactStatus = dedAns === "HAAN" ? "CONFIRMED" : "UNKNOWN";
  const anyIncomeUnknown = cgAns === "PATA_NAHI" || dirAns === "PATA_NAHI" || othAns === "PATA_NAHI";

  return {
    deductionInventoryComplete,
    deductionsFactStatus,
    incomeCompleteness: anyIncomeUnknown ? "UNKNOWN" : "CONFIRMED",
    capitalGains: cgAns === "HAAN",
    companyDirector: dirAns === "HAAN",
    otherUnmodelled: othAns === "HAAN",
    anyIncomeUnknown,
  };
}

/** Check client-side R16 guard: filter any banned comparison wording if BELATED. */
export function sanitizeSummaryLineForTimeliness(line, filingTimeliness) {
  if (filingTimeliness !== "BELATED") {
    return line;
  }
  const low = String(line).toLowerCase();
  for (const phrase of BANNED_BELATED_PHRASES) {
    if (low.includes(phrase)) {
      return "Belated return regime choice and comparison require CA review.";
    }
  }
  return line;
}

/** Extract ASSEMBLER summary pack payload cleanly from OpenAPI ComputeResult. */
export function extractAssemblerSummary(apiComputeResult) {
  const packs = apiComputeResult?.packs || [];
  const asm = packs.find((p) => p.pack_id === "ASSEMBLER_FY2526");
  if (!asm || !asm.results) {
    return null;
  }
  const mergedWorkings = Array.isArray(asm.workings) && asm.workings.length > 0
    ? asm.workings
    : (Array.isArray(apiComputeResult?.workings) ? apiComputeResult.workings : []);
  const mergedWarnings = Array.isArray(asm.warnings) && asm.warnings.length > 0
    ? asm.warnings
    : (Array.isArray(apiComputeResult?.warnings) ? apiComputeResult.warnings : []);
  const mergedScope = Array.isArray(asm.scope_blocked) && asm.scope_blocked.length > 0
    ? asm.scope_blocked
    : (Array.isArray(apiComputeResult?.scope_blocked) ? apiComputeResult.scope_blocked : []);
  return {
    assembler: {
      ...asm.results,
      status: asm.status || apiComputeResult.status,
      workings: mergedWorkings,
      warnings: mergedWarnings,
      scope_blocked: mergedScope,
    },
    apiResult: apiComputeResult,
  };
}
