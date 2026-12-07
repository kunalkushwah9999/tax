package com.taxplatform.startup;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.stream.Stream;

/**
 * Session capacity of the starter server, on a real server over real sockets with small limits injected through the
 * package-private constructor (the public constructors always use the documented 500 anonymous and 1,000 signed-in sessions).
 *
 * What is proved: the anonymous limit drops the oldest anonymous session and nothing else; a crowd of page views never ends a
 * signed-in session; at the signed-in limit a sign-in is refused with 503 SESSION_CAPACITY before the password is hashed and
 * before an account is created, and nobody is dropped; a person who is already signed in can sign in again at the limit; both
 * limits hold exactly when sign-ins and page views arrive together. What is NOT proved here: the default limits over real
 * HTTP from many addresses (test_session_capacity.py does that), a pending second-factor challenge (it is held with the anonymous
 * sessions because it has no user yet; no test of its own), or any production capacity.
 */
final class SessionCapacityTests {
    private static int passed;

    private SessionCapacityTests() { }

    @FunctionalInterface
    interface Test { void run() throws Exception; }

    private static void check(String name, Test test) throws Exception {
        test.run();
        passed++;
        System.out.println("PASS " + name);
    }

    private static void eq(Object expected, Object actual, String what) {
        if (!java.util.Objects.equals(expected, actual)) {
            throw new AssertionError(what + ": expected " + expected + " but was " + actual);
        }
    }

    private record Reply(int status, Map<String, Object> json, String setCookie) {
        String code() {
            return json == null ? null : (String) json.get("status");
        }
    }

    /** One browser: the session cookie and CSRF token it currently holds. */
    private static final class Visitor {
        String token;
        String csrf;
        String username;
        String password = "Sample-password-" + UUID.randomUUID();
    }

    private static final class Fixture implements AutoCloseable {
        final Path directory;
        final Server server;
        final String origin;
        final HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).build();

        Fixture(int anonymousLimit, int signedInLimit) throws Exception {
            directory = Files.createTempDirectory("session-capacity-");
            server = new Server(0, new VaultStore(directory.resolve("data"), directory.resolve("key")), null, NativeImports.disabled(),
                    PaymentGateway.disabled(), ProfessionalRegistry.disabled(), anonymousLimit, signedInLimit);
            server.start();
            origin = server.url();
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

        /** A new anonymous page view: GET /api/bootstrap without a cookie. */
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

        /** Registers with the visitor's current (anonymous) session; on success the visitor holds the new signed-in session. */
        Reply register(Visitor visitor, String username) throws Exception {
            visitor.username = username;
            Reply reply = call("POST", "/api/register", credentials(visitor, true), visitor);
            if (reply.status() == 200) {
                adopt(visitor, reply);
            }
            return reply;
        }

        Reply login(Visitor visitor) throws Exception {
            Reply reply = call("POST", "/api/login", credentials(visitor, false), visitor);
            if (reply.status() == 200) {
                adopt(visitor, reply);
            }
            return reply;
        }

        /** Registration takes a display name as well; sign-in rejects any field beyond username and password. */
        static Map<String, Object> credentials(Visitor visitor, boolean registration) {
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("username", visitor.username);
            if (registration) {
                body.put("display_name", "Sample " + visitor.username);
            }
            body.put("password", visitor.password);
            return body;
        }

        Reply logout(Visitor visitor) throws Exception {
            Reply reply = call("POST", "/api/logout", null, visitor);
            eq(200, reply.status(), "sign-out");
            return reply;
        }

        /**
         * An anonymous session is alive when a write request with it passes the session check; a dropped one is refused with
         * 401 SESSION_REQUIRED. The public form guide is used because it changes nothing and has no sign-in counter.
         */
        boolean anonymousAlive(Visitor visitor) throws Exception {
            Reply reply = call("POST", "/api/form-guide", Map.of(), visitor);
            if (reply.status() == 401) {
                eq("SESSION_REQUIRED", reply.code(), "a dropped anonymous session is refused for lacking a session");
                return false;
            }
            if (reply.status() != 200 && reply.status() != 400) {
                throw new AssertionError("unexpected status " + reply.status() + " " + reply.code());
            }
            return true;
        }

        boolean signedInAlive(Visitor visitor) throws Exception {
            Reply reply = call("GET", "/api/security", null, visitor);
            if (reply.status() == 401) {
                eq("LOGIN_REQUIRED", reply.code(), "an ended signed-in session is refused for lacking a login");
                return false;
            }
            eq(200, reply.status(), "signed-in read");
            return true;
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

    private static void deleteTree(Path directory) throws IOException {
        try (Stream<Path> paths = Files.walk(directory)) {
            for (Path path : (Iterable<Path>) paths.sorted(Comparator.reverseOrder())::iterator) {
                Files.deleteIfExists(path);
            }
        }
    }

    private static Visitor signedIn(Fixture fixture, String username) throws Exception {
        Visitor visitor = fixture.visit();
        eq(200, fixture.register(visitor, username).status(), "registering " + username);
        return visitor;
    }

    public static void main(String[] args) throws Exception {
        check("the documented limits are 500 anonymous and 1,000 signed-in sessions, and a limit below one is refused", () -> {
            for (Map.Entry<String, Integer> expected : Map.of("ANONYMOUS_SESSION_LIMIT", 500, "SIGNED_IN_SESSION_LIMIT", 1000).entrySet()) {
                java.lang.reflect.Field field = Server.class.getDeclaredField(expected.getKey());
                field.setAccessible(true);
                eq(expected.getValue().intValue(), field.getInt(null), expected.getKey());
            }
            for (int[] bad : new int[][] {{0, 1}, {1, 0}, {-5, 3}, {3, -5}}) {
                Path directory = Files.createTempDirectory("session-capacity-bad-");
                VaultStore store = new VaultStore(directory.resolve("data"), directory.resolve("key"));
                Server accepted = null;
                try {
                    try {
                        accepted = new Server(0, store, null, NativeImports.disabled(), PaymentGateway.disabled(), ProfessionalRegistry.disabled(), bad[0], bad[1]);
                    } catch (IllegalArgumentException expected) {
                        // refused before anything was opened
                    }
                    if (accepted != null) {
                        throw new AssertionError("limits " + bad[0] + "," + bad[1] + " were accepted");
                    }
                } finally {
                    if (accepted != null) {
                        accepted.close(); // the server owns the store it was given
                    } else {
                        store.close();
                    }
                    deleteTree(directory);
                }
            }
        });

        check("anonymous sessions stop at the limit and the oldest goes first; the visitor who lost theirs starts again", () -> {
            try (Fixture f = new Fixture(3, 2)) {
                Visitor v1 = f.visit(), v2 = f.visit(), v3 = f.visit();
                eq(3, f.server.sessionsHeld(false), "three held");
                for (Visitor v : List.of(v1, v2, v3)) {
                    eq(true, f.anonymousAlive(v), "alive before the limit is passed");
                }
                Visitor v4 = f.visit();
                eq(3, f.server.sessionsHeld(false), "still three after the fourth");
                eq(false, f.anonymousAlive(v1), "the oldest was dropped");
                for (Visitor v : List.of(v2, v3, v4)) {
                    eq(true, f.anonymousAlive(v), "the newer three stay");
                }
                Visitor v5 = f.visit();
                eq(false, f.anonymousAlive(v2), "next the second oldest");
                for (Visitor v : List.of(v3, v4, v5)) {
                    eq(true, f.anonymousAlive(v), "the newest three stay");
                }
                // a dropped visitor reloads the page: bootstrap with the dead cookie issues a new session at once
                Reply again = f.call("GET", "/api/bootstrap", null, v1);
                eq(200, again.status(), "reload with a dropped cookie");
                eq(true, f.anonymousAlive(Fixture.adopt(v1, again)), "a new session after the reload");
                eq(3, f.server.sessionsHeld(false), "never more than three");
                eq(0, f.server.sessionsHeld(true), "no signed-in session appeared");
            }
        });

        check("a crowd of page views never ends a signed-in session, even the oldest session on the server", () -> {
            try (Fixture f = new Fixture(3, 2)) {
                Visitor first = signedIn(f, "first_user");
                for (int i = 0; i < 25; i++) {
                    f.visit();
                }
                eq(3, f.server.sessionsHeld(false), "the anonymous sessions are capped");
                eq(1, f.server.sessionsHeld(true), "the signed-in session is untouched");
                eq(true, f.signedInAlive(first), "the signed-in session still works");
                Visitor second = signedIn(f, "second_user");
                for (int i = 0; i < 10; i++) {
                    f.visit();
                }
                eq(true, f.signedInAlive(first), "still works after more page views");
                eq(true, f.signedInAlive(second), "the second one works too");
                eq(2, f.server.sessionsHeld(true), "two signed in");
            }
        });

        check("at the signed-in limit a sign-in is refused before the password is hashed or an account is created, and nobody is dropped", () -> {
            try (Fixture f = new Fixture(3, 2)) {
                Visitor a = signedIn(f, "ann_cap"), b = signedIn(f, "bob_cap");
                Visitor c = f.visit();
                Reply refused = f.register(c, "carol_cap");
                eq(503, refused.status(), "registration refused");
                eq("SESSION_CAPACITY", refused.code(), "registration refusal code");
                eq(true, f.anonymousAlive(c), "the refused person keeps their anonymous session and can try again");
                eq(true, f.signedInAlive(a), "ann kept");
                eq(true, f.signedInAlive(b), "bob kept");
                eq(2, f.server.sessionsHeld(true), "still two signed in");
                f.logout(b);
                eq(1, f.server.sessionsHeld(true), "one slot freed by a sign-out");
                // the refused registration created no account: signing in as carol fails for lack of an account, not for lack of room
                Reply unknown = f.login(c);
                eq(401, unknown.status(), "no such account");
                eq("LOGIN_FAILED", unknown.code(), "carol was never created");
                eq(200, f.register(c, "carol_cap").status(), "registration works once there is room");
                eq(2, f.server.sessionsHeld(true), "two signed in again");
                // an existing account is refused at sign-in too while the limit is reached, with the same code
                Visitor bobAgain = f.visit();
                bobAgain.username = b.username;
                bobAgain.password = b.password;
                Reply loginRefused = f.login(bobAgain);
                eq(503, loginRefused.status(), "sign-in refused at the limit");
                eq("SESSION_CAPACITY", loginRefused.code(), "sign-in refusal code");
                eq(true, f.anonymousAlive(bobAgain), "bob's anonymous session survives the refusal");
                f.logout(a);
                eq(200, f.login(bobAgain).status(), "sign-in works when a slot is free");
                eq(true, f.signedInAlive(bobAgain), "bob is signed in");
            }
        });

        check("a person who is already signed in can sign in again at the limit: their own slot is reused", () -> {
            try (Fixture f = new Fixture(3, 2)) {
                Visitor a = signedIn(f, "ann_again"), b = signedIn(f, "bob_again");
                String oldToken = a.token;
                Reply again = f.login(a);
                eq(200, again.status(), "ann signs in again at the limit");
                eq(2, f.server.sessionsHeld(true), "the count did not grow");
                if (oldToken.equals(a.token)) {
                    throw new AssertionError("a new session was expected");
                }
                Visitor stale = new Visitor();
                stale.token = oldToken;
                eq(false, f.signedInAlive(stale), "the replaced session ended");
                eq(true, f.signedInAlive(a), "the new one works");
                eq(true, f.signedInAlive(b), "bob untouched");
            }
        });

        check("with one slot left, simultaneous sign-ups admit exactly one; then a crowd of page views cannot end any admitted session", () -> {
            try (Fixture f = new Fixture(20, 6)) {
                List<Visitor> admitted = new ArrayList<>();
                for (int i = 0; i < 5; i++) {
                    admitted.add(signedIn(f, String.format("crowd_%02d", i)));
                }
                eq(5, f.server.sessionsHeld(true), "five signed in, one slot left");
                ExecutorService workers = Executors.newFixedThreadPool(8);
                try {
                    // Four people press "register" at the same moment. All four pass the early check (it sees five), each then spends
                    // a moment hashing the password, and only the first to finish gets the last slot: the check under the lock refuses the rest.
                    List<Visitor> racers = new ArrayList<>();
                    for (int i = 0; i < 4; i++) {
                        racers.add(f.visit());
                    }
                    CountDownLatch go = new CountDownLatch(1);
                    List<Future<Reply>> race = new ArrayList<>();
                    for (int i = 0; i < racers.size(); i++) {
                        Visitor visitor = racers.get(i);
                        String name = String.format("racer_%02d", i);
                        race.add(workers.submit(() -> {
                            go.await();
                            return f.register(visitor, name);
                        }));
                    }
                    go.countDown();
                    int accepted = 0, refused = 0;
                    for (Future<Reply> entry : race) {
                        Reply reply = entry.get();
                        if (reply.status() == 200) {
                            accepted++;
                            continue;
                        }
                        eq(503, reply.status(), "the only refusal is capacity");
                        eq("SESSION_CAPACITY", reply.code(), "the refusal code");
                        refused++;
                    }
                    eq(1, accepted, "exactly the one free slot was taken");
                    eq(3, refused, "the others were refused");
                    eq(6, f.server.sessionsHeld(true), "signed-in sessions held");

                    // Now the early check sees six: four more people are refused, and keep their anonymous sessions.
                    List<Visitor> late = new ArrayList<>();
                    for (int i = 0; i < 4; i++) {
                        late.add(f.visit());
                    }
                    for (int i = 0; i < late.size(); i++) {
                        Reply reply = f.register(late.get(i), String.format("late_%02d", i));
                        eq(503, reply.status(), "refused at the early check");
                        eq(true, f.anonymousAlive(late.get(i)), "the early refusal keeps the anonymous session");
                    }
                    eq(6, f.server.sessionsHeld(true), "still six");

                    // A crowd of page views from eight threads: the anonymous table ends exactly full, every admitted person is still in.
                    List<Future<Visitor>> views = new ArrayList<>();
                    for (int i = 0; i < 120; i++) {
                        views.add(workers.submit(f::visit));
                    }
                    for (Future<Visitor> view : views) {
                        view.get();
                    }
                    eq(20, f.server.sessionsHeld(false), "anonymous sessions are exactly at their limit");
                    eq(6, f.server.sessionsHeld(true), "no signed-in session was dropped by the crowd");
                    int stillSignedIn = 0;
                    for (Visitor visitor : admitted) {
                        eq(true, f.signedInAlive(visitor), "an admitted person is still signed in");
                        stillSignedIn++;
                    }
                    eq(5, stillSignedIn, "all five early arrivals");
                    int racersAdmitted = 0;
                    for (Visitor visitor : racers) {
                        if (f.call("GET", "/api/security", null, visitor).status() == 200) {
                            racersAdmitted++;
                        }
                    }
                    eq(1, racersAdmitted, "and the one racer who got the slot");
                } finally {
                    workers.shutdownNow();
                }
            }
        });

        System.out.println("{\"session_capacity_unit_groups\":" + passed + ",\"default_limits\":{\"anonymous\":500,\"signed_in\":1000},\"tax_approval\":false}");
    }
}
