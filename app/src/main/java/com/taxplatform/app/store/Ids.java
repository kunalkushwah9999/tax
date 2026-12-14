package com.taxplatform.app.store;

import java.math.BigInteger;
import java.security.SecureRandom;
import java.util.Arrays;

/** Time-ordered 128-bit ids (48-bit ms timestamp + 80 random bits), written as prefix_ + 26 Crockford base32 chars.
 *  Stored as BINARY(16) in MySQL. The prefix makes a cross-type id mix-up fail at the edge. */
public final class Ids {
    private Ids() {}

    static final String ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
    private static final SecureRandom RNG = new SecureRandom();
    private static final BigInteger MAX80 = BigInteger.ONE.shiftLeft(80).subtract(BigInteger.ONE);
    private static long lastMs = -1;
    private static BigInteger lastRand = BigInteger.ZERO;

    public static synchronized String newId(String prefix) {
        return newId(prefix, System.currentTimeMillis());
    }

    static synchronized String newId(String prefix, long ms) {
        checkPrefix(prefix);
        if (ms < lastMs) ms = lastMs;                       // clock stepped back: stay monotonic
        BigInteger r;
        if (ms == lastMs) {
            r = lastRand.add(BigInteger.ONE);               // same millisecond: strictly increasing
            if (r.compareTo(MAX80) > 0) { ms++; r = random80(); }
        } else {
            r = random80();
        }
        lastMs = ms;
        lastRand = r;
        return prefix + "_" + encode(BigInteger.valueOf(ms).shiftLeft(80).or(r));
    }

    private static BigInteger random80() {
        byte[] b = new byte[10];
        RNG.nextBytes(b);
        return new BigInteger(1, b);
    }

    private static void checkPrefix(String p) {
        if (p == null || !p.matches("[a-z]{2,6}")) throw new StoreException(StoreException.Code.INVALID_ARGUMENT, "id prefix");
    }

    private static String encode(BigInteger v) {
        char[] out = new char[26];
        BigInteger mask = BigInteger.valueOf(31);
        for (int i = 25; i >= 0; i--) {
            out[i] = ALPHABET.charAt(v.and(mask).intValue());
            v = v.shiftRight(5);
        }
        return new String(out);
    }

    public static boolean isValid(String id, String prefix) {
        if (id == null || prefix == null) return false;
        String head = prefix + "_";
        if (id.length() != head.length() + 26 || !id.startsWith(head)) return false;
        for (int i = head.length(); i < id.length(); i++) if (ALPHABET.indexOf(id.charAt(i)) < 0) return false;
        return id.charAt(head.length()) <= '7';             // 26 chars carry 130 bits, ids use 128
    }

    private static BigInteger decode(String id) {
        BigInteger v = BigInteger.ZERO;
        String body = id.substring(id.indexOf('_') + 1);
        for (int i = 0; i < body.length(); i++) v = v.shiftLeft(5).or(BigInteger.valueOf(ALPHABET.indexOf(body.charAt(i))));
        return v;
    }

    public static long timestampMs(String id) {
        return decode(id).shiftRight(80).longValue();
    }

    public static byte[] toBytes(String id) {
        byte[] raw = decode(id).toByteArray();
        byte[] out = new byte[16];
        int n = Math.min(16, raw.length);
        System.arraycopy(raw, raw.length - n, out, 16 - n, n);
        return out;
    }

    public static String fromBytes(String prefix, byte[] b) {
        if (b == null || b.length != 16) throw new StoreException(StoreException.Code.INVALID_ARGUMENT, "id bytes");
        return prefix + "_" + encode(new BigInteger(1, Arrays.copyOf(b, 16)));
    }
}
