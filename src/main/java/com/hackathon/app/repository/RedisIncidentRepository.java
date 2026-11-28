package com.hackathon.app.repository;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.domain.AnalysisKind;
import com.hackathon.app.domain.Incident;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.data.redis.core.script.RedisScript;
import org.springframework.stereotype.Repository;

import java.time.Duration;
import java.util.Comparator;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;

/**
 * Redis keys:
 * <ul>
 *   <li>{@code incident:{id}} – incident JSON</li>
 *   <li>{@code incidents} – set of all incident IDs</li>
 *   <li>{@code incident:seq} – counter for generated IDs</li>
 *   <li>{@code analysis:{id}:{revision}:{statistics|diagnosis}} – result JSON with a TTL</li>
 * </ul>
 */
@Repository
public class RedisIncidentRepository implements IncidentRepository {
    static final String INDEX_KEY = RedisKeys.index();
    static final String SEQUENCE_KEY = RedisKeys.sequence();

    /** Compare-and-set on the stored revision, so concurrent evidence updates are not lost. */
    private static final RedisScript<Long> REPLACE_IF_REVISION = new DefaultRedisScript<>("""
            local current = redis.call('GET', KEYS[1])
            if not current then return -1 end
            if cjson.decode(current)['revision'] ~= tonumber(ARGV[1]) then return 0 end
            redis.call('SET', KEYS[1], ARGV[2])
            return 1
            """, Long.class);

    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;
    private final Duration resultTtl;

    public RedisIncidentRepository(StringRedisTemplate redis, ObjectMapper objectMapper,
                                   @Value("${incidents.analysis-ttl:24h}") Duration resultTtl) {
        this.redis = redis;
        this.objectMapper = objectMapper;
        this.resultTtl = resultTtl;
    }

    @Override
    public Optional<Incident> findById(String id) {
        return Optional.ofNullable(redis.opsForValue().get(incidentKey(id))).map(json -> read(json, Incident.class));
    }

    @Override
    public List<Incident> findAll() {
        Set<String> ids = redis.opsForSet().members(INDEX_KEY);
        if (ids == null || ids.isEmpty()) return List.of();
        List<String> values = redis.opsForValue().multiGet(ids.stream().map(RedisIncidentRepository::incidentKey).toList());
        if (values == null) return List.of();
        return values.stream().filter(Objects::nonNull)
                .map(json -> read(json, Incident.class))
                .sorted(Comparator.comparing(Incident::createdAt).thenComparing(Incident::id))
                .toList();
    }

    @Override
    public String nextId() {
        Long value = redis.opsForValue().increment(SEQUENCE_KEY);
        return "INC-%03d".formatted(Objects.requireNonNull(value));
    }

    @Override
    public boolean create(Incident incident) {
        boolean created = Boolean.TRUE.equals(redis.opsForValue().setIfAbsent(incidentKey(incident.id()), write(incident)));
        if (created) redis.opsForSet().add(INDEX_KEY, incident.id());
        return created;
    }

    @Override
    public boolean replace(Incident incident, long expectedRevision) {
        Long outcome = redis.execute(REPLACE_IF_REVISION, List.of(incidentKey(incident.id())),
                String.valueOf(expectedRevision), write(incident));
        return outcome != null && outcome == 1;
    }

    @Override
    public <T> void saveResult(String incidentId, long revision, AnalysisKind kind, T result) {
        redis.opsForValue().set(resultKey(incidentId, revision, kind), write(result), resultTtl);
    }

    @Override
    public <T> Optional<T> findResult(String incidentId, long revision, AnalysisKind kind, Class<T> type) {
        return Optional.ofNullable(redis.opsForValue().get(resultKey(incidentId, revision, kind)))
                .map(json -> read(json, type));
    }

    static String incidentKey(String id) {
        return RedisKeys.incident(id);
    }

    static String resultKey(String incidentId, long revision, AnalysisKind kind) {
        return RedisKeys.analysis(incidentId, revision, kind);
    }

    private String write(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException error) {
            throw new IllegalStateException("Cannot serialize " + value.getClass().getSimpleName(), error);
        }
    }

    private <T> T read(String json, Class<T> type) {
        try {
            return objectMapper.readValue(json, type);
        } catch (JsonProcessingException error) {
            throw new IllegalStateException("Stored " + type.getSimpleName() + " is not valid JSON", error);
        }
    }
}
