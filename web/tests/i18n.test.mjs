import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { lookupKey } from "../src/i18n.js";

function collectKeys(obj, prefix = "") {
  const out = new Set();
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (value && typeof value === "object") {
      for (const child of collectKeys(value, path)) out.add(child);
    } else {
      out.add(path);
    }
  }
  return out;
}

function* leafStrings(obj, prefix = "") {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (value && typeof value === "object") {
      yield* leafStrings(value, path);
    } else {
      yield [path, String(value)];
    }
  }
}

const bannedClaimParts = [
  ["approved", " by"].join(""),
  ["ca", " verified"].join(""),
  "cert" + "ified",
  ["guaran", "teed refund"].join(""),
  ["100%", "\\s*", "accurate"].join(""),
];
const bannedClaimRe = new RegExp(bannedClaimParts.join("|"), "i");

test("EN and HI message key sets stay identical and honestly marked", async () => {
  const en = JSON.parse(await readFile(new URL("../messages/en.json", import.meta.url), "utf8"));
  const hi = JSON.parse(await readFile(new URL("../messages/hi.json", import.meta.url), "utf8"));
  assert.equal(en.meta.status, "DRAFT_SOURCE");
  assert.equal(hi.meta.status, "DRAFT_TRANSLATION");
  const enKeys = collectKeys(en);
  const hiKeys = collectKeys(hi);
  assert.deepEqual([...enKeys].sort(), [...hiKeys].sort());
  for (const bundle of [en, hi]) {
    for (const [key, value] of leafStrings(bundle)) {
      assert.notEqual(value.trim(), "", key);
      assert.doesNotMatch(value, bannedClaimRe);
    }
  }
});

test("lookupKey resolves dotted keys and returns null for unknown keys", () => {
  const bundle = { a: { b: "value" }, list: [1, 2] };
  assert.equal(lookupKey(bundle, "a.b"), "value");
  assert.equal(lookupKey(bundle, "a.missing"), null);
  assert.equal(lookupKey(bundle, "list"), null);
  assert.equal(lookupKey(null, "a.b"), null);
});
