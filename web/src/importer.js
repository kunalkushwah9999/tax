/** Safe client-side CSV/JSON Form 16 & Bank Interest preview parser (zero floats, zero auto-apply). */

import { normalizeMoneyInput } from "./format.js";

const MAX_IMPORT_BYTES = 65536;
const FORMULA_PREFIXES = ["=", "+", "-", "@", "\t", "\r"];
const ALLOWED_FIELDS = new Map([
  ["gross_salary", "Gross Salary (Rs)"],
  ["basic_plus_da", "Basic + DA (Rs)"],
  ["hra_received", "HRA Received (Rs)"],
  ["rent_paid", "Rent Paid (Rs)"],
  ["professional_tax", "Professional Tax (Rs)"],
  ["employer_nps_80ccd2", "Employer NPS 80CCD(2) (Rs)"],
  ["tds", "TDS Paid (Rs)"],
  ["savings_interest", "Savings Account Interest (Rs)"],
  ["fd_interest", "Bank FD Interest (Rs)"],
]);

const BANNED_KEYS = new Set(["__proto__", "constructor", "prototype"]);

function assertNoFormula(raw, label) {
  const s = String(raw ?? "");
  for (const ch of FORMULA_PREFIXES) {
    if (s.startsWith(ch) || s.trimStart().startsWith(ch)) {
      throw new Error(`Unsafe spreadsheet formula prefix rejected in ${label}.`);
    }
  }
}

function parseStrictMoney(raw, fieldKey) {
  assertNoFormula(raw, fieldKey);
  const txt = String(raw ?? "").trim();
  if (txt === "") {
    throw new Error(`Empty amount for ${fieldKey}.`);
  }
  if (/[eE]/.test(txt) || txt.startsWith("-")) {
    throw new Error(`Invalid numeric notation or negative amount for ${fieldKey}.`);
  }
  const norm = normalizeMoneyInput(txt, { allowBlankZero: false });
  if (norm === null) {
    throw new Error(`Invalid rupee amount for ${fieldKey} (use non-negative amount with at most 2 decimals).`);
  }
  return norm;
}

function splitCsvLine(line) {
  const cells = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      cells.push(cur);
      cur = "";
    } else {
      cur += ch;
    }
  }
  if (inQuotes) {
    throw new Error("Malformed CSV: unclosed quote.");
  }
  cells.push(cur);
  return cells;
}

/**
 * Parse a local Form 16 / Bank Interest JSON or CSV text strictly into an UNVERIFIED preview.
 * Returns { source, confidence, format, fields: [{ key, label, value, source, confidence }] }.
 */
export function parseImportPreview(rawText, fileName = "pasted_input") {
  if (typeof rawText !== "string") {
    throw new Error("Import content must be text.");
  }
  if (rawText.length === 0 || rawText.trim().length === 0) {
    throw new Error("Import content is empty.");
  }
  if (rawText.length > MAX_IMPORT_BYTES) {
    throw new Error(`Import exceeds ${MAX_IMPORT_BYTES} byte safety limit.`);
  }
  if (rawText.startsWith("\uFEFF")) {
    throw new Error("UTF-8 BOM is not permitted in imported files.");
  }

  const trimmed = rawText.trim();
  const extracted = [];
  const seen = new Set();
  let format = "csv";

  if (trimmed.startsWith("{")) {
    format = "json";
    let obj;
    try {
      obj = JSON.parse(trimmed);
    } catch {
      throw new Error("Invalid JSON syntax in Form 16 / Interest preview.");
    }
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
      throw new Error("Imported JSON root must be an object.");
    }
    for (const key of Object.keys(obj)) {
      if (BANNED_KEYS.has(key)) {
        throw new Error(`Forbidden key rejected: ${key}`);
      }
      if (!ALLOWED_FIELDS.has(key)) {
        throw new Error(`Unknown import field: ${key}`);
      }
      if (typeof obj[key] !== "string") {
        throw new Error(`Field ${key} must be a 2-decimal rupee string (JSON numbers/floats rejected).`);
      }
      const val = parseStrictMoney(obj[key], key);
      extracted.push({
        key,
        label: ALLOWED_FIELDS.get(key),
        value: val,
        source: "USER_IMPORT_UNVERIFIED",
        confidence: "MANUAL_REVIEW_REQUIRED",
      });
    }
  } else {
    const lines = rawText.split(/\r\n|\n|\r/).filter((ln) => ln.trim().length > 0);
    if (lines.length < 2) {
      throw new Error("CSV must contain a header row and at least one data row.");
    }
    const headers = splitCsvLine(lines[0]).map((h) => {
      assertNoFormula(h, "CSV header");
      return h.trim().toLowerCase();
    });
    if (headers.length === 2 && headers[0] === "field" && headers[1] === "value") {
      for (let i = 1; i < lines.length; i += 1) {
        const cols = splitCsvLine(lines[i]);
        if (cols.length !== 2) {
          throw new Error(`CSV row ${i + 1} must have exactly 2 columns (field,value).`);
        }
        assertNoFormula(cols[0], `CSV row ${i + 1} field`);
        const key = cols[0].trim();
        if (BANNED_KEYS.has(key) || !ALLOWED_FIELDS.has(key)) {
          throw new Error(`Unknown CSV field on row ${i + 1}: ${key}`);
        }
        if (seen.has(key)) {
          throw new Error(`Duplicate field in CSV import: ${key}`);
        }
        seen.add(key);
        extracted.push({
          key,
          label: ALLOWED_FIELDS.get(key),
          value: parseStrictMoney(cols[1], key),
          source: "USER_IMPORT_UNVERIFIED",
          confidence: "MANUAL_REVIEW_REQUIRED",
        });
      }
    } else {
      if (lines.length !== 2) {
        throw new Error("Wide CSV format expects exactly 1 header row and 1 data row.");
      }
      const vals = splitCsvLine(lines[1]);
      if (vals.length !== headers.length) {
        throw new Error("CSV data row column count does not match header.");
      }
      for (let c = 0; c < headers.length; c += 1) {
        const key = headers[c];
        if (BANNED_KEYS.has(key) || !ALLOWED_FIELDS.has(key)) {
          throw new Error(`Unknown CSV column: ${key}`);
        }
        if (seen.has(key)) {
          throw new Error(`Duplicate CSV column: ${key}`);
        }
        seen.add(key);
        extracted.push({
          key,
          label: ALLOWED_FIELDS.get(key),
          value: parseStrictMoney(vals[c], key),
          source: "USER_IMPORT_UNVERIFIED",
          confidence: "MANUAL_REVIEW_REQUIRED",
        });
      }
    }
  }

  if (extracted.length === 0) {
    throw new Error("No recognized financial fields found in import.");
  }

  return {
    fileName: String(fileName || "pasted_input").slice(0, 120),
    format,
    source: "USER_IMPORT_UNVERIFIED",
    confidence: "MANUAL_REVIEW_REQUIRED",
    fields: extracted,
  };
}
