package com.hackathon.app.server;

import org.slf4j.MDC;
import java.util.UUID;
import java.util.regex.Pattern;

public final class RequestIds {
    public static final String HEADER = "X-Request-Id";
    private static final Pattern VALID = Pattern.compile("[A-Za-z0-9][A-Za-z0-9._-]{0,63}");
    private RequestIds() {}

    public static String normalize(String candidate) {
        return candidate != null && VALID.matcher(candidate).matches()
                ? candidate : UUID.randomUUID().toString();
    }

    public static String current() {
        String value = MDC.get("requestId");
        return value != null ? value : UUID.randomUUID().toString();
    }
}
