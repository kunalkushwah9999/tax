package com.taxplatform.startup;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.stream.Stream;

/**
 * Request counters and the availability line of the starter server.
 *
 * What is proved: a limiter admits exactly its allowance per identity and window, and a full table drops its oldest window instead
 * of refusing a newcomer (the 5.4.0 behaviour, which let a crowd lock everybody else out for a minute or fifteen minutes); the
 * tables of page requests, sign-ins, user names and receipt checks are separate, so a flood of one cannot use up the places of
 * another; the per-identity allowances (180 page requests a minute per session or address, 10 sign-in attempts per user name and 30
 * per address, 30 receipt checks per address) still hold on a real server whose tables are far smaller than the crowd; the
 * availability line reports refusals, dropped sessions, dropped table entries, shed connections and status counts as numbers only.
 * What is NOT proved here: the shipped table sizes under a real crowd of addresses (test_request_limits.py does that), overload of
 * a real server's worker threads (the load probe measures that), or any production capacity.
 */
final class RequestLimitTests {
    private static int passed;
    private static final SecureRandom RANDOM = new SecureRandom();

    private RequestLimitTests() { }

    @FunctionalInterface
    interface Test { void run() throws Exception; }

    /** Any failure, including an unexpected exception inside the server code under test, is reported as an AssertionError that names the group. */
    private static void check(String name, Test test) {
        try {
            test.run();
        } catch (AssertionError failure) {
            throw failure;
        } catch (Throwable failure) {
            throw new AssertionError(name + " failed unexpectedly: " + failure, failure);
        }
        passed++;
        System.out.println("PASS " + name);
    }

    private static void eq(Object expected, Object actual, String what) {
        if (!java.util.Objects.equals(expected, actual)) {
            throw new AssertionError(what + ": expected " + expected + " but was " + actual);
        }
    }

    private static void yes(boolean condition, String what) {
        if (!condition) {
            throw new AssertionError(what);
        }
    }

    /** A clock the test moves by hand. */
    private static final class TestClock extends Clock {
        private volatile Instant now = Instant.parse("2026-11-20T00:00:00Z");

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }

        void advance(Duration by) {
            now = now.plus(by);
        }
    }

    /** True when the attempt was refused with 429 REQUEST_LIMIT, false when it was admitted. */
    private static boolean refused(RequestLimiter limiter, String identity) {
        try {
            limiter.admit(identity);
            return false;
        } catch (Workspace.Problem problem) {
            eq(429, problem.status, "refusal status");
            eq("REQUEST_LIMIT", problem.code, "refusal code");
            return true;
        }
    }

    private static void rejects(Test creation, String what) throws Exception {
        try {
            creation.run();
        } catch (IllegalArgumentException expected) {
            return;
        }
        throw new AssertionError(what + " was accepted");
    }

    private record Reply(int status, Map<String, Object> json, String setCookie) {
        String code() {
            return json == null ? null : (String) json.get("status");
        }
    }

    private static final class Visitor {
        String token;
        String csrf;
        String username;
        String password = "Sample-password-" + UUID.randomUUID();
    }

    private static void deleteTree(Path directory) throws IOException {
        try (Stream<Path> paths = Files.walk(directory)) {
            for (Path path : (Iterable<Path>) paths.sorted(Comparator.reverseOrder())::iterator) {
                Files.deleteIfExists(path);
            }
        }
    }

    /** A real server on a throw-away store, with small tables injected, and everything its availability line writes. */
    private static final class Fixture implements AutoCloseable {
        final Path directory;
        final Server server;
        final String origin;
        final int port;
        final List<String> lines = new CopyOnWriteArrayList<>();
        final HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).build();

        /** Table sizes: page requests, sign-in addresses, sign-in user names, receipt addresses. Sessions: 1,000 and 1,000 unless a test says otherwise. */
        Fixture(int general, int addresses, int accounts, int receipts) throws Exception {
            this(Server.defaultLimits().withTables(general, addresses, accounts, receipts));
        }

        Fixture(Server.Limits limits) throws Exception {
            this(limits, Duration.ofHours(1));
        }

        /** {@code every}: how often the started server writes its availability line by itself (an hour means: only when a test asks). */
        Fixture(Server.Limits limits, Duration every) throws Exception {
            directory = Files.createTempDirectory("request-limits-");
            server = new Server(0, new VaultStore(directory.resolve("data"), directory.resolve("key")), null, NativeImports.disabled(),
                    PaymentGateway.disabled(), ProfessionalRegistry.disabled(), limits.reporting(every, lines::add));
            server.start();
            origin = server.url();
            port = URI.create(origin).getPort();
        }

        Reply call(String method, String path, Map<String, Object> body, Visitor visitor) throws Exception {
            HttpRequest.Builder request = HttpRequest.newBuilder(URI.create(origin + path)).timeout(Duration.ofSeconds(60));
            if (visitor != null && visitor.token != null) {
                request.header("Cookie", "tax_startup_session=" + visitor.token);
            }
            if (method.equals("POST")) {
                request.header("Origin", origin).header("Content-Type", "application/json");
                if (visitor != null && visitor.csrf != null) {
                    request.header("X-CSRF-Token", visitor.csrf);
                }
                request.POST(body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(Json.bytes(body)));
            } else {
                request.GET();
            }
            HttpResponse<byte[]> response = client.send(request.build(), HttpResponse.BodyHandlers.ofByteArray());
            String contentType = response.headers().firstValue("Content-Type").orElse("");
            Map<String, Object> json = contentType.contains("json") ? Json.object(response.body()) : null;
            return new Reply(response.statusCode(), json, response.headers().firstValue("Set-Cookie").orElse(null));
        }

        /** The same request from a chosen source address (any 127.x.y.z is this machine), over a plain socket. */
        Reply raw(String source, String method, String path, Visitor visitor, Map<String, Object> body) throws IOException {
            byte[] payload = body == null ? new byte[0] : Json.bytes(body);
            StringBuilder head = new StringBuilder();
            head.append(method).append(' ').append(path).append(" HTTP/1.1\r\nHost: 127.0.0.1:").append(port).append("\r\nConnection: close\r\n");
            if (visitor != null && visitor.token != null) {
                head.append("Cookie: tax_startup_session=").append(visitor.token).append("\r\n");
            }
            if (method.equals("POST")) {
                head.append("Origin: ").append(origin).append("\r\nContent-Type: application/json\r\n");
                if (visitor != null && visitor.csrf != null) {
                    head.append("X-CSRF-Token: ").append(visitor.csrf).append("\r\n");
                }
                head.append("Content-Length: ").append(payload.length).append("\r\n");
            }
            head.append("\r\n");
            try (Socket socket = new Socket()) {
                socket.bind(new InetSocketAddress(InetAddress.getByName(source), 0));
                socket.connect(new InetSocketAddress("127.0.0.1", port), 10_000);
                socket.setSoTimeout(60_000);
                OutputStream out = socket.getOutputStream();
                out.write(head.toString().getBytes(StandardCharsets.US_ASCII));
                out.write(payload);
                out.flush();
                String answer = new String(socket.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
                int split = answer.indexOf("\r\n\r\n");
                String headers = answer.substring(0, split);
                String content = answer.substring(split + 4);
                int status = Integer.parseInt(headers.split(" ", 3)[1]);
                Map<String, Object> json = headers.toLowerCase(java.util.Locale.ROOT).contains("application/json") && !content.isEmpty() ? Json.object(content.getBytes(StandardCharsets.UTF_8)) : null;
                return new Reply(status, json, null);
            }
        }

        Visitor visit() throws Exception {
            Reply reply = call("GET", "/api/bootstrap", null, null);
            eq(200, reply.status(), "bootstrap status");
            return adopt(new Visitor(), reply);
        }

        static Visitor adopt(Visitor visitor, Reply reply) {
            visitor.token = reply.setCookie().split(";", 2)[0].split("=", 2)[1];
            visitor.csrf = (String) reply.json().get("csrf_token");
            return visitor;
        }

        Reply register(Visitor visitor, String username) throws Exception {
            visitor.username = username;
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("username", username);
            body.put("display_name", "Sample " + username);
            body.put("password", visitor.password);
            Reply reply = call("POST", "/api/register", body, visitor);
            if (reply.status() == 200) {
                adopt(visitor, reply);
            }
            return reply;
        }

        Reply login(Visitor visitor, String username, String password) throws Exception {
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("username", username);
            body.put("password", password);
            return call("POST", "/api/login", body, visitor);
        }

        Reply health(Visitor visitor) throws Exception {
            return call("GET", "/api/health", null, visitor);
        }

        long total(String name) {
            return server.totals().get(name);
        }

        long gauge(String name) {
            return server.gauges().get(name);
        }

        @Override
        public void close() throws IOException {
            try {
                server.close();
            } finally {
                deleteTree(directory);
            }
        }
    }

    /** A 40-character name: too long to be a user name, so the sign-in is refused as invalid before any password is hashed. */
    private static String overLongName(int number) {
        return String.format("an_over_long_user_name_%016d", number);
    }

    private static String receiptToken() {
        byte[] bytes = new byte[32];
        RANDOM.nextBytes(bytes);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
    }

    private static Map<String, Object> object(Object value) {
        return Json.map(value);
    }

    private static long number(Object value) {
        return ((Number) value).longValue();
    }

    /** Calls reportNow() until the aggregate of the lines it writes satisfies {@code done} (the server counts an answer just after sending it). */
    private static Map<String, Map<String, Object>> aggregate(Fixture f, java.util.function.Predicate<Map<String, Map<String, Object>>> done) throws Exception {
        Map<String, Map<String, Object>> sum = new LinkedHashMap<>();
        sum.put("events", new LinkedHashMap<>());
        sum.put("responses", new LinkedHashMap<>());
        sum.put("gauges", new LinkedHashMap<>());
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
        while (true) {
            int before = f.lines.size();
            f.server.reportNow();
            for (int i = before; i < f.lines.size(); i++) {
                Map<String, Object> line = Json.object(f.lines.get(i).getBytes(StandardCharsets.UTF_8));
                if (!"availability".equals(line.get("event"))) {
                    continue;
                }
                for (String part : List.of("events", "responses")) {
                    for (Map.Entry<String, Object> entry : object(line.get(part)).entrySet()) {
                        sum.get(part).merge(entry.getKey(), number(entry.getValue()), (a, b) -> number(a) + number(b));
                    }
                }
                sum.get("gauges").putAll(object(line.get("gauges")));
            }
            if (done.test(sum) || System.nanoTime() > deadline) {
                return sum;
            }
            Thread.sleep(50);
        }
    }

    public static void main(String[] args) throws Exception {
        // ---------------------------------------------------------------------------------------------------- the limiter alone

        check("a limiter admits exactly its allowance per identity and refuses the next attempt with 429 REQUEST_LIMIT; other identities are unaffected", () -> {
            RequestLimiter limiter = new RequestLimiter("t", 10, 3, Duration.ofSeconds(60), new TestClock());
            for (int i = 1; i <= 3; i++) {
                eq(false, refused(limiter, "a"), "attempt " + i + " of a");
            }
            eq(true, refused(limiter, "a"), "the 4th attempt of a");
            eq(true, refused(limiter, "a"), "the 5th attempt of a");
            for (int i = 1; i <= 3; i++) {
                eq(false, refused(limiter, "b"), "attempt " + i + " of b");
            }
            eq(true, refused(limiter, "b"), "the 4th attempt of b");
            eq(3L, limiter.refused(), "refusals counted");
            eq(0L, limiter.evicted(), "nothing was dropped early");
            eq(2, limiter.size(), "two identities remembered");
            eq("t", limiter.name(), "name");
            eq(10, limiter.capacity(), "capacity");
            eq(3, limiter.max(), "allowance");
            eq(Duration.ofSeconds(60), limiter.length(), "window length");
        });

        check("a window ends exactly at its length, and a refused attempt does not extend it", () -> {
            TestClock clock = new TestClock();
            RequestLimiter limiter = new RequestLimiter("t", 10, 2, Duration.ofSeconds(60), clock);
            eq(false, refused(limiter, "a"), "first");
            eq(false, refused(limiter, "a"), "second");
            clock.advance(Duration.ofSeconds(30));
            eq(true, refused(limiter, "a"), "third inside the window");
            clock.advance(Duration.ofSeconds(29).plusMillis(999));
            eq(true, refused(limiter, "a"), "one millisecond before the window ends");
            clock.advance(Duration.ofMillis(1));
            eq(false, refused(limiter, "a"), "at the instant the window ends the identity starts a new window");
            eq(false, refused(limiter, "a"), "its second attempt of the new window");
            eq(true, refused(limiter, "a"), "its third attempt of the new window");
        });

        check("a full table drops the oldest window and never refuses a newcomer; every newer window keeps its count", () -> {
            TestClock clock = new TestClock();
            RequestLimiter limiter = new RequestLimiter("t", 3, 1, Duration.ofSeconds(60), clock);
            eq(false, refused(limiter, "A"), "A arrives");
            clock.advance(Duration.ofSeconds(1));
            eq(false, refused(limiter, "B"), "B arrives");
            clock.advance(Duration.ofSeconds(1));
            eq(false, refused(limiter, "C"), "C arrives");
            clock.advance(Duration.ofSeconds(1));
            eq(false, refused(limiter, "D"), "D arrives at a full table and is admitted");
            eq(3, limiter.size(), "the table stays at its capacity");
            eq(1L, limiter.evicted(), "one window was dropped early");
            eq(0L, limiter.refused(), "nobody was refused for lack of room");
            eq(true, refused(limiter, "C"), "C is still remembered, so its second attempt is refused");
            eq(true, refused(limiter, "B"), "B is still remembered");
            eq(false, refused(limiter, "A"), "A lost its window to the newcomer and starts again; this drops the oldest window, which is B");
            eq(2L, limiter.evicted(), "two windows dropped early");
            eq(false, refused(limiter, "B"), "B lost its window and starts again; this drops C");
            eq(3L, limiter.evicted(), "three windows dropped early");
            eq(true, refused(limiter, "D"), "D was not dropped and is still refused");
            eq(3, limiter.size(), "still at capacity");
        });

        check("windows that have ended are dropped before any live window is dropped early", () -> {
            TestClock clock = new TestClock();
            RequestLimiter limiter = new RequestLimiter("t", 3, 1, Duration.ofSeconds(60), clock);
            eq(false, refused(limiter, "A"), "A at 0 s");
            clock.advance(Duration.ofSeconds(10));
            eq(false, refused(limiter, "B"), "B at 10 s");
            clock.advance(Duration.ofSeconds(10));
            eq(false, refused(limiter, "C"), "C at 20 s");
            clock.advance(Duration.ofSeconds(45));
            eq(false, refused(limiter, "D"), "D at 65 s: A has ended, so D takes its place");
            eq(0L, limiter.evicted(), "nothing live was dropped");
            eq(3, limiter.size(), "B, C and D");
            eq(true, refused(limiter, "B"), "B is live and keeps its count");
            eq(true, refused(limiter, "C"), "C is live and keeps its count");
            clock.advance(Duration.ofSeconds(10));
            eq(false, refused(limiter, "E"), "E at 75 s: B has ended too");
            eq(0L, limiter.evicted(), "still nothing live was dropped");
            eq(true, refused(limiter, "C"), "C is live until 80 s");
            eq(false, refused(limiter, "A"), "A has long been forgotten and starts again");
            eq(1L, limiter.evicted(), "now the table was full of live windows (C, D, E), so the oldest, C, was dropped");
        });

        check("however many distinct identities arrive the table never holds more than its capacity, and it keeps the newest", () -> {
            RequestLimiter limiter = new RequestLimiter("t", 50, 1, Duration.ofSeconds(60), new TestClock());
            for (int i = 0; i < 5000; i++) {
                eq(false, refused(limiter, "id-" + i), "newcomer " + i);
            }
            eq(50, limiter.size(), "capacity");
            eq(4950L, limiter.evicted(), "windows dropped early");
            eq(0L, limiter.refused(), "refusals");
            eq(true, refused(limiter, "id-4999"), "the newest is remembered");
            eq(true, refused(limiter, "id-4950"), "the 50th newest is remembered");
            eq(false, refused(limiter, "id-4949"), "the 51st newest was dropped");
            eq(false, refused(limiter, "id-0"), "the oldest was dropped");
        });

        check("settings below one are refused", () -> {
            Clock clock = new TestClock();
            rejects(() -> new RequestLimiter("t", 0, 1, Duration.ofSeconds(1), clock), "capacity 0");
            rejects(() -> new RequestLimiter("t", 1, 0, Duration.ofSeconds(1), clock), "allowance 0");
            rejects(() -> new RequestLimiter("t", 1, 1, Duration.ZERO, clock), "window 0");
            rejects(() -> new RequestLimiter("t", 1, 1, Duration.ofSeconds(-1), clock), "negative window");
            rejects(() -> new RequestLimiter("t", -3, 1, Duration.ofSeconds(1), clock), "negative capacity");
        });

        check("concurrent attempts lose no count and never overfill the table", () -> {
            ExecutorService workers = Executors.newFixedThreadPool(8);
            try {
                RequestLimiter hot = new RequestLimiter("hot", 10, 100_000, Duration.ofHours(1), new TestClock());
                AtomicInteger admitted = new AtomicInteger();
                CountDownLatch go = new CountDownLatch(1);
                List<Future<?>> jobs = new ArrayList<>();
                for (int t = 0; t < 8; t++) {
                    jobs.add(workers.submit(() -> {
                        go.await();
                        for (int i = 0; i < 25_000; i++) {
                            if (!refused(hot, "one-identity")) {
                                admitted.incrementAndGet();
                            }
                        }
                        return null;
                    }));
                }
                go.countDown();
                for (Future<?> job : jobs) {
                    job.get();
                }
                eq(100_000, admitted.get(), "exactly the allowance was admitted out of 200,000 attempts");
                eq(100_000L, hot.refused(), "and 100,000 were refused");

                RequestLimiter churn = new RequestLimiter("churn", 64, 5, Duration.ofHours(1), new TestClock());
                CountDownLatch start = new CountDownLatch(1);
                jobs.clear();
                for (int t = 0; t < 8; t++) {
                    int thread = t;
                    jobs.add(workers.submit(() -> {
                        start.await();
                        for (int i = 0; i < 25_000; i++) {
                            churn.admit("t" + thread + "-" + i);
                        }
                        return null;
                    }));
                }
                start.countDown();
                for (Future<?> job : jobs) {
                    job.get();
                }
                eq(64, churn.size(), "the table holds exactly its capacity");
                eq(200_000L - 64L, churn.evicted(), "every other window was dropped early, none twice");
                eq(0L, churn.refused(), "nobody was refused");
            } finally {
                workers.shutdownNow();
            }
        });

        // ---------------------------------------------------------------------------------------------------- the availability line alone

        check("a quiet interval writes nothing; a refusal, a dropped session or entry, a shed connection or a 5xx answer each write a line; 2xx and 4xx answers alone do not", () -> {
            AtomicLong refusals = new AtomicLong();
            AtomicLong evictions = new AtomicLong();
            List<String> lines = new ArrayList<>();
            Availability availability = new Availability(() -> Map.of("request_limit_general", refusals.get(), "limit_entries_evicted_general", evictions.get()),
                    () -> Map.of("anonymous_sessions", 4L), Map::of, lines::add);
            eq(false, availability.report(), "nothing happened");
            availability.response(200);
            availability.response(401);
            availability.response(404);
            availability.response(429);
            eq(false, availability.report(), "answers below 500 alone are not noteworthy");
            eq(0, lines.size(), "no line yet");
            refusals.incrementAndGet();
            eq(true, availability.report(), "a refusal");
            evictions.incrementAndGet();
            eq(true, availability.report(), "a table entry dropped early");
            availability.anonymousSessionDropped();
            eq(true, availability.report(), "an anonymous session dropped");
            availability.capacityRefused();
            eq(true, availability.report(), "a sign-in refused for capacity");
            availability.shed();
            eq(true, availability.report(), "a shed connection");
            availability.response(500);
            eq(true, availability.report(), "a 500 answer");
            availability.response(503);
            eq(true, availability.report(), "a 503 answer");
            eq(false, availability.report(), "and then quiet again");
            eq(7, lines.size(), "seven lines for seven noteworthy intervals");
        });

        check("a line holds only what changed since the previous line, the status counts and the gauges, and every value is a number", () -> {
            AtomicLong a = new AtomicLong(5);
            AtomicLong b = new AtomicLong();
            List<String> lines = new ArrayList<>();
            Availability availability = new Availability(() -> Map.of("request_limit_general", a.get(), "request_limit_sign_in_account", b.get()),
                    () -> {
                        Map<String, Long> gauges = new LinkedHashMap<>();
                        gauges.put("anonymous_sessions", 7L);
                        gauges.put("signed_in_sessions", 2L);
                        return gauges;
                    }, Map::of, lines::add);
            availability.response(200);
            availability.response(200);
            availability.response(429);
            eq(true, availability.report(), "first line");
            Map<String, Object> first = Json.object(lines.get(0).getBytes(StandardCharsets.UTF_8));
            eq(List.of("event", "seconds", "events", "responses", "gauges"), new ArrayList<>(first.keySet()), "fields of a line");
            eq("availability", first.get("event"), "event name");
            eq(Map.of("request_limit_general", 5L), object(first.get("events")), "first events");
            eq(Map.of("200", 2L, "429", 1L), object(first.get("responses")), "first responses");
            eq(Map.of("anonymous_sessions", 7L, "signed_in_sessions", 2L), object(first.get("gauges")), "gauges");
            a.set(7);
            b.set(1);
            availability.response(200);
            eq(true, availability.report(), "second line");
            Map<String, Object> second = Json.object(lines.get(1).getBytes(StandardCharsets.UTF_8));
            eq(Map.of("request_limit_general", 2L, "request_limit_sign_in_account", 1L), object(second.get("events")), "only the new refusals");
            eq(Map.of("200", 1L), object(second.get("responses")), "only the new answers");
            for (String line : lines) {
                Map<String, Object> parsed = Json.object(line.getBytes(StandardCharsets.UTF_8));
                yes(number(parsed.get("seconds")) >= 0, "elapsed seconds");
                for (String part : List.of("events", "responses", "gauges")) {
                    for (Map.Entry<String, Object> entry : object(parsed.get(part)).entrySet()) {
                        yes(entry.getKey().matches("[a-z0-9_]+"), "a field name is a plain identifier or a status code: " + entry.getKey());
                        yes(entry.getValue() instanceof Number, "every value is a number: " + entry.getKey());
                    }
                }
            }
        });

        check("the limits line is written once, when asked, with the configured limits", () -> {
            List<String> lines = new ArrayList<>();
            Map<String, Object> limits = new LinkedHashMap<>();
            limits.put("anonymous_sessions", 500);
            limits.put("general", Map.of("identities", 8192, "attempts", 180, "window_seconds", 60L));
            Availability availability = new Availability(Map::of, Map::of, () -> limits, lines::add);
            eq(0, lines.size(), "nothing is written by construction");
            availability.announceLimits();
            eq(1, lines.size(), "one line");
            Map<String, Object> line = Json.object(lines.get(0).getBytes(StandardCharsets.UTF_8));
            eq("availability_limits", line.get("event"), "event name");
            eq(500L, number(object(line.get("limits")).get("anonymous_sessions")), "a configured value");
            eq(8192L, number(object(object(line.get("limits")).get("general")).get("identities")), "a nested configured value");
            eq(2, line.size(), "no other field");
        });

        check("the timer writes lines by itself; close() writes the last partial interval, stops the timer and writes nothing afterwards", () -> {
            List<String> lines = new CopyOnWriteArrayList<>();
            Availability running = new Availability(Map::of, Map::of, Map::of, lines::add);
            running.start(Duration.ofMillis(40));
            running.shed();
            long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(10);
            while (lines.isEmpty() && System.nanoTime() < deadline) {
                Thread.sleep(20);
            }
            yes(!lines.isEmpty(), "the timer wrote a line within 10 seconds");
            running.close();

            List<String> late = new CopyOnWriteArrayList<>();
            Availability slow = new Availability(Map::of, Map::of, Map::of, late::add);
            slow.start(Duration.ofHours(1));
            slow.shed();
            slow.shed();
            eq(0, late.size(), "an hour-long interval has not elapsed");
            slow.close();
            eq(1, late.size(), "close() wrote what had happened since the last line");
            eq(2L, number(object(Json.object(late.get(0).getBytes(StandardCharsets.UTF_8)).get("events")).get("connections_shed")), "the two shed connections");
            slow.shed();
            Thread.sleep(300);
            eq(1, late.size(), "nothing is written by a stopped timer");
            long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
            boolean alive = true;
            while (alive && System.nanoTime() < end) {
                alive = Thread.getAllStackTraces().keySet().stream().anyMatch(t -> t.getName().equals("availability-report") && t.isAlive());
                if (alive) {
                    Thread.sleep(50);
                }
            }
            eq(false, alive, "the timer thread has ended");
        });

        check("a failing sink or a failing counter never stops the reporting", () -> {
            AtomicInteger sinkCalls = new AtomicInteger();
            List<String> lines = new CopyOnWriteArrayList<>();
            Availability sinkBroken = new Availability(Map::of, Map::of, Map::of, line -> {
                if (sinkCalls.incrementAndGet() <= 2) {
                    throw new IllegalStateException("log is full");
                }
                lines.add(line);
            });
            sinkBroken.shed();
            eq(true, sinkBroken.report(), "reporting reports its line even though the sink threw");
            sinkBroken.shed();
            eq(true, sinkBroken.report(), "and again");
            sinkBroken.shed();
            eq(true, sinkBroken.report(), "and the third line reaches the sink");
            eq(1, lines.size(), "one line arrived");

            AtomicInteger readings = new AtomicInteger();
            List<String> timed = new CopyOnWriteArrayList<>();
            Availability counterBroken = new Availability(() -> {
                if (readings.incrementAndGet() == 1) {
                    throw new IllegalStateException("counter failed");
                }
                return Map.of();
            }, Map::of, Map::of, timed::add);
            counterBroken.start(Duration.ofMillis(30));
            counterBroken.shed();
            long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(10);
            while (timed.isEmpty() && System.nanoTime() < deadline) {
                Thread.sleep(20);
            }
            boolean wroteByItself = !timed.isEmpty();
            counterBroken.close();
            yes(wroteByItself, "the timer survived a failing counter and wrote a line by itself afterwards (close() does not count)");
        });

        check("the shedding policy still refuses a task that does not fit, and counts it", () -> {
            List<String> lines = new ArrayList<>();
            Availability availability = new Availability(Map::of, Map::of, Map::of, lines::add);
            ThreadPoolExecutor pool = new ThreadPoolExecutor(1, 1, 0L, TimeUnit.MILLISECONDS, new ArrayBlockingQueue<>(1), new Server.Shedding(availability));
            CountDownLatch release = new CountDownLatch(1);
            CountDownLatch started = new CountDownLatch(1);
            try {
                pool.execute(() -> {
                    started.countDown();
                    try {
                        release.await();
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                    }
                });
                started.await();
                pool.execute(() -> { });
                eq(false, availability.report(), "two tasks fit: nothing was shed");
                for (int i = 0; i < 3; i++) {
                    try {
                        pool.execute(() -> { });
                        throw new AssertionError("a task beyond the queue was accepted");
                    } catch (RejectedExecutionException expected) {
                        // the same refusal the plain abort policy gives
                    }
                }
                eq(true, availability.report(), "three tasks were shed");
                eq(3L, number(object(Json.object(lines.get(0).getBytes(StandardCharsets.UTF_8)).get("events")).get("connections_shed")), "counted");
            } finally {
                release.countDown();
                pool.shutdownNow();
            }
        });

        // ---------------------------------------------------------------------------------------------------- a real server

        check("the documented table sizes, allowances and windows are the shipped ones, and a size below one is refused", () -> {
            Server.Limits shipped = Server.defaultLimits();
            eq(500, shipped.anonymousSessions(), "anonymous sessions");
            eq(1000, shipped.signedInSessions(), "signed-in sessions");
            eq(8192, shipped.generalIdentities(), "page-request identities");
            eq(16384, shipped.signInAddresses(), "sign-in addresses");
            eq(16384, shipped.signInAccounts(), "sign-in user names");
            eq(4096, shipped.receiptAddresses(), "receipt-check addresses");
            eq(Duration.ofSeconds(60), shipped.reportEvery(), "report interval");
            for (Map.Entry<String, Object> expected : Map.<String, Object>of("GENERAL_REQUESTS", 180, "SIGN_IN_ADDRESS_ATTEMPTS", 30, "SIGN_IN_ACCOUNT_ATTEMPTS", 10,
                    "RECEIPT_ATTEMPTS", 30, "WORKER_THREADS", 4, "QUEUED_REQUESTS", 64, "GENERAL_WINDOW", Duration.ofMinutes(1), "SIGN_IN_WINDOW", Duration.ofMinutes(15)).entrySet()) {
                java.lang.reflect.Field field = Server.class.getDeclaredField(expected.getKey());
                field.setAccessible(true);
                eq(expected.getValue(), field.get(null), expected.getKey());
            }
            Server.Limits ok = Server.defaultLimits();
            rejects(() -> ok.withSessions(0, 1), "0 anonymous sessions");
            rejects(() -> ok.withSessions(1, 0), "0 signed-in sessions");
            rejects(() -> ok.withTables(0, 1, 1, 1), "0 page-request identities");
            rejects(() -> ok.withTables(1, 0, 1, 1), "0 sign-in addresses");
            rejects(() -> ok.withTables(1, 1, 0, 1), "0 sign-in user names");
            rejects(() -> ok.withTables(1, 1, 1, 0), "0 receipt addresses");
            rejects(() -> ok.reporting(Duration.ZERO, line -> { }), "a zero report interval");
            rejects(() -> ok.reporting(Duration.ofSeconds(-1), line -> { }), "a negative report interval");
        });

        check("many more visitors than the page-request table holds are all answered; the table stays small and the drops are counted", () -> {
            try (Fixture f = new Fixture(3, 100, 100, 100)) {
                List<Visitor> visitors = new ArrayList<>();
                for (int i = 0; i < 12; i++) {
                    Visitor visitor = f.visit();
                    visitors.add(visitor);
                    eq(200, f.health(visitor).status(), "a visitor's first request with a session, number " + i);
                }
                for (Visitor visitor : visitors) {
                    eq(200, f.health(visitor).status(), "a second round, after the table has turned over many times");
                }
                yes(f.gauge("general_identities") <= 3, "the table holds at most 3 identities, holds " + f.gauge("general_identities"));
                eq(0L, f.total("request_limit_general"), "nobody was refused");
                yes(f.total("limit_entries_evicted_general") >= 20, "older windows were dropped to make room: " + f.total("limit_entries_evicted_general"));
            }
        });

        check("one session still gets 180 requests a minute and no more, and a second session has its own allowance", () -> {
            try (Fixture f = new Fixture(100, 100, 100, 100)) {
                Visitor a = f.visit();
                for (int i = 1; i <= 180; i++) {
                    eq(200, f.health(a).status(), "request " + i + " of the first session");
                }
                Reply refusedReply = f.health(a);
                eq(429, refusedReply.status(), "the 181st request");
                eq("REQUEST_LIMIT", refusedReply.code(), "the 181st request's code");
                Visitor b = f.visit();
                for (int i = 1; i <= 100; i++) {
                    eq(200, f.health(b).status(), "request " + i + " of the second session, while the first is limited");
                }
                eq(429, f.health(a).status(), "the first session is still limited");
                eq(2L, f.total("request_limit_general"), "two refusals counted");
            }
        });

        check("sign-in tables answer more names and addresses than they hold, and still stop one name at 10 attempts and one address at 30", () -> {
            try (Fixture f = new Fixture(100, 3, 3, 100)) {
                Visitor v = f.visit();
                for (int i = 0; i < 12; i++) {
                    Reply reply = f.login(v, overLongName(i), "x");
                    eq(400, reply.status(), "an invalid name is answered as invalid, not limited: " + i);
                }
                for (int i = 1; i <= 10; i++) {
                    Reply reply = f.login(v, "ghost_user", "not-the-password");
                    eq(401, reply.status(), "attempt " + i + " on one name");
                    eq("LOGIN_FAILED", reply.code(), "attempt " + i + " code");
                }
                Reply limited = f.login(v, "ghost_user", "not-the-password");
                eq(429, limited.status(), "the 11th attempt on one name");
                eq("REQUEST_LIMIT", limited.code(), "the 11th attempt's code");
                for (int i = 12; i < 19; i++) {
                    eq(400, f.login(v, overLongName(i), "x").status(), "address attempt " + (i + 12));
                }
                Reply addressLimited = f.login(v, overLongName(99), "x");
                eq(429, addressLimited.status(), "the 31st attempt from one address");
                eq("REQUEST_LIMIT", addressLimited.code(), "the 31st attempt's code");
                eq(1L, f.total("request_limit_sign_in_account"), "one refusal for the name");
                eq(1L, f.total("request_limit_sign_in_address"), "one refusal for the address");
                yes(f.total("limit_entries_evicted_sign_in_account") >= 10, "names were dropped early to make room: " + f.total("limit_entries_evicted_sign_in_account"));
                yes(f.gauge("sign_in_account_identities") <= 3, "name table within its size");
                yes(f.gauge("sign_in_address_identities") <= 3, "address table within its size");
            }
        });

        check("receipt checks and sign-ins use separate tables: ten addresses checking receipts take no sign-in places, and a sign-in from a new address is served", () -> {
            try (Fixture f = new Fixture(100, 3, 100, 3)) {
                Visitor v = f.visit();
                for (int i = 0; i < 10; i++) {
                    Reply reply = f.raw("127.0.8." + (i + 1), "POST", "/api/account-deletion/status", v, Map.of("receipt_token", receiptToken()));
                    eq(404, reply.status(), "receipt check from address " + i);
                    eq("ERASURE_RECEIPT_NOT_FOUND", reply.code(), "receipt check code " + i);
                }
                yes(f.gauge("receipts_identities") <= 3, "receipt table within its size");
                eq(0L, f.gauge("sign_in_address_identities"), "receipt checks took no sign-in address place");
                eq(0L, f.gauge("sign_in_account_identities"), "receipt checks took no sign-in name place");
                eq(7L, f.total("limit_entries_evicted_receipts"), "seven of ten receipt identities pushed an older one out");
                eq(0L, f.total("request_limit_receipts"), "nobody was refused");

                for (int i = 1; i <= 30; i++) {
                    eq(404, f.raw("127.0.8.200", "POST", "/api/account-deletion/status", v, Map.of("receipt_token", receiptToken())).status(), "receipt check " + i + " from one address");
                }
                Reply limited = f.raw("127.0.8.200", "POST", "/api/account-deletion/status", v, Map.of("receipt_token", receiptToken()));
                eq(429, limited.status(), "the 31st receipt check from one address");
                eq("REQUEST_LIMIT", limited.code(), "the 31st receipt check's code");
                eq(1L, f.total("request_limit_receipts"), "one receipt refusal counted");

                for (int i = 0; i < 6; i++) {
                    eq(400, f.raw("127.0.9." + (i + 1), "POST", "/api/login", v, Map.of("username", overLongName(i), "password", "x")).status(), "sign-in from address " + i);
                }
                yes(f.gauge("sign_in_address_identities") <= 3, "sign-in address table within its size");
                yes(f.total("limit_entries_evicted_sign_in_address") >= 3, "six addresses in a table of three dropped at least three windows");
                eq(0L, f.total("request_limit_sign_in_address"), "no address was refused for lack of room");

                Visitor member = f.visit();
                eq(200, f.register(member, "member_limits").status(), "registration");
                Visitor again = f.visit();
                Reply signedIn = f.raw("127.0.9.99", "POST", "/api/login", again, Map.of("username", "member_limits", "password", member.password));
                eq(200, signedIn.status(), "a real sign-in from a new address after all that");
            }
        });

        check("a running server reports refusals, dropped sessions and status counts, and its line holds no address, name, session or token", () -> {
            Server.Limits limits = Server.defaultLimits().withSessions(3, 1).withTables(100, 100, 100, 100);
            try (Fixture f = new Fixture(limits)) {
                for (int i = 0; i < 6; i++) {
                    f.visit();
                }
                Visitor member = f.visit();
                eq(200, f.register(member, "secret_name_xyz").status(), "the one signed-in place is taken");
                Visitor second = f.visit();
                Reply refused = f.register(second, "second_member");
                eq(503, refused.status(), "no place left");
                eq("SESSION_CAPACITY", refused.code(), "refusal code");
                eq(404, f.call("GET", "/nothing.js", null, null).status(), "an unknown page");
                Map<String, Map<String, Object>> report = aggregate(f, sum -> sum.get("responses").containsKey("404") && sum.get("responses").containsKey("503"));
                yes(number(report.get("events").getOrDefault("anonymous_sessions_dropped", 0L)) >= 3, "anonymous sessions dropped: " + report.get("events"));
                eq(1L, number(report.get("events").get("session_capacity")), "exactly one refusal for capacity");
                yes(number(report.get("responses").getOrDefault("200", 0L)) >= 8, "answers with 200: " + report.get("responses"));
                eq(1L, number(report.get("responses").get("503")), "one 503");
                eq(1L, number(report.get("responses").get("404")), "one 404");
                eq(1L, number(report.get("gauges").get("signed_in_sessions")), "signed-in sessions gauge");
                eq((long) f.server.sessionsHeld(false), number(report.get("gauges").get("anonymous_sessions")), "anonymous sessions gauge");
                yes(!f.lines.isEmpty(), "at least one line was written");
                for (String line : f.lines) {
                    for (String secret : List.of("secret_name_xyz", member.password, member.token, member.csrf, second.token, "127.0.0.1", "second_member")) {
                        yes(!line.contains(secret), "a line must not contain " + secret.substring(0, 6) + "...: " + line);
                    }
                }
            }
        });

        check("the server writes the configured limits when asked and a last line when it closes", () -> {
            Server.Limits limits = Server.defaultLimits().withSessions(7, 9).withTables(5, 6, 8, 4);
            Fixture f = new Fixture(limits);
            try {
                f.server.announceLimits();
                eq(1, f.lines.size(), "one line after announceLimits");
                Map<String, Object> line = Json.object(f.lines.get(0).getBytes(StandardCharsets.UTF_8));
                eq("availability_limits", line.get("event"), "event name");
                Map<String, Object> shown = object(line.get("limits"));
                eq(7L, number(shown.get("anonymous_sessions")), "anonymous sessions");
                eq(9L, number(shown.get("signed_in_sessions")), "signed-in sessions");
                eq(Map.of("identities", 5L, "attempts", 180L, "window_seconds", 60L), object(shown.get("general")), "page requests");
                eq(Map.of("identities", 6L, "attempts", 30L, "window_seconds", 900L), object(shown.get("sign_in_address")), "sign-in addresses");
                eq(Map.of("identities", 8L, "attempts", 10L, "window_seconds", 900L), object(shown.get("sign_in_account")), "sign-in names");
                eq(Map.of("identities", 4L, "attempts", 30L, "window_seconds", 900L), object(shown.get("receipts")), "receipt checks");
                eq(4L, number(shown.get("workers")), "worker threads");
                eq(64L, number(shown.get("queued_requests")), "queued requests");
                for (int i = 0; i < 9; i++) {
                    eq(200, f.health(f.visit()).status(), "a visitor's request with a session, number " + i);
                }
                eq(1, f.lines.size(), "the hour-long interval has not elapsed, so no line yet");
            } finally {
                f.close();
            }
            eq(2, f.lines.size(), "closing wrote the last line");
            Map<String, Object> last = Json.object(f.lines.get(1).getBytes(StandardCharsets.UTF_8));
            eq("availability", last.get("event"), "the last line is an availability line");
            yes(number(object(last.get("events")).get("limit_entries_evicted_general")) >= 1, "it carries the drops that happened");
        });

        check("a started server writes its availability line by itself, without anybody asking", () -> {
            Server.Limits limits = Server.defaultLimits().withTables(3, 100, 100, 100);
            try (Fixture f = new Fixture(limits, Duration.ofMillis(100))) {
                for (int i = 0; i < 8; i++) {
                    eq(200, f.health(f.visit()).status(), "a visitor's request with a session, number " + i);
                }
                long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(10);
                while (f.lines.isEmpty() && System.nanoTime() < deadline) {
                    Thread.sleep(20);
                }
                yes(!f.lines.isEmpty(), "a line was written by the timer within 10 seconds");
                Map<String, Object> line = Json.object(f.lines.get(0).getBytes(StandardCharsets.UTF_8));
                eq("availability", line.get("event"), "event name");
                yes(number(object(line.get("events")).get("limit_entries_evicted_general")) >= 1, "it reports the dropped table entries");
            }
        });

        check("every counter and gauge a server reports has a plain name and a numeric value, so a line can hold no personal data", () -> {
            try (Fixture f = new Fixture(5, 5, 5, 5)) {
                Visitor v = f.visit();
                eq(200, f.health(v).status(), "request");
                Map<String, Long> totals = f.server.totals();
                Map<String, Long> gauges = f.server.gauges();
                yes(totals.size() >= 8 && gauges.size() >= 8, "the usual counters and gauges are there: " + totals.keySet() + " " + gauges.keySet());
                for (String name : Stream.concat(totals.keySet().stream(), gauges.keySet().stream()).toList()) {
                    yes(name.matches("[a-z0-9_]+"), "a plain name: " + name);
                }
                for (String name : List.of("request_limit_general", "request_limit_sign_in_address", "request_limit_sign_in_account", "request_limit_receipts",
                        "limit_entries_evicted_general", "limit_entries_evicted_sign_in_address", "limit_entries_evicted_sign_in_account", "limit_entries_evicted_receipts")) {
                    yes(totals.containsKey(name), "counter " + name);
                }
                for (String name : List.of("anonymous_sessions", "signed_in_sessions", "general_identities", "sign_in_address_identities", "sign_in_account_identities",
                        "receipts_identities", "workers_busy", "queued_requests")) {
                    yes(gauges.containsKey(name), "gauge " + name);
                }
                eq(1L, gauges.get("anonymous_sessions"), "one visitor");
            }
        });

        System.out.println("{\"request_limit_unit_groups\":" + passed + ",\"shipped\":{\"page_request_identities\":8192,\"sign_in_address_identities\":16384,\"sign_in_name_identities\":16384,\"receipt_identities\":4096},\"tax_approval\":false}");
    }
}
