package com.hackathon.app.repository;

import com.hackathon.app.domain.Incident;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Base64;

/** Fixed-width UTC timestamps preserve nanosecond ordering in the lexicographic Redis index. */
public final class IncidentCursor {
    private static final DateTimeFormatter TIME = DateTimeFormatter
            .ofPattern("uuuu-MM-dd'T'HH:mm:ss.SSSSSSSSS'Z'").withZone(ZoneOffset.UTC);
    private IncidentCursor() {}

    public static String member(Incident incident) { return TIME.format(incident.createdAt()) + "|" + incident.id(); }
    public static String id(String member) { return member.substring(31); }
    public static String encode(String member) {
        return Base64.getUrlEncoder().withoutPadding().encodeToString(member.getBytes(StandardCharsets.UTF_8));
    }
    public static String decode(String cursor) {
        if (cursor == null) return null;
        try {
            if (cursor.isBlank() || cursor.length() > 128 || !cursor.matches("[A-Za-z0-9_-]+"))
                throw new IllegalArgumentException();
            String member = new String(Base64.getUrlDecoder().decode(cursor), StandardCharsets.UTF_8);
            if (member.length() < 32 || member.charAt(30) != '|') throw new IllegalArgumentException();
            Incident.requireValidId(id(member));
            if (!TIME.format(Instant.parse(member.substring(0, 30))).equals(member.substring(0, 30))
                    || !encode(member).equals(cursor)) throw new IllegalArgumentException();
            return member;
        } catch (RuntimeException error) {
            throw new IllegalArgumentException("after must be a valid incident cursor");
        }
    }
    public static void requireLimit(int limit) {
        if (limit < 1 || limit > 100) throw new IllegalArgumentException("limit must be between 1 and 100");
    }
}
