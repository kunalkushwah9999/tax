package com.taxplatform.app.store;

import static com.taxplatform.app.store.StoreException.Code.FORBIDDEN;
import static com.taxplatform.app.store.StoreException.Code.IDEMPOTENCY_KEY_INVALID;
import static com.taxplatform.app.store.StoreException.Code.INVALID_ARGUMENT;
import static com.taxplatform.app.store.StoreException.Code.INVALID_CURSOR;
import static com.taxplatform.app.store.StoreException.Code.NOT_FOUND;
import static com.taxplatform.app.store.StoreException.Code.PRECONDITION_FAILED;
import static com.taxplatform.app.store.StoreException.Code.PRECONDITION_REQUIRED;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicLong;

/** Plain-JDK test runner (no JUnit: the platform is JDK-only). Prints one `TEST <id> PASS|FAIL` line per test. Synthetic data only. */
public final class StoreTests {
    interface T { void run() throws Exception; }

    static int total, failed;
    static final byte[] KEY = "synthetic-test-cursor-key-32bytes".getBytes(StandardCharsets.UTF_8);
    static final String K = "idem-key-0123456789";

    static void test(String id, String title, T t) {
        total++;
        try {
            t.run();
            System.out.println("TEST " + id + " PASS " + title);
        } catch (Throwable e) {
            failed++;
            System.out.println("TEST " + id + " FAIL " + title + " :: " + e);
        }
    }

    static void eq(Object exp, Object act, String what) {
        if (!Objects.equals(exp, act)) throw new AssertionError(what + ": expected <" + exp + "> got <" + act + ">");
    }

    static void yes(boolean c, String what) {
        if (!c) throw new AssertionError(what);
    }

    static void code(StoreException.Code c, T t) throws Exception {
        try {
            t.run();
        } catch (StoreException e) {
            if (e.code != c) throw new AssertionError("expected " + c + " got " + e.code);
            return;
        }
        throw new AssertionError("expected " + c + " but nothing was thrown");
    }

    static TenantRepo.Ctx ctx(String tenant, String role, String... assigned) {
        return new TenantRepo.Ctx(tenant, "usr_synthetic", role, Set.of(assigned));
    }

    static final class Fx {
        final AtomicLong clock = new AtomicLong(1_000);
        final TenantRepo repo = new TenantRepo(KEY, clock::incrementAndGet);
        final String tA = Ids.newId("ten");
        final String tB = Ids.newId("ten");
        final TenantRepo.Ctx ownerA = ctx(tA, "FIRM_OWNER");
        final TenantRepo.Ctx ownerB = ctx(tB, "FIRM_OWNER");
    }

    static List<String> mkReturns(Fx f, TenantRepo.Ctx c, int n, String status) {
        List<String> ids = new ArrayList<>();
        for (int i = 0; i < n; i++) ids.add(f.repo.create(c, "return", Map.of("period", "AY2026-27", "status", status)).id());
        return ids;
    }

    static List<String> ids(TenantRepo.Page p) {
        return p.items().stream().map(TenantRepo.Rec::id).toList();
    }

    static byte[] fp(String s) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8));
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    static AuditLog.Event ap(AuditLog log, String tenant, int i) {
        return log.append(tenant, 1_000L + i, "usr_a", "FIRM_ADMIN", "return.update", "return", "ret_" + i, "ALLOW", "req_" + i, "{\"fields\":[\"label\"]}");
    }

    static AuditLog chain(String tenant, int n) {
        AuditLog log = new AuditLog();
        for (int i = 0; i < n; i++) ap(log, tenant, i);
        return log;
    }

    public static void main(String[] args) throws Exception {
        // ---------------------------------------------------------------- Ids
        test("T-STO-01", "id format prefix_ + 26 Crockford chars", () -> {
            String id = Ids.newId("ret");
            yes(id.matches("^ret_[0-7][0-9A-HJKMNP-TV-Z]{25}$"), id);
            yes(Ids.isValid(id, "ret"), "isValid");
        });
        test("T-STO-02", "5000 ids unique and strictly increasing", () -> {
            String prev = Ids.newId("cli");
            for (int i = 0; i < 5000; i++) {
                String n = Ids.newId("cli");
                yes(n.compareTo(prev) > 0, "not increasing at " + i);
                prev = n;
            }
        });
        test("T-STO-03", "isValid rejects wrong prefix, case, length, alphabet, overflow", () -> {
            String id = Ids.newId("ret");
            String body = id.substring(4);
            yes(!Ids.isValid(id, "cli"), "prefix");
            yes(!Ids.isValid(id.toLowerCase(Locale.ROOT), "ret"), "lowercase");
            yes(!Ids.isValid(id.substring(0, id.length() - 1), "ret"), "short");
            yes(!Ids.isValid(id + "0", "ret"), "long");
            for (char c : "ILOU".toCharArray()) yes(!Ids.isValid("ret_" + body.charAt(0) + c + body.substring(2), "ret"), "letter " + c);
            yes(!Ids.isValid("ret_8" + body.substring(1), "ret"), "first char above 7");
            yes(!Ids.isValid(null, "ret") && !Ids.isValid("", "ret"), "null/empty");
        });
        test("T-STO-04", "bytes round trip, timestamp, bad byte length", () -> {
            long before = System.currentTimeMillis();
            String id = Ids.newId("doc");
            eq(id, Ids.fromBytes("doc", Ids.toBytes(id)), "round trip");
            long ts = Ids.timestampMs(id);
            yes(ts >= before - 1 && ts <= before + 5000, "timestamp " + ts);
            code(INVALID_ARGUMENT, () -> Ids.fromBytes("doc", new byte[15]));
        });

        // ------------------------------------------------------------- Cursor
        test("T-STO-05", "cursor round trip", () -> {
            String t = Cursor.encode(KEY, "ten_A", "listReturns", "fh", "ret_X");
            eq("ret_X", Cursor.decode(KEY, "ten_A", "listReturns", "fh", t), "last id");
        });
        test("T-STO-06", "tampered cursor rejected", () -> {
            String t = Cursor.encode(KEY, "ten_A", "listReturns", "fh", "ret_X");
            for (int pos : new int[] {2, t.indexOf('.') + 2, t.length() - 2}) {
                char[] c = t.toCharArray();
                c[pos] = c[pos] == 'A' ? 'B' : 'A';
                String bad = new String(c);
                code(INVALID_CURSOR, () -> Cursor.decode(KEY, "ten_A", "listReturns", "fh", bad));
            }
        });
        test("T-STO-07", "cursor bound to tenant", () -> {
            String t = Cursor.encode(KEY, "ten_A", "listReturns", "fh", "ret_X");
            code(INVALID_CURSOR, () -> Cursor.decode(KEY, "ten_B", "listReturns", "fh", t));
        });
        test("T-STO-08", "cursor bound to route", () -> {
            String t = Cursor.encode(KEY, "ten_A", "listReturns", "fh", "ret_X");
            code(INVALID_CURSOR, () -> Cursor.decode(KEY, "ten_A", "listClients", "fh", t));
        });
        test("T-STO-09", "cursor bound to filter and to the signing key", () -> {
            String t = Cursor.encode(KEY, "ten_A", "listReturns", "fh1", "ret_X");
            code(INVALID_CURSOR, () -> Cursor.decode(KEY, "ten_A", "listReturns", "fh2", t));
            code(INVALID_CURSOR, () -> Cursor.decode("another-synthetic-key-another-key".getBytes(StandardCharsets.UTF_8), "ten_A", "listReturns", "fh1", t));
        });
        test("T-STO-10", "garbage cursors only ever raise INVALID_CURSOR", () -> {
            String[] bad = {null, "", ".", "a.b", "....", "x".repeat(600), "!!!.!!!", "AAAA.AAAA", "AAAA.", ".AAAA", "a.b.c"};
            for (String b : bad) code(INVALID_CURSOR, () -> Cursor.decode(KEY, "ten_A", "listReturns", "fh", b));
        });

        // ---------------------------------------------------------- TenantRepo
        test("T-STO-11", "create gives version 1 and get returns it", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("period", "AY2026-27", "status", "DRAFT_UNAPPROVED"));
            eq(1L, r.version(), "version");
            yes(Ids.isValid(r.id(), "ret"), "id");
            eq(r, f.repo.get(f.ownerA, "return", r.id()).orElseThrow(), "get");
        });
        test("T-STO-12", "cross-tenant get is empty", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("period", "AY2026-27"));
            yes(f.repo.get(f.ownerB, "return", r.id()).isEmpty(), "tenant B must not see tenant A");
            yes(f.repo.get(ctx(f.tB, "INDIVIDUAL"), "return", r.id()).isEmpty(), "individual B");
        });
        test("T-STO-13", "cross-tenant update/delete answer NOT_FOUND even without If-Match", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("period", "AY2026-27"));
            f.repo.create(f.ownerB, "return", Map.of("period", "AY2026-27"));
            code(NOT_FOUND, () -> f.repo.update(f.ownerB, "return", r.id(), null, Map.of("label", "x")));
            code(NOT_FOUND, () -> f.repo.update(f.ownerB, "return", r.id(), 1L, Map.of("label", "x")));
            code(NOT_FOUND, () -> f.repo.delete(f.ownerB, "return", r.id(), 1L));
        });
        test("T-STO-14", "update without If-Match is PRECONDITION_REQUIRED", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("period", "AY2026-27"));
            code(PRECONDITION_REQUIRED, () -> f.repo.update(f.ownerA, "return", r.id(), null, Map.of("label", "x")));
        });
        test("T-STO-15", "stale version fails, right version bumps and merges", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("period", "AY2026-27"));
            TenantRepo.Rec v2 = f.repo.update(f.ownerA, "return", r.id(), 1L, Map.of("label", "first"));
            eq(2L, v2.version(), "v2");
            eq("AY2026-27", v2.fields().get("period"), "old field kept");
            code(PRECONDITION_FAILED, () -> f.repo.update(f.ownerA, "return", r.id(), 1L, Map.of("label", "stale")));
            code(PRECONDITION_FAILED, () -> f.repo.update(f.ownerA, "return", r.id(), 3L, Map.of("label", "future")));
            eq(3L, f.repo.update(f.ownerA, "return", r.id(), 2L, Map.of("label", "second")).version(), "v3");
        });
        test("T-STO-16", "soft delete hides record from get and list", () -> {
            Fx f = new Fx();
            List<String> ids = mkReturns(f, f.ownerA, 2, "DRAFT_UNAPPROVED");
            code(PRECONDITION_REQUIRED, () -> f.repo.delete(f.ownerA, "return", ids.get(0), null));
            f.repo.delete(f.ownerA, "return", ids.get(0), 1L);
            yes(f.repo.get(f.ownerA, "return", ids.get(0)).isEmpty(), "deleted record visible");
            eq(List.of(ids.get(1)), ids(f.repo.list(f.ownerA, "return", Map.of(), null, null, "listReturns")), "list");
            code(NOT_FOUND, () -> f.repo.update(f.ownerA, "return", ids.get(0), 2L, Map.of("label", "x")));
        });
        test("T-STO-17", "7 records, limit 3: pages 3+3+1 newest first, no gap, no repeat", () -> {
            Fx f = new Fx();
            List<String> expect = new ArrayList<>(mkReturns(f, f.ownerA, 7, "DRAFT_UNAPPROVED"));
            Collections.reverse(expect);
            TenantRepo.Page p1 = f.repo.list(f.ownerA, "return", Map.of(), 3, null, "listReturns");
            eq(expect.subList(0, 3), ids(p1), "page 1");
            yes(p1.nextCursor() != null, "cursor 1");
            TenantRepo.Page p2 = f.repo.list(f.ownerA, "return", Map.of(), 3, p1.nextCursor(), "listReturns");
            eq(expect.subList(3, 6), ids(p2), "page 2");
            TenantRepo.Page p3 = f.repo.list(f.ownerA, "return", Map.of(), 3, p2.nextCursor(), "listReturns");
            eq(expect.subList(6, 7), ids(p3), "page 3");
            eq(null, p3.nextCursor(), "end of list");
        });
        test("T-STO-18", "inserts between pages never duplicate or skip", () -> {
            Fx f = new Fx();
            List<String> expect = new ArrayList<>(mkReturns(f, f.ownerA, 7, "DRAFT_UNAPPROVED"));
            Collections.reverse(expect);
            TenantRepo.Page p1 = f.repo.list(f.ownerA, "return", Map.of(), 3, null, "listReturns");
            List<String> fresh = mkReturns(f, f.ownerA, 2, "DRAFT_UNAPPROVED");
            TenantRepo.Page p2 = f.repo.list(f.ownerA, "return", Map.of(), 3, p1.nextCursor(), "listReturns");
            eq(expect.subList(3, 6), ids(p2), "page 2 unchanged");
            for (String n : fresh) yes(!ids(p2).contains(n), "new record leaked into page 2");
        });
        test("T-STO-19", "limit validation and default", () -> {
            Fx f = new Fx();
            mkReturns(f, f.ownerA, 30, "DRAFT_UNAPPROVED");
            for (int bad : new int[] {0, -1, 101, Integer.MIN_VALUE, Integer.MAX_VALUE}) {
                code(INVALID_ARGUMENT, () -> f.repo.list(f.ownerA, "return", Map.of(), bad, null, "listReturns"));
            }
            TenantRepo.Page d = f.repo.list(f.ownerA, "return", Map.of(), null, null, "listReturns");
            eq(25, d.items().size(), "default limit");
            yes(d.nextCursor() != null, "more pages");
            eq(1, f.repo.list(f.ownerA, "return", Map.of(), 1, null, "listReturns").items().size(), "limit 1");
            eq(30, f.repo.list(f.ownerA, "return", Map.of(), 100, null, "listReturns").items().size(), "limit 100");
        });
        test("T-STO-20", "filter works and a cursor cannot change filter", () -> {
            Fx f = new Fx();
            mkReturns(f, f.ownerA, 4, "A");
            mkReturns(f, f.ownerA, 4, "B");
            TenantRepo.Page p = f.repo.list(f.ownerA, "return", Map.of("status", "A"), 2, null, "listReturns");
            eq(2, p.items().size(), "page size");
            for (TenantRepo.Rec r : p.items()) eq("A", r.fields().get("status"), "filter");
            code(INVALID_CURSOR, () -> f.repo.list(f.ownerA, "return", Map.of("status", "B"), 2, p.nextCursor(), "listReturns"));
            TenantRepo.Page p2 = f.repo.list(f.ownerA, "return", Map.of("status", "A"), 2, p.nextCursor(), "listReturns");
            eq(2, p2.items().size(), "second page");
            eq(null, p2.nextCursor(), "exactly 4 matches");
            code(INVALID_ARGUMENT, () -> f.repo.list(f.ownerA, "return", Map.of("Bad-Key", "x"), 2, null, "listReturns"));
        });
        test("T-STO-21", "STAFF sees only assigned clients and their returns/documents", () -> {
            Fx f = new Fx();
            TenantRepo.Rec c1 = f.repo.create(f.ownerA, "client", Map.of("display_name", "Synthetic One"));
            TenantRepo.Rec c2 = f.repo.create(f.ownerA, "client", Map.of("display_name", "Synthetic Two"));
            TenantRepo.Rec c3 = f.repo.create(f.ownerA, "client", Map.of("display_name", "Synthetic Three"));
            TenantRepo.Rec r1 = f.repo.create(f.ownerA, "return", Map.of("client_id", c1.id()));
            f.repo.create(f.ownerA, "return", Map.of("client_id", c2.id()));
            TenantRepo.Rec r3 = f.repo.create(f.ownerA, "return", Map.of("client_id", c3.id()));
            TenantRepo.Rec d3 = f.repo.create(f.ownerA, "document", Map.of("client_id", c3.id()));
            TenantRepo.Ctx staff = ctx(f.tA, "STAFF", c1.id(), c2.id());
            eq(List.of(c2.id(), c1.id()), ids(f.repo.list(staff, "client", Map.of(), null, null, "listClients")), "clients");
            eq(2, f.repo.list(staff, "return", Map.of(), null, null, "listReturns").items().size(), "returns");
            yes(f.repo.get(staff, "client", c1.id()).isPresent(), "assigned client");
            yes(f.repo.get(staff, "return", r1.id()).isPresent(), "assigned return");
            yes(f.repo.get(staff, "client", c3.id()).isEmpty(), "unassigned client");
            yes(f.repo.get(staff, "return", r3.id()).isEmpty(), "unassigned return");
            yes(f.repo.get(staff, "document", d3.id()).isEmpty(), "unassigned document");
            code(NOT_FOUND, () -> f.repo.update(staff, "return", r3.id(), 1L, Map.of("label", "x")));
        });
        test("T-STO-22", "STAFF with no assignment sees nothing; may create only for assigned clients", () -> {
            Fx f = new Fx();
            TenantRepo.Rec c1 = f.repo.create(f.ownerA, "client", Map.of("display_name", "Synthetic One"));
            TenantRepo.Ctx none = ctx(f.tA, "STAFF");
            yes(f.repo.list(none, "client", Map.of(), null, null, "listClients").items().isEmpty(), "clients");
            code(NOT_FOUND, () -> f.repo.create(none, "return", Map.of("client_id", c1.id())));
            code(NOT_FOUND, () -> f.repo.create(none, "return", Map.of("period", "AY2026-27")));
            TenantRepo.Ctx assigned = ctx(f.tA, "STAFF", c1.id());
            yes(f.repo.create(assigned, "return", Map.of("client_id", c1.id())).version() == 1, "assigned create");
            yes(f.repo.create(assigned, "client", Map.of("display_name", "Synthetic New")).version() == 1, "staff may create a client");
        });
        test("T-STO-23", "PLATFORM_OPS, ANON and unknown roles see and write nothing", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("period", "AY2026-27"));
            for (String role : new String[] {"PLATFORM_OPS", "ANON", "SUPERUSER", ""}) {
                TenantRepo.Ctx c = ctx(f.tA, role);
                yes(f.repo.get(c, "return", r.id()).isEmpty(), role + " get");
                yes(f.repo.list(c, "return", Map.of(), null, null, "listReturns").items().isEmpty(), role + " list");
                code(FORBIDDEN, () -> f.repo.create(c, "return", Map.of("period", "AY2026-27")));
                code(NOT_FOUND, () -> f.repo.update(c, "return", r.id(), 1L, Map.of("label", "x")));
                code(NOT_FOUND, () -> f.repo.delete(c, "return", r.id(), 1L));
            }
        });
        test("T-STO-24", "INDIVIDUAL, FIRM_OWNER and FIRM_ADMIN see everything in their own tenant", () -> {
            Fx f = new Fx();
            mkReturns(f, f.ownerA, 3, "DRAFT_UNAPPROVED");
            for (String role : new String[] {"INDIVIDUAL", "FIRM_OWNER", "FIRM_ADMIN"}) {
                eq(3, f.repo.list(ctx(f.tA, role), "return", Map.of(), null, null, "listReturns").items().size(), role);
            }
        });
        test("T-STO-25", "mass assignment and malformed fields are rejected", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("period", "AY2026-27"));
            for (String k : new String[] {"id", "tenant_id", "version", "created_at", "updated_at", "created_by", "deleted", "kind", "Bad-Key", "x".repeat(33), "1abc", ""}) {
                code(INVALID_ARGUMENT, () -> f.repo.create(f.ownerA, "return", Map.of(k, "v")));
                code(INVALID_ARGUMENT, () -> f.repo.update(f.ownerA, "return", r.id(), 1L, Map.of(k, "v")));
            }
            code(INVALID_ARGUMENT, () -> f.repo.create(f.ownerA, "return", Map.of("label", "x".repeat(10_001))));
            code(INVALID_ARGUMENT, () -> f.repo.create(f.ownerA, "nonsense", Map.of("label", "x")));
            eq(1L, f.repo.get(f.ownerA, "return", r.id()).orElseThrow().version(), "record untouched");
        });
        test("T-STO-26", "purgeTenant removes only that tenant", () -> {
            Fx f = new Fx();
            List<String> a = mkReturns(f, f.ownerA, 5, "DRAFT_UNAPPROVED");
            List<String> b = mkReturns(f, f.ownerB, 3, "DRAFT_UNAPPROVED");
            eq(5, f.repo.purgeTenant(f.tA), "purged rows");
            for (String id : a) yes(f.repo.get(f.ownerA, "return", id).isEmpty(), "A row survived");
            for (String id : b) yes(f.repo.get(f.ownerB, "return", id).isPresent(), "B row lost");
            eq(0, f.repo.purgeTenant(f.tA), "second purge");
            eq(0, f.repo.purgeTenant(Ids.newId("ten")), "unknown tenant");
        });
        test("T-STO-27", "8 threads x 200 optimistic increments lose no update", () -> {
            Fx f = new Fx();
            TenantRepo.Rec r = f.repo.create(f.ownerA, "return", Map.of("n", "0"));
            ExecutorService ex = Executors.newFixedThreadPool(8);
            List<Future<?>> fs = new ArrayList<>();
            for (int t = 0; t < 8; t++) {
                fs.add(ex.submit(() -> {
                    for (int i = 0; i < 200; i++) {
                        while (true) {
                            TenantRepo.Rec cur = f.repo.get(f.ownerA, "return", r.id()).orElseThrow();
                            try {
                                f.repo.update(f.ownerA, "return", r.id(), cur.version(), Map.of("n", Long.toString(Long.parseLong(cur.fields().get("n")) + 1)));
                                break;
                            } catch (StoreException e) {
                                if (e.code != PRECONDITION_FAILED) throw e;
                            }
                        }
                    }
                }));
            }
            for (Future<?> x : fs) x.get();
            ex.shutdown();
            TenantRepo.Rec fin = f.repo.get(f.ownerA, "return", r.id()).orElseThrow();
            eq("1600", fin.fields().get("n"), "counter");
            eq(1601L, fin.version(), "version");
        });
        test("T-STO-28", "4 tenants x 4 threads x 250 creates: exact counts, no leakage", () -> {
            Fx f = new Fx();
            String[] tenants = {Ids.newId("ten"), Ids.newId("ten"), Ids.newId("ten"), Ids.newId("ten")};
            ExecutorService ex = Executors.newFixedThreadPool(16);
            List<Future<?>> fs = new ArrayList<>();
            for (String t : tenants) {
                for (int k = 0; k < 4; k++) {
                    fs.add(ex.submit(() -> {
                        for (int i = 0; i < 250; i++) f.repo.create(ctx(t, "FIRM_OWNER"), "return", Map.of("period", "AY2026-27"));
                    }));
                }
            }
            for (Future<?> x : fs) x.get();
            ex.shutdown();
            for (String t : tenants) {
                int count = 0;
                String cursor = null;
                do {
                    TenantRepo.Page p = f.repo.list(ctx(t, "FIRM_OWNER"), "return", Map.of(), 100, cursor, "listReturns");
                    for (TenantRepo.Rec r : p.items()) yes(r.tenantId().equals(t), "foreign record");
                    count += p.items().size();
                    cursor = p.nextCursor();
                } while (cursor != null);
                eq(1000, count, "rows of tenant");
            }
        });

        // --------------------------------------------------------- Idempotency
        test("T-STO-29", "first call NEW, then REPLAY with the stored response", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 60_000L);
            eq(IdempotencyStore.State.NEW, st.begin("t", "u", "createReturn", K, fp("a"), 1000L).state(), "first");
            yes(st.complete("t", "u", "createReturn", K, 201, "{\"id\":\"x\"}", 1001L), "stored");
            IdempotencyStore.Begin b = st.begin("t", "u", "createReturn", K, fp("a"), 1002L);
            eq(IdempotencyStore.State.REPLAY, b.state(), "replay");
            eq(201, b.stored().status(), "status");
            eq("{\"id\":\"x\"}", b.stored().body(), "body");
        });
        test("T-STO-30", "same key with a different request is MISMATCH, before and after completion", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 60_000L);
            st.begin("t", "u", "createReturn", K, fp("a"), 1000L);
            eq(IdempotencyStore.State.MISMATCH, st.begin("t", "u", "createReturn", K, fp("b"), 1001L).state(), "in progress");
            st.complete("t", "u", "createReturn", K, 201, "{}", 1002L);
            eq(IdempotencyStore.State.MISMATCH, st.begin("t", "u", "createReturn", K, fp("b"), 1003L).state(), "done");
        });
        test("T-STO-31", "duplicate while in flight is IN_PROGRESS", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 60_000L);
            st.begin("t", "u", "createReturn", K, fp("a"), 1000L);
            eq(IdempotencyStore.State.IN_PROGRESS, st.begin("t", "u", "createReturn", K, fp("a"), 1001L).state(), "in flight");
        });
        test("T-STO-32", "scope is tenant + user + route + key", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 60_000L);
            st.begin("t1", "u1", "createReturn", K, fp("a"), 1000L);
            eq(IdempotencyStore.State.NEW, st.begin("t2", "u1", "createReturn", K, fp("a"), 1000L).state(), "other tenant");
            eq(IdempotencyStore.State.NEW, st.begin("t1", "u2", "createReturn", K, fp("a"), 1000L).state(), "other user");
            eq(IdempotencyStore.State.NEW, st.begin("t1", "u1", "createClient", K, fp("a"), 1000L).state(), "other route");
            eq(4, st.size(), "four independent entries");
        });
        test("T-STO-33", "TTL boundary: valid at ttl-1, expired at ttl", () -> {
            IdempotencyStore st = new IdempotencyStore(1000L, 500L);
            st.begin("t", "u", "r", K, fp("a"), 0L);
            st.complete("t", "u", "r", K, 200, "{}", 1L);
            eq(IdempotencyStore.State.REPLAY, st.begin("t", "u", "r", K, fp("a"), 999L).state(), "ttl-1");
            eq(IdempotencyStore.State.NEW, st.begin("t", "u", "r", K, fp("a"), 1000L).state(), "ttl");
        });
        test("T-STO-34", "transient failures release the key, deterministic ones are stored", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 60_000L);
            for (int status : new int[] {500, 503, 408, 429}) {
                st.begin("t", "u", "r", K, fp("a"), 1000L);
                yes(!st.complete("t", "u", "r", K, status, "{}", 1001L), "status " + status + " must not be stored");
                eq(IdempotencyStore.State.NEW, st.begin("t", "u", "r", K, fp("a"), 1002L).state(), "retry after " + status);
                st.abandon("t", "u", "r", K);
            }
            st.begin("t", "u", "r", K, fp("a"), 2000L);
            yes(st.complete("t", "u", "r", K, 404, "{}", 2001L), "404 is deterministic");
            eq(IdempotencyStore.State.REPLAY, st.begin("t", "u", "r", K, fp("a"), 2002L).state(), "replay 404");
        });
        test("T-STO-35", "in-flight entry expires after the in-progress timeout", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 500L);
            st.begin("t", "u", "r", K, fp("a"), 0L);
            eq(IdempotencyStore.State.IN_PROGRESS, st.begin("t", "u", "r", K, fp("a"), 499L).state(), "499");
            eq(IdempotencyStore.State.NEW, st.begin("t", "u", "r", K, fp("a"), 500L).state(), "500");
        });
        test("T-STO-36", "key format: 16..64 of [A-Za-z0-9_-]", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 60_000L);
            for (String bad : new String[] {"a".repeat(15), "a".repeat(65), "has space 0123456789", "slash/0123456789ab", "ünïcode-0123456789", "", null}) {
                code(IDEMPOTENCY_KEY_INVALID, () -> st.begin("t", "u", "r", bad, fp("a"), 0L));
            }
            eq(IdempotencyStore.State.NEW, st.begin("t", "u", "r", "a".repeat(16), fp("a"), 0L).state(), "16 ok");
            eq(IdempotencyStore.State.NEW, st.begin("t", "u", "r", "A_-".repeat(21) + "z", fp("a"), 0L).state(), "64 ok");
        });
        test("T-STO-37", "16 threads racing on one key: exactly one NEW", () -> {
            IdempotencyStore st = new IdempotencyStore(86_400_000L, 60_000L);
            ExecutorService ex = Executors.newFixedThreadPool(16);
            CountDownLatch go = new CountDownLatch(1);
            List<Future<IdempotencyStore.State>> fs = new ArrayList<>();
            for (int i = 0; i < 16; i++) {
                fs.add(ex.submit(() -> {
                    go.await();
                    return st.begin("t", "u", "createReturn", K, fp("x"), 1000L).state();
                }));
            }
            go.countDown();
            int news = 0, inflight = 0;
            for (Future<IdempotencyStore.State> x : fs) {
                IdempotencyStore.State s = x.get();
                if (s == IdempotencyStore.State.NEW) news++;
                if (s == IdempotencyStore.State.IN_PROGRESS) inflight++;
            }
            ex.shutdown();
            eq(1, news, "NEW count");
            eq(15, inflight, "IN_PROGRESS count");
        });

        // ------------------------------------------------------------- Audit
        test("T-STO-38", "genesis link, seq 1.., head hash", () -> {
            AuditLog log = chain("ten_A", 3);
            List<AuditLog.Event> ev = log.read("ten_A", 0, 10);
            eq(3, ev.size(), "events");
            eq(AuditLog.GENESIS, ev.get(0).prevHash(), "genesis");
            eq(ev.get(0).hash(), ev.get(1).prevHash(), "link");
            eq(List.of(1L, 2L, 3L), ev.stream().map(AuditLog.Event::seq).toList(), "seq");
            eq(ev.get(2).hash(), log.head("ten_A"), "head");
            yes(ev.get(0).hash().matches("[0-9a-f]{64}"), "hex sha-256");
            eq(AuditLog.GENESIS, log.head("ten_unknown"), "empty chain head");
        });
        test("T-STO-39", "verify passes on 100 untouched events", () -> {
            AuditLog.Verify v = chain("ten_A", 100).verify("ten_A", null);
            yes(v.ok(), "ok");
            eq(100L, v.checked(), "checked");
        });
        test("T-STO-40", "edited event detected at its seq", () -> {
            AuditLog log = chain("ten_A", 100);
            AuditLog.Event e = log.read("ten_A", 50, 1).get(0);
            log.tamperReplace("ten_A", 50, new AuditLog.Event(e.seq(), e.tenantId(), e.tsMs(), e.actor(), e.role(), e.action(), e.resourceType(), e.resourceId(), "DENY", e.requestId(), e.detail(), e.prevHash(), e.hash()));
            AuditLog.Verify v = log.verify("ten_A", null);
            yes(!v.ok(), "must fail");
            eq(51L, v.firstBadSeq(), "seq");
            eq("HASH_MISMATCH", v.reason(), "reason");
        });
        test("T-STO-41", "deleted event detected", () -> {
            AuditLog log = chain("ten_A", 100);
            log.tamperRemove("ten_A", 10);
            AuditLog.Verify v = log.verify("ten_A", null);
            yes(!v.ok(), "must fail");
            eq(11L, v.firstBadSeq(), "seq");
            eq("SEQ_GAP", v.reason(), "reason");
        });
        test("T-STO-42", "swapped events detected", () -> {
            AuditLog log = chain("ten_A", 100);
            log.tamperSwap("ten_A", 5, 6);
            AuditLog.Verify v = log.verify("ten_A", null);
            yes(!v.ok(), "must fail");
            eq(6L, v.firstBadSeq(), "seq");
        });
        test("T-STO-43", "tail truncation needs the external anchor", () -> {
            AuditLog log = chain("ten_A", 100);
            String anchor = log.head("ten_A");
            log.tamperTruncate("ten_A", 80);
            yes(log.verify("ten_A", null).ok(), "chain alone cannot see a dropped tail (documented limit)");
            AuditLog.Verify v = log.verify("ten_A", anchor);
            yes(!v.ok(), "anchor must expose it");
            eq("HEAD_MISMATCH", v.reason(), "reason");
        });
        test("T-STO-44", "chains are independent per tenant", () -> {
            AuditLog log = chain("ten_A", 10);
            for (int i = 0; i < 10; i++) ap(log, "ten_B", i);
            log.tamperRemove("ten_A", 3);
            yes(!log.verify("ten_A", null).ok(), "A broken");
            yes(log.verify("ten_B", null).ok(), "B untouched");
        });
        test("T-STO-45", "8 threads x 100 appends: contiguous seq, valid chain", () -> {
            AuditLog log = new AuditLog();
            ExecutorService ex = Executors.newFixedThreadPool(8);
            List<Future<?>> fs = new ArrayList<>();
            for (int t = 0; t < 8; t++) {
                final int base = t * 1000;
                fs.add(ex.submit(() -> {
                    for (int i = 0; i < 100; i++) ap(log, "ten_A", base + i);
                }));
            }
            for (Future<?> x : fs) x.get();
            ex.shutdown();
            List<AuditLog.Event> ev = log.read("ten_A", 0, 10_000);
            eq(800, ev.size(), "events");
            for (int i = 0; i < ev.size(); i++) eq(i + 1L, ev.get(i).seq(), "seq at " + i);
            yes(log.verify("ten_A", null).ok(), "valid chain");
        });
        test("T-STO-46", "field boundaries are length-prefixed: shifted fields hash differently", () -> {
            AuditLog a = new AuditLog();
            AuditLog b = new AuditLog();
            AuditLog.Event x = a.append("t", 1L, "a", "bc", "act", "res", "id", "ALLOW", "req", "{}");
            AuditLog.Event y = b.append("t", 1L, "ab", "c", "act", "res", "id", "ALLOW", "req", "{}");
            yes(!x.hash().equals(y.hash()), "collision");
        });

        test("T-STO-51", "a consistent rewrite of one event still breaks the next hash (the hash covers the previous hash)", () -> {
            AuditLog log = chain("ten_A", 100);
            AuditLog.Event e = log.read("ten_A", 50, 1).get(0);
            AuditLog.Event draft = new AuditLog.Event(e.seq(), e.tenantId(), e.tsMs(), e.actor(), e.role(), e.action(), e.resourceType(), e.resourceId(), "DENY", e.requestId(), e.detail(), e.prevHash(), "");
            AuditLog.Event forged = new AuditLog.Event(draft.seq(), draft.tenantId(), draft.tsMs(), draft.actor(), draft.role(), draft.action(), draft.resourceType(), draft.resourceId(), draft.outcome(), draft.requestId(), draft.detail(), draft.prevHash(), AuditLog.hashOf(draft, draft.prevHash()));
            AuditLog.Event n = log.read("ten_A", 51, 1).get(0);
            AuditLog.Event relinked = new AuditLog.Event(n.seq(), n.tenantId(), n.tsMs(), n.actor(), n.role(), n.action(), n.resourceType(), n.resourceId(), n.outcome(), n.requestId(), n.detail(), forged.hash(), n.hash());
            log.tamperReplace("ten_A", 50, forged);
            log.tamperReplace("ten_A", 51, relinked);
            AuditLog.Verify v = log.verify("ten_A", null);
            yes(!v.ok(), "a forged but self-consistent event must not pass");
            eq(52L, v.firstBadSeq(), "seq");
            eq("HASH_MISMATCH", v.reason(), "reason");
        });

        // --------------------------------------------- Retention (ADR-011 vectors)
        test("T-STO-47", "retention vector 1: 2026-07-31, 8 and 10 years", () -> {
            eq(LocalDate.of(2034, 7, 31), Retention.earliestPurge(LocalDate.of(2026, 7, 31), 8), "8y");
            eq(LocalDate.of(2036, 7, 31), Retention.earliestPurge(LocalDate.of(2026, 7, 31), 10), "10y");
        });
        test("T-STO-48", "retention vector 2: 29 Feb lands on 28 Feb in non-leap target years", () -> {
            eq(LocalDate.of(2036, 2, 29), Retention.earliestPurge(LocalDate.of(2028, 2, 29), 8), "8y leap");
            eq(LocalDate.of(2038, 2, 28), Retention.earliestPurge(LocalDate.of(2028, 2, 29), 10), "10y non-leap");
            eq(LocalDate.of(2035, 2, 28), Retention.earliestPurge(LocalDate.of(2028, 2, 29), 7), "7y non-leap");
        });
        test("T-STO-49", "retention vector 3: year end", () -> {
            eq(LocalDate.of(2034, 12, 31), Retention.earliestPurge(LocalDate.of(2026, 12, 31), 8), "8y");
            eq(LocalDate.of(2036, 12, 31), Retention.earliestPurge(LocalDate.of(2026, 12, 31), 10), "10y");
        });
        test("T-STO-50", "retention vector 4: eligible on the day itself, not the day before; bad years rejected", () -> {
            LocalDate base = LocalDate.of(2026, 7, 31);
            yes(!Retention.purgeEligible(base, 8, LocalDate.of(2034, 7, 30)), "day before");
            yes(Retention.purgeEligible(base, 8, LocalDate.of(2034, 7, 31)), "day of");
            yes(Retention.purgeEligible(base, 8, LocalDate.of(2034, 8, 1)), "day after");
            yes(!Retention.purgeEligible(base, 10, LocalDate.of(2034, 8, 1)), "10y not yet");
            code(INVALID_ARGUMENT, () -> Retention.earliestPurge(base, 0));
            code(INVALID_ARGUMENT, () -> Retention.earliestPurge(base, 51));
            code(INVALID_ARGUMENT, () -> Retention.earliestPurge(null, 8));
        });

        System.out.println("RESULT total=" + total + " failed=" + failed);
        System.exit(failed == 0 ? 0 : 1);
    }
}
