package com.taxplatform.app.store;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.NavigableMap;
import java.util.Optional;
import java.util.Set;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.LongSupplier;

/** In-memory, tenant-scoped repository used by tests before MySQL is involved. There is NO method that works without a Ctx:
 *  a record of another tenant is never reachable, and an unassigned or hidden record answers NOT_FOUND, never FORBIDDEN. */
public final class TenantRepo {
    public record Ctx(String tenantId, String userId, String role, Set<String> assignedClientIds) {}

    public record Rec(String id, String tenantId, String kind, long version, Map<String, String> fields,
                      boolean deleted, long createdAtMs, long updatedAtMs) {}

    public record Page(List<Rec> items, String nextCursor) {}

    public static final int DEFAULT_LIMIT = 25;
    public static final int MAX_LIMIT = 100;
    private static final Map<String, String> PREFIX = Map.of("client", "cli", "return", "ret", "document", "doc", "consent", "con");
    private static final Set<String> RESERVED = Set.of("id", "tenant_id", "version", "created_at", "updated_at", "created_by", "deleted", "kind");

    private static final class TenantData {
        final ReentrantLock lock = new ReentrantLock();
        final Map<String, TreeMap<String, Rec>> kinds = new java.util.HashMap<>();
    }

    private final ConcurrentHashMap<String, TenantData> tenants = new ConcurrentHashMap<>();
    private final byte[] cursorKey;
    private final LongSupplier clock;

    public TenantRepo(byte[] cursorKey, LongSupplier clock) {
        this.cursorKey = cursorKey.clone();
        this.clock = clock;
    }

    private static StoreException err(StoreException.Code c, String m) {
        return new StoreException(c, m);
    }

    private static void checkFields(Map<String, String> f) {
        if (f == null || f.size() > 64) throw err(StoreException.Code.INVALID_ARGUMENT, "fields");
        for (Map.Entry<String, String> e : f.entrySet()) {
            // mass-assignment guard: server-owned names can never arrive from a caller
            if (e.getKey() == null || RESERVED.contains(e.getKey()) || !e.getKey().matches("[a-z][a-z0-9_]{0,31}")
                    || e.getValue() == null || e.getValue().length() > 10_000) {
                throw err(StoreException.Code.INVALID_ARGUMENT, "field");
            }
        }
    }

    private static boolean canWrite(String role) {
        return role.equals("INDIVIDUAL") || role.equals("FIRM_OWNER") || role.equals("FIRM_ADMIN") || role.equals("STAFF");
    }

    private static boolean visible(Ctx ctx, String kind, Rec r) {
        if (r.deleted() || !r.tenantId().equals(ctx.tenantId())) return false;
        return switch (ctx.role()) {
            case "INDIVIDUAL", "FIRM_OWNER", "FIRM_ADMIN" -> true;
            case "STAFF" -> {
                String cid = kind.equals("client") ? r.id() : r.fields().get("client_id");
                yield cid != null && ctx.assignedClientIds().contains(cid);
            }
            default -> false;                       // PLATFORM_OPS, ANON and unknown roles see no tenant data
        };
    }

    public Rec create(Ctx ctx, String kind, Map<String, String> fields) {
        String prefix = PREFIX.get(kind);
        if (prefix == null) throw err(StoreException.Code.INVALID_ARGUMENT, "kind");
        checkFields(fields);
        if (!canWrite(ctx.role())) throw err(StoreException.Code.FORBIDDEN, "role");
        if (ctx.role().equals("STAFF") && !kind.equals("client")) {
            String cid = fields.get("client_id");
            if (cid == null || !ctx.assignedClientIds().contains(cid)) throw err(StoreException.Code.NOT_FOUND, "client");
        }
        TenantData td = tenants.computeIfAbsent(ctx.tenantId(), k -> new TenantData());
        td.lock.lock();
        try {
            long now = clock.getAsLong();
            String id = Ids.newId(prefix);
            Rec r = new Rec(id, ctx.tenantId(), kind, 1, Map.copyOf(fields), false, now, now);
            td.kinds.computeIfAbsent(kind, k -> new TreeMap<>()).put(id, r);
            return r;
        } finally {
            td.lock.unlock();
        }
    }

    public Optional<Rec> get(Ctx ctx, String kind, String id) {
        TenantData td = tenants.get(ctx.tenantId());
        if (td == null) return Optional.empty();
        td.lock.lock();
        try {
            TreeMap<String, Rec> m = td.kinds.get(kind);
            Rec r = m == null ? null : m.get(id);
            return r != null && visible(ctx, kind, r) ? Optional.of(r) : Optional.empty();
        } finally {
            td.lock.unlock();
        }
    }

    private Rec mutate(Ctx ctx, String kind, String id, Long ifMatch, Map<String, String> patch, boolean delete) {
        if (patch != null) checkFields(patch);
        if (!canWrite(ctx.role())) {
            // hidden records stay hidden for read-only roles too: answer NOT_FOUND unless the role may write at all
            if (get(ctx, kind, id).isEmpty()) throw err(StoreException.Code.NOT_FOUND, "record");
            throw err(StoreException.Code.FORBIDDEN, "role");
        }
        TenantData td = tenants.get(ctx.tenantId());
        if (td == null) throw err(StoreException.Code.NOT_FOUND, "record");
        td.lock.lock();
        try {
            TreeMap<String, Rec> m = td.kinds.get(kind);
            Rec old = m == null ? null : m.get(id);
            if (old == null || !visible(ctx, kind, old)) throw err(StoreException.Code.NOT_FOUND, "record");   // existence first: no probing via 428/412
            if (ifMatch == null) throw err(StoreException.Code.PRECONDITION_REQUIRED, "If-Match");
            if (ifMatch != old.version()) throw err(StoreException.Code.PRECONDITION_FAILED, "version");
            java.util.HashMap<String, String> merged = new java.util.HashMap<>(old.fields());
            if (patch != null) merged.putAll(patch);
            Rec next = new Rec(old.id(), old.tenantId(), old.kind(), old.version() + 1, Map.copyOf(merged),
                    delete, old.createdAtMs(), clock.getAsLong());
            m.put(id, next);
            return next;
        } finally {
            td.lock.unlock();
        }
    }

    public Rec update(Ctx ctx, String kind, String id, Long ifMatch, Map<String, String> patch) {
        return mutate(ctx, kind, id, ifMatch, patch, false);
    }

    /** Soft delete: the row stays (audit, erasure workflow) but is invisible. */
    public Rec delete(Ctx ctx, String kind, String id, Long ifMatch) {
        return mutate(ctx, kind, id, ifMatch, null, true);
    }

    static String filterHash(Map<String, String> f) {
        StringBuilder sb = new StringBuilder();
        for (Map.Entry<String, String> e : new TreeMap<>(f).entrySet()) sb.append(e.getKey().length()).append(':').append(e.getKey()).append('=').append(e.getValue().length()).append(':').append(e.getValue()).append(';');
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(sb.toString().getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static boolean matches(Rec r, Map<String, String> f) {
        for (Map.Entry<String, String> e : f.entrySet()) if (!e.getValue().equals(r.fields().get(e.getKey()))) return false;
        return true;
    }

    /** Newest first (ids are time-ordered). Cursor = last id of the previous page, signed and bound to tenant/route/filter. */
    public Page list(Ctx ctx, String kind, Map<String, String> filter, Integer limit, String cursor, String route) {
        int lim = limit == null ? DEFAULT_LIMIT : limit;
        if (lim < 1 || lim > MAX_LIMIT) throw err(StoreException.Code.INVALID_ARGUMENT, "limit");
        Map<String, String> f = filter == null ? Map.of() : filter;
        for (Map.Entry<String, String> e : f.entrySet()) {
            if (e.getKey() == null || !e.getKey().matches("[a-z][a-z0-9_]{0,31}") || e.getValue() == null || e.getValue().length() > 200) {
                throw err(StoreException.Code.INVALID_ARGUMENT, "filter");
            }
        }
        String fh = filterHash(f);
        String after = cursor == null ? null : Cursor.decode(cursorKey, ctx.tenantId(), route, fh, cursor);
        TenantData td = tenants.get(ctx.tenantId());
        if (td == null) return new Page(List.of(), null);
        td.lock.lock();
        try {
            TreeMap<String, Rec> m = td.kinds.get(kind);
            if (m == null) return new Page(List.of(), null);
            NavigableMap<String, Rec> base = after == null ? m : m.headMap(after, false);
            List<Rec> out = new ArrayList<>();
            boolean more = false;
            for (Rec r : base.descendingMap().values()) {
                if (!visible(ctx, kind, r) || !matches(r, f)) continue;
                if (out.size() == lim) { more = true; break; }
                out.add(r);
            }
            String next = more ? Cursor.encode(cursorKey, ctx.tenantId(), route, fh, out.get(out.size() - 1).id()) : null;
            return new Page(List.copyOf(out), next);
        } finally {
            td.lock.unlock();
        }
    }

    /** Erasure: removes every row of one tenant (the MySQL version also destroys the tenant's data-encryption key). */
    public int purgeTenant(String tenantId) {
        TenantData td = tenants.remove(tenantId);
        if (td == null) return 0;
        td.lock.lock();
        try {
            int n = 0;
            for (TreeMap<String, Rec> m : td.kinds.values()) n += m.size();
            td.kinds.clear();
            return n;
        } finally {
            td.lock.unlock();
        }
    }
}
