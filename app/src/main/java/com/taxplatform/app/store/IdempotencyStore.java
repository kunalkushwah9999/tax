package com.taxplatform.app.store;

import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Pattern;

/** Idempotency-Key bookkeeping. Scope = tenant + user + route + key. A key never changes meaning: same key with a
 *  different request fingerprint is MISMATCH, even after the first call finished. Entries expire at created + ttl. */
public final class IdempotencyStore {
    public enum State { NEW, REPLAY, IN_PROGRESS, MISMATCH }

    public record Stored(int status, String body) {}

    public record Begin(State state, Stored stored) {}

    private record Entry(byte[] fp, boolean done, Stored stored, long expiresMs, long inProgressUntilMs) {}

    public static final Pattern KEY = Pattern.compile("^[A-Za-z0-9_-]{16,64}$");

    private final long ttlMs;
    private final long inProgressMs;
    private final Map<String, Entry> map = new HashMap<>();

    public IdempotencyStore(long ttlMs, long inProgressMs) {
        this.ttlMs = ttlMs;
        this.inProgressMs = inProgressMs;
    }

    private static String scope(String tenant, String user, String route, String key) {
        return tenant.length() + ":" + tenant + "|" + user.length() + ":" + user + "|" + route.length() + ":" + route + "|" + key;
    }

    public synchronized Begin begin(String tenant, String user, String route, String key, byte[] fp, long now) {
        if (key == null || !KEY.matcher(key).matches()) throw new StoreException(StoreException.Code.IDEMPOTENCY_KEY_INVALID, "key");
        String k = scope(tenant, user, route, key);
        Entry e = map.get(k);
        if (e != null && now >= e.expiresMs()) { map.remove(k); e = null; }                       // expired exactly at created + ttl
        if (e != null && !e.done() && now >= e.inProgressUntilMs()) { map.remove(k); e = null; }  // first attempt crashed: allow a retry
        if (e == null) {
            map.put(k, new Entry(fp.clone(), false, null, now + ttlMs, now + inProgressMs));
            return new Begin(State.NEW, null);
        }
        if (!MessageDigest.isEqual(e.fp(), fp)) return new Begin(State.MISMATCH, null);
        return e.done() ? new Begin(State.REPLAY, e.stored()) : new Begin(State.IN_PROGRESS, null);
    }

    /** Stores the outcome. Transient outcomes (5xx, 408, 429) are NOT stored: the key is released so a retry can run. */
    public synchronized boolean complete(String tenant, String user, String route, String key, int status, String body, long now) {
        String k = scope(tenant, user, route, key);
        Entry e = map.get(k);
        if (e == null || e.done()) return false;
        if (status >= 500 || status == 408 || status == 429) { map.remove(k); return false; }
        map.put(k, new Entry(e.fp(), true, new Stored(status, body), e.expiresMs(), e.inProgressUntilMs()));
        return true;
    }

    public synchronized void abandon(String tenant, String user, String route, String key) {
        String k = scope(tenant, user, route, key);
        Entry e = map.get(k);
        if (e != null && !e.done()) map.remove(k);
    }

    public synchronized int sweep(long now) {
        int before = map.size();
        map.values().removeIf(e -> now >= e.expiresMs());
        return before - map.size();
    }

    public synchronized int size() {
        return map.size();
    }
}
