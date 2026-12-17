import test from "node:test";
import assert from "node:assert/strict";
import { buildQuickCalcPayload, extractAssemblerSummary, sanitizeSummaryLineForTimeliness } from "../src/payload.js";

const VALID_FORM = {
  dob: "1995-06-15",
  residency: "ROR",
  regime: "BOTH",
  timeliness: "ORIGINAL",
  salary: "1500000.00",
  savings: "15000.00",
  fd: "25000.00",
  ded80c: "150000.00",
  ded80d: "25000.00",
  ded80ccd1b: "50000.00",
  taxes_paid: "50000.00",
};

test("buildQuickCalcPayload emits strict RETURN_INPUT_V1 money strings", () => {
  const payload = buildQuickCalcPayload({ ...VALID_FORM, salary: "12,00,000.00" });
  assert.equal(payload.return_input_version, "1.0");
  assert.equal(payload.period.income_fy, "2025-26");
  assert.equal(payload.taxpayer.dob, "1995-06-15");
  assert.equal(payload.salary_by_employer[0].gross_salary_before_standard_deduction, "1200000.00");
  assert.equal(payload.interest.eligible_savings, "15000.00");
  assert.equal(payload.deductions["80C"], "150000.00");
  assert.equal(payload.credits.tds, "50000.00");
  assert.equal(payload.fact_status.credits, "CONFIRMED");
  assert.equal(payload.completeness.deduction_inventory_complete, true);
  assert.equal(Object.values(payload.screening).every((v) => v === false), true);
});

test("buildQuickCalcPayload keeps blank taxes paid unknown instead of guessing zero", () => {
  const payload = buildQuickCalcPayload({ ...VALID_FORM, taxes_paid: "" });
  assert.equal(payload.credits.tds, null);
  assert.equal(payload.credits.tcs, null);
  assert.equal(payload.fact_status.credits, "UNKNOWN");
});

test("buildQuickCalcPayload rejects hostile values", () => {
  assert.throws(() => buildQuickCalcPayload({ ...VALID_FORM, salary: "1.0" }), /exactly 2 decimals/);
  assert.throws(() => buildQuickCalcPayload({ ...VALID_FORM, savings: "1,000.00" }), /exactly 2 decimals/);
  assert.throws(() => buildQuickCalcPayload({ ...VALID_FORM, dob: "15-06-1995" }), /YYYY-MM-DD/);
});

test("sanitizeSummaryLineForTimeliness blocks belated regime advice wording", () => {
  assert.equal(sanitizeSummaryLineForTimeliness("OLD regime saves you Rs 1000.00", "BELATED"), "Belated return regime choice and comparison require CA review.");
  assert.equal(sanitizeSummaryLineForTimeliness("NEW regime is recommended", "BELATED"), "Belated return regime choice and comparison require CA review.");
  assert.equal(sanitizeSummaryLineForTimeliness("OLD regime saves you Rs 1000.00", "ORIGINAL"), "OLD regime saves you Rs 1000.00");
});

test("extractAssemblerSummary selects ASSEMBLER results and forwards diagnostics", () => {
  const apiResult = {
    status: "CALCULATED_UNAPPROVED",
    claims: { approved: false, filing_ready: false, ca_reviewed: false },
    packs: [
      { pack_id: "SETOFF_FY2526", results: {}, workings: [{ step_id: "S" }] },
      {
        pack_id: "ASSEMBLER_FY2526",
        status: "CALCULATED_UNAPPROVED",
        results: { comparison: { disclaimer: "DRAFT - not reviewed by a CA - not for filing" } },
        workings: [{ step_id: "A1" }],
        warnings: [{ severity: "L", pack_id: "X", regime: "NEW", code: "C", message: "M" }],
        scope_blocked: [{ code: "X", pack_id: "P", reason: "R" }],
      },
    ],
  };
  const extracted = extractAssemblerSummary(apiResult);
  assert.equal(extracted.apiResult, apiResult);
  assert.equal(extracted.assembler.comparison.disclaimer, "DRAFT - not reviewed by a CA - not for filing");
  assert.equal(extracted.assembler.workings.length, 1);
  assert.equal(extracted.assembler.warnings.length, 1);
  assert.equal(extracted.assembler.scope_blocked.length, 1);
  assert.equal(extractAssemblerSummary({ packs: [] }), null);
});
