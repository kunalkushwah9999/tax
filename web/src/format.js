/** Pure string-based Indian Rupee formatting and exact BigInt paise money helpers (zero floats). */

const MONEY_INPUT_RE = /^(0|[1-9][0-9]{0,12})(\.[0-9]{2})?$/;
const INDIAN_GROUPED_MONEY_RE = /^[1-9][0-9]{0,1}(,[0-9]{2})+,[0-9]{3}(\.[0-9]{2})?$/;

/** Normalize user-entered rupee string (e.g. "500000", "12,34,567.00") into exact 2-decimal ASCII string or null. */
export function normalizeMoneyInput(raw, { allowBlankZero = true } = {}) {
  if (raw === null || raw === undefined) {
    return allowBlankZero ? "0.00" : null;
  }
  if (typeof raw !== "string") {
    return null;
  }
  const stripped = raw.trim();
  if (stripped === "") {
    return allowBlankZero ? "0.00" : null;
  }
  if (stripped.includes(",") && !INDIAN_GROUPED_MONEY_RE.test(stripped)) {
    return null;
  }
  const match = MONEY_INPUT_RE.exec(stripped.replace(/,/g, ""));
  if (!match) {
    return null;
  }
  const intPart = match[1];
  const fracPart = match[2] ? match[2].slice(1).padEnd(2, "0") : "00";
  return `${intPart}.${fracPart}`;
}

/** Format an exact ASCII 2-decimal money string with Indian comma grouping (e.g. "1234567.00" -> "Rs 12,34,567.00"). */
export function formatInr(moneyStr) {
  if (moneyStr === null || moneyStr === undefined || moneyStr === "") {
    return "Unknown";
  }
  const s = String(moneyStr).trim();
  const neg = s.startsWith("-");
  const unsigned = neg ? s.slice(1) : s;
  const parts = unsigned.split(".");
  if (parts.length !== 2 || !/^[0-9]+$/.test(parts[0]) || !/^[0-9]{2}$/.test(parts[1])) {
    return s;
  }
  const intDigits = parts[0];
  let grouped = intDigits;
  if (intDigits.length > 3) {
    const last3 = intDigits.slice(-3);
    const head = intDigits.slice(0, -3);
    const pairs = [];
    for (let idx = head.length; idx > 0; idx -= 2) {
      pairs.unshift(head.slice(Math.max(0, idx - 2), idx));
    }
    grouped = `${pairs.join(",")},${last3}`;
  }
  return `${neg ? "-" : ""}Rs ${grouped}.${parts[1]}`;
}

/** Sum multiple 2-decimal money strings cleanly using BigInt paise (zero float drift). */
export function sumMoneyStrings(values) {
  let totalPaise = 0n;
  for (const val of values) {
    const norm = normalizeMoneyInput(val, { allowBlankZero: true });
    if (norm === null) {
      return null;
    }
    const [ip, fp] = norm.split(".");
    totalPaise += BigInt(ip) * 100n + BigInt(fp);
  }
  const intOut = totalPaise / 100n;
  const fracOut = totalPaise % 100n;
  return `${intOut.toString()}.${fracOut.toString().padStart(2, "0")}`;
}
