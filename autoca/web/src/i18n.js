/** Bilingual EN / HI (DRAFT_TRANSLATION) UI labels for AutoCA v3. */

const STRINGS = {
  en: {
    langBtn: "हिंदी (Draft)",
    brandSub: "Multi-Act Exact C++20 Engine · ITA 1961 (FY25-26) & ITA 2025 (TY26-27)",
    draftBanner: "DRAFT — CALCULATED_UNAPPROVED — Not reviewed by a CA — Not for electronic filing (0/30 golden & 0/12 ITR CA sign-offs)",
    tabStudio: "Tax Studio",
    tabImport: "Smart Import",
    tabOptimizer: "Tax Saver",
    tabPlanners: "Advance Tax & CTC",
    tabAis: "AIS / 26AS Sync",
    tabNotice: "Notice Doctor",
    tabGst: "GST & TDS",
    tabFirm: "CA Firm Desk",
    tabVault: "Saved & Account",
    presetLabel: "Try a realistic profile:",
    verifierTitle: "Dual-Engine Cross-Check & Escalation Metrics",
    verifierBtn: "Run Dual-Engine Cross-Check",
    verifierRefresh: "Refresh Metrics",
  },
  hi: {
    langBtn: "English",
    brandSub: "मल्टी-एक्ट सटीक C++20 इंजन · ITA 1961 (FY25-26) व ITA 2025 (TY26-27)",
    draftBanner: "प्रारूप (DRAFT) — CA द्वारा समीक्षित नहीं — इलेक्ट्रॉनिक फाइलिंग के लिए नहीं (0/30 गोल्डन व 0/12 ITR अनुमोदित)",
    tabStudio: "टैक्स स्टूडियो",
    tabImport: "स्मार्ट इम्पोर्ट",
    tabOptimizer: "टैक्स सेवर",
    tabPlanners: "एडवांस टैक्स व CTC",
    tabAis: "AIS / 26AS मिलान",
    tabNotice: "नोटिस डॉक्टर",
    tabGst: "GST व TDS",
    tabFirm: "CA फर्म डेस्क",
    tabVault: "सहेजे गए व खाता",
    presetLabel: "तैयार प्रोफ़ाइल चुनें:",
    verifierTitle: "डुअल-इंजन क्रॉस-चेक व एस्केलेशन मेट्रिक्स",
    verifierBtn: "डुअल-इंजन जांच चलाएं",
    verifierRefresh: "मेट्रिक्स ताज़ा करें",
  },
};

let currentLang = "en";

export function toggleLang() {
  currentLang = currentLang === "en" ? "hi" : "en";
  return STRINGS[currentLang];
}
