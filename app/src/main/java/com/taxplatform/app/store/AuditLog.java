package com.taxplatform.app.store;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;

/** Append-only, per-tenant hash chain. Detects edits, deletions inside the chain and reordering. Dropping the TAIL is only
 *  detectable against an external anchor (head hash stored elsewhere). `detail` must never hold personal data. */
public final class AuditLog {
    public static final String GENESIS = "0".repeat(64);

    public record Event(long seq, String tenantId, long tsMs, String actor, String role, String action, String resourceType,
                        String resourceId, String outcome, String requestId, String detail, String prevHash, String hash) {}

    public record Verify(boolean ok, long firstBadSeq, long checked, String reason) {}

    private final Map<String, List<Event>> chains = new HashMap<>();

    private static String canon(String... parts) {
        StringBuilder sb = new StringBuilder();
        for (String p : parts) sb.append(p.length()).append(':').append(p).append(';');
        return sb.toString();
    }

    static String hashOf(Event e, String prev) {
        String c = canon(prev, Long.toString(e.seq()), e.tenantId(), Long.toString(e.tsMs()), e.actor(), e.role(), e.action(),
                e.resourceType(), e.resourceId(), e.outcome(), e.requestId(), e.detail());
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(c.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException ex) {
            throw new IllegalStateException(ex);
        }
    }

    public synchronized Event append(String tenantId, long tsMs, String actor, String role, String action, String resourceType,
                                     String resourceId, String outcome, String requestId, String detail) {
        List<Event> chain = chains.computeIfAbsent(tenantId, k -> new ArrayList<>());
        String prev = chain.isEmpty() ? GENESIS : chain.get(chain.size() - 1).hash();
        Event draft = new Event(chain.size() + 1L, tenantId, tsMs, actor, role, action, resourceType, resourceId, outcome, requestId, detail, prev, "");
        Event e = new Event(draft.seq(), tenantId, tsMs, actor, role, action, resourceType, resourceId, outcome, requestId, detail, prev, hashOf(draft, prev));
        chain.add(e);
        return e;
    }

    public synchronized String head(String tenantId) {
        List<Event> c = chains.get(tenantId);
        return c == null || c.isEmpty() ? GENESIS : c.get(c.size() - 1).hash();
    }

    public synchronized List<Event> read(String tenantId, long afterSeq, int limit) {
        List<Event> c = chains.getOrDefault(tenantId, List.of());
        List<Event> out = new ArrayList<>();
        for (Event e : c) if (e.seq() > afterSeq && out.size() < limit) out.add(e);
        return out;
    }

    public synchronized Verify verify(String tenantId, String anchorHead) {
        List<Event> c = chains.getOrDefault(tenantId, List.of());
        String prev = GENESIS;
        long n = 0;
        for (int i = 0; i < c.size(); i++) {
            Event e = c.get(i);
            if (e.seq() != i + 1L) return new Verify(false, i + 1L, n, "SEQ_GAP");
            if (!e.prevHash().equals(prev)) return new Verify(false, e.seq(), n, "BROKEN_LINK");
            if (!hashOf(e, prev).equals(e.hash())) return new Verify(false, e.seq(), n, "HASH_MISMATCH");
            prev = e.hash();
            n++;
        }
        if (anchorHead != null && !anchorHead.equals(prev)) return new Verify(false, n + 1, n, "HEAD_MISMATCH");
        return new Verify(true, 0, n, "OK");
    }

    // ---- test hooks (package-private): simulate somebody editing the table directly ----
    synchronized void tamperReplace(String tenantId, int index, Event e) { chains.get(tenantId).set(index, e); }

    synchronized void tamperRemove(String tenantId, int index) { chains.get(tenantId).remove(index); }

    synchronized void tamperSwap(String tenantId, int i, int j) { java.util.Collections.swap(chains.get(tenantId), i, j); }

    synchronized void tamperTruncate(String tenantId, int newSize) {
        List<Event> c = chains.get(tenantId);
        while (c.size() > newSize) c.remove(c.size() - 1);
    }
}
