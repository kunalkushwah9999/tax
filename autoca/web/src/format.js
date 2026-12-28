/** Pure-string & BigInt paise Indian rupee formatting (zero floating-point money math). */

const RE_MONEY_IN = /^-?(?:0|[1-9][0-9]{0,16})(?:\.[0-9]{1,2})?$/;

export function cleanMoney(raw) {
  const s = String(raw ?? "").trim().replaceAll(",", "");
  if (s === "") {
    return "0.00";
  }
  if (!RE_MONEY_IN.test(s)) {
    return null;
  }
  const neg = s.startsWith("-");
  const body = neg ? s.slice(1) : s;
  const [w, f = ""] = body.split(".");
  const frac = (f + "00").slice(0, 2);
  if (w === "0" && frac === "00") {
    return "0.00";
  }
  return `${neg ? "-" : ""}${w}.${frac}`;
}

export function formatInr(raw) {
  const norm = cleanMoney(raw);
  if (norm === null) {
    return String(raw ?? "");
  }
  const neg = norm.startsWith("-");
  const body = neg ? norm.slice(1) : norm;
  const [whole, frac] = body.split(".");
  let grouped = whole;
  if (whole.length > 3) {
    const tail = whole.slice(-3);
    let head = whole.slice(0, -3);
    const parts = [];
    while (head.length > 2) {
      parts.unshift(head.slice(-2));
      head = head.slice(0, -2);
    }
    if (head) {
      parts.unshift(head);
    }
    grouped = `${parts.join(",")},${tail}`;
  }
  return `${neg ? "-₹" : "₹"}${grouped}.${frac}`;
}

export function formatInrWhole(raw) {
  const norm = cleanMoney(raw);
  if (norm === null) {
    return String(raw ?? "");
  }
  const neg = norm.startsWith("-");
  const body = neg ? norm.slice(1) : norm;
  const [wStr, fStr] = body.split(".");
  let wholeBi = BigInt(wStr);
  if (Number(fStr) >= 50) { // not money: display rounding only
    wholeBi += 1n;
  }
  const whole = wholeBi.toString();
  let grouped = whole;
  if (whole.length > 3) {
    const tail = whole.slice(-3);
    let head = whole.slice(0, -3);
    const parts = [];
    while (head.length > 2) {
      parts.unshift(head.slice(-2));
      head = head.slice(0, -2);
    }
    if (head) {
      parts.unshift(head);
    }
    grouped = `${parts.join(",")},${tail}`;
  }
  return `${neg && wholeBi > 0n ? "-₹" : "₹"}${grouped}`;
}

export function toPaiseBigInt(raw) {
  const norm = cleanMoney(raw);
  if (norm === null) {
    return 0n;
  }
  const neg = norm.startsWith("-");
  const body = neg ? norm.slice(1) : norm;
  const [w, f] = body.split(".");
  const v = BigInt(w) * 100n + BigInt(f);
  return neg ? -v : v;
}

export function formatBpsPercent(bps) {
  const bi = BigInt(String(bps ?? 0));
  const whole = bi / 100n;
  const rem = bi % 100n;
  const remStr = rem.toString().padStart(2, "0");
  return `${whole.toString()}.${remStr}%`;
}
