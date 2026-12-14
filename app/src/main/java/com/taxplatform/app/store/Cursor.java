package com.taxplatform.app.store;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Base64;

/** Opaque, HMAC-signed pagination cursor bound to tenant + route + filter. Every failure looks the same (no oracle). */
public final class Cursor {
    private Cursor() {}

    private static final Base64.Encoder B64 = Base64.getUrlEncoder().withoutPadding();
    private static final Base64.Decoder B64D = Base64.getUrlDecoder();

    private static StoreException invalid() {
        return new StoreException(StoreException.Code.INVALID_CURSOR, "cursor");
    }

    private static byte[] hmac(byte[] key, byte[] data) {
        try {
            Mac m = Mac.getInstance("HmacSHA256");
            m.init(new SecretKeySpec(key, "HmacSHA256"));
            return m.doFinal(data);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    public static String encode(byte[] key, String tenant, String route, String filterHash, String lastId) {
        byte[] p = ("v1|" + tenant + "|" + route + "|" + filterHash + "|" + lastId).getBytes(StandardCharsets.UTF_8);
        return B64.encodeToString(p) + "." + B64.encodeToString(hmac(key, p));
    }

    /** Returns the last id of the previous page, or throws INVALID_CURSOR. */
    public static String decode(byte[] key, String tenant, String route, String filterHash, String token) {
        if (token == null || token.isEmpty() || token.length() > 512) throw invalid();
        int dot = token.indexOf('.');
        if (dot <= 0 || dot != token.lastIndexOf('.')) throw invalid();
        byte[] p, mac;
        try {
            p = B64D.decode(token.substring(0, dot));
            mac = B64D.decode(token.substring(dot + 1));
        } catch (IllegalArgumentException e) {
            throw invalid();
        }
        if (!MessageDigest.isEqual(hmac(key, p), mac)) throw invalid();
        String[] parts = new String(p, StandardCharsets.UTF_8).split("\\|", -1);
        if (parts.length != 5 || !parts[0].equals("v1") || !parts[1].equals(tenant)
                || !parts[2].equals(route) || !parts[3].equals(filterHash)) throw invalid();
        return parts[4];
    }
}
