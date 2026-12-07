package com.taxplatform.startup;

import java.time.Duration;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.LongAdder;
import java.util.function.Consumer;
import java.util.function.Supplier;

/**
 * What an operator needs to know when a crowd arrives: who was refused, which table was under pressure, how many sessions and
 * identities are held. The server counts; this class turns the counts into one JSON line, at most once an interval and only
 * when something noteworthy happened (a refusal, a dropped session or table entry, a shed connection, or any 5xx answer).
 * A quiet minute writes nothing.
 *
 * <p>The line holds numbers only. It never holds an address, a user name, a session, a token or any request content, and it is
 * never sent to a client: it goes to the sink (standard output, which the service manager collects).
 *
 * <p>Counters are monotonic and are kept by whoever owns the event; this class reads them, remembers what it read, and writes
 * the difference. Counters it owns itself are shed connections, dropped anonymous sessions and 503 SESSION_CAPACITY refusals.
 */
final class Availability implements AutoCloseable {
    static final String SHED = "connections_shed";
    static final String DROPPED = "anonymous_sessions_dropped";
    static final String CAPACITY = "session_capacity";

    private final LongAdder shed = new LongAdder();
    private final LongAdder dropped = new LongAdder();
    private final LongAdder capacity = new LongAdder();
    private final ConcurrentHashMap<Integer, LongAdder> responses = new ConcurrentHashMap<>();
    private final Supplier<Map<String, Long>> totals;
    private final Supplier<Map<String, Long>> gauges;
    private final Supplier<Map<String, Object>> limits;
    private final Consumer<String> sink;
    private ScheduledExecutorService timer;
    private Map<String, Long> lastTotals = new HashMap<>();
    private Map<Integer, Long> lastResponses = new HashMap<>();
    private long lastNanos = System.nanoTime();

    /**
     * @param totals monotonic counters kept elsewhere (name to count since the server started)
     * @param gauges values that go up and down (name to the value right now)
     * @param limits the configured limits, written once by {@link #announceLimits()}
     * @param sink   where lines go; it may throw, nothing depends on it
     */
    Availability(Supplier<Map<String, Long>> totals, Supplier<Map<String, Long>> gauges, Supplier<Map<String, Object>> limits, Consumer<String> sink) {
        this.totals = totals;
        this.gauges = gauges;
        this.limits = limits;
        this.sink = sink;
    }

    /** A connection was closed without an answer because all workers were busy and the queue was full. */
    void shed() {
        shed.increment();
    }

    /** An anonymous session was dropped to make room for a newer visitor. */
    void anonymousSessionDropped() {
        dropped.increment();
    }

    /** A sign-in or sign-up was refused with 503 SESSION_CAPACITY. */
    void capacityRefused() {
        capacity.increment();
    }

    /** One answer was sent with this status code. */
    void response(int status) {
        if (status > 0) {
            responses.computeIfAbsent(status, key -> new LongAdder()).increment();
        }
    }

    /**
     * Writes one line if anything noteworthy happened since the previous call, and returns whether it did. The line covers the
     * time since the previous call, quiet or not.
     */
    synchronized boolean report() {
        long nanos = System.nanoTime();
        Map<String, Long> current = new LinkedHashMap<>(totals.get());
        current.put(SHED, shed.sum());
        current.put(DROPPED, dropped.sum());
        current.put(CAPACITY, capacity.sum());
        Map<String, Object> events = new LinkedHashMap<>();
        for (Map.Entry<String, Long> entry : current.entrySet()) {
            long delta = entry.getValue() - lastTotals.getOrDefault(entry.getKey(), 0L);
            if (delta > 0) {
                events.put(entry.getKey(), delta);
            }
        }
        Map<Integer, Long> statuses = new TreeMap<>();
        responses.forEach((status, count) -> statuses.put(status, count.sum()));
        Map<String, Object> answered = new LinkedHashMap<>();
        long serverErrors = 0;
        for (Map.Entry<Integer, Long> entry : statuses.entrySet()) {
            long delta = entry.getValue() - lastResponses.getOrDefault(entry.getKey(), 0L);
            if (delta > 0) {
                answered.put(String.valueOf(entry.getKey()), delta);
                if (entry.getKey() >= 500) {
                    serverErrors += delta;
                }
            }
        }
        long seconds = Math.round((nanos - lastNanos) / 1_000_000_000.0);
        lastTotals = current;
        lastResponses = statuses;
        lastNanos = nanos;
        if (events.isEmpty() && serverErrors == 0) {
            return false;
        }
        Map<String, Object> line = new LinkedHashMap<>();
        line.put("event", "availability");
        line.put("seconds", seconds);
        line.put("events", events);
        line.put("responses", answered);
        line.put("gauges", new LinkedHashMap<String, Object>(gauges.get()));
        emit(Json.encode(line));
        return true;
    }

    /** Writes the configured limits, so that a reader of the log knows what the numbers in later lines are measured against. */
    void announceLimits() {
        Map<String, Object> line = new LinkedHashMap<>();
        line.put("event", "availability_limits");
        line.put("limits", limits.get());
        emit(Json.encode(line));
    }

    /** Starts the periodic report. Calling it again does nothing. */
    synchronized void start(Duration every) {
        if (timer != null) {
            return;
        }
        lastNanos = System.nanoTime();
        timer = Executors.newSingleThreadScheduledExecutor(task -> {
            Thread thread = new Thread(task, "availability-report");
            thread.setDaemon(true);
            return thread;
        });
        long millis = Math.max(1, every.toMillis());
        timer.scheduleWithFixedDelay(this::tick, millis, millis, TimeUnit.MILLISECONDS);
    }

    private void tick() {
        try {
            report();
        } catch (RuntimeException ignored) {
            // Reporting must never end the schedule or disturb the server.
        }
    }

    /** Stops the timer and writes what happened since the last line, so that a restart does not hide the last interval. */
    @Override
    public void close() {
        ScheduledExecutorService stopped;
        synchronized (this) {
            stopped = timer;
            timer = null;
        }
        if (stopped != null) {
            stopped.shutdownNow();
        }
        try {
            report();
        } catch (RuntimeException ignored) {
            // The process is stopping.
        }
    }

    private void emit(String line) {
        try {
            sink.accept(line);
        } catch (RuntimeException ignored) {
            // A broken log must not take the server down.
        }
    }
}
