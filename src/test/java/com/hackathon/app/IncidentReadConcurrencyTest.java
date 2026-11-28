package com.hackathon.app;

import com.hackathon.app.analytics.AnalyticsGateway;
import com.hackathon.app.analytics.model.Evidence;
import com.hackathon.app.analytics.model.StatisticsResult;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.domain.AnalysisKind;
import com.hackathon.app.domain.Incident;
import com.hackathon.app.repository.IncidentRepository;
import com.hackathon.app.service.AnalysisResultValidator;
import com.hackathon.app.service.IncidentConflictException;
import com.hackathon.app.service.IncidentService;
import com.hackathon.app.service.InvalidAnalyticsResultException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.mockito.ArgumentMatchers.*;

class IncidentReadConcurrencyTest {
    private static final String ID = "INC-READ";
    private static final Instant NOW = Instant.parse("2026-11-28T12:00:00Z");

    @Test void stableRevisionReturnsItsSavedResult() {
        var repository = new InMemoryIncidentRepository();
        repository.create(incident(1));
        var saved = statistics("0.1", 1);
        repository.saveResult(ID, 1, AnalysisKind.STATISTICS, saved);
        var snapshot = service(repository).latestResults(ID);
        assertEquals(1, snapshot.revision());
        assertSame(saved, snapshot.statistics());
    }

    @Test @Timeout(10)
    void concurrentEvidenceUpdateRetriesAndDoesNotExposeTheOldSnapshot() throws Exception {
        class PausingRepository extends InMemoryIncidentRepository {
            final CountDownLatch firstResultRead = new CountDownLatch(1);
            final CountDownLatch resumeRead = new CountDownLatch(1);
            final AtomicBoolean pauseOnce = new AtomicBoolean(true);
            @Override public <T> Optional<T> findResult(String id, long revision, AnalysisKind kind, Class<T> type) {
                Optional<T> captured = super.findResult(id, revision, kind, type);
                if (kind == AnalysisKind.STATISTICS && revision == 1 && pauseOnce.getAndSet(false)) {
                    firstResultRead.countDown();
                    try {
                        if (!resumeRead.await(5, TimeUnit.SECONDS)) throw new AssertionError("Reader was not released");
                    } catch (InterruptedException error) {
                        Thread.currentThread().interrupt();
                        throw new AssertionError(error);
                    }
                }
                return captured;
            }
        }
        var repository = new PausingRepository();
        repository.create(incident(1));
        // Even a cached legacy/unsupported result must be ignored once its revision is outdated.
        repository.saveResult(ID, 1, AnalysisKind.STATISTICS, statistics("0.0", 1));
        var current = statistics("0.1", 2);
        try (var executor = Executors.newSingleThreadExecutor()) {
            var reader = executor.submit(() -> service(repository).latestResults(ID));
            try {
                assertTrue(repository.firstResultRead.await(5, TimeUnit.SECONDS));
                assertTrue(repository.replace(incident(2), 1));
                repository.saveResult(ID, 2, AnalysisKind.STATISTICS, current);
            } finally {
                repository.resumeRead.countDown();
            }
            var snapshot = reader.get(5, TimeUnit.SECONDS);
            assertEquals(2, snapshot.revision());
            assertSame(current, snapshot.statistics());
        }
    }

    @Test void continuousUpdatesFailWithAConflictInsteadOfReturningStaleData() {
        var repository = mock(IncidentRepository.class);
        var calls = new AtomicInteger();
        when(repository.findById(ID)).thenAnswer(invocation -> Optional.of(incident(1 + (calls.getAndIncrement() + 1) / 2)));
        when(repository.findResult(eq(ID), anyLong(), eq(AnalysisKind.STATISTICS), eq(StatisticsResult.class)))
                .thenReturn(Optional.empty());
        when(repository.findResult(eq(ID), anyLong(), eq(AnalysisKind.DIAGNOSIS), eq(DiagnosisResult.class)))
                .thenReturn(Optional.empty());
        assertThrows(IncidentConflictException.class, () -> service(repository).latestResults(ID));
        verify(repository, times(6)).findById(ID);
    }

    @Test void aStableCachedResultWithAnUnsupportedContractIsRejected() {
        var repository = new InMemoryIncidentRepository();
        repository.create(incident(1));
        repository.saveResult(ID, 1, AnalysisKind.STATISTICS, statistics("9.9", 1));
        assertThrows(InvalidAnalyticsResultException.class, () -> service(repository).latestResults(ID));
    }

    private static IncidentService service(IncidentRepository repository) {
        return new IncidentService(repository, mock(AnalyticsGateway.class), new AnalysisResultValidator(), new com.hackathon.app.service.IncidentLimits(
                new com.fasterxml.jackson.databind.ObjectMapper().findAndRegisterModules(), 1_048_576));
    }

    private static Incident incident(int revision) {
        Incident incident = Incident.create(ID, "Revision read test", List.of("Slow requests"), null,
                List.of(evidence(1)), List.of(), NOW);
        for (int i = 2; i <= revision; i++) incident = incident.withEvidence(evidence(i), NOW.plusSeconds(i));
        return incident;
    }

    private static Evidence evidence(int index) {
        return new Evidence("E" + index, "test-source", NOW.plusSeconds(index), "api", "Observation " + index);
    }

    private static StatisticsResult statistics(String version, int count) {
        return new StatisticsResult(version, ID, List.of(),
                new StatisticsResult.DataQuality(count, List.of(), List.of(), List.of()), List.of(), List.of(), null);
    }
}
