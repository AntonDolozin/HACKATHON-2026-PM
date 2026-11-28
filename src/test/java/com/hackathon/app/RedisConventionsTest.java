package com.hackathon.app;

import com.hackathon.app.domain.AnalysisVersion;
import com.hackathon.app.repository.RedisKeys;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class RedisConventionsTest {
    @Test void resultKeysAreIsolatedByIncidentRevisionAndOperation() {
        var statistics = RedisKeys.analysis("INC-001", 1, RedisKeys.AnalysisKind.STATISTICS);
        assertEquals("hackathon:v1:analysis:{INC-001}:r1:statistics", statistics);
        assertNotEquals(statistics, RedisKeys.analysis("INC-001", 2, RedisKeys.AnalysisKind.STATISTICS));
        assertNotEquals(statistics, RedisKeys.analysis("INC-002", 1, RedisKeys.AnalysisKind.STATISTICS));
        assertNotEquals(statistics, RedisKeys.analysis("INC-001", 1, RedisKeys.AnalysisKind.PREDICTION));
        assertEquals("hackathon:v1:incident:{INC-001}", RedisKeys.incident("INC-001"));
    }

    @Test void idsCannotInjectHashTagsOrCollideThroughEncoding() {
        String key = RedisKeys.incident("odd:{id}/+ space");
        assertEquals(1, key.chars().filter(c -> c == '{').count());
        assertEquals(1, key.chars().filter(c -> c == '}').count());
        assertNotEquals(RedisKeys.incident("A B"), RedisKeys.incident("A+B"));
        assertTrue(key.contains("%7B"));
    }

    @Test void aResultBecomesOutdatedAfterTheEvidenceRevisionChanges() {
        var saved = new AnalysisVersion("INC-001", 1);
        assertTrue(saved.isCurrent(1));
        assertFalse(saved.isCurrent(2));
        assertThrows(IllegalArgumentException.class, () -> saved.isCurrent(0));
    }

    @Test void invalidStorageReferencesAreRejected() {
        assertThrows(IllegalArgumentException.class, () -> RedisKeys.incident(" "));
        assertThrows(IllegalArgumentException.class, () -> RedisKeys.analysis("INC-001", 0, RedisKeys.AnalysisKind.STATISTICS));
        assertThrows(IllegalArgumentException.class, () -> new AnalysisVersion("INC-001", 0));
    }
}
