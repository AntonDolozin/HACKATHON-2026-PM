package com.hackathon.app;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.hackathon.app.analytics.AnalyticsGateway;
import com.hackathon.app.analytics.model.Evidence;
import com.hackathon.app.domain.AnalysisKind;
import com.hackathon.app.domain.Incident;
import com.hackathon.app.repository.*;
import com.hackathon.app.service.*;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.connection.lettuce.LettuceConnectionFactory;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.data.redis.core.StringRedisTemplate;
import java.net.ServerSocket;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.BooleanSupplier;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.mock;

/** Owns a disposable redis-server process and directory. Never connects to the application's Redis. */
@EnabledIfEnvironmentVariable(named = "RUN_REDIS_TESTS", matches = "true")
@Timeout(60)
class RedisPersistenceTest {
    @TempDir Path directory;
    final ObjectMapper mapper = new ObjectMapper().findAndRegisterModules()
            .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
    final Instant now = Instant.parse("2026-11-28T12:00:00Z");
    Process process;
    LettuceConnectionFactory connections;
    StringRedisTemplate redis;
    RedisIncidentRepository repository;
    int port;

    @BeforeEach void start() throws Exception {
        try (var socket = new ServerSocket(0)) { port = socket.getLocalPort(); }
        launch();
    }
    void launch() throws Exception {
        String executable = System.getenv().getOrDefault("REDIS_TEST_EXECUTABLE", "redis-server");
        String distro = System.getenv().getOrDefault("REDIS_TEST_WSL_DISTRO", "");
        List<String> command = new ArrayList<>();
        String dataDirectory = directory.toAbsolutePath().toString();
        if (!distro.isBlank()) {
            command.addAll(List.of("wsl.exe", "-d", distro, "--exec"));
            var convert = new ProcessBuilder("wsl.exe", "-d", distro, "--exec", "wslpath", "-a", dataDirectory.replace('\\', '/'))
                    .redirectError(ProcessBuilder.Redirect.INHERIT).start();
            dataDirectory = new String(convert.getInputStream().readAllBytes(), StandardCharsets.UTF_8).trim();
            if (!convert.waitFor(10, TimeUnit.SECONDS) || convert.exitValue() != 0)
                throw new IllegalStateException("Could not convert the disposable Redis test directory");
        }
        command.addAll(List.of(executable, "--bind", "127.0.0.1", "--port", String.valueOf(port),
                "--dir", dataDirectory, "--appendonly", "yes", "--appendfsync", "always"));
        process = new ProcessBuilder(command).redirectErrorStream(true)
                .redirectOutput(ProcessBuilder.Redirect.appendTo(directory.resolve("redis.log").toFile())).start();
        connections = new LettuceConnectionFactory("127.0.0.1", port);
        connections.afterPropertiesSet();
        redis = new StringRedisTemplate(connections);
        await(() -> {
            if (!process.isAlive()) throw new AssertionError("Disposable Redis stopped: " + redisLog());
            try { return "PONG".equals(redis.execute((RedisCallback<String>) c -> c.ping())); }
            catch (DataAccessException offline) { return false; }
        }, Duration.ofSeconds(15));
        repository = new RedisIncidentRepository(redis, mapper, Duration.ofHours(1));
    }
    String redisLog() {
        try { return Files.readString(directory.resolve("redis.log")); }
        catch (java.io.IOException error) { return error.toString(); }
    }
    @AfterEach void stop() throws Exception {
        try {
            if (process != null && process.isAlive() && redis != null) {
                try { redis.execute((RedisCallback<Void>) c -> { c.serverCommands().shutdown(); return null; }); }
                catch (DataAccessException closedOnShutdown) { /* SHUTDOWN closes the socket. */ }
            }
        } finally {
            if (connections != null) { connections.destroy(); connections = null; }
            if (process != null && !process.waitFor(10, TimeUnit.SECONDS)) {
                process.destroyForcibly();
                if (!process.waitFor(5, TimeUnit.SECONDS)) throw new AssertionError("Disposable Redis did not stop");
            }
        }
    }
    Incident incident(String id) { return Incident.create(id, "Redis integration", List.of(), null, List.of(), List.of(), now); }
    IncidentService service() { return new IncidentService(repository, mock(AnalyticsGateway.class),
            new AnalysisResultValidator(), new IncidentLimits(mapper, 1_048_576)); }
    static void await(BooleanSupplier condition, Duration timeout) throws Exception {
        long deadline = System.nanoTime() + timeout.toNanos();
        do { if (condition.getAsBoolean()) return; Thread.sleep(25); } while (System.nanoTime() < deadline);
        fail("Condition did not become true within " + timeout);
    }

    @Test void creationAndBothIndexesAreAtomicAndDuplicateIdsDoNotOverwrite() throws Exception {
        String id = "INC-ATOMIC";
        try (var pool = Executors.newFixedThreadPool(8)) {
            var barrier = new CountDownLatch(1);
            List<Callable<Boolean>> writers = new ArrayList<>();
            for (int i = 0; i < 8; i++) writers.add(() -> { barrier.await(); return repository.create(incident(id)); });
            var futures = writers.stream().map(pool::submit).toList();
            barrier.countDown();
            int created = 0;
            for (var future : futures) if (future.get(10, TimeUnit.SECONDS)) created++;
            assertEquals(1, created);
        }
        assertEquals(Set.of(id), redis.opsForSet().members(RedisKeys.index()));
        assertEquals(Set.of(IncidentCursor.member(incident(id))), redis.opsForZSet().range(RedisKeys.orderedIndex(), 0, -1));
        assertFalse(repository.create(Incident.create(id, "Must not overwrite", List.of(), null, List.of(), List.of(), now)));
        assertEquals("Redis integration", repository.findById(id).orElseThrow().title());
    }

    @Test void aWrongIndexTypeFailsBeforeAnyIncidentOrIndexIsWritten() {
        for (String broken : List.of(RedisKeys.index(), RedisKeys.orderedIndex())) {
            redis.opsForValue().set(broken, "invalid-type");
            assertThrows(DataAccessException.class, () -> repository.create(incident("INC-FAILED")));
            assertFalse(Boolean.TRUE.equals(redis.hasKey(RedisKeys.incident("INC-FAILED"))));
            String other = broken.equals(RedisKeys.index()) ? RedisKeys.orderedIndex() : RedisKeys.index();
            assertFalse(Boolean.TRUE.equals(redis.hasKey(other)));
            redis.delete(broken);
        }
    }

    @Test void incidentEvidenceResultsAndIndexesSurviveARealRedisRestart() throws Exception {
        var service = service();
        service.create("INC-PERSIST", "Saved incident", List.of("Errors"), null, List.of(), List.of());
        service.addEvidence("INC-PERSIST", new Evidence("E1", "log", now, "api", "Error rate increased"));
        repository.saveResult("INC-PERSIST", 2, AnalysisKind.STATISTICS, Map.of("contractVersion", "0.1"));
        assertEquals("INC-001", repository.nextId());
        stop();
        launch();
        var saved = repository.findById("INC-PERSIST").orElseThrow();
        assertEquals(2, saved.revision());
        assertEquals("E1", saved.evidence().getFirst().id());
        assertEquals("0.1", repository.findResult("INC-PERSIST", 2, AnalysisKind.STATISTICS, Map.class).orElseThrow().get("contractVersion"));
        assertEquals("INC-PERSIST", repository.findPage(50, null).items().getFirst().id());
        assertEquals("INC-002", repository.nextId());
        assertEquals("INC-003", repository.nextId());
    }

    @Test void analysisExpiresButTheIncidentAndItsIndexesDoNot() throws Exception {
        var expiring = new RedisIncidentRepository(redis, mapper, Duration.ofMillis(350));
        expiring.create(incident("INC-TTL"));
        expiring.saveResult("INC-TTL", 1, AnalysisKind.STATISTICS, Map.of("contractVersion", "0.1"));
        assertTrue(expiring.findResult("INC-TTL", 1, AnalysisKind.STATISTICS, Map.class).isPresent());
        await(() -> expiring.findResult("INC-TTL", 1, AnalysisKind.STATISTICS, Map.class).isEmpty(), Duration.ofSeconds(5));
        assertTrue(expiring.findById("INC-TTL").isPresent());
        assertEquals(-1L, redis.getExpire(RedisKeys.incident("INC-TTL")));
        assertEquals(-1L, redis.getExpire(RedisKeys.index()));
        assertEquals(-1L, redis.getExpire(RedisKeys.orderedIndex()));
    }

    @Test void simultaneousEvidenceAppendsNeverLoseAnAcceptedWrite() throws Exception {
        var service = service();
        service.create("INC-RACE", "Parallel append", List.of(), null, List.of(), List.of());
        int accepted = 0;
        try (var pool = Executors.newFixedThreadPool(8)) {
            var barrier = new CountDownLatch(1);
            List<Callable<Boolean>> writers = new ArrayList<>();
            for (int i = 0; i < 8; i++) {
                int index = i;
                writers.add(() -> {
                    barrier.await();
                    try { service.addEvidence("INC-RACE", new Evidence("E" + index, "log", now, null, "Item " + index)); return true; }
                    catch (IncidentConflictException boundedContention) { return false; }
                });
            }
            var futures = writers.stream().map(pool::submit).toList();
            barrier.countDown();
            for (var future : futures) if (future.get(10, TimeUnit.SECONDS)) accepted++;
        }
        var saved = repository.findById("INC-RACE").orElseThrow();
        assertTrue(accepted > 0);
        assertEquals(accepted, saved.evidence().size());
        assertEquals(1L + accepted, saved.revision());
        assertEquals(accepted, saved.evidence().stream().map(Evidence::id).distinct().count());
    }

    @Test void legacyIncidentsAreIndexedAndPagingPreservesTimestampAndIdOrdering() throws Exception {
        for (String id : List.of("INC-C", "INC-A", "INC-B")) {
            var legacy = incident(id);
            redis.opsForValue().set(RedisKeys.incident(id), mapper.writeValueAsString(legacy));
            redis.opsForSet().add(RedisKeys.index(), id);
        }
        var first = repository.findPage(2, null);
        assertEquals(List.of("INC-A", "INC-B"), first.items().stream().map(Incident::id).toList());
        // New incident sorts before the cursor; it must not shift the second page or duplicate INC-B.
        repository.create(incident("INC-0"));
        var second = repository.findPage(2, first.nextCursor());
        assertEquals(List.of("INC-C"), second.items().stream().map(Incident::id).toList());
        assertNull(second.nextCursor());
        var nano = Incident.create("INC-NANO", "Nanos", List.of(), null, List.of(), List.of(), now.plusNanos(1));
        repository.create(nano);
        assertEquals(List.of("INC-C", "INC-NANO"), repository.findPage(2, first.nextCursor()).items().stream().map(Incident::id).toList());
    }
}
