package com.taxplatform.app.store;

/** Store-level failure. Messages are fixed strings: never put ids, names or other personal data in them. */
public final class StoreException extends RuntimeException {
    public enum Code {
        NOT_FOUND, FORBIDDEN, PRECONDITION_REQUIRED, PRECONDITION_FAILED, INVALID_ARGUMENT, INVALID_CURSOR, IDEMPOTENCY_KEY_INVALID
    }

    public final Code code;

    public StoreException(Code code, String message) {
        super(code + ": " + message);
        this.code = code;
    }
}
