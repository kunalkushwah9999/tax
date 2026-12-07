package com.taxplatform.startup;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * ITR form-applicability guidance for individuals, FY 2025-26 / AY 2026-27.
 *
 * <p>Facts are user declarations. A missing or UNKNOWN fact can never make a form eligible, and a definite
 * violation always wins over unknown facts. The output is guidance pending independent review: it is not tax
 * advice, a CA opinion, a filing, or a statement that any particular return is correct. Rule text was compiled
 * from the AY 2026-27 portal pages and notified forms (as read by an automated tool, not by a person) and from
 * secondary summaries; each rule lists its basis so a reviewer can check it against the official instructions.
 */
public final class FormEligibility {
    public static final String PERIOD = "FY2025-26-AY2026-27";
    public static final String RULE_SET = "ITR_FORM_APPLICABILITY_AY2026_27_V2";
    public static final long REVIEWER_CASES = 12L;
    public static final List<String> FORMS = List.of("ITR-1", "ITR-2", "ITR-3", "ITR-4");

    /** A declared question. UNKNOWN is always an allowed answer and is always listed first. */
    public record Fact(String key, String label, String help, Map<String, String> options) { }

    private record Rule(String id, String form, String fact, Set<String> allowed, String message, List<String> basis) { }

    private record Source(String code, String title, String url, String kind) { }

    private static final Map<String, Fact> FACTS = new LinkedHashMap<>();
    private static final List<Rule> RULES = new ArrayList<>();
    private static final List<Source> SOURCES = List.of(
        new Source("S1", "ClearTax: ITR-1 Sahaj eligibility (AY 2026-27)", "https://cleartax.in/ITR1", "SECONDARY"),
        new Source("S2", "Zoho Payroll academy: ITR forms for FY 2025-26 (AY 2026-27)", "https://zdblogs.zohocorp.com/payroll/academy/in/taxes-and-compliance/types-of-itr-forms.html", "SECONDARY"),
        new Source("S3", "Business Today, 31 Mar 2026: CBDT releases ITR forms for AY 2026-27", "https://www.businesstoday.in/personal-finance/tax/story/cbdt-releases-itr-forms-for-ay-2026-27-check-key-changes-for-return-filing-523394-2026-03-31", "SECONDARY"),
        new Source("S4", "Upstox: what changed in ITR-1 and ITR-2 for AY 2026-27", "https://upstox.com/learning-center/personal-finance/what-has-changed-in-itr-1-and-itr-2-for-ay-2026-27-new-rules-explained/article-1702/", "SECONDARY"),
        new Source("P1", "Income Tax Department portal help: which ITR applies, salaried individuals, AY 2026-27 (an overview that says it is not exhaustive)", "https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1", "OFFICIAL_PAGE_READ_BY_TOOL"),
        new Source("P2", "CBDT Notification No. 45/2026 (G.S.R. 226(E), 30 March 2026): ITR-1 and ITR-4 for AY 2026-27", "https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-04/Notification%20No.45_2026.pdf", "OFFICIAL_PAGE_READ_BY_TOOL"),
        new Source("P3", "Notified Form ITR-1 SAHAJ, AY 2026-27 (Gazette of India)", "https://www.incometaxindia.gov.in/documents/d/guest/itr-1-2026-eng-pdf", "OFFICIAL_PAGE_READ_BY_TOOL"),
        new Source("P4", "Notified Form ITR-4 SUGAM, AY 2026-27 (Gazette of India)", "https://www.incometaxindia.gov.in/documents/d/guest/itr-4-2026-eng", "OFFICIAL_PAGE_READ_BY_TOOL"),
        new Source("P5", "Notified Form ITR-2, AY 2026-27 (Gazette of India)", "https://www.incometaxindia.gov.in/documents/d/guest/itr-2-2026-eng-pdf", "OFFICIAL_PAGE_READ_BY_TOOL"),
        new Source("P6", "Income Tax Department portal help: which ITR applies, non-resident individuals, AY 2026-27 (an overview that says it is not exhaustive)", "https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-0", "OFFICIAL_PAGE_READ_BY_TOOL"),
        new Source("E", "Earlier-year official instruction recalled; not re-verified for AY 2026-27", "", "UNVERIFIED_RECALL"));
    public static final List<String> DISCLAIMERS = List.of(
        "Guidance from your own declarations. It is not tax advice, not CA advice and not a filing.",
        "The rules were compiled from the AY 2026-27 portal pages and notified forms as read by an automated tool, and from secondary summaries. No human reviewer has checked them. Check the official instructions before choosing a form.",
        "Independent review of this guidance is pending; no reviewer case has been approved.");
    public static final List<String> OPEN_REVIEW_POINTS = List.of(
        "The portal page words the 50 lakh test as total income not exceeding ₹50 lakh, excluding long-term gains under section 112A up to ₹1.25 lakh. Whether it is measured before or after Chapter VI-A deductions is for the reviewer to confirm.",
        "Presumptive-scheme conditions (turnover or receipts limits, eligible professions, vehicle counts) are declared by you and are not tested here.",
        "Clubbing of a spouse's or minor child's income is not assessed.",
        "HUF, firm, company and trust returns are outside this guide.",
        "Residential status is a declaration; this guide does not compute it.",
        "Audit requirements and due dates are not determined here.",
        "The portal overview describes ITR-2 as the form for individuals who cannot use ITR-1, while the ITR-2 form header only excludes business or professional income. Whether an individual who also qualifies for ITR-1 may file ITR-2 is for the reviewer to confirm. This guide shows ITR-2 as having no bar but always suggests the simpler form first. ITR-4 is optional even when allowed.",
        "House properties: the portal overview still says one house property for ITR-1 and ITR-4, while Notification 45/2026 and the notified ITR-1 and ITR-4 forms say up to two. This guide follows the notified forms.",
        "Section 194N is treated as a bar to ITR-1 only. The notified ITR-4 form and the portal overview do not list it as an ITR-4 condition.",
        "Income from outside India is treated as a bar to ITR-4 because the portal overview lists it; the notified ITR-4 form header names only foreign assets.",
        "Lottery and race winnings, virtual digital asset income and relief under section 90, 90A or 91 are treated as bars to ITR-1 and ITR-4 as a conservative reading from earlier-year instructions and secondary sources. The AY 2026-27 portal pages and form headers read by the tool do not list them. A wrong bar only sends a person to the broader form.");

    private static Map<String, String> options(String... pairs) {
        Map<String, String> out = new LinkedHashMap<>();
        out.put("UNKNOWN", "Not checked / unsure");
        for (int i = 0; i < pairs.length; i += 2) {
            out.put(pairs[i], pairs[i + 1]);
        }
        return java.util.Collections.unmodifiableMap(out);
    }

    private static Map<String, String> yesNo() {
        return options("YES", "Yes", "NO", "No");
    }

    private static void fact(String key, String label, String help, Map<String, String> options) {
        FACTS.put(key, new Fact(key, label, help, options));
    }

    private static void rule(String id, String form, String fact, String message, String basis, String... allowed) {
        RULES.add(new Rule(id, form, fact, Set.of(allowed), message, List.of(basis.split(","))));
    }

    static {
        fact("individual", "This return is for an individual.", "HUF, firm, company and trust returns are outside this guide.", yesNo());
        fact("residency", "Residential status for FY 2025–26", "Use a reviewed residency determination. One day-count is not enough.",
            options("ROR", "Resident and ordinarily resident", "RNOR", "Resident but not ordinarily resident", "NON_RESIDENT", "Non-resident"));
        fact("income_above_50_lakh", "Total income for the year is above ₹50 lakh.", "Use total income for the return, not salary alone. Do not count long-term gains under section 112A up to ₹1.25 lakh. A reviewer confirms the basis of this test.", yesNo());
        fact("business_profession", "Business or professional income", "Trading such as F&O or intraday counts as business income, and so does remuneration or interest from a firm where you are a partner. Choose presumptive only after confirming that scheme's conditions.",
            options("NONE", "None, and no firm remuneration",
                "PRESUMPTIVE_ONLY", "Presumptive only (44AD, 44ADA, 44AE)",
                "REGULAR_OR_OTHER", "Any other business or professional income"));
        fact("capital_gains", "Capital gains", "Count every sale of shares, funds, property, gold, bonds or other capital assets in FY 2025–26. Section 112A means long-term gains on listed equity shares or equity funds.",
            options("NONE", "None",
                "LTCG_112A_WITHIN_LIMIT", "Only 112A gains, up to ₹1.25 lakh in total",
                "OTHER", "Any other capital gain or loss"));
        fact("losses_carried", "A loss is brought forward from an earlier year, or a loss of this year is to be carried forward, under any head.", "A house-property loss can be set off against other income only up to ₹2 lakh in a year. Any balance is carried forward, and ITR-1 and ITR-4 have no place for that.", yesNo());
        fact("house_property", "House properties with income or loss in the year", "",
            options("NONE", "None", "ONE", "One", "TWO", "Two", "MORE_THAN_TWO", "More than two"));
        fact("agricultural_income", "Agricultural income", "",
            options("NONE", "None", "UP_TO_5000", "Up to ₹5,000", "ABOVE_5000", "Above ₹5,000"));
        fact("winnings", "Winnings from lotteries, crosswords, races (including horse races), card games or online games.", "", yesNo());
        fact("virtual_digital_assets", "Income from transferring virtual digital assets such as crypto or NFTs.", "", yesNo());
        fact("foreign_assets", "Any asset or financial interest outside India, or signing authority in an account outside India.", "", yesNo());
        fact("foreign_income", "Income from a source outside India.", "", yesNo());
        fact("foreign_tax_relief", "Relief claimed under section 90, 90A or 91 for tax paid abroad.", "", yesNo());
        fact("director", "A director of a company at any time during the year.", "", yesNo());
        fact("unlisted_equity", "Held unlisted equity shares at any time during the year.", "", yesNo());
        fact("esop_deferred_tax", "Tax on a start-up ESOP perquisite is deferred.", "", yesNo());
        fact("tds_194n", "Tax was deducted under section 194N on cash withdrawals.", "", yesNo());

        for (String form : List.of("ITR-1", "ITR-4")) {
            String p = form.replace("-", "") + ".";
            rule(p + "INDIVIDUAL", form, "individual", form + " is an individual return in this guide.", "P1,S1,S2", "YES");
            rule(p + "RESIDENCY", form, "residency", form + " needs a resident and ordinarily resident individual. RNOR and non-residents cannot use it.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "ROR");
            rule(p + "INCOME_CEILING", form, "income_above_50_lakh", form + " needs total income of ₹50 lakh or less, not counting long-term gains under section 112A up to ₹1.25 lakh.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");
            rule(p + "CAPITAL_GAINS", form, "capital_gains", form + " allows only long-term gains under section 112A up to ₹1.25 lakh. Other capital gains need ITR-2 or ITR-3.", form.equals("ITR-1") ? "P1,P3,S1" : "P1,P2,P4", "NONE", "LTCG_112A_WITHIN_LIMIT");
            rule(p + "LOSSES", form, "losses_carried", form + " has no place for losses brought forward or carried forward.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");
            rule(p + "HOUSE_PROPERTY", form, "house_property", form + " allows income from up to two house properties for AY 2026-27.", form.equals("ITR-1") ? "P2,P3,S1,S3" : "P4,S2", "NONE", "ONE", "TWO");
            rule(p + "AGRICULTURAL", form, "agricultural_income", form + " allows agricultural income up to ₹5,000.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NONE", "UP_TO_5000");
            rule(p + "WINNINGS", form, "winnings", form + " cannot report lottery, race or similar winnings.", "E", "NO");
            rule(p + "VDA", form, "virtual_digital_assets", form + " cannot report virtual digital asset income.", form.equals("ITR-1") ? "S1" : "E", "NO");
            rule(p + "FOREIGN_ASSETS", form, "foreign_assets", form + " cannot be used with foreign assets or foreign signing authority.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");
            rule(p + "FOREIGN_INCOME", form, "foreign_income", form + " cannot be used with income from outside India.", form.equals("ITR-1") ? "P1,P3" : "P1,S2", "NO");
            rule(p + "FOREIGN_TAX_RELIEF", form, "foreign_tax_relief", form + " cannot be used when relief under section 90, 90A or 91 is claimed.", form.equals("ITR-1") ? "S1" : "E", "NO");
            rule(p + "DIRECTOR", form, "director", form + " cannot be used by a company director.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");
            rule(p + "UNLISTED_EQUITY", form, "unlisted_equity", form + " cannot be used when unlisted equity shares were held.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");
            rule(p + "ESOP_DEFERRED_TAX", form, "esop_deferred_tax", form + " cannot be used when tax on a start-up ESOP perquisite is deferred.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");
        }
        rule("ITR1.TDS_194N", "ITR-1", "tds_194n", "ITR-1 cannot be used when tax was deducted under section 194N.", "P1,P3", "NO");
        rule("ITR1.NO_BUSINESS", "ITR-1", "business_profession", "ITR-1 cannot report business or professional income, including partner remuneration.", "P1,P3", "NONE");
        rule("ITR4.PRESUMPTIVE", "ITR-4", "business_profession", "ITR-4 is for income under the presumptive schemes 44AD, 44ADA or 44AE only.", "P1,P4", "PRESUMPTIVE_ONLY");
        rule("ITR2.INDIVIDUAL", "ITR-2", "individual", "ITR-2 is an individual return in this guide.", "P1,P5", "YES");
        rule("ITR2.NO_BUSINESS", "ITR-2", "business_profession", "ITR-2 is for individuals without business or professional income.", "P1,P5,P6", "NONE");
        rule("ITR3.INDIVIDUAL", "ITR-3", "individual", "ITR-3 is an individual return in this guide.", "P1,P6", "YES");
        rule("ITR3.BUSINESS_PRESENT", "ITR-3", "business_profession", "ITR-3 is for individuals with business or professional income.", "P1,P6", "PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER");
    }

    private FormEligibility() { }

    private static Workspace.Problem problem(String code) {
        return new Workspace.Problem(400, code);
    }

    public static Map<String, String> defaultFacts() {
        Map<String, String> out = new LinkedHashMap<>();
        FACTS.keySet().forEach(k -> out.put(k, "UNKNOWN"));
        return out;
    }

    /** Exact key set, string values from the fixed option list. Anything else is rejected, never repaired. */
    public static Map<String, String> parseFacts(Object raw) {
        if (!(raw instanceof Map<?, ?> input) || !input.keySet().equals(FACTS.keySet())) {
            throw problem("FORM_FACTS_REQUIRED");
        }
        Map<String, String> out = new LinkedHashMap<>();
        for (Fact fact : FACTS.values()) {
            Object value = input.get(fact.key());
            if (!(value instanceof String text) || !fact.options().containsKey(text)) {
                throw problem("FORM_FACT_VALUE_INVALID");
            }
            out.put(fact.key(), text);
        }
        return out;
    }

    public static Map<String, Object> catalog() {
        List<Object> facts = new ArrayList<>();
        for (Fact fact : FACTS.values()) {
            List<Object> options = new ArrayList<>();
            fact.options().forEach((value, label) -> options.add(Map.of("value", value, "label", label)));
            facts.add(Map.of("key", fact.key(), "label", fact.label(), "help", fact.help(), "options", options));
        }
        List<Object> sources = new ArrayList<>();
        for (Source source : SOURCES) {
            sources.add(Map.of("code", source.code(), "title", source.title(), "url", source.url(), "kind", source.kind()));
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("period", PERIOD);
        out.put("rule_set", RULE_SET);
        out.put("facts", facts);
        out.put("sources", sources);
        out.put("review", review());
        out.put("disclaimers", DISCLAIMERS);
        out.put("open_review_points", OPEN_REVIEW_POINTS);
        return out;
    }

    private static Map<String, Object> review() {
        Map<String, Object> review = new LinkedHashMap<>();
        review.put("independent_review", "PENDING");
        review.put("reviewer_cases_total", REVIEWER_CASES);
        review.put("reviewer_cases_approved", 0L);
        review.put("rule_basis", "OFFICIAL_PAGES_AND_FORMS_READ_BY_TOOL_PLUS_SECONDARY_HUMAN_REVIEW_PENDING");
        return review;
    }

    private static String outcome(Rule rule, Map<String, String> facts) {
        String value = facts.get(rule.fact());
        if (value.equals("UNKNOWN")) {
            return "UNKNOWN";
        }
        return rule.allowed().contains(value) ? "PASS" : "FAIL";
    }

    private static Map<String, Object> form(String name, Map<String, String> facts) {
        List<Object> rules = new ArrayList<>();
        List<String> blocking = new ArrayList<>();
        Set<String> missing = new LinkedHashSet<>();
        boolean failed = false;
        boolean unknown = false;
        for (Rule rule : RULES) {
            if (!rule.form().equals(name)) {
                continue;
            }
            String result = outcome(rule, facts);
            failed |= result.equals("FAIL");
            unknown |= result.equals("UNKNOWN");
            if (result.equals("FAIL")) {
                blocking.add(rule.fact());
            }
            if (result.equals("UNKNOWN")) {
                missing.add(rule.fact());
            }
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("rule", rule.id());
            row.put("fact", rule.fact());
            row.put("result", result);
            row.put("message", rule.message());
            row.put("basis", rule.basis());
            rules.add(row);
        }
        String status = failed ? "NOT_ELIGIBLE" : unknown ? "UNDETERMINED" : "ELIGIBLE";
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("form", name);
        out.put("status", status);
        out.put("blocking_facts", new ArrayList<>(new LinkedHashSet<>(blocking)));
        out.put("missing_facts", status.equals("UNDETERMINED") ? new ArrayList<>(missing) : List.of());
        out.put("rules", rules);
        return out;
    }

    private static Map<String, Object> notAssessed(String name) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("form", name);
        out.put("status", "NOT_ASSESSED");
        out.put("blocking_facts", List.of());
        out.put("missing_facts", List.of());
        out.put("rules", List.of());
        return out;
    }

    private static Map<String, Object> byForm(List<Object> forms, String name) {
        return Json.map(forms.stream().filter(f -> Json.map(f).get("form").equals(name)).findFirst().orElseThrow());
    }

    /** Evaluates validated facts. Pure function: no clock, no storage, no randomness. */
    public static Map<String, Object> evaluate(Map<String, String> facts) {
        Map<String, String> checked = parseFacts(facts);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("format", "ITR_FORM_APPLICABILITY_GUIDANCE_NOT_A_RETURN");
        out.put("period", PERIOD);
        out.put("rule_set", RULE_SET);
        out.put("facts", checked);
        List<Object> forms = new ArrayList<>();
        Map<String, Object> suggestion = new LinkedHashMap<>();
        String path;
        if (checked.get("individual").equals("NO")) {
            FORMS.forEach(f -> forms.add(notAssessed(f)));
            path = "OUT_OF_SCOPE";
            suggestion.put("status", "OUT_OF_SCOPE_NOT_INDIVIDUAL");
            suggestion.put("form", null);
            suggestion.put("reasons", List.of("This guide covers individual returns only."));
            suggestion.put("needs_information", List.of());
        } else {
            FORMS.forEach(f -> forms.add(form(f, checked)));
            String business = checked.get("business_profession");
            path = business.equals("NONE") ? "NON_BUSINESS" : business.equals("UNKNOWN") ? "UNDETERMINED" : "BUSINESS";
            decide(path, checked, forms, suggestion);
        }
        out.put("path", path);
        out.put("forms", forms);
        out.put("suggestion", suggestion);
        out.put("starter_pack", starter(checked, suggestion));
        out.put("review", review());
        out.put("disclaimers", DISCLAIMERS);
        out.put("open_review_points", OPEN_REVIEW_POINTS);
        out.put("official_instruction_check_required", true);
        out.put("statutory_form_eligibility_approved", false);
        out.put("ca_required_determined", false);
        out.put("tax_values_released", false);
        out.put("filing_available", false);
        return out;
    }

    /**
     * The suggestion walks two forms in a fixed order: the simpler form of the path first, then the broader one.
     * A broader form is always legally usable once the individual and business facts are settled, so a failed
     * simpler form with an eligible broader form yields a suggestion; everything else asks for more facts.
     */
    private static void decide(String path, Map<String, String> facts, List<Object> forms, Map<String, Object> suggestion) {
        if (path.equals("UNDETERMINED")) {
            List<String> needs = new ArrayList<>(List.of("business_profession"));
            if (facts.get("individual").equals("UNKNOWN")) {
                needs.add("individual");
            }
            suggestion.put("status", "NEEDS_INFORMATION");
            suggestion.put("form", null);
            suggestion.put("reasons", List.of("Business or professional income decides the form family and is not yet declared."));
            suggestion.put("needs_information", needs);
            return;
        }
        String primary = path.equals("NON_BUSINESS") ? "ITR-1" : "ITR-4";
        String fallback = path.equals("NON_BUSINESS") ? "ITR-2" : "ITR-3";
        String first = statusOf(forms, primary);
        if (first.equals("ELIGIBLE")) {
            pick(suggestion, primary, "Every " + primary + " condition is satisfied by your declarations.");
        } else if (first.equals("NOT_ELIGIBLE") && statusOf(forms, fallback).equals("ELIGIBLE")) {
            pick(suggestion, fallback, primary + " is blocked by: " + String.join(", ", strings(byForm(forms, primary).get("blocking_facts"))).replace('_', ' ') + ".");
        } else {
            Set<String> needs = new LinkedHashSet<>(strings(byForm(forms, first.equals("UNDETERMINED") ? primary : fallback).get("missing_facts")));
            suggestion.put("status", "NEEDS_INFORMATION");
            suggestion.put("form", null);
            suggestion.put("reasons", List.of("Some declarations are still unknown, so no form can be suggested yet."));
            suggestion.put("needs_information", new ArrayList<>(needs));
        }
    }

    private static void pick(Map<String, Object> suggestion, String form, String reason) {
        suggestion.put("status", "SUGGESTED_PENDING_REVIEW");
        suggestion.put("form", form);
        suggestion.put("reasons", List.of(reason));
        suggestion.put("needs_information", List.of());
    }

    private static String statusOf(List<Object> forms, String name) {
        return (String) byForm(forms, name).get("status");
    }

    private static List<String> strings(Object value) {
        List<String> out = new ArrayList<>();
        for (Object item : Json.list(value)) {
            out.add((String) item);
        }
        return out;
    }

    /** Product support is a separate gate from legal form applicability. */
    private static Map<String, Object> starter(Map<String, String> facts, Map<String, Object> suggestion) {
        Map<String, Object> out = new LinkedHashMap<>();
        String status;
        if (!suggestion.get("status").equals("SUGGESTED_PENDING_REVIEW")) {
            status = "NOT_DETERMINED";
        } else if (suggestion.get("form").equals("ITR-1") && facts.get("house_property").equals("NONE")
            && facts.get("capital_gains").equals("NONE") && facts.get("agricultural_income").equals("NONE")) {
            status = "POSSIBLY_WITHIN_STARTER_PREPARATION_SCOPE";
        } else {
            status = "OUTSIDE_STARTER_PREPARATION_SCOPE";
        }
        out.put("status", status);
        out.put("note", "The starter pack prepares salary and ordinary interest only, for ages 18 to 59 throughout the year. Age is not asked here, so confirm the preparation-scope checklist separately. A form that is legally usable can still be outside what this product prepares.");
        return out;
    }

    public static Map<String, Object> publicGuide(Map<String, Object> body) {
        Workspace.fields(body, "facts");
        Map<String, Object> out = new LinkedHashMap<>(evaluate(parseFacts(body.get("facts"))));
        out.put("stored", false);
        return out;
    }

    /** Case-bound declaration. Requires an explicit review flag, like the ITR scope declaration. */
    public static Map<String, Object> save(Map<String, Object> body) {
        if (!Workspace.text(body, "period", 1, 32).equals(PERIOD)) {
            throw problem("FORM_PERIOD_UNSUPPORTED");
        }
        if (!Workspace.flag(body, "facts_reviewed")) {
            throw problem("FORM_EXPLICIT_FACT_REVIEW_REQUIRED");
        }
        Map<String, Object> saved = new LinkedHashMap<>();
        saved.put("period", PERIOD);
        saved.put("facts", parseFacts(body.get("facts")));
        saved.put("facts_reviewed", true);
        saved.put("version", Workspace.id());
        saved.put("declaration_only", true);
        return saved;
    }

    static Map<String, Object> saved(Map<String, Object> row) {
        Object tools = row.get("self_service");
        if (tools == null) {
            return null;
        }
        Object value = Json.map(tools).get("form_facts");
        return value == null ? null : Json.map(value);
    }

    public static Map<String, Object> projection(Map<String, Object> saved) {
        Map<String, String> facts = saved == null ? defaultFacts() : parseFacts(saved.get("facts"));
        Map<String, Object> out = new LinkedHashMap<>(evaluate(facts));
        out.put("declared", saved != null);
        out.put("facts_reviewed", saved != null && Boolean.TRUE.equals(saved.get("facts_reviewed")));
        out.put("version", saved == null ? "" : saved.get("version"));
        return out;
    }

    /** How an ITR scope question relates to the form declarations. */
    private record Link(String question, String direction, List<String> facts) { }

    /**
     * TWO_WAY: scope YES means the declared things are there and scope NO means they are not.
     * NO_ONLY: the scope question is wider than the declared facts, so only a scope NO can contradict a present fact.
     * YES_ONLY: only a scope YES can contradict a present fact.
     * UNKNOWN on either side is never a contradiction.
     */
    private static final List<Link> LINKS = List.of(
        new Link("individual", "TWO_WAY", List.of("individual")),
        new Link("ordinary_resident", "TWO_WAY", List.of("residency")),
        new Link("business_or_profession", "TWO_WAY", List.of("business_profession")),
        new Link("capital_gains", "TWO_WAY", List.of("capital_gains", "virtual_digital_assets")),
        new Link("house_property", "TWO_WAY", List.of("house_property")),
        new Link("agricultural_income", "TWO_WAY", List.of("agricultural_income")),
        new Link("directorship_or_unlisted_shares", "TWO_WAY", List.of("director", "unlisted_equity")),
        new Link("loss_adjustment", "NO_ONLY", List.of("losses_carried")),
        new Link("foreign_income_or_assets", "NO_ONLY", List.of("foreign_assets", "foreign_income", "foreign_tax_relief")),
        new Link("special_rate_or_other_income", "NO_ONLY", List.of("winnings", "virtual_digital_assets")),
        new Link("salary_and_ordinary_interest_only", "YES_ONLY",
            List.of("business_profession", "capital_gains", "house_property", "agricultural_income", "winnings", "virtual_digital_assets", "foreign_income")));

    /** TRUE: the declared value means the thing is there. FALSE: declared absent. null: unknown. */
    private static Boolean present(String fact, String value) {
        if (value.equals("UNKNOWN")) {
            return null;
        }
        return switch (fact) {
            case "business_profession", "capital_gains", "house_property", "agricultural_income" -> !value.equals("NONE");
            case "residency" -> value.equals("ROR");
            default -> value.equals("YES");
        };
    }

    /**
     * Contradictions between the person's ITR scope answers and the form declarations. Both are the person's own
     * declarations. This only reports that they disagree; it never changes either of them and never repairs anything.
     */
    static List<Map<String, Object>> conflicts(Map<String, Object> scopeAnswers, Map<String, Object> savedForm) {
        List<Map<String, Object>> out = new ArrayList<>();
        if (scopeAnswers == null || savedForm == null) {
            return out;
        }
        Map<String, String> facts = parseFacts(savedForm.get("facts"));
        for (Link link : LINKS) {
            Object answer = scopeAnswers.get(link.question());
            if (!"YES".equals(answer) && !"NO".equals(answer)) {
                continue;
            }
            boolean yes = answer.equals("YES");
            boolean anyPresent = false;
            boolean allAbsent = true;
            List<String> presentFacts = new ArrayList<>();
            for (String key : link.facts()) {
                Boolean p = present(key, facts.get(key));
                if (Boolean.TRUE.equals(p)) {
                    anyPresent = true;
                    presentFacts.add(key);
                }
                if (!Boolean.FALSE.equals(p)) {
                    allAbsent = false;
                }
            }
            List<String> deciding;
            if (yes && link.direction().equals("TWO_WAY") && allAbsent) {
                deciding = link.facts();
            } else if (yes && link.direction().equals("YES_ONLY") && anyPresent) {
                deciding = presentFacts;
            } else if (!yes && !link.direction().equals("YES_ONLY") && anyPresent) {
                deciding = presentFacts;
            } else {
                continue;
            }
            Map<String, Object> decided = new LinkedHashMap<>();
            List<String> parts = new ArrayList<>();
            for (String key : deciding) {
                Fact fact = FACTS.get(key);
                decided.put(key, facts.get(key));
                parts.add(fact.label().replaceAll("\\.$", "") + ": " + fact.options().get(facts.get(key)));
            }
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("code", "SCOPE_FORM_CONFLICT");
            item.put("scope_question", link.question());
            item.put("scope_answer", answer);
            item.put("form_facts", decided);
            item.put("message", "The ITR scope answer is " + (yes ? "Yes" : "No") + " to \""
                + SelfServicePreparation.QUESTIONS.get(link.question()).replaceAll("\\.$", "")
                + "\", but the form declarations say " + String.join("; ", parts) + ".");
            out.add(item);
        }
        return out;
    }

    /** Small projection for the ITR readiness screen. */
    static Map<String, Object> summary(Map<String, Object> row) {
        Map<String, Object> full = projection(saved(row));
        Map<String, Object> suggestion = Json.map(full.get("suggestion"));
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("declared", full.get("declared"));
        out.put("status", suggestion.get("status"));
        out.put("suggested_form", suggestion.get("form"));
        out.put("independent_review", "PENDING");
        out.put("official_instruction_check_required", true);
        return out;
    }
}
