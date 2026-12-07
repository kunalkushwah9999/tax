package com.taxplatform.startup;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Iterator;
import java.util.LinkedHashMap;

/**
 * Counts attempts per identity (a client address, a session, a user name) in fixed windows, in a table of bounded size.
 *
 * <p>An identity gets a window the first time it is seen. The window ends {@code length} later. Inside it the first
 * {@code max} attempts are admitted and every further attempt is refused with 429 REQUEST_LIMIT. A refused attempt does not
 * extend the window, so a refused client is served again as soon as its window has ended.
 *
 * <p>The table never refuses an identity because it is full. All windows of one limiter have the same length, so the table,
 * which is kept in creation order, is also in expiry order. Windows that have ended are dropped from the front. When a new
 * identity arrives at a full table, the front window (the one that would have ended first) is dropped to make room, and the
 * identity that owned it starts a new window the next time it is seen. 5.4.0 and earlier refused every newcomer while the table
 * was full, so a crowd, or a few thousand cheap requests from as many addresses, kept all new visitors out until the old
 * windows ended (one minute for page requests, fifteen for sign-in and receipt checks).
 *
 * <p>The price of that choice is that an identity whose window was dropped early gets a fresh allowance. Dropping one window on
 * purpose takes attempts from as many other identities as the table holds (see {@link #capacity()}) within one window. Every
 * address is limited as well, so for the user-name table of the sign-in limiter that means at least 16,384 / 30 = 547 distinct
 * addresses, each trying 30 different names, and the gain is one more allowance of 10 attempts for the name it targeted. This
 * class decides counts only; it never approves a request on its own.
 */
final class RequestLimiter {
    private static final class Window {
        final Instant until;
        int attempts;

        Window(Instant until) {
            this.until = until;
        }
    }

    private final String name;
    private final int capacity;
    private final int max;
    private final Duration length;
    private final Clock clock;
    private final LinkedHashMap<String, Window> windows = new LinkedHashMap<>();
    private long refused;
    private long evicted;

    /**
     * @param name     what the table counts, for reports ("general", "sign_in_account", ...)
     * @param capacity most identities remembered at one time
     * @param max      attempts one identity may make inside one window
     * @param length   how long a window lasts, counted from the identity's first attempt
     */
    RequestLimiter(String name, int capacity, int max, Duration length, Clock clock) {
        if (capacity < 1 || max < 1 || length.isZero() || length.isNegative()) {
            throw new IllegalArgumentException("limiter settings must be positive");
        }
        this.name = name;
        this.capacity = capacity;
        this.max = max;
        this.length = length;
        this.clock = clock;
    }

    /** Counts one attempt by {@code identity}; throws 429 REQUEST_LIMIT when the identity has used up its window. */
    synchronized void admit(String identity) {
        Instant now = clock.instant();
        dropEnded(now);
        Window window = windows.get(identity);
        if (window == null) {
            while (windows.size() >= capacity) {
                Iterator<String> oldest = windows.keySet().iterator();
                oldest.next();
                oldest.remove();
                evicted++;
            }
            window = new Window(now.plus(length));
            windows.put(identity, window);
        }
        if (window.attempts >= max) {
            refused++;
            throw new Workspace.Problem(429, "REQUEST_LIMIT");
        }
        window.attempts++;
    }

    /** Windows are in creation order and all have the same length, so the ended ones are exactly a prefix of the table. */
    private void dropEnded(Instant now) {
        Iterator<Window> oldest = windows.values().iterator();
        while (oldest.hasNext() && !now.isBefore(oldest.next().until)) {
            oldest.remove();
        }
    }

    String name() {
        return name;
    }

    int capacity() {
        return capacity;
    }

    int max() {
        return max;
    }

    Duration length() {
        return length;
    }

    /** Identities remembered right now (windows that ended are counted until the next attempt drops them). */
    synchronized int size() {
        return windows.size();
    }

    /** Attempts refused since the server started. */
    synchronized long refused() {
        return refused;
    }

    /** Windows dropped before they ended, to make room for a new identity, since the server started. */
    synchronized long evicted() {
        return evicted;
    }
}
