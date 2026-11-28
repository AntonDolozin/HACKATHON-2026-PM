# Freeze verification — Redis, pagination, revision invalidation, diagnosis

**Date:** 2026-11-29  
**Commit:** `dae630b6544b110e3b1b28dabbe537d691eb5797` (`fix(diagnosis): collapse exact duplicate evidence`)  
**Scope:** Maksim's final Redis/HTTP stability checks and Yehor's diagnosis freeze checks. No product features were added or changed for this verification.

---

## Maksim — Java backend and Redis

### Real Redis test suite

The host has no `redis-server`, so the suite ran in the Maven container with Redis installed inside it. The mounted Maven cache and the project sources were unchanged.

```bash
docker run --rm \
  -v "$PWD":/workspace \
  -v "$HOME/.m2":/root/.m2 \
  -w /workspace \
  -e RUN_REDIS_TESTS=true \
  maven:3.10-eclipse-temurin-25 \
  bash -lc 'apt-get update -qq && apt-get install -y -qq redis-server >/dev/null && mvn -B -ntp verify'
```

Result:

```text
Tests run: 79, Failures: 0, Errors: 0, Skipped: 0
BUILD SUCCESS
```

All six Redis integration tests executed against disposable `redis-server` processes. No application Redis data was used.

### Pagination

Checked against the rebuilt live stack over real HTTP:

```http
GET /api/incidents?limit=2
```

Observed:

```text
X-Page-Limit: 2
X-Next-Cursor: MjAyNi0xMS0yOFQyMjozMToyMi41ODM2ODIyODRafElOQy0wMDI
Link: <http://localhost:18080/api/incidents?limit=2&after=...>; rel="next"
```

The first page returned exactly two incidents. Following the cursor returned a second page with no repeated IDs.

### Revision invalidation

A dedicated verification incident was created and analyzed through the live Java → Python → Redis path:

1. `POST /api/incidents` → `INC-006`, revision 1.
2. `POST /api/statistics` and `POST /api/predictions` → results stored for revision 1.
3. `GET /api/incidents/INC-006/analysis` → statistics and diagnosis present, revision 1.
4. `POST /api/incidents/INC-006/evidence` → revision 2.
5. `GET /api/incidents/INC-006/analysis` → both stored results are `null`, snapshot reports revision 2.

Result: **all revision-invalidation checks passed**. The verification incident remains in the demo Redis; no data was deleted.

---

## Yehor — Diagnosis stability

### Python suite

```bash
cd services/python-analytics
uv run --locked python -m unittest discover -s tests
```

```text
Ran 95 tests in 0.263s
OK
```

This includes the duplicate-evidence tests, hidden/obvious/insufficient cases, contradictory and noisy evidence, event ordering, evidence-reference validation and the optional AI hook.

### Frozen synthetic benchmark

```bash
uv run --locked --project services/python-analytics \
  python scripts/evaluate_diagnosis.py --check
```

Exit code: `0`.

| Metric | Full inputs | Symptoms only |
| --- | --- | --- |
| Cases | 24 | 24 |
| Exact root-cause accuracy | **24/24 (1.00)** | 8/24 (0.33) |
| Top-1 hypothesis accuracy | 1.00 | 0.00 |
| Initial-hypothesis false-positive rate | 0.00 | 0.00 |
| Insufficient-data precision / recall | 1.00 / 1.00 | 0.33 / 1.00 |
| Macro F1 | 1.00 | 0.10 |

The benchmark is synthetic and was authored after the rules. It is a regression check, not independent held-out or public-data accuracy. No real-world accuracy is claimed.

---

## Runtime state used for the HTTP checks

```json
{
  "status": "UP",
  "python": {
    "mode": "live",
    "contractVersion": "0.1",
    "contractStatus": "MATCH",
    "build": {
      "commit": "dae630b6544b110e3b1b28dabbe537d691eb5797",
      "sourceState": "clean"
    }
  },
  "build": {
    "commit": "dae630b6544b110e3b1b28dabbe537d691eb5797",
    "sourceState": "clean"
  }
}
```

The stack was rebuilt with `ANALYTICS_MODE=live`, the final SHA and `BUILD_SOURCE_STATE=clean`. The Redis volume was preserved.

---

## Outcome

- No new features.
- No production code changed for this verification.
- Java: 79/79, 0 skipped with real Redis.
- Pagination and revision invalidation verified over HTTP on the final build.
- Python: 95/95.
- Benchmark: 24/24 full-input regression matches; symptoms-only remains intentionally lower.
- Diagnosis engine unchanged during the freeze.
