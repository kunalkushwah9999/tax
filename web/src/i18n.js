/** Same-origin EN / HI (DRAFT_TRANSLATION) message loader & safe DOM translator. */

const CACHE = {};
let currentLang = "en";

export const HI_TRANSLATION_STATUS = "DRAFT_TRANSLATION";

export async function loadMessages(lang) {
  const safeLang = lang === "hi" ? "hi" : "en";
  if (!CACHE[safeLang]) {
    const resp = await fetch(`/messages/${safeLang}.json`, { credentials: "same-origin" });
    if (!resp.ok) {
      throw new Error(`Failed to load /messages/${safeLang}.json`);
    }
    CACHE[safeLang] = await resp.json();
  }
  currentLang = safeLang;
  return CACHE[safeLang];
}

export function getLang() {
  return currentLang;
}

export function lookupKey(bundle, dottedKey) {
  const parts = dottedKey.split(".");
  let cur = bundle;
  for (const part of parts) {
    if (cur && typeof cur === "object" && Object.prototype.hasOwnProperty.call(cur, part)) {
      cur = cur[part];
    } else {
      return null;
    }
  }
  return typeof cur === "string" ? cur : null;
}

export function applyTranslations(rootNode, bundle) {
  const nodes = rootNode.querySelectorAll("[data-i18n]");
  for (const el of nodes) {
    const key = el.getAttribute("data-i18n");
    const txt = key ? lookupKey(bundle, key) : null;
    if (txt !== null) {
      el.textContent = txt;
    }
  }
  document.documentElement.lang = bundle?.meta?.language || "en";
}
