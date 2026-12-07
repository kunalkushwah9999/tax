package com.taxplatform.startup;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Random;
import java.util.Set;

/** Form-applicability guidance invariants. This is engineering verification, never an independent tax or CA approval. */
public final class FormEligibilityTests {
    private static int passed, generated;
    private FormEligibilityTests() { }

    static Map<String, Object> body(Object... pairs) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i < pairs.length; i += 2) {
            m.put((String) pairs[i], pairs[i + 1]);
        }
        return m;
    }

    static void eq(Object a, Object b) {
        if (!Objects.equals(a, b)) {
            throw new AssertionError(a + " != " + b);
        }
    }

    static void check(String name, Runnable test) {
        test.run();
        passed++;
        System.out.println("PASS " + name);
    }

    static void fail(String code, Runnable test) {
        try {
            test.run();
            throw new AssertionError("accepted: " + code);
        } catch (Workspace.Problem e) {
            eq(e.code, code);
        }
    }

    /** A resident salaried individual with no other income: the plain ITR-1 profile. */
    static Map<String, String> base(String... overrides) {
        Map<String, String> m = new LinkedHashMap<>();
        m.put("individual", "YES");
        m.put("residency", "ROR");
        m.put("income_above_50_lakh", "NO");
        m.put("business_profession", "NONE");
        m.put("capital_gains", "NONE");
        m.put("losses_carried", "NO");
        m.put("house_property", "NONE");
        m.put("agricultural_income", "NONE");
        m.put("winnings", "NO");
        m.put("virtual_digital_assets", "NO");
        m.put("foreign_assets", "NO");
        m.put("foreign_income", "NO");
        m.put("foreign_tax_relief", "NO");
        m.put("director", "NO");
        m.put("unlisted_equity", "NO");
        m.put("esop_deferred_tax", "NO");
        m.put("tds_194n", "NO");
        for (int i = 0; i < overrides.length; i += 2) {
            if (!m.containsKey(overrides[i])) {
                throw new AssertionError("unknown fact " + overrides[i]);
            }
            m.put(overrides[i], overrides[i + 1]);
        }
        return m;
    }

    static Map<String, String> allUnknown() {
        Map<String, String> m = base();
        m.replaceAll((k, v) -> "UNKNOWN");
        return m;
    }

    /** All fourteen ITR scope questions UNKNOWN, with the given answers. */
    static Map<String, Object> scope(String... overrides) {
        Map<String, Object> m = new LinkedHashMap<>();
        SelfServicePreparation.QUESTIONS.keySet().forEach(k -> m.put(k, "UNKNOWN"));
        for (int i = 0; i < overrides.length; i += 2) {
            if (!m.containsKey(overrides[i])) {
                throw new AssertionError("unknown scope question " + overrides[i]);
            }
            m.put(overrides[i], overrides[i + 1]);
        }
        return m;
    }

    /** One contradiction is expected (or none) when only this scope question is answered and only the listed facts are declared. */
    static void conflict(boolean expected, String question, String answer, String... factPairs) {
        Map<String, String> facts = allUnknown();
        for (int i = 0; i < factPairs.length; i += 2) {
            if (!facts.containsKey(factPairs[i])) {
                throw new AssertionError("unknown fact " + factPairs[i]);
            }
            facts.put(factPairs[i], factPairs[i + 1]);
        }
        List<Map<String, Object>> found = FormEligibility.conflicts(scope(question, answer), Map.<String, Object>of("facts", new LinkedHashMap<String, String>(facts)));
        eq(found.size(), expected ? 1 : 0);
        if (expected) {
            eq(found.get(0).get("code"), "SCOPE_FORM_CONFLICT");
            eq(found.get(0).get("scope_question"), question);
            eq(found.get(0).get("scope_answer"), answer);
        }
    }

    static List<String> taskCodes(Map<String, Object> readiness) {
        List<String> out = new ArrayList<>();
        for (Object raw : Json.list(readiness.get("tasks"))) {
            out.add((String) Json.map(raw).get("code"));
        }
        return out;
    }

    static Object taskStatus(Map<String, Object> readiness, String code) {
        for (Object raw : Json.list(readiness.get("tasks"))) {
            if (Json.map(raw).get("code").equals(code)) {
                return Json.map(raw).get("status");
            }
        }
        return null;
    }

    static Set<String> conflictQuestions(Object conflicts) {
        Set<String> out = new HashSet<>();
        for (Object raw : Json.list(conflicts)) {
            out.add((String) Json.map(raw).get("scope_question"));
        }
        return out;
    }

    static Map<String, Object> form(Map<String, Object> result, String name) {
        for (Object raw : Json.list(result.get("forms"))) {
            Map<String, Object> f = Json.map(raw);
            if (f.get("form").equals(name)) {
                return f;
            }
        }
        throw new AssertionError("form " + name);
    }

    static String status(Map<String, Object> result, String name) {
        return (String) form(result, name).get("status");
    }

    static Map<String, Object> suggestion(Map<String, Object> result) {
        return Json.map(result.get("suggestion"));
    }

    static List<String> strings(Object value) {
        List<String> out = new ArrayList<>();
        for (Object item : Json.list(value)) {
            out.add((String) item);
        }
        return out;
    }

    static void statuses(Map<String, Object> r, String one, String two, String three, String four) {
        eq(status(r, "ITR-1"), one);
        eq(status(r, "ITR-2"), two);
        eq(status(r, "ITR-3"), three);
        eq(status(r, "ITR-4"), four);
    }

    /** Re-derives every status from the per-rule results and checks the suggestion against those statuses. */
    static void invariants(Map<String, String> facts) {
        Map<String, Object> r = FormEligibility.evaluate(facts);
        eq(Json.encode(r), Json.encode(FormEligibility.evaluate(new LinkedHashMap<>(facts))));
        eq(r.get("filing_available"), false);
        eq(r.get("tax_values_released"), false);
        eq(r.get("ca_required_determined"), false);
        eq(r.get("statutory_form_eligibility_approved"), false);
        eq(r.get("official_instruction_check_required"), true);
        Set<String> eligible = new HashSet<>();
        for (String name : FormEligibility.FORMS) {
            Map<String, Object> f = form(r, name);
            String st = (String) f.get("status");
            if (facts.get("individual").equals("NO")) {
                eq(st, "NOT_ASSESSED");
                eq(Json.list(f.get("rules")).size(), 0);
                continue;
            }
            boolean failed = false, unknown = false;
            Set<String> blocking = new HashSet<>(), missing = new HashSet<>();
            for (Object raw : Json.list(f.get("rules"))) {
                Map<String, Object> rule = Json.map(raw);
                String result = (String) rule.get("result"), fact = (String) rule.get("fact");
                eq(result.equals("UNKNOWN"), facts.get(fact).equals("UNKNOWN"));
                if (result.equals("FAIL")) {
                    failed = true;
                    blocking.add(fact);
                }
                if (result.equals("UNKNOWN")) {
                    unknown = true;
                    missing.add(fact);
                }
            }
            eq(st, failed ? "NOT_ELIGIBLE" : unknown ? "UNDETERMINED" : "ELIGIBLE");
            eq(new HashSet<>(strings(f.get("blocking_facts"))), blocking);
            eq(new HashSet<>(strings(f.get("missing_facts"))), st.equals("UNDETERMINED") ? missing : Set.of());
            if (st.equals("ELIGIBLE")) {
                eligible.add(name);
            }
        }
        Map<String, Object> s = suggestion(r);
        Object chosen = s.get("form");
        if (chosen != null) {
            eq(s.get("status"), "SUGGESTED_PENDING_REVIEW");
            eq(eligible.contains((String) chosen), true);
            if (chosen.equals("ITR-2")) {
                eq(status(r, "ITR-1"), "NOT_ELIGIBLE");
            }
            if (chosen.equals("ITR-3")) {
                eq(status(r, "ITR-4"), "NOT_ELIGIBLE");
            }
            eq(Set.of("ITR-1", "ITR-2", "ITR-3", "ITR-4").contains((String) chosen), true);
        } else {
            eq(s.get("status").equals("SUGGESTED_PENDING_REVIEW"), false);
        }
        eq(Json.map(r.get("starter_pack")).get("status").equals("POSSIBLY_WITHIN_STARTER_PREPARATION_SCOPE"), "ITR-1".equals(chosen)
            && facts.get("house_property").equals("NONE") && facts.get("capital_gains").equals("NONE") && facts.get("agricultural_income").equals("NONE"));
        generated++;
    }

    /** A missing summary is a failed assertion, not a crash, so removing it is reported as a behaviour difference. */
    static Map<String, Object> guidance(Workspace w, String actor, String id) {
        Map<String, Object> readiness = w.itrReadiness(actor, id);
        eq(readiness.containsKey("form_guidance"), true);
        return Json.map(readiness.get("form_guidance"));
    }

    /** A rejected retry is a failed assertion, not a crash, so a broken replay path is reported as a behaviour difference. */
    static Object retryStatus(Workspace w, String actor, String id, Map<String, Object> request) {
        try {
            return w.saveFormFacts(actor, id, request).get("status");
        } catch (Workspace.Problem e) {
            throw new AssertionError("retry rejected with " + e.code);
        }
    }

    static Map<String, Object> saveBody(Workspace w, String actor, String id, Map<String, String> facts) {
        return body("request_id", Workspace.id(), "expected_revision", w.readCase(actor, id).get("revision"), "period", FormEligibility.PERIOD, "facts", new LinkedHashMap<>(facts), "facts_reviewed", true);
    }

    public static void main(String[] args) throws Exception {
        List<Map<String, Object>> catalogFacts = new ArrayList<>();
        for (Object raw : Json.list(FormEligibility.catalog().get("facts"))) {
            catalogFacts.add(Json.map(raw));
        }

        check("catalog has 17 declared facts, UNKNOWN first, and every rule cites a known source", () -> {
            eq(catalogFacts.size(), 17);
            Set<String> keys = new HashSet<>();
            for (Map<String, Object> fact : catalogFacts) {
                keys.add((String) fact.get("key"));
                eq(Json.map(Json.list(fact.get("options")).get(0)).get("value"), "UNKNOWN");
            }
            eq(keys, base().keySet());
            Set<String> sources = new HashSet<>();
            for (Object raw : Json.list(FormEligibility.catalog().get("sources"))) {
                sources.add((String) Json.map(raw).get("code"));
            }
            Map<String, Object> r = FormEligibility.evaluate(base());
            int rules = 0;
            for (String name : FormEligibility.FORMS) {
                for (Object raw : Json.list(form(r, name).get("rules"))) {
                    Map<String, Object> rule = Json.map(raw);
                    eq(keys.contains((String) rule.get("fact")), true);
                    eq(Json.list(rule.get("basis")).isEmpty(), false);
                    for (Object code : Json.list(rule.get("basis"))) {
                        eq(sources.contains((String) code), true);
                    }
                    rules++;
                }
            }
            eq(rules, 37);
            Map<String, Object> review = Json.map(FormEligibility.catalog().get("review"));
            eq(review.get("independent_review"), "PENDING");
            eq(review.get("reviewer_cases_approved"), 0L);
            eq(review.get("reviewer_cases_total"), 12L);
        });

        check("plain salaried resident reaches ITR-1 only as a pending-review suggestion", () -> {
            Map<String, Object> r = FormEligibility.evaluate(base());
            statuses(r, "ELIGIBLE", "ELIGIBLE", "NOT_ELIGIBLE", "NOT_ELIGIBLE");
            eq(suggestion(r).get("status"), "SUGGESTED_PENDING_REVIEW");
            eq(suggestion(r).get("form"), "ITR-1");
            eq(r.get("path"), "NON_BUSINESS");
            eq(Json.map(r.get("starter_pack")).get("status"), "POSSIBLY_WITHIN_STARTER_PREPARATION_SCOPE");
            eq(r.get("statutory_form_eligibility_approved"), false);
            eq(r.get("filing_available"), false);
            eq(r.get("tax_values_released"), false);
            eq(r.get("ca_required_determined"), false);
            eq(r.get("official_instruction_check_required"), true);
            eq(r.get("format"), "ITR_FORM_APPLICABILITY_GUIDANCE_NOT_A_RETURN");
        });

        check("all-unknown declarations make every form undetermined and request the deciding facts", () -> {
            Map<String, Object> r = FormEligibility.evaluate(allUnknown());
            statuses(r, "UNDETERMINED", "UNDETERMINED", "UNDETERMINED", "UNDETERMINED");
            eq(suggestion(r).get("status"), "NEEDS_INFORMATION");
            eq(suggestion(r).get("form"), null);
            eq(strings(suggestion(r).get("needs_information")), List.of("business_profession", "individual"));
            eq(r.get("path"), "UNDETERMINED");
            eq(Json.map(r.get("starter_pack")).get("status"), "NOT_DETERMINED");
        });

        check("one unknown fact stops every form that relies on it from becoming eligible", () -> {
            for (String key : base().keySet()) {
                Map<String, String> facts = base(key, "UNKNOWN");
                Map<String, Object> r = FormEligibility.evaluate(facts);
                for (String name : FormEligibility.FORMS) {
                    boolean relies = false;
                    for (Object raw : Json.list(form(r, name).get("rules"))) {
                        relies |= Json.map(raw).get("fact").equals(key);
                    }
                    if (relies) {
                        eq(status(r, name).equals("ELIGIBLE"), false);
                    }
                }
                eq("ITR-1".equals(suggestion(r).get("form")), false);
                invariants(facts);
            }
        });

        check("unknown residency leaves the simpler form open instead of silently choosing the broader one", () -> {
            Map<String, Object> r = FormEligibility.evaluate(base("residency", "UNKNOWN"));
            statuses(r, "UNDETERMINED", "ELIGIBLE", "NOT_ELIGIBLE", "NOT_ELIGIBLE");
            eq(suggestion(r).get("status"), "NEEDS_INFORMATION");
            eq(suggestion(r).get("form"), null);
            eq(strings(suggestion(r).get("needs_information")), List.of("residency"));
        });

        check("every ITR-1 bar blocks ITR-1, names the blocking fact and moves the suggestion to ITR-2", () -> {
            String[][] bars = {
                {"residency", "RNOR"}, {"residency", "NON_RESIDENT"}, {"income_above_50_lakh", "YES"}, {"capital_gains", "OTHER"},
                {"losses_carried", "YES"}, {"house_property", "MORE_THAN_TWO"}, {"agricultural_income", "ABOVE_5000"}, {"winnings", "YES"},
                {"virtual_digital_assets", "YES"}, {"foreign_assets", "YES"}, {"foreign_income", "YES"}, {"foreign_tax_relief", "YES"},
                {"director", "YES"}, {"unlisted_equity", "YES"}, {"esop_deferred_tax", "YES"}, {"tds_194n", "YES"}};
            for (String[] bar : bars) {
                Map<String, String> facts = base(bar[0], bar[1]);
                Map<String, Object> r = FormEligibility.evaluate(facts);
                eq(status(r, "ITR-1"), "NOT_ELIGIBLE");
                eq(strings(form(r, "ITR-1").get("blocking_facts")), List.of(bar[0]));
                eq(status(r, "ITR-2"), "ELIGIBLE");
                eq(suggestion(r).get("form"), "ITR-2");
                eq(Json.map(r.get("starter_pack")).get("status"), "OUTSIDE_STARTER_PREPARATION_SCOPE");
                invariants(facts);
            }
        });

        check("values inside the ITR-1 limits keep ITR-1 but fall outside the starter preparation pack", () -> {
            String[][] inside = {{"capital_gains", "LTCG_112A_WITHIN_LIMIT"}, {"house_property", "ONE"}, {"house_property", "TWO"}, {"agricultural_income", "UP_TO_5000"}};
            for (String[] edge : inside) {
                Map<String, String> facts = base(edge[0], edge[1]);
                Map<String, Object> r = FormEligibility.evaluate(facts);
                eq(status(r, "ITR-1"), "ELIGIBLE");
                eq(suggestion(r).get("form"), "ITR-1");
                eq(Json.map(r.get("starter_pack")).get("status"), "OUTSIDE_STARTER_PREPARATION_SCOPE");
                invariants(facts);
            }
        });

        check("presumptive business income chooses ITR-4 and other business income chooses ITR-3", () -> {
            Map<String, Object> r = FormEligibility.evaluate(base("business_profession", "PRESUMPTIVE_ONLY"));
            statuses(r, "NOT_ELIGIBLE", "NOT_ELIGIBLE", "ELIGIBLE", "ELIGIBLE");
            eq(suggestion(r).get("form"), "ITR-4");
            eq(r.get("path"), "BUSINESS");
            eq(Json.map(r.get("starter_pack")).get("status"), "OUTSIDE_STARTER_PREPARATION_SCOPE");
            r = FormEligibility.evaluate(base("business_profession", "REGULAR_OR_OTHER"));
            statuses(r, "NOT_ELIGIBLE", "NOT_ELIGIBLE", "ELIGIBLE", "NOT_ELIGIBLE");
            eq(strings(form(r, "ITR-4").get("blocking_facts")), List.of("business_profession"));
            eq(suggestion(r).get("form"), "ITR-3");
        });

        check("every ITR-4 bar moves a presumptive filer to ITR-3 with the blocking fact named", () -> {
            String[][] bars = {
                {"residency", "RNOR"}, {"residency", "NON_RESIDENT"}, {"income_above_50_lakh", "YES"}, {"capital_gains", "OTHER"},
                {"losses_carried", "YES"}, {"house_property", "MORE_THAN_TWO"}, {"agricultural_income", "ABOVE_5000"}, {"winnings", "YES"},
                {"virtual_digital_assets", "YES"}, {"foreign_assets", "YES"}, {"foreign_income", "YES"}, {"foreign_tax_relief", "YES"},
                {"director", "YES"}, {"unlisted_equity", "YES"}, {"esop_deferred_tax", "YES"}};
            for (String[] bar : bars) {
                Map<String, String> facts = base("business_profession", "PRESUMPTIVE_ONLY", bar[0], bar[1]);
                Map<String, Object> r = FormEligibility.evaluate(facts);
                eq(status(r, "ITR-4"), "NOT_ELIGIBLE");
                eq(strings(form(r, "ITR-4").get("blocking_facts")), List.of(bar[0]));
                eq(status(r, "ITR-3"), "ELIGIBLE");
                eq(suggestion(r).get("form"), "ITR-3");
                invariants(facts);
            }
            Map<String, String> edge = base("business_profession", "PRESUMPTIVE_ONLY", "capital_gains", "LTCG_112A_WITHIN_LIMIT", "house_property", "TWO", "agricultural_income", "UP_TO_5000");
            eq(suggestion(FormEligibility.evaluate(edge)).get("form"), "ITR-4");
        });

        check("section 194N bars ITR-1 only: the notified ITR-4 form does not list it, so it neither bars nor blocks ITR-4", () -> {
            Map<String, String> yes = base("business_profession", "PRESUMPTIVE_ONLY", "tds_194n", "YES");
            Map<String, Object> r = FormEligibility.evaluate(yes);
            eq(status(r, "ITR-4"), "ELIGIBLE");
            eq(strings(form(r, "ITR-4").get("blocking_facts")), List.of());
            eq(suggestion(r).get("form"), "ITR-4");
            invariants(yes);
            Map<String, String> unknown = base("business_profession", "PRESUMPTIVE_ONLY", "tds_194n", "UNKNOWN");
            r = FormEligibility.evaluate(unknown);
            eq(status(r, "ITR-4"), "ELIGIBLE");
            eq(suggestion(r).get("form"), "ITR-4");
            invariants(unknown);
            for (Object raw : Json.list(form(r, "ITR-4").get("rules"))) {
                eq(Json.map(raw).get("fact").equals("tds_194n"), false);
            }
            int itr1 = 0;
            for (Object raw : Json.list(form(r, "ITR-1").get("rules"))) {
                itr1 += Json.map(raw).get("fact").equals("tds_194n") ? 1 : 0;
            }
            eq(itr1, 1);
        });

        check("ITR scope answers against form declarations: only certain contradictions are reported", () -> {
            // nothing is ever reported when either side is missing or unknown
            Map<String, Object> noForm = null;
            eq(FormEligibility.conflicts(scope("business_or_profession", "NO"), noForm).size(), 0);
            eq(FormEligibility.conflicts(null, Map.<String, Object>of("facts", new LinkedHashMap<String, String>(base("business_profession", "PRESUMPTIVE_ONLY")))).size(), 0);
            eq(FormEligibility.conflicts(scope(), Map.<String, Object>of("facts", new LinkedHashMap<String, String>(base("business_profession", "PRESUMPTIVE_ONLY")))).size(), 0);
            eq(FormEligibility.conflicts(scope("business_or_profession", "NO"), Map.<String, Object>of("facts", new LinkedHashMap<String, String>(allUnknown()))).size(), 0);
            // individual
            conflict(true, "individual", "NO", "individual", "YES");
            conflict(true, "individual", "YES", "individual", "NO");
            conflict(false, "individual", "YES", "individual", "YES");
            conflict(false, "individual", "NO", "individual", "NO");
            conflict(false, "individual", "YES", "individual", "UNKNOWN");
            conflict(false, "individual", "UNKNOWN", "individual", "NO");
            // residency
            conflict(true, "ordinary_resident", "YES", "residency", "RNOR");
            conflict(true, "ordinary_resident", "YES", "residency", "NON_RESIDENT");
            conflict(false, "ordinary_resident", "YES", "residency", "ROR");
            conflict(true, "ordinary_resident", "NO", "residency", "ROR");
            conflict(false, "ordinary_resident", "NO", "residency", "RNOR");
            conflict(false, "ordinary_resident", "NO", "residency", "NON_RESIDENT");
            conflict(false, "ordinary_resident", "YES", "residency", "UNKNOWN");
            // business or profession
            conflict(true, "business_or_profession", "NO", "business_profession", "PRESUMPTIVE_ONLY");
            conflict(true, "business_or_profession", "NO", "business_profession", "REGULAR_OR_OTHER");
            conflict(false, "business_or_profession", "NO", "business_profession", "NONE");
            conflict(true, "business_or_profession", "YES", "business_profession", "NONE");
            conflict(false, "business_or_profession", "YES", "business_profession", "PRESUMPTIVE_ONLY");
            conflict(false, "business_or_profession", "YES", "business_profession", "REGULAR_OR_OTHER");
            conflict(false, "business_or_profession", "YES", "business_profession", "UNKNOWN");
            conflict(false, "business_or_profession", "UNKNOWN", "business_profession", "PRESUMPTIVE_ONLY");
            // capital gains, which the scope question also defines to include virtual digital assets
            conflict(true, "capital_gains", "NO", "capital_gains", "LTCG_112A_WITHIN_LIMIT");
            conflict(true, "capital_gains", "NO", "capital_gains", "OTHER");
            conflict(true, "capital_gains", "NO", "capital_gains", "NONE", "virtual_digital_assets", "YES");
            conflict(false, "capital_gains", "NO", "capital_gains", "NONE", "virtual_digital_assets", "NO");
            conflict(true, "capital_gains", "YES", "capital_gains", "NONE", "virtual_digital_assets", "NO");
            conflict(false, "capital_gains", "YES", "capital_gains", "NONE", "virtual_digital_assets", "UNKNOWN");
            conflict(false, "capital_gains", "YES", "capital_gains", "NONE", "virtual_digital_assets", "YES");
            conflict(false, "capital_gains", "YES", "capital_gains", "OTHER", "virtual_digital_assets", "NO");
            conflict(false, "capital_gains", "YES", "capital_gains", "UNKNOWN", "virtual_digital_assets", "NO");
            // house property
            for (String count : List.of("ONE", "TWO", "MORE_THAN_TWO")) {
                conflict(true, "house_property", "NO", "house_property", count);
                conflict(false, "house_property", "YES", "house_property", count);
            }
            conflict(false, "house_property", "NO", "house_property", "NONE");
            conflict(true, "house_property", "YES", "house_property", "NONE");
            conflict(false, "house_property", "YES", "house_property", "UNKNOWN");
            // agricultural income
            conflict(true, "agricultural_income", "NO", "agricultural_income", "UP_TO_5000");
            conflict(true, "agricultural_income", "NO", "agricultural_income", "ABOVE_5000");
            conflict(false, "agricultural_income", "NO", "agricultural_income", "NONE");
            conflict(true, "agricultural_income", "YES", "agricultural_income", "NONE");
            conflict(false, "agricultural_income", "YES", "agricultural_income", "UP_TO_5000");
            // directorship or unlisted shares
            conflict(true, "directorship_or_unlisted_shares", "NO", "director", "YES");
            conflict(true, "directorship_or_unlisted_shares", "NO", "unlisted_equity", "YES");
            conflict(false, "directorship_or_unlisted_shares", "NO", "director", "NO", "unlisted_equity", "NO");
            conflict(true, "directorship_or_unlisted_shares", "YES", "director", "NO", "unlisted_equity", "NO");
            conflict(false, "directorship_or_unlisted_shares", "YES", "director", "NO", "unlisted_equity", "UNKNOWN");
            conflict(false, "directorship_or_unlisted_shares", "YES", "director", "YES", "unlisted_equity", "NO");
            // losses: the scope question is wider than a carried loss, so only a scope NO can be contradicted
            conflict(true, "loss_adjustment", "NO", "losses_carried", "YES");
            conflict(false, "loss_adjustment", "NO", "losses_carried", "NO");
            conflict(false, "loss_adjustment", "YES", "losses_carried", "NO");
            conflict(false, "loss_adjustment", "YES", "losses_carried", "YES");
            // foreign items: wider than the three declared facts, so only a scope NO can be contradicted
            for (String fact : List.of("foreign_assets", "foreign_income", "foreign_tax_relief")) {
                conflict(true, "foreign_income_or_assets", "NO", fact, "YES");
            }
            conflict(false, "foreign_income_or_assets", "NO", "foreign_assets", "NO", "foreign_income", "NO", "foreign_tax_relief", "NO");
            conflict(false, "foreign_income_or_assets", "YES", "foreign_assets", "NO", "foreign_income", "NO", "foreign_tax_relief", "NO");
            conflict(false, "foreign_income_or_assets", "YES", "foreign_assets", "YES");
            // special-rate or other income: only a scope NO can be contradicted
            conflict(true, "special_rate_or_other_income", "NO", "winnings", "YES");
            conflict(true, "special_rate_or_other_income", "NO", "virtual_digital_assets", "YES");
            conflict(false, "special_rate_or_other_income", "NO", "winnings", "NO", "virtual_digital_assets", "NO");
            conflict(false, "special_rate_or_other_income", "YES", "winnings", "NO", "virtual_digital_assets", "NO");
            // salary and ordinary interest only: only a scope YES can be contradicted, by any declared income of another kind
            conflict(true, "salary_and_ordinary_interest_only", "YES", "business_profession", "PRESUMPTIVE_ONLY");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "business_profession", "REGULAR_OR_OTHER");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "capital_gains", "LTCG_112A_WITHIN_LIMIT");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "capital_gains", "OTHER");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "house_property", "ONE");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "agricultural_income", "UP_TO_5000");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "winnings", "YES");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "virtual_digital_assets", "YES");
            conflict(true, "salary_and_ordinary_interest_only", "YES", "foreign_income", "YES");
            conflict(false, "salary_and_ordinary_interest_only", "YES", "losses_carried", "YES");
            conflict(false, "salary_and_ordinary_interest_only", "YES", "foreign_assets", "YES");
            conflict(false, "salary_and_ordinary_interest_only", "YES", "business_profession", "NONE", "capital_gains", "NONE", "house_property", "NONE");
            conflict(false, "salary_and_ordinary_interest_only", "NO", "business_profession", "REGULAR_OR_OTHER");
            // questions with no counterpart in the form declarations never conflict
            for (String question : List.of("adult_under_60_throughout_fy", "audit_or_certification", "notice_or_dispute")) {
                for (String answer : List.of("YES", "NO")) {
                    eq(FormEligibility.conflicts(scope(question, answer), Map.<String, Object>of("facts", new LinkedHashMap<String, String>(base("business_profession", "REGULAR_OR_OTHER")))).size(), 0);
                }
            }
            // the report names the deciding declarations, repairs nothing and leaves its inputs unchanged
            Map<String, Object> answers = scope("business_or_profession", "NO", "salary_and_ordinary_interest_only", "YES", "house_property", "NO");
            Map<String, String> facts = base("business_profession", "PRESUMPTIVE_ONLY", "house_property", "TWO");
            Map<String, Object> savedForm = Map.<String, Object>of("facts", new LinkedHashMap<String, String>(facts));
            Map<String, Object> answersBefore = new LinkedHashMap<>(answers);
            Map<String, String> factsBefore = new LinkedHashMap<>(facts);
            List<Map<String, Object>> found = FormEligibility.conflicts(answers, savedForm);
            eq(found.size(), 3);
            eq(found.get(0).get("scope_question"), "business_or_profession");
            eq(Json.map(found.get(0).get("form_facts")), Map.of("business_profession", "PRESUMPTIVE_ONLY"));
            eq(found.get(1).get("scope_question"), "house_property");
            eq(Json.map(found.get(1).get("form_facts")), Map.of("house_property", "TWO"));
            eq(found.get(2).get("scope_question"), "salary_and_ordinary_interest_only");
            eq(Json.map(found.get(2).get("form_facts")), Map.of("business_profession", "PRESUMPTIVE_ONLY", "house_property", "TWO"));
            // the message quotes the scope question without its final full stop and names the declared value in plain words
            eq(found.get(0).get("message"), "The ITR scope answer is No to \"Business or professional income is present\", but the form declarations say Business or professional income: Presumptive only (44AD, 44ADA, 44AE).");
            eq(found.get(1).get("message"), "The ITR scope answer is No to \"House-property income or loss is present\", but the form declarations say House properties with income or loss in the year: Two.");
            eq(((String) found.get(2).get("message")).startsWith("The ITR scope answer is Yes to \""), true);
            eq(((String) found.get(2).get("message")).endsWith("Business or professional income: Presumptive only (44AD, 44ADA, 44AE); House properties with income or loss in the year: Two."), true);
            for (Map<String, Object> item : found) {
                eq(((String) item.get("message")).contains(".\""), false);
            }
            eq(answers, answersBefore);
            eq(facts, factsBefore);
            // a consistent salaried profile reports nothing
            Map<String, Object> salaried = scope("individual", "YES", "ordinary_resident", "YES", "salary_and_ordinary_interest_only", "YES", "business_or_profession", "NO",
                "capital_gains", "NO", "house_property", "NO", "agricultural_income", "NO", "foreign_income_or_assets", "NO", "special_rate_or_other_income", "NO",
                "loss_adjustment", "NO", "directorship_or_unlisted_shares", "NO");
            eq(FormEligibility.conflicts(salaried, Map.<String, Object>of("facts", new LinkedHashMap<String, String>(base()))).size(), 0);
        });

        check("ITR-2 and ITR-3 depend only on the individual and business facts", () -> {
            Map<String, String> heavy = base("residency", "NON_RESIDENT", "income_above_50_lakh", "YES", "capital_gains", "OTHER", "losses_carried", "YES", "house_property", "MORE_THAN_TWO",
                "agricultural_income", "ABOVE_5000", "winnings", "YES", "virtual_digital_assets", "YES", "foreign_assets", "YES", "foreign_income", "YES", "foreign_tax_relief", "YES",
                "director", "YES", "unlisted_equity", "YES", "esop_deferred_tax", "YES", "tds_194n", "YES");
            Map<String, Object> r = FormEligibility.evaluate(heavy);
            statuses(r, "NOT_ELIGIBLE", "ELIGIBLE", "NOT_ELIGIBLE", "NOT_ELIGIBLE");
            eq(suggestion(r).get("form"), "ITR-2");
            heavy.put("business_profession", "REGULAR_OR_OTHER");
            r = FormEligibility.evaluate(heavy);
            statuses(r, "NOT_ELIGIBLE", "NOT_ELIGIBLE", "ELIGIBLE", "NOT_ELIGIBLE");
            eq(suggestion(r).get("form"), "ITR-3");
            invariants(heavy);
        });

        check("a return that is not for an individual is outside this guide for every form", () -> {
            for (Map<String, String> facts : List.of(base("individual", "NO"), allUnknown(), base("individual", "NO", "business_profession", "REGULAR_OR_OTHER", "foreign_assets", "YES"))) {
                facts.put("individual", "NO");
                Map<String, Object> r = FormEligibility.evaluate(facts);
                statuses(r, "NOT_ASSESSED", "NOT_ASSESSED", "NOT_ASSESSED", "NOT_ASSESSED");
                eq(suggestion(r).get("status"), "OUT_OF_SCOPE_NOT_INDIVIDUAL");
                eq(suggestion(r).get("form"), null);
                eq(r.get("path"), "OUT_OF_SCOPE");
                eq(Json.map(r.get("starter_pack")).get("status"), "NOT_DETERMINED");
                invariants(facts);
            }
        });

        check("a definite bar wins over unknown facts, but unknown business income still blocks a suggestion", () -> {
            Map<String, String> facts = allUnknown();
            facts.put("individual", "YES");
            facts.put("business_profession", "NONE");
            facts.put("foreign_assets", "YES");
            Map<String, Object> r = FormEligibility.evaluate(facts);
            statuses(r, "NOT_ELIGIBLE", "ELIGIBLE", "NOT_ELIGIBLE", "NOT_ELIGIBLE");
            eq(suggestion(r).get("form"), "ITR-2");
            facts.put("business_profession", "UNKNOWN");
            r = FormEligibility.evaluate(facts);
            statuses(r, "NOT_ELIGIBLE", "UNDETERMINED", "UNDETERMINED", "NOT_ELIGIBLE");
            eq(suggestion(r).get("status"), "NEEDS_INFORMATION");
            eq(strings(suggestion(r).get("needs_information")), List.of("business_profession"));
            invariants(facts);
        });

        check("fact parser rejects missing, extra, non-string, unlisted and differently-cased values", () -> {
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.parseFacts(null));
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.parseFacts("YES"));
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.parseFacts(List.of()));
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.parseFacts(new LinkedHashMap<>()));
            Map<String, String> missing = base();
            missing.remove("director");
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.parseFacts(missing));
            Map<String, String> extra = base();
            extra.put("tax_approved", "YES");
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.parseFacts(extra));
            for (Object bad : new Object[] {true, 1L, null, "yes", " YES", "YES ", "MAYBE", "", "ROR"}) {
                Map<String, Object> facts = new LinkedHashMap<>(base());
                facts.put("director", bad);
                fail("FORM_FACT_VALUE_INVALID", () -> FormEligibility.parseFacts(facts));
            }
            Map<String, Object> wrongEnum = new LinkedHashMap<>(base());
            wrongEnum.put("residency", "YES");
            fail("FORM_FACT_VALUE_INVALID", () -> FormEligibility.parseFacts(wrongEnum));
            eq(FormEligibility.parseFacts(base()), base());
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.evaluate(missing));
        });

        check("public guide is stateless, strict about fields and never claims storage", () -> {
            Map<String, Object> r = FormEligibility.publicGuide(body("facts", new LinkedHashMap<>(base())));
            eq(r.get("stored"), false);
            eq(suggestion(r).get("form"), "ITR-1");
            fail("UNEXPECTED_FIELDS", () -> FormEligibility.publicGuide(body("facts", new LinkedHashMap<>(base()), "case_id", "x")));
            fail("UNEXPECTED_FIELDS", () -> FormEligibility.publicGuide(body()));
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.publicGuide(body("facts", "ITR-1")));
        });

        check("saved declaration needs the current period, an explicit review flag and exact facts", () -> {
            Map<String, Object> good = body("period", FormEligibility.PERIOD, "facts", new LinkedHashMap<>(base()), "facts_reviewed", true);
            Map<String, Object> saved = FormEligibility.save(good);
            eq(saved.get("declaration_only"), true);
            eq(saved.get("facts_reviewed"), true);
            eq(saved.get("period"), FormEligibility.PERIOD);
            Map<String, Object> wrongPeriod = new LinkedHashMap<>(good);
            wrongPeriod.put("period", "FY2024-25-AY2025-26");
            fail("FORM_PERIOD_UNSUPPORTED", () -> FormEligibility.save(wrongPeriod));
            Map<String, Object> noReview = new LinkedHashMap<>(good);
            noReview.put("facts_reviewed", false);
            fail("FORM_EXPLICIT_FACT_REVIEW_REQUIRED", () -> FormEligibility.save(noReview));
            Map<String, Object> inferred = new LinkedHashMap<>(good);
            inferred.put("facts_reviewed", "true");
            fail("EXPLICIT_BOOLEAN_REQUIRED", () -> FormEligibility.save(inferred));
            Map<String, Object> noPeriod = new LinkedHashMap<>(good);
            noPeriod.remove("period");
            fail("INVALID_PERIOD", () -> FormEligibility.save(noPeriod));
            Map<String, Object> badFacts = new LinkedHashMap<>(good);
            badFacts.put("facts", new LinkedHashMap<>(Map.of("individual", "YES")));
            fail("FORM_FACTS_REQUIRED", () -> FormEligibility.save(badFacts));
        });

        check("every pair of deviations from three baseline profiles keeps all invariants", () -> {
            List<Map<String, String>> baselines = List.of(base(), base("business_profession", "PRESUMPTIVE_ONLY"), base("business_profession", "REGULAR_OR_OTHER", "residency", "NON_RESIDENT"));
            int before = generated;
            for (Map<String, String> baseline : baselines) {
                invariants(baseline);
                List<String[]> deviations = new ArrayList<>();
                for (Map<String, Object> fact : catalogFacts) {
                    for (Object raw : Json.list(fact.get("options"))) {
                        String value = (String) Json.map(raw).get("value");
                        if (!value.equals(baseline.get((String) fact.get("key")))) {
                            deviations.add(new String[] {(String) fact.get("key"), value});
                        }
                    }
                }
                for (int i = 0; i < deviations.size(); i++) {
                    Map<String, String> one = new LinkedHashMap<>(baseline);
                    one.put(deviations.get(i)[0], deviations.get(i)[1]);
                    invariants(one);
                    for (int j = i + 1; j < deviations.size(); j++) {
                        if (deviations.get(j)[0].equals(deviations.get(i)[0])) {
                            continue;
                        }
                        Map<String, String> two = new LinkedHashMap<>(one);
                        two.put(deviations.get(j)[0], deviations.get(j)[1]);
                        invariants(two);
                    }
                }
            }
            eq(generated - before > 2000, true);
        });

        check("twenty thousand seeded random declarations keep every invariant", () -> {
            Random random = new Random(20261108L);
            for (int n = 0; n < 20000; n++) {
                Map<String, String> facts = new LinkedHashMap<>();
                for (Map<String, Object> fact : catalogFacts) {
                    List<Object> options = Json.list(fact.get("options"));
                    // Bias toward declared answers so that eligible and blocked outcomes both occur often.
                    String value = random.nextInt(8) == 0 ? "UNKNOWN" : (String) Json.map(options.get(1 + random.nextInt(options.size() - 1))).get("value");
                    facts.put((String) fact.get("key"), value);
                }
                invariants(facts);
            }
        });

        Clock clock = Clock.fixed(Instant.parse("2026-11-08T05:00:00Z"), ZoneOffset.UTC);
        Path directory = Files.createTempDirectory("form-eligibility-unit-");
        try (VaultStore store = new VaultStore(directory.resolve("forms.vault"), directory.resolve("forms.key"))) {
            Workspace w = new Workspace(store, clock);
            String owner = (String) w.register(body("username", "form_owner", "display_name", "Synthetic owner", "password", "Synthetic-unit-password-31")).get("id");
            String other = (String) w.register(body("username", "form_other", "display_name", "Other", "password", "Synthetic-unit-password-32")).get("id");
            String staff = (String) w.createOperator("form_staff", "Sample preparer", "Synthetic-unit-password-33", "PREPARER").get("id");
            String admin = (String) w.createOperator("form_admin", "Admin", "Synthetic-unit-password-34", "ADMIN").get("id");
            String id = (String) w.createCase(owner, body("title", "Form declarations", "request_id", Workspace.id())).get("id");

            check("a new case is undeclared, all-unknown and carries the full question catalog", () -> {
                Map<String, Object> r = w.formEligibility(owner, id);
                eq(r.get("declared"), false);
                eq(r.get("facts_reviewed"), false);
                eq(suggestion(r).get("status"), "NEEDS_INFORMATION");
                eq(Json.map(r.get("facts")), new LinkedHashMap<>(allUnknown()));
                eq(Json.list(Json.map(r.get("catalog")).get("facts")).size(), 17);
                Map<String, Object> guidance = guidance(w, owner, id);
                eq(guidance.get("declared"), false);
                eq(guidance.get("suggested_form"), null);
                eq(guidance.get("independent_review"), "PENDING");
                eq(w.itrReadiness(owner, id).get("scope_is_statutory_form_eligibility"), false);
            });

            check("saving facts needs exact fields, an explicit review flag and the current revision", () -> {
                Map<String, Object> b = saveBody(w, owner, id, base());
                Map<String, Object> extra = new LinkedHashMap<>(b);
                extra.put("tax_approved", true);
                fail("UNEXPECTED_FIELDS", () -> w.saveFormFacts(owner, id, extra));
                Map<String, Object> noReview = new LinkedHashMap<>(b);
                noReview.put("facts_reviewed", false);
                fail("FORM_EXPLICIT_FACT_REVIEW_REQUIRED", () -> w.saveFormFacts(owner, id, noReview));
                Map<String, Object> stale = new LinkedHashMap<>(b);
                stale.put("expected_revision", 99L);
                fail("STALE_CASE", () -> w.saveFormFacts(owner, id, stale));
                long revision = ((Number) w.readCase(owner, id).get("revision")).longValue();
                eq(w.saveFormFacts(owner, id, b).get("status"), "APPLIED");
                eq(((Number) w.readCase(owner, id).get("revision")).longValue(), revision + 1);
                Map<String, Object> r = w.formEligibility(owner, id);
                eq(r.get("declared"), true);
                eq(r.get("facts_reviewed"), true);
                eq(suggestion(r).get("form"), "ITR-1");
                eq(guidance(w, owner, id).get("suggested_form"), "ITR-1");
            });

            check("an exact retry replays without a second revision and a changed retry conflicts", () -> {
                Map<String, Object> b = saveBody(w, owner, id, base("house_property", "ONE"));
                long revision = ((Number) w.readCase(owner, id).get("revision")).longValue();
                eq(w.saveFormFacts(owner, id, b).get("status"), "APPLIED");
                eq(retryStatus(w, owner, id, b), "REPLAYED");
                eq(((Number) w.readCase(owner, id).get("revision")).longValue(), revision + 1);
                Map<String, Object> changed = new LinkedHashMap<>(b);
                changed.put("facts", new LinkedHashMap<>(base("house_property", "TWO")));
                fail("IDEMPOTENCY_CONFLICT", () -> w.saveFormFacts(owner, id, changed));
                eq(Json.map(Json.map(w.formEligibility(owner, id).get("facts"))).get("house_property"), "ONE");
            });

            check("declaring forms keeps an earlier ITR scope review current", () -> {
                Map<String, Object> answers = new LinkedHashMap<>();
                SelfServicePreparation.QUESTIONS.keySet().forEach(k -> answers.put(k, "UNKNOWN"));
                w.saveItrScope(owner, id, body("request_id", Workspace.id(), "expected_revision", w.readCase(owner, id).get("revision"), "period", "FY2025-26-AY2026-27", "answers", answers, "answers_reviewed", true));
                eq(w.itrReadiness(owner, id).get("scope_review_current"), true);
                w.saveFormFacts(owner, id, saveBody(w, owner, id, base("business_profession", "PRESUMPTIVE_ONLY")));
                eq(w.itrReadiness(owner, id).get("scope_review_current"), true);
                eq(guidance(w, owner, id).get("suggested_form"), "ITR-4");
                eq(w.itrReadiness(owner, id).get("tax_values_released"), false);
            });

            check("scope answers that contradict the form declarations are reported, block 'complete' and are never repaired", () -> {
                String c = (String) w.createCase(owner, body("title", "Scope versus form", "request_id", Workspace.id())).get("id");
                Set<String> positive = Set.of("individual", "ordinary_resident", "adult_under_60_throughout_fy", "salary_and_ordinary_interest_only");
                Map<String, Object> answers = new LinkedHashMap<>();
                SelfServicePreparation.QUESTIONS.keySet().forEach(k -> answers.put(k, positive.contains(k) ? "YES" : "NO"));
                w.saveItrScope(owner, c, body("request_id", Workspace.id(), "expected_revision", w.readCase(owner, c).get("revision"), "period", "FY2025-26-AY2026-27",
                    "answers", new LinkedHashMap<>(answers), "answers_reviewed", true));
                // scope saved, nothing declared in the form guide: nothing to compare
                Map<String, Object> ready = w.itrReadiness(owner, c);
                eq(Json.list(ready.get("declaration_conflicts")).size(), 0);
                eq(taskCodes(ready).contains("declarations_consistent"), false);
                eq(Json.list(w.formEligibility(owner, c).get("scope_conflicts")).size(), 0);
                // declarations that agree with the scope answers
                w.saveFormFacts(owner, c, saveBody(w, owner, c, base()));
                eq(Json.list(w.itrReadiness(owner, c).get("declaration_conflicts")).size(), 0);
                eq(Json.list(w.formEligibility(owner, c).get("scope_conflicts")).size(), 0);
                // a contradiction: no business income in the scope, presumptive business in the form guide
                w.saveFormFacts(owner, c, saveBody(w, owner, c, base("business_profession", "PRESUMPTIVE_ONLY")));
                ready = w.itrReadiness(owner, c);
                eq(conflictQuestions(ready.get("declaration_conflicts")), Set.of("business_or_profession", "salary_and_ordinary_interest_only"));
                eq(taskStatus(ready, "declarations_consistent"), "ACTION_NEEDED");
                eq(ready.get("status").equals("SUPPORTED_PREPARATION_DECLARED_COMPLETE"), false);
                eq(conflictQuestions(w.formEligibility(owner, c).get("scope_conflicts")), Set.of("business_or_profession", "salary_and_ordinary_interest_only"));
                // nothing was repaired on either side
                eq(Json.map(ready.get("answers")).get("business_or_profession"), "NO");
                eq(Json.map(w.formEligibility(owner, c).get("facts")).get("business_profession"), "PRESUMPTIVE_ONLY");
                // unknown is never a contradiction, and correcting a declaration clears the report
                w.saveFormFacts(owner, c, saveBody(w, owner, c, base("business_profession", "UNKNOWN")));
                ready = w.itrReadiness(owner, c);
                eq(Json.list(ready.get("declaration_conflicts")).size(), 0);
                eq(taskCodes(ready).contains("declarations_consistent"), false);
                eq(Json.list(w.formEligibility(owner, c).get("scope_conflicts")).size(), 0);
            });

            check("other customers, staff and admins cannot read or write form declarations, even with a grant", () -> {
                w.grant(owner, id, body("request_id", Workspace.id(), "expected_revision", w.readCase(owner, id).get("revision"), "preparer_username", "form_staff", "expires_days", 7L, "consent", true));
                eq(w.readCase(staff, id).containsKey("self_service"), false);
                for (String actor : List.of(other, staff, admin)) {
                    fail("CASE_NOT_FOUND", () -> w.formEligibility(actor, id));
                    fail("CASE_NOT_FOUND", () -> w.saveFormFacts(actor, id, saveBody(w, owner, id, base())));
                }
                eq(w.readCase(owner, id).containsKey("self_service"), false);
            });

            check("export carries the declaration as declaration-only and audit holds no declared values", () -> {
                Map<String, Object> exported = Json.map(w.exportCase(owner, id).get("case"));
                Map<String, Object> saved = Json.map(Json.map(exported.get("self_service_preparation")).get("form_facts"));
                eq(saved.get("declaration_only"), true);
                eq(Json.map(saved.get("facts")).get("business_profession"), "PRESUMPTIVE_ONLY");
                String audit = Json.encode(w.audit(admin));
                eq(audit.contains("FORM_FACTS_DECLARED"), true);
                eq(audit.contains("PRESUMPTIVE_ONLY"), false);
            });

            check("a deleted case rejects retained form commands before any receipt lookup", () -> {
                Map<String, Object> retained = saveBody(w, owner, id, base());
                Map<String, Object> row = w.readCase(owner, id);
                w.deleteCase(owner, id, body("expected_revision", row.get("revision"), "confirm", "DELETE"));
                fail("CASE_NOT_FOUND", () -> w.saveFormFacts(owner, id, retained));
                fail("CASE_NOT_FOUND", () -> w.formEligibility(owner, id));
            });
        } finally {
            try (var paths = Files.walk(directory)) {
                for (Path p : paths.sorted(Comparator.reverseOrder()).toList()) {
                    Files.deleteIfExists(p);
                }
            }
        }
        System.out.println(Json.encode(Map.of("form_named_groups", passed, "generated_cases", generated, "independent_tax_approval", false, "filing_available", false)));
    }
}
