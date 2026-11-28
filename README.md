# Hackathon App

Application stack: Java 21, Maven, Spring Boot 3.2.4 and Thymeleaf. The database is **Redis**. Python runs as a separate process. The Spring Boot version was kept from the original project.

Only the infrastructure is in place: pages, request routing, the HTTP client for the Python service, Redis settings and extension points. Application logic, statistical calculations, the prediction model, script execution and data storage operations are **not implemented yet**. Game logic, the bot, comments, ratings, users, the original tests and game assets were not carried over. PostgreSQL, JPA and the original credentials were removed from the skeleton. The original archive was left unchanged.

## Architecture

```text
Browser → Java / Spring Boot :8080
          ├── Thymeleaf: home page, statistics, predictions
          ├── Redis :6379 (connection is configured, data operations are still missing)
          └── AnalyticsGateway → HTTP → Python :8001
                                         └── ScriptService.run(...) [placeholder implementation]
                                               ├── scripts/statistics.py
                                               └── scripts/prediction.py
```

The Python service does not access Redis yet: the Java application passes it the data for future calculations. A direct Python connection to the database can be added once the data requirements are defined.

## Structure

```text
pom.xml                           Java application
compose.yaml                      Local Redis with a persistent volume
src/main/java/com/hackathon/app/
  Application.java                Main entry point
  config/                         HTTP client settings
  server/controller/              Thymeleaf pages
  server/webservice/              API and Python service error handling
  analytics/                      Python service contract and HTTP adapter
  domain/                         Space for future domain entities
  repository/                     Space for Redis access
  service/                        Space for application use cases
src/main/resources/
  application.properties          Ports, Redis, Python address and timeouts
  templates/                      UI base and shared fragments
  static/css/                     Base styles
services/python-analytics/
  analytics_service/api.py         HTTP routing
  analytics_service/service.py     Interface for future script execution
  scripts/                        Placeholder statistics and model implementations
  tests/                          Routing and contract tests
```

The main Java package is `com.hackathon.app`, the Maven coordinates are `com.hackathon:hackathon-app`. Empty layers are marked with `package-info.java` files.

## Running

You need JDK 21, Maven 3.6.3+ and Python 3.10+. Docker is only used as a convenient way to run a local Redis. The Python service does not need any external packages yet.

From the project root:

```powershell
docker compose up -d redis
```

In a separate terminal, from the project root:

```powershell
cd services/python-analytics
python -m analytics_service
```

In another terminal, from the project root:

```powershell
mvn spring-boot:run
```

Open <http://localhost:8080>. Health checks: `GET http://localhost:8080/api/health` and `GET http://127.0.0.1:8001/health`.

The health checks confirm that the processes are running, not that Redis is connected or the model is ready. The Java application starts even without Redis or Python running: those connections will be needed for future operations. Python's built-in WSGI server is intended for local development only.

## Settings

The processes read environment variables directly; a `.env` file is not loaded automatically.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_PORT` | `8080` | Java application port |
| `ANALYTICS_BASE_URL` | `http://127.0.0.1:8001` | Python service address used by the Java application |
| `ANALYTICS_HOST` | `127.0.0.1` | Address the Python service listens on |
| `ANALYTICS_PORT` | `8001` | Python service port |
| `REDIS_HOST` | `127.0.0.1` | Redis address |
| `REDIS_PORT` | `6379` | Redis port |
| `REDIS_DATABASE` | `0` | Database number |
| `REDIS_USERNAME` | empty | Redis username, if required |
| `REDIS_PASSWORD` | empty | Redis password, if required |

Redis in `compose.yaml` is exposed only on the loopback address and stores data in the `redis-data` volume. Spring Boot creates a `StringRedisTemplate`; custom repositories are not implemented yet and their auto-discovery is disabled. Key schemas, TTLs and value formats will be decided when the domain logic is implemented.

## Analytics contract

| Java API | Python API | Current result |
| --- | --- | --- |
| `POST /api/statistics` | `POST /v1/statistics` | `501 NOT_IMPLEMENTED` |
| `POST /api/predictions` | `POST /v1/predictions` | `501 NOT_IMPLEMENTED` |

The temporary JSON request format is the same for both operations:

```json
{"data": {}}
```

The `data` field is required and must be an object. The specific fields and the success response format are not defined yet. Java returns `503 ANALYTICS_UNAVAILABLE` if the Python service is unreachable, and `502 ANALYTICS_ERROR` for any other error response from the Python service. The connect timeout is 2 seconds and the read timeout is 5 seconds.

Checking the placeholder implementation in PowerShell:

```powershell
Invoke-WebRequest -Method Post -Uri http://localhost:8080/api/statistics -ContentType application/json -Body '{"data":{}}'
```

The expected response is HTTP 501; PowerShell may show it as a request error. This is the intended behavior of the placeholder implementation. Scripts are not imported or executed yet. The API has no parameters for passing an arbitrary script name or command.

## Verification

From the project root:

```powershell
mvn test
```

From the `services/python-analytics` directory:

```powershell
python -m unittest discover -s tests -v
```

The Java tests check context startup with the Redis configuration, the pages, request forwarding by the HTTP client and handling of an unavailable Python service; the external HTTP service is replaced with a test double. The Python tests check the HTTP contract and the placeholder implementations. Actual Redis reads and writes and model quality are not tested: that functionality is not implemented yet.

## Next implementation steps

1. Define the domain model and the request and response fields.
2. Decide on Redis keys and data structures and add repositories.
3. Implement statistical calculations in `scripts/statistics.py`.
4. Plug the model into `scripts/prediction.py`.
5. Replace the `ScriptService.run` placeholder with a fixed script selection, an execution timeout and error handling.
6. Connect data input and result display to the prepared pages.
