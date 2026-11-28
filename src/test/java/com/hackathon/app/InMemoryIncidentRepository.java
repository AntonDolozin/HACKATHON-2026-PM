package com.hackathon.app;

import com.hackathon.app.domain.AnalysisKind;
import com.hackathon.app.domain.Incident;
import com.hackathon.app.repository.IncidentRepository;
import com.hackathon.app.repository.IncidentPage;
import com.hackathon.app.repository.IncidentCursor;

import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/** Test double with the same semantics as the Redis repository, so API tests do not need a Redis server. */
class InMemoryIncidentRepository implements IncidentRepository {
    private final Map<String, Incident> incidents = new ConcurrentHashMap<>();
    private final Map<String, Object> results = new ConcurrentHashMap<>();
    private final AtomicLong sequence = new AtomicLong();

    void clear() {
        incidents.clear();
        results.clear();
        sequence.set(0);
    }

    @Override
    public Optional<Incident> findById(String id) {
        return Optional.ofNullable(incidents.get(id));
    }

    @Override
    public IncidentPage findPage(int limit, String after) {
        IncidentCursor.requireLimit(limit);
        String lower = IncidentCursor.decode(after);
        var ordered = incidents.values().stream().sorted(Comparator.comparing(IncidentCursor::member))
                .filter(item -> lower == null || IncidentCursor.member(item).compareTo(lower) > 0)
                .limit(limit + 1L).toList();
        var items = ordered.subList(0, Math.min(limit, ordered.size()));
        return new IncidentPage(items, ordered.size() > limit
                ? IncidentCursor.encode(IncidentCursor.member(items.getLast())) : null);
    }

    @Override
    public String nextId() {
        return "INC-%03d".formatted(sequence.incrementAndGet());
    }

    @Override
    public boolean create(Incident incident) {
        return incidents.putIfAbsent(incident.id(), incident) == null;
    }

    @Override
    public synchronized boolean replace(Incident incident, long expectedRevision) {
        Incident current = incidents.get(incident.id());
        if (current == null || current.revision() != expectedRevision) return false;
        incidents.put(incident.id(), incident);
        return true;
    }

    @Override
    public <T> void saveResult(String incidentId, long revision, AnalysisKind kind, T result) {
        results.put(incidentId + ":" + revision + ":" + kind.key(), result);
    }

    @Override
    public <T> Optional<T> findResult(String incidentId, long revision, AnalysisKind kind, Class<T> type) {
        return Optional.ofNullable(results.get(incidentId + ":" + revision + ":" + kind.key())).map(type::cast);
    }
}
