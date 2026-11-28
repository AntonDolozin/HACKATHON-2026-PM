package com.hackathon.app.service;

import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.AnalyticsGateway;
import com.hackathon.app.analytics.model.AnalysisData;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.Evidence;
import com.hackathon.app.analytics.model.StatisticsResult;
import com.hackathon.app.domain.AnalysisKind;
import com.hackathon.app.domain.Incident;
import com.hackathon.app.repository.IncidentRepository;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.List;
import java.util.function.Function;

@Service
public class IncidentService {
    private static final int UPDATE_ATTEMPTS = 3;

    private final IncidentRepository incidents;
    private final AnalyticsGateway analytics;

    public IncidentService(IncidentRepository incidents, AnalyticsGateway analytics) {
        this.incidents = incidents;
        this.analytics = analytics;
    }

    public List<Incident> list() {
        return incidents.findAll();
    }

    public Incident get(String id) {
        Incident.requireValidId(id);
        return incidents.findById(id).orElseThrow(() -> new IncidentNotFoundException(id));
    }

    /** Creates an incident. Without an explicit ID one is generated, e.g. {@code INC-001}. */
    public Incident create(String id, String title, List<String> symptoms, List<Evidence> evidence) {
        boolean generated = id == null;
        for (int attempt = 0; attempt < UPDATE_ATTEMPTS; attempt++) {
            String candidate = generated ? incidents.nextId() : id;
            Incident incident = Incident.create(candidate, title, symptoms, evidence, Instant.now());
            if (incidents.create(incident)) return incident;
            if (!generated) throw new IncidentConflictException("Incident " + id + " already exists");
            // A generated ID can collide with a manually chosen one; take the next number.
        }
        throw new IncidentConflictException("Could not generate a free incident ID");
    }

    /** Adds evidence and bumps the revision, which makes earlier analysis results outdated. */
    public Incident addEvidence(String id, Evidence item) {
        for (int attempt = 0; attempt < UPDATE_ATTEMPTS; attempt++) {
            Incident current = get(id);
            if (current.hasEvidence(item.id())) {
                throw new IncidentConflictException("Evidence " + item.id() + " already exists in incident " + id);
            }
            Incident updated = current.withEvidence(item, Instant.now());
            if (incidents.replace(updated, current.revision())) return updated;
        }
        throw new IncidentConflictException("Incident " + id + " is being changed concurrently, try again");
    }

    public StatisticsResult statistics(AnalysisRequest request) {
        return analyse(request, AnalysisKind.STATISTICS, analytics::statistics);
    }

    public DiagnosisResult predict(AnalysisRequest request) {
        return analyse(request, AnalysisKind.DIAGNOSIS, analytics::predict);
    }

    public AnalysisSnapshot latestResults(String id) {
        Incident incident = get(id);
        long revision = incident.revision();
        return new AnalysisSnapshot(id, revision,
                incidents.findResult(id, revision, AnalysisKind.STATISTICS, StatisticsResult.class).orElse(null),
                incidents.findResult(id, revision, AnalysisKind.DIAGNOSIS, DiagnosisResult.class).orElse(null));
    }

    /**
     * A request carrying only {@code incidentId} is analysed with the evidence stored in Redis, and the result
     * is saved under the revision that was analysed. A request with inline symptoms or evidence is forwarded as is.
     */
    private <T> T analyse(AnalysisRequest request, AnalysisKind kind, Function<AnalysisRequest, T> operation) {
        AnalysisData data = request.data();
        boolean storedIncident = data.incidentId() != null && data.symptoms().isEmpty() && data.evidence().isEmpty()
                && data.sources().isEmpty() && data.title() == null && data.initialHypothesis() == null && data.mockCase() == null;
        if (!storedIncident) return operation.apply(request);

        Incident incident = get(data.incidentId());
        T result = operation.apply(new AnalysisRequest(incident.toAnalysisData()));
        if (result != null) incidents.saveResult(incident.id(), incident.revision(), kind, result);
        return result;
    }
}
