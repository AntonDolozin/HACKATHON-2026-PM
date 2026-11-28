package com.hackathon.app.repository;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.domain.AnalysisKind;
import com.hackathon.app.domain.Incident;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.domain.Range;
import org.springframework.data.redis.connection.Limit;
import org.springframework.data.redis.core.ScanOptions;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.data.redis.core.script.RedisScript;
import org.springframework.stereotype.Repository;

import java.time.Duration;
import java.util.ArrayList;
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

    /** Preflight every index type before the first mutation: Lua does not roll back runtime errors. */
    private static final RedisScript<Long> CREATE_INDEXED = new DefaultRedisScript<>("""
            if redis.call('EXISTS', KEYS[1]) == 1 then return 0 end
            local legacyType = redis.call('TYPE', KEYS[2]).ok
            local orderedType = redis.call('TYPE', KEYS[3]).ok
            if legacyType ~= 'none' and legacyType ~= 'set' then
                return redis.error_reply('Invalid incident index type')
            end
            if orderedType ~= 'none' and orderedType ~= 'zset' then
                return redis.error_reply('Invalid ordered incident index type')
            end
            redis.call('SET', KEYS[1], ARGV[1])
            redis.call('SADD', KEYS[2], ARGV[2])
            redis.call('ZADD', KEYS[3], 0, ARGV[3])
            return 1
            """, Long.class);

    private volatile boolean orderedIndexReady;
    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;
    private final Duration resultTtl;

    public RedisIncidentRepository(StringRedisTemplate redis, ObjectMapper objectMapper,
                                   @Value("${incidents.analysis-ttl:24h}") Duration resultTtl) {
        this.redis = redis;
        this.objectMapper = objectMapper;
        if (resultTtl.isZero() || resultTtl.isNegative())
            throw new IllegalArgumentException("incidents.analysis-ttl must be positive");
        this.resultTtl = resultTtl;
    }

    @Override
    public Optional<Incident> findById(String id) {
        return Optional.ofNullable(redis.opsForValue().get(incidentKey(id))).map(json -> read(json, Incident.class));
    }

    @Override
    public IncidentPage findPage(int limit, String after) {
        IncidentCursor.requireLimit(limit);
        String lower = IncidentCursor.decode(after);
        ensureOrderedIndex();
        Range<String> range = lower == null ? Range.unbounded()
                : Range.from(Range.Bound.exclusive(lower)).to(Range.Bound.unbounded());
        Set<String> members = redis.opsForZSet().rangeByLex(RedisKeys.orderedIndex(), range,
                Limit.limit().count(limit + 1));
        if (members == null || members.isEmpty()) return new IncidentPage(List.of(), null);
        List<String> ordered = new ArrayList<>(members);
        List<String> selected = ordered.subList(0, Math.min(limit, ordered.size()));
        List<String> values = redis.opsForValue().multiGet(selected.stream()
                .map(IncidentCursor::id).map(RedisIncidentRepository::incidentKey).toList());
        List<Incident> items = values == null ? List.of() : values.stream().filter(Objects::nonNull)
                .map(json -> read(json, Incident.class)).toList();
        String next = ordered.size() > limit ? IncidentCursor.encode(selected.getLast()) : null;
        return new IncidentPage(items, next);
    }

    /** Upgrade the legacy set in bounded batches once per application process; never rewrite incident data. */
    private synchronized void ensureOrderedIndex() {
        if (orderedIndexReady) return;
        try (var cursor = redis.opsForSet().scan(INDEX_KEY, ScanOptions.scanOptions().count(256).build())) {
            List<String> keys = new ArrayList<>(256);
            while (cursor.hasNext()) {
                keys.add(incidentKey(cursor.next()));
                if (keys.size() == 256) { indexLegacyBatch(keys); keys.clear(); }
            }
            if (!keys.isEmpty()) indexLegacyBatch(keys);
        }
        orderedIndexReady = true;
    }

    private void indexLegacyBatch(List<String> keys) {
        List<String> values = redis.opsForValue().multiGet(keys);
        if (values == null) return;
        for (String value : values) {
            if (value != null) redis.opsForZSet().add(RedisKeys.orderedIndex(),
                    IncidentCursor.member(read(value, Incident.class)), 0);
        }
    }

    @Override
    public String nextId() {
        Long value = redis.opsForValue().increment(SEQUENCE_KEY);
        return "INC-%03d".formatted(Objects.requireNonNull(value));
    }

    @Override
    public boolean create(Incident incident) {
        Long created = redis.execute(CREATE_INDEXED,
                List.of(incidentKey(incident.id()), INDEX_KEY, RedisKeys.orderedIndex()),
                write(incident), incident.id(), IncidentCursor.member(incident));
        return Long.valueOf(1).equals(created);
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
