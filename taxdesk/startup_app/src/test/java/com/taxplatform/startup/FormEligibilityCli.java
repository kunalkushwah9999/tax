package com.taxplatform.startup;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * JSON-lines bridge used only to compare the Java engine with the separate Python verifier.
 * One declared-facts object per input line; one reply object per output line. It stores nothing.
 * A line holding "scope_answers" and "facts" instead asks for the contradictions between ITR scope answers and the
 * form declarations.
 */
public final class FormEligibilityCli {
    private FormEligibilityCli() { }

    public static void main(String[] args) throws IOException {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintStream out = new PrintStream(System.out, false, StandardCharsets.UTF_8);
        String line;
        while ((line = in.readLine()) != null) {
            Map<String, Object> reply = new LinkedHashMap<>();
            try {
                Map<String, Object> input = Json.object(line.getBytes(StandardCharsets.UTF_8));
                if (input.containsKey("scope_answers")) {
                    Map<String, Object> saved = new LinkedHashMap<>();
                    saved.put("facts", input.get("facts"));
                    reply.put("ok", true);
                    reply.put("conflicts", FormEligibility.conflicts(Json.map(input.get("scope_answers")), saved));
                } else {
                    Map<String, Object> request = new LinkedHashMap<>();
                    request.put("facts", input);
                    reply.put("ok", true);
                    reply.put("result", FormEligibility.publicGuide(request));
                }
            } catch (Workspace.Problem e) {
                reply.put("ok", false);
                reply.put("error", e.code);
            } catch (IllegalArgumentException e) {
                reply.put("ok", false);
                reply.put("error", "INVALID_REQUEST");
            }
            out.println(Json.encode(reply));
        }
        out.flush();
    }
}
