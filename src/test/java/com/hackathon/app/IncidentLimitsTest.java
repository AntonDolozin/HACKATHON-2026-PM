package com.hackathon.app;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.AnalyticsGateway;
import com.hackathon.app.analytics.PayloadTooLargeException;
import com.hackathon.app.analytics.model.AnalysisData.Source;
import com.hackathon.app.analytics.model.Evidence;
import com.hackathon.app.domain.Incident;
import com.hackathon.app.service.*;
import org.junit.jupiter.api.Test;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.stream.IntStream;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.mock;

class IncidentLimitsTest {
    final ObjectMapper mapper = new ObjectMapper().findAndRegisterModules().disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
    final Instant now = Instant.parse("2026-11-28T12:00:00Z");
    Incident incident(String title, List<String> symptoms, List<Evidence> evidence, List<Source> sources) {
        return Incident.create("INC-LIMIT", title, symptoms, null, evidence, sources, now);
    }
    @Test void byteLimitUsesTheActualUtf8AnalysisEnvelope() {
        var item = incident("Žltý dôkaz", List.of(), List.of(), List.of());
        int bytes = mapper.valueToTree(new AnalysisRequest(item.toAnalysisData())).toString().getBytes(StandardCharsets.UTF_8).length;
        assertDoesNotThrow(() -> new IncidentLimits(mapper, bytes).validate(item));
        assertThrows(PayloadTooLargeException.class, () -> new IncidentLimits(mapper, bytes - 1).validate(item));
    }
    @Test void titleSymptomAndSourceCountsHaveExplicitBounds() {
        var limits = new IncidentLimits(mapper, 1_048_576);
        assertThrows(PayloadTooLargeException.class, () -> limits.validate(incident("x".repeat(501), List.of(), List.of(), List.of())));
        assertThrows(PayloadTooLargeException.class, () -> limits.validate(incident("x", java.util.Collections.nCopies(101, "symptom"), List.of(), List.of())));
        var sources = IntStream.range(0, 101).mapToObj(i -> new Source("S" + i, null, null, List.of())).toList();
        assertThrows(PayloadTooLargeException.class, () -> limits.validate(incident("x", List.of(), List.of(), sources)));
    }
    @Test void totalRecordLimitSpansAllSourcesAndRejectedAppendDoesNotAdvanceRevision() {
        var repository = new InMemoryIncidentRepository();
        var limits = new IncidentLimits(mapper, 1_048_576);
        var service = new IncidentService(repository, mock(AnalyticsGateway.class), new AnalysisResultValidator(), limits);
        var rows = IntStream.range(0, 1000).mapToObj(i -> Map.of(
                "id", mapper.getNodeFactory().textNode("R" + i),
                "timestamp", mapper.getNodeFactory().textNode(now.toString())))
                .map(row -> Map.<String, com.fasterxml.jackson.databind.JsonNode>copyOf(row)).toList();
        service.create("INC-LIMIT", "x", List.of(), null, List.of(), List.of(new Source("S1", null, null, rows)));
        var extra = new Source("S2", null, null, List.of(Map.of(
                "id", mapper.getNodeFactory().textNode("R-EXTRA"), "timestamp", mapper.getNodeFactory().textNode(now.toString()))));
        assertThrows(PayloadTooLargeException.class, () -> service.addSource("INC-LIMIT", extra));
        assertEquals(1, service.get("INC-LIMIT").revision());
        assertEquals(1, service.get("INC-LIMIT").sources().size());
    }
    @Test void accumulatedBytesAreCheckedBeforeEveryEvidenceAppend() {
        var repository = new InMemoryIncidentRepository();
        var first = new Evidence("E1", "log", now, null, "ž".repeat(100));
        var second = new Evidence("E2", "log", now, null, "ž".repeat(100));
        var candidate = incident("x", List.of(), List.of(first), List.of());
        int bytes = mapper.valueToTree(new AnalysisRequest(candidate.toAnalysisData())).toString()
                .getBytes(StandardCharsets.UTF_8).length;
        var service = new IncidentService(repository, mock(AnalyticsGateway.class),
                new AnalysisResultValidator(), new IncidentLimits(mapper, bytes));
        service.create("INC-LIMIT", "x", List.of(), null, List.of(), List.of());
        assertEquals(2, service.addEvidence("INC-LIMIT", first).revision());
        assertThrows(PayloadTooLargeException.class, () -> service.addEvidence("INC-LIMIT", second));
        assertEquals(2, service.get("INC-LIMIT").revision());
        assertEquals(List.of(first), service.get("INC-LIMIT").evidence());
    }
}
