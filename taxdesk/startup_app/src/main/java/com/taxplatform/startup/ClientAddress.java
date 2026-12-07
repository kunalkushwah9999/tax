package com.taxplatform.startup;

import java.net.InetAddress;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

/**
 * The network identity a request is counted under by the abuse limiters (login and sign-up attempts, anonymous requests).
 *
 * <p>Behind a reverse proxy every connection comes from the proxy, so the TCP peer says nothing about the visitor. Only a
 * trusted TLS proxy (the operator passed {@code --public-origin}) is believed about the visitor's address, and only through
 * one {@code X-Real-IP} header that holds one literal IP address. The proxy must set that header itself (Nginx:
 * {@code proxy_set_header X-Real-IP $remote_addr;}), which replaces whatever the browser sent. Anything else is ignored and
 * the peer address is used, which behind a proxy is the proxy itself: a stricter shared bucket, never a looser one.
 * Without {@code --public-origin} the header is never read, so a browser cannot choose its own bucket.
 *
 * <p>Parsing is done by hand so that no host-name lookup can ever happen. IPv6 addresses are grouped by their /64 prefix
 * because one subscriber normally holds a whole /64 and could otherwise mint unlimited identities. An IPv4-mapped IPv6
 * address counts as the IPv4 address it carries. This class decides an identity only; it never approves a request.
 */
final class ClientAddress {
    static final String HEADER = "X-Real-IP";

    private ClientAddress() { }

    /**
     * @param peer       the TCP peer as the JDK reports it
     * @param realIp     every value of the X-Real-IP header, or null when it is absent
     * @param trustProxy true only when the operator configured a trusted reverse proxy
     */
    static String identity(InetAddress peer, List<String> realIp, boolean trustProxy) {
        if (trustProxy && realIp != null && realIp.size() == 1) {
            String claimed = canonical(realIp.get(0));
            if (claimed != null) {
                return claimed;
            }
        }
        return peer.getHostAddress();
    }

    /** The identity of one literal address, or null when the text is not exactly one IPv4 or IPv6 literal. */
    static String canonical(String text) {
        if (text == null) {
            return null;
        }
        String value = text.strip();
        if (value.isEmpty() || value.length() > 45) {
            return null;
        }
        int[] four = ipv4(value);
        if (four != null) {
            return four[0] + "." + four[1] + "." + four[2] + "." + four[3];
        }
        int[] words = ipv6(value);
        if (words == null) {
            return null;
        }
        boolean mapped = words[0] == 0 && words[1] == 0 && words[2] == 0 && words[3] == 0 && words[4] == 0 && words[5] == 0xffff;
        if (mapped) {
            return (words[6] >> 8) + "." + (words[6] & 255) + "." + (words[7] >> 8) + "." + (words[7] & 255);
        }
        return String.format(Locale.ROOT, "%x:%x:%x:%x::/64", words[0], words[1], words[2], words[3]);
    }

    /** Dotted quad: four decimal fields of one to three digits, no leading zeros, each 0 to 255. */
    private static int[] ipv4(String text) {
        String[] parts = text.split("\\.", -1);
        if (parts.length != 4) {
            return null;
        }
        int[] out = new int[4];
        for (int i = 0; i < 4; i++) {
            String part = parts[i];
            if (part.isEmpty() || part.length() > 3 || (part.length() > 1 && part.charAt(0) == '0')) {
                return null;
            }
            int value = 0;
            for (int k = 0; k < part.length(); k++) {
                char c = part.charAt(k);
                if (c < '0' || c > '9') {
                    return null;
                }
                value = value * 10 + (c - '0');
            }
            if (value > 255) {
                return null;
            }
            out[i] = value;
        }
        return out;
    }

    /** Eight 16-bit words of an IPv6 literal (RFC 4291 text forms, no zone, no brackets, no port), or null. */
    private static int[] ipv6(String text) {
        if (text.indexOf(':') < 0) {
            return null;
        }
        int gap = text.indexOf("::");
        if (gap >= 0 && text.indexOf("::", gap + 1) >= 0) {
            return null;
        }
        int[] before = words(gap < 0 ? text : text.substring(0, gap), gap < 0);
        int[] after = gap < 0 ? new int[0] : words(text.substring(gap + 2), true);
        if (before == null || after == null) {
            return null;
        }
        int total = before.length + after.length;
        if (gap < 0 ? total != 8 : total > 7) {
            return null;
        }
        int[] out = new int[8];
        System.arraycopy(before, 0, out, 0, before.length);
        System.arraycopy(after, 0, out, 8 - after.length, after.length);
        return out;
    }

    /** The groups of one side of an IPv6 literal. Only the last group of the address may be an embedded IPv4 address. */
    private static int[] words(String part, boolean mayEndWithIpv4) {
        if (part.isEmpty()) {
            return new int[0];
        }
        String[] tokens = part.split(":", -1);
        int[] out = new int[tokens.length + 1];
        int count = 0;
        for (int i = 0; i < tokens.length; i++) {
            String token = tokens[i];
            if (token.indexOf('.') >= 0) {
                int[] four = i == tokens.length - 1 && mayEndWithIpv4 ? ipv4(token) : null;
                if (four == null) {
                    return null;
                }
                out[count++] = four[0] << 8 | four[1];
                out[count++] = four[2] << 8 | four[3];
            } else {
                if (token.isEmpty() || token.length() > 4) {
                    return null;
                }
                int value = 0;
                for (int k = 0; k < token.length(); k++) {
                    int digit = hex(token.charAt(k));
                    if (digit < 0) {
                        return null;
                    }
                    value = value << 4 | digit;
                }
                out[count++] = value;
            }
        }
        return Arrays.copyOf(out, count);
    }

    private static int hex(char c) {
        if (c >= '0' && c <= '9') {
            return c - '0';
        }
        if (c >= 'a' && c <= 'f') {
            return c - 'a' + 10;
        }
        if (c >= 'A' && c <= 'F') {
            return c - 'A' + 10;
        }
        return -1;
    }
}
