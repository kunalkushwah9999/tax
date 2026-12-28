import test from "node:test";
import assert from "node:assert/strict";
import { formatInr, normalizeMoneyInput, sumMoneyStrings } from "../src/format.js";

const huge13 = `${"9".repeat(13)}.99`;
const huge14 = `${"9".repeat(14)}.99`;
const arabicIndicDigits = "\u0661\u0662\u0663.\u0660\u0660";

test("normalizeMoneyInput accepts Indian grouping and exact two-decimal strings", () => {
  assert.equal(normalizeMoneyInput("12,34,567.00"), "1234567.00");
  assert.equal(normalizeMoneyInput(" 1.00 "), "1.00");
  assert.equal(normalizeMoneyInput("1,00,000"), "100000.00");
  assert.equal(normalizeMoneyInput("500000"), "500000.00");
  assert.equal(normalizeMoneyInput(""), "0.00");
  assert.equal(normalizeMoneyInput(null), "0.00");
  assert.equal(normalizeMoneyInput(huge13), huge13);
});

test("normalizeMoneyInput rejects hostile money strings cleanly", () => {
  for (const bad of ["1.0", "1.000", "01.00", "-0.00", "+5.00", "1e3", "NaN", "Infinity", "1,000.00", arabicIndicDigits, huge14, [], {}, true]) {
    assert.equal(normalizeMoneyInput(bad), null, String(bad));
  }
  assert.equal(normalizeMoneyInput("", { allowBlankZero: false }), null);
  assert.equal(normalizeMoneyInput(null, { allowBlankZero: false }), null);
});

test("formatInr uses Indian digit grouping without float arithmetic", () => {
  assert.equal(formatInr("0.00"), "Rs 0.00");
  assert.equal(formatInr("1234567.00"), "Rs 12,34,567.00");
  assert.equal(formatInr("10000000.00"), "Rs 1,00,00,000.00");
  assert.equal(formatInr("-123456.78"), "-Rs 1,23,456.78");
  assert.equal(formatInr(huge13), "Rs 99,99,99,99,99,999.99");
  assert.equal(formatInr(null), "Unknown");
  assert.equal(formatInr("not-money"), "not-money");
});

test("sumMoneyStrings stays exact across carries and huge values", () => {
  assert.equal(sumMoneyStrings(["1.23", "2.77"]), "4.00");
  assert.equal(sumMoneyStrings(["0.00", huge13]), huge13);
  assert.equal(sumMoneyStrings(["bad"]), null);
});
