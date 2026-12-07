package com.taxplatform.startup;

import java.net.Inet6Address;
import java.net.InetAddress;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Random;

/** Which network identity a request is limited under: the trusted-proxy rules, the strict literal parser and the /64 grouping. */
final class ClientAddressTests {
    private static int passed;
    private static final List<String> NO_HEADER = null;

    private ClientAddressTests() { }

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

    private static InetAddress peer(String dotted) throws Exception {
        String[] parts = dotted.split("\\.");
        byte[] bytes = new byte[4];
        for (int i = 0; i < 4; i++) {
            bytes[i] = (byte) Integer.parseInt(parts[i]);
        }
        return InetAddress.getByAddress(bytes);
    }

    private static String trusted(String header) throws Exception {
        return ClientAddress.identity(peer("127.0.0.1"), List.of(header), true);
    }

    /** A reference compressor (RFC 5952: the longest run of two or more zero words becomes "::"). */
    private static String compressed(int[] w) {
        int bestStart = -1, bestLength = 0;
        for (int i = 0; i < 8; ) {
            if (w[i] != 0) {
                i++;
                continue;
            }
            int j = i;
            while (j < 8 && w[j] == 0) {
                j++;
            }
            if (j - i > bestLength) {
                bestStart = i;
                bestLength = j - i;
            }
            i = j;
        }
        if (bestLength < 2) {
            bestStart = -1;
        }
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < 8; i++) {
            if (i == bestStart) {
                out.append("::");
                i += bestLength - 1;
                continue;
            }
            if (out.length() > 0 && !out.toString().endsWith(":")) {
                out.append(':');
            }
            out.append(Integer.toHexString(w[i]));
        }
        return out.toString();
    }

    public static void main(String[] args) throws Exception {
        check("the peer address is used when there is no proxy header", () -> {
            eq("127.0.0.1", ClientAddress.identity(peer("127.0.0.1"), NO_HEADER, true), "no header, proxy mode");
            eq("127.0.0.1", ClientAddress.identity(peer("127.0.0.1"), List.of(), true), "empty header list, proxy mode");
            eq("127.0.0.1", ClientAddress.identity(peer("127.0.0.1"), NO_HEADER, false), "no header, direct mode");
            eq("X-Real-IP", ClientAddress.HEADER, "header name");
        });
        check("the peer identity is exactly what the JDK reports, so direct-mode behaviour is unchanged", () -> {
            InetAddress other = peer("10.20.30.40");
            eq(other.getHostAddress(), ClientAddress.identity(other, null, false), "peer text");
            eq("10.20.30.40", ClientAddress.identity(other, List.of("203.0.113.9"), false), "valid header, direct mode");
        });
        check("without a trusted proxy the header is never read, however valid it is", () -> {
            for (String claimed : List.of("203.0.113.9", "198.51.100.77", "2401:4900:1c2a:3b00::1", "::ffff:203.0.113.9", "127.0.0.1")) {
                eq("127.0.0.1", ClientAddress.identity(peer("127.0.0.1"), List.of(claimed), false), "direct mode with " + claimed);
            }
        });
        check("behind a trusted proxy one valid IPv4 header chooses the identity, and different visitors differ", () -> {
            eq("203.0.113.9", trusted("203.0.113.9"), "first visitor");
            eq("198.51.100.77", trusted("198.51.100.77"), "second visitor");
            eq("0.0.0.0", trusted("0.0.0.0"), "lowest literal");
            eq("255.255.255.255", trusted("255.255.255.255"), "highest literal");
            eq("203.0.113.9", trusted(" 203.0.113.9 "), "surrounding spaces are not part of the address");
        });
        check("several X-Real-IP headers are ambiguous and fall back to the proxy's own address", () -> {
            eq("127.0.0.1", ClientAddress.identity(peer("127.0.0.1"), List.of("203.0.113.9", "198.51.100.77"), true), "two headers");
            eq("127.0.0.1", ClientAddress.identity(peer("127.0.0.1"), List.of("203.0.113.9", "203.0.113.9"), true), "the same twice");
        });
        check("anything that is not exactly one literal address is ignored, never looked up", () -> {
            List<String> bad = new ArrayList<>(List.of("", " ", "abc", "deadbeef", "localhost", "example.com", "1.2.3", "1.2.3.4.5", "256.1.1.1",
                    "1.2.3.256", "01.2.3.4", "1.2.3.04", "1.2.3.", ".1.2.3", "1..2.3", "1.2.3.4:80", "1.2.3.4 5", "1.2.3.4,5.6.7.8",
                    "1.2.3.4/24", "-1.2.3.4", "+1.2.3.4", "0x7f.0.0.1", "2130706433", "1.2.3.4\u0000", "１.２.３.４",
                    "[::1]", "[2001:db8::1]:443", "::1%eth0", "fe80::1%1", ":::", "::::", "1:2:3:4:5:6:7", "1:2:3:4:5:6:7:8:9", "1::2::3",
                    "12345::1", "g::1", ":1:2:3:4:5:6:7", "1:2:3:4:5:6:7:", "1:2:3:4:5:6:7:8::", "::1.2.3.256", "1.2.3.4::", "1.2.3.4:1::",
                    "1:2:3:4:5:6:1.2.3.4:8", "1.2.3.4:1:2:3:4:5:6", "::ffff:1.2.3", "::ffff:01.2.3.4", "2001:db8:::1", "2001:db8::1::",
                    "fe80::1%", "::1/128", "：：1", "x".repeat(46), "1".repeat(100), "1:".repeat(30)));
            for (String text : bad) {
                eq("127.0.0.1", trusted(text), "invalid text " + text.replace("\u0000", "\\0"));
                eq(null, ClientAddress.canonical(text), "canonical of invalid text " + text.replace("\u0000", "\\0"));
            }
            eq(null, ClientAddress.canonical(null), "null text");
        });
        check("an IPv6 visitor is counted by its /64, whatever the spelling", () -> {
            String prefix = "2401:4900:1c2a:3b00::/64";
            for (String text : List.of("2401:4900:1c2a:3b00:aaaa:bbbb:cccc:dddd", "2401:4900:1c2a:3b00::1", "2401:4900:1C2A:3B00::", "2401:4900:1c2a:3b00:0:0:0:1",
                    "2401:4900:1c2a:3b00:0000:0000:0000:0001", "2401:4900:1c2a:3b00:ffff:ffff:ffff:ffff", "2401:4900:1C2A:3B00:1::")) {
                eq(prefix, trusted(text), "same /64 as " + text);
            }
            eq("2401:4900:1c2a:3b01::/64", trusted("2401:4900:1c2a:3b01::1"), "the next /64 is another visitor");
            eq("2001:db8:0:0::/64", trusted("2001:db8::1"), "documentation prefix");
            eq("0:0:0:0::/64", trusted("::1"), "loopback");
            eq("0:0:0:0::/64", trusted("::"), "unspecified");
            eq("0:0:0:0::/64", trusted("::203.0.113.9"), "IPv4-compatible form is not the IPv4 address");
        });
        check("an IPv4-mapped IPv6 address is the IPv4 visitor it carries", () -> {
            for (String text : List.of("::ffff:203.0.113.9", "::FFFF:203.0.113.9", "::ffff:cb00:7109", "0:0:0:0:0:ffff:203.0.113.9", "0:0:0:0:0:ffff:cb00:7109")) {
                eq("203.0.113.9", trusted(text), "mapped form " + text);
            }
            eq("0:0:0:1::/64", trusted("0:0:0:1:0:ffff:203.0.113.9"), "a non-zero earlier word is not a mapped address");
        });
        check("IPv4 and IPv6 identities can never be the same text", () -> {
            eq(true, trusted("2401:4900:1c2a:3b00::1").endsWith("::/64"), "an IPv6 identity ends with its prefix length");
            eq(false, trusted("203.0.113.9").contains(":"), "an IPv4 identity has no colon");
            eq(false, trusted("203.0.113.9").equals(trusted("0:0:0:0::cb00:7109")), "an IPv4-compatible address is not the IPv4 visitor");
        });
        check("every IPv4 literal round-trips and distinct literals stay distinct", () -> {
            Random random = new Random(20261114);
            java.util.Set<String> written = new java.util.HashSet<>(), read = new java.util.HashSet<>();
            for (int i = 0; i < 4000; i++) {
                int a = random.nextInt(256), b = random.nextInt(256), c = random.nextInt(256), d = random.nextInt(256);
                String text = a + "." + b + "." + c + "." + d;
                eq(text, ClientAddress.canonical(text), "round trip " + text);
                written.add(text);
                read.add(ClientAddress.canonical(text));
            }
            eq(written.size(), read.size(), "distinct literals stay distinct");
        });
        check("random IPv6 literals agree with the JDK parser for full, compressed, upper-case and embedded-IPv4 spellings", () -> {
            Random random = new Random(20261115);
            for (int i = 0; i < 3000; i++) {
                int[] w = new int[8];
                for (int k = 0; k < 8; k++) {
                    w[k] = random.nextInt(4) == 0 ? 0 : random.nextInt(65536);
                }
                if (random.nextInt(5) == 0) {
                    w[5] = 0xffff;
                    for (int k = 0; k < 5; k++) {
                        w[k] = 0;
                    }
                }
                StringBuilder full = new StringBuilder();
                for (int k = 0; k < 8; k++) {
                    full.append(k == 0 ? "" : ":").append(String.format(Locale.ROOT, "%x", w[k]));
                }
                byte[] bytes = new byte[16];
                for (int k = 0; k < 8; k++) {
                    bytes[2 * k] = (byte) (w[k] >> 8);
                    bytes[2 * k + 1] = (byte) w[k];
                }
                InetAddress reference = InetAddress.getByAddress(bytes);  // the JDK's own reading of the same bytes
                String expected;
                if (reference instanceof Inet6Address) {
                    expected = String.format(Locale.ROOT, "%x:%x:%x:%x::/64", w[0], w[1], w[2], w[3]);
                } else {
                    expected = (w[6] >> 8) + "." + (w[6] & 255) + "." + (w[7] >> 8) + "." + (w[7] & 255);
                }
                List<String> spellings = new ArrayList<>(List.of(full.toString(), full.toString().toUpperCase(Locale.ROOT), compressed(w),
                        compressed(w).toUpperCase(Locale.ROOT)));
                spellings.add(String.format(Locale.ROOT, "%x:%x:%x:%x:%x:%x:%d.%d.%d.%d", w[0], w[1], w[2], w[3], w[4], w[5],
                        w[6] >> 8, w[6] & 255, w[7] >> 8, w[7] & 255));
                for (String spelling : spellings) {
                    eq(expected, ClientAddress.canonical(spelling), "spelling " + spelling);
                }
            }
        });
        check("the parser makes no host-name lookup: the class never refers to a resolver", () -> {
            try (java.io.InputStream in = ClientAddress.class.getResourceAsStream("ClientAddress.class")) {
                String bytecode = new String(in.readAllBytes(), java.nio.charset.StandardCharsets.ISO_8859_1);
                for (String resolver : List.of("getByName", "getAllByName", "getCanonicalHostName", "getHostName", "InetSocketAddress")) {
                    eq(false, bytecode.contains(resolver), "resolver reference " + resolver);
                }
            }
        });
        check("a claim of any length is judged without raising, and only a well-formed address is accepted", () -> {
            for (int groups = 0; groups < 200; groups++) {
                String text = String.join(":", java.util.Collections.nCopies(groups, "1"));
                eq(groups == 8 ? "1:1:1:1::/64" : "127.0.0.1", trusted(text), groups + " groups");
            }
            eq("127.0.0.1", trusted("1".repeat(46)), "46 characters");
        });
        System.out.println("{\"client_address_unit_groups\":" + passed + ",\"dns_lookups_possible\":false,\"tax_approval\":false}");
    }
}
