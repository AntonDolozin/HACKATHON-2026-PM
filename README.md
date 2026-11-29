# Hackathon App

Aplikácia Dr. House: Java 25, Spring Boot 3.5.16, Thymeleaf, Redis a samostatná Python analytika. Docker predvolene používa `ANALYTICS_MODE=live`: počíta štatistiku zo vstupných záznamov a porovnáva finančné hypotézy pomocou transparentných pravidiel. Incidenty a výsledky sa ukladajú v Redis. Predvolené demo nepoužíva LLM ani experimentálny ML; voliteľný Groq a ML sú opísané v `docs/INFERENCE_MODES_EN.md`; `mock` zostáva voliteľný režim označených ukážkových odpovedí.

## Architektúra

```text
Prehliadač :18080 → Docker → Java / Spring Boot :8080
             ├── Thymeleaf: úvodná stránka, štatistika, predikcie
             ├── Redis :6379 (incidenty, revízie a uložené výsledky)
             └── AnalyticsGateway → HTTP → Python :8001
                                            ├── validácia typovaných vstupov a výsledkov
                                            └── ScriptService.run(...) (dve pevné operácie)
                                                  ├── scripts/statistics.py [počty, kvalita, časová os]
                                                  └── scripts/prediction.py [heuristická diagnostika]
```

Java prijíma údaje a odovzdáva ich Pythonu. Python nemá priamy prístup k Redis. Požiadavka obsahujúca iba `incidentId` načíta aktuálny incident z Redis a odošle rozšírené symptómy a evidence; inline symptómy a evidence sa odovzdajú priamo.

## Spustenie celého projektu cez Docker

Potrebujete Docker s podporou Compose. Z koreňového adresára projektu:

```powershell
Copy-Item .env.example .env
python scripts/start_demo.py
```

Kopírovanie `.env` je voliteľné; predvolené hodnoty fungujú aj bez neho. Existujúci `.env` zachovajte a upravte iba potrebné hodnoty. Compose spustí Redis, Python a Java aplikáciu. Java čaká na úspešnú kontrolu dostupnosti Redis a Pythonu. Prvé zostavenie obrazov vyžaduje internet na stiahnutie základných obrazov a závislostí.

- Aplikácia: <http://localhost:18080>
- Kontrola Java procesu: <http://localhost:18080/api/health>
- Kontrola Python procesu: <http://localhost:8001/health>

Zastavenie služieb pri spustení na pozadí:

```powershell
docker compose down
```

Údaje Redis zostávajú vo zväzku `redis-data`. Hostiteľské porty sa dajú meniť v koreňovom `.env`; porty vo vnútri kontajnerov zostávajú 8080, 8001 a 6379. Java sa v kontajneri pripája cez názvy služieb `python-analytics` a `redis`.


### Rýchla kontrola a práca v prehliadači

Docker predvolene publikuje aplikáciu na `http://localhost:18080`, pretože Windows môže blokovať port 8080. Java v kontajneri naďalej používa 8080. Pri lokálnom spustení Java používa 8080, preto nastavte `$env:APP_PORT = "18080"`, ak je tento port blokovaný.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ./scripts/smoke.ps1
```

Skript v live režime overí vypočítaný výsledok aj zmenu po odstránení notifikácií a vypíše `Java -> Python checks passed.`. Kontrola závislostí: `http://localhost:18080/api/health/ready` má vrátiť `UP` pre Redis aj Python. Otvorte `/predictions`, kliknite **Load VIP churn sample** a **Save & analyze**. Stránka uloží incident a zobrazí počty, časovú os, hypotézy a neistotu. `ANALYTICS_MODE=live`; LLM sa nevolá. Podrobnosti: [FINANCE_WORKFLOW.md](docs/FINANCE_WORKFLOW.md).

Na stránke incidentu sa posledný vybraný uložený incident obnoví po obnovení stránky. Načítanie vzorky, súboru alebo iného incidentu pred prepísaním rozpracovaných úprav požiada o potvrdenie. Úprava uloženého incidentu a následné uloženie vytvorí novú položku; pôvodný incident zostáva zachovaný. Analýza vždy načíta výsledky pre aktuálnu revíziu a označí prípad, keď treba spustiť novú analýzu. Dashboard si ponecháva jasne označené syntetické prehľady; **Connected** alebo **Analyze incident** otvoria API workflow priamo v hlavnom dashboarde. Serverové stránky `/statistics` a `/predictions` ponúkajú ten istý workflow. Na backend sa nedá pripojiť z priameho `file://` náhľadu; spustite aplikáciu a otvorte jej lokálnu URL (Docker predvolene `http://localhost:18080`).

Ďalšiu end-to-end regresnú kontrolu uloženého workflow spustíte cez HTTP API:

```bash
python scripts/start_demo.py
python3 scripts/regression_diagnosis.py
```

Na Windows použite `python scripts/regression_diagnosis.py`. Skript overí live režim, vytvorenie incidentu, vypočítanú štatistiku, nájdenie skrytej príčiny, counter-evidence voči očakávanej hypotéze, platnosť evidence ID, uloženie výsledkov, `insufficient_data` pri neúplných dátach a invalidáciu výsledkov po zmene revision. Vypíše `PASS`/`FAIL` pre každú kontrolu a pri chybe skončí s kódom `1`. Vyžaduje bežiaci stack v `live` režime; v `mock` režime zámerne zlyhá. Testovacie incidenty necháva v Redis.

## Lokálny vývoj

Potrebujete JDK 25, Maven 3.6.3+, Python 3.10+ a uv. Kontajner Pythonu používa uv 0.13.9 a Python 3.13. Python závislosti sú uvedené v `pyproject.toml` a ich konkrétne verzie sú uložené v `uv.lock`.

Z koreňa projektu spustite iba Redis:

```powershell
docker compose up -d redis
```

V samostatnom termináli z koreňového adresára projektu:

```powershell
cd services/python-analytics
uv sync --locked
uv run --locked python -m analytics_service
```

V ďalšom termináli z koreňa projektu:

```powershell
mvn spring-boot:run
```

Použite buď celý Docker stack, alebo lokálne Java/Python procesy s Redis; pri súbežnom spustení na rovnakých portoch vznikne konflikt. Vstavaný WSGI server Pythonu slúži na lokálny vývoj a prototyp.

## Štruktúra

```text
compose.yaml                      Spoločné spustenie Java, Python a Redis
Dockerfile                        Viacfázové zostavenie aplikácie Java
.env.example                      Príklad premenných pre Compose
contracts/
  README.md                       Pravidlá spoločného kontraktu
  examples/                       Vstup a ukážkové výsledky pre oba jazyky
  schemas/                        Exportované JSON Schema
docs/DIAGNOSIS.md                 Pravidlá diagnostiky a integračné body
src/main/java/com/hackathon/app/
  analytics/model/                Java záznamy pre evidence, vstup a výsledky
  analytics/                      Typovaný HTTP klient služby Python
  config/                         Konfigurácia HTTP klienta
  server/controller/              Stránky Thymeleaf
  server/webservice/              API a spracovanie chýb
  domain/, repository/, service/  Incidenty, Redis perzistencia a riadenie analýzy
src/main/resources/               Nastavenia, šablóny a štýly
services/python-analytics/
  analytics_service/models/       Pydantic modely vstupu a výsledkov
  analytics_service/settings.py   Jednotné nastavenia služby
  analytics_service/api.py        HTTP vrstva a validácia
  analytics_service/service.py    Rozhranie budúceho spúšťania výpočtov
  scripts/                        Typované štatistické a diagnostické výpočty
  tools/export_schemas.py         Export JSON Schema z modelov
  tests/                          Testy API, kontraktov a nastavení
  pyproject.toml, uv.lock          Závislosti a uzamknuté verzie
```

Hlavný balík je `com.hackathon.app`, Maven súradnice sú `com.hackathon:hackathon-app`.

## Konfigurácia

Koreňový `.env` číta Docker Compose. Služba Python pri lokálnom spustení číta vlastný `.env` z aktuálneho pracovného adresára `services/python-analytics`; príklad je v rovnakom adresári. Skutočné premenné prostredia majú prednosť. Java pri lokálnom spustení číta premenné prostredia priamo a `.env` automaticky nenačítava.

| Premenná | Predvolená hodnota | Účel |
| --- | --- | --- |
| `APP_PORT` | `18080` v Compose; `8080` lokálne | Hostiteľský port v Compose alebo port lokálnej Java aplikácie |
| `ANALYTICS_BASE_URL` | `http://127.0.0.1:8001` | Adresa Pythonu pre lokálnu Java aplikáciu |
| `ANALYTICS_HOST` | `127.0.0.1` | Lokálna adresa Pythonu; v kontajneri `0.0.0.0` |
| `ANALYTICS_PORT` | `8001` | Hostiteľský port v Compose alebo port lokálneho Pythonu |
| `ANALYTICS_MAX_BODY_BYTES` | `1048576` | Limit serializovaného vstupu Java → Python aj HTTP požiadavky na Python v bajtoch |
| `ANALYTICS_MAX_IMPORT_ROWS` | `1000` | Maximálny počet záznamov pri importe |
| `ANALYTICS_LOG_LEVEL` | `INFO` | Úroveň logovania služby Python |
| `ANALYTICS_MODE` | `live` v Compose; `mock` v lokálnych Python nastaveniach | `mock` vracia označené demo fixtures; `live` spúšťa implementované skripty |
| `REDIS_HOST` | `127.0.0.1` | Adresa Redis pre lokálnu Java aplikáciu |
| `REDIS_PORT` | `6379` | Hostiteľský port v Compose alebo port Redis pre lokálnu Java aplikáciu |
| `REDIS_DATABASE` | `0` | Číslo databázy Redis pri lokálnom spustení |
| `REDIS_USERNAME`, `REDIS_PASSWORD` | prázdne | Voliteľné prihlasovacie údaje lokálnej Java aplikácie |

Dodané Compose prostredie používa lokálny Redis bez autentifikácie a porty publikuje iba na loopback adrese. Premenné pre databázu a prihlasovacie údaje sa do kontajnera Java týmto Compose súborom neprenášajú. Automatické vyhľadávanie Redis repozitárov zostáva vypnuté; incidenty a výsledky ukladá `RedisIncidentRepository`.

Nastavenia Pythonu sa kontrolujú pri spustení. Port musí byť 1–65535 a limit požiadavky kladný. Povolené úrovne logovania sú `DEBUG`, `INFO`, `WARNING`, `ERROR` a `CRITICAL`.

Docker predvolene používa `ANALYTICS_MODE=live`: obe operácie vracajú vypočítané výsledky. Voliteľný `mock` vracia označené fixtures vrátane troch prezentačných stavov pre `request-vip-churn.json`. Existujúci `.env` alebo premenné terminálu môžu predvolený režim prepísať.

## API a spoločné kontrakty

| Java API | Python API | Aktuálny výsledok pre platný vstup |
| --- | --- | --- |
| `POST /api/imports` | `POST /v1/imports` | `200` – normalizovaný vstup |
| `GET /api/datasets` | `GET /v1/datasets` | `200` – zoznam CSV/parquet súborov v `services/python-analytics/analytics_service/datasets/`; nepodporované formáty majú `supported=false` a dôvod |
| `POST /api/datasets/request` | `POST /v1/datasets/request` | `200` – deterministická vzorka datasetu vo formáte `AnalysisRequest`; vstup `{"dataset":"diamonds","limit":300,"target":"price"}` |
| `POST /api/statistics` | `POST /v1/statistics` | `200` – vypočítané počty, kvalita a časová os v live režime |
| `POST /api/predictions` | `POST /v1/predictions` | `200` v mock režime (demo fixtures); v live režime `200` s hypotézami alebo `insufficient_data` |

Obálka zostáva `{"data": {...}}`; prázdny objekt `{"data":{}}` je platný a diagnostika naň odpovie `insufficient_data`. Polia `incidentId`, `symptoms` a `evidence` sú definované v [kontraktoch](contracts/README.md). Neznáme polia a neplatné hodnoty sa odmietajú. Príklady v `contracts/examples/` sú syntetické testovacie údaje, nie uložené výsledky; v režime `live` server vracia vypočítanú diagnostiku pre skutočný vstup, v režime `mock` označené demo odpovede.

Overenie z koreňového adresára projektu:

```powershell
Invoke-WebRequest -Method Post -Uri http://localhost:18080/api/statistics -ContentType application/json -InFile contracts/examples/analysis-request.json
```

Obe operácie v live režime vracajú 200. Finančné pravidlá a obmedzenia sú v [docs/FINANCE_WORKFLOW.md](docs/FINANCE_WORKFLOW.md); pravidlá pre textové IT incidenty sú v [docs/DIAGNOSIS.md](docs/DIAGNOSIS.md). Neplatný vstup vracia 400. Java zachováva chyby vstupu 400 a 413 z Pythonu, vracia 503 pri nedostupnom spojení a 502 pri ostatných chybových odpovediach; výsledok, ktorý odkazuje na neexistujúce evidence ID alebo porušuje kontrakt, vracia 502 `ANALYTICS_INVALID_RESULT`. Časové limity pripojenia a odpovede sú 2 a 60 sekúnd.

### Tabuľkové datasety

UI na `/predictions` ponúka výber lokálneho datasetu a cieľového stĺpca. Adapter vyberie deterministickú vzorku (predvolene 300, max 1000 riadkov), zachová pôvodné stĺpce ako records a označí zdroj `dataset:<id>;rows=...;target=...;timestamp=...`. Diagnostika potom zmeria, ktorý stĺpec najviac súvisí s cieľom (Pearson/point-biserial, Cramér's V alebo correlation ratio), a výsledok označí ako observačnú asociáciu, nie kauzálnu príčinu.

36 CSV súborov je čitateľných; `european_government_debt.parquet` je uvedený ako nepodporovaný, pretože runtime nemá parquet engine. Pôvod a licencia týchto súborov nie sú doložené, preto nie sú súčasťou submission ZIP-u. Podrobnosti a limity: [data/README.md](data/README.md) a [docs/DIAGNOSIS.md](docs/DIAGNOSIS.md).

### Incidenty (Redis)

| Java API | Význam |
| --- | --- |
| `GET /api/incidents` | Stránkovaný zoznam: predvolene 50, `limit` 1–100, ďalšia stránka cez `X-Next-Cursor` a parameter `after` |
| `POST /api/incidents` | Vytvorenie incidentu: `{"title": "...", "symptoms": [...], "initialHypothesis": {"title": "..."}, "evidence": [...], "sources": [...]}` (polia ako v kontrakte, napr. `contracts/examples/request-vip-churn.json`); `id` je voliteľné, inak sa vygeneruje `INC-001`, `INC-002`… Vracia 201 |
| `GET /api/incidents/{id}` | Detail incidentu vrátane `revision` |
| `POST /api/incidents/{id}/evidence` | Pridanie jednej evidence (rovnaký formát ako v kontrakte); zvýši `revision` |
| `POST /api/incidents/{id}/sources` | Pridanie celého zdroja `{"id": "...", "name": "...", "records": [...]}`; zvýši `revision` |
| `GET /api/incidents/{id}/analysis` | Uložené výsledky štatistiky a diagnostiky pre aktuálnu `revision`; zastarané výsledky sa vracajú ako `null` |

Požiadavka `{"data":{"incidentId":"INC-001"}}` na `/api/statistics` alebo `/api/predictions` načíta z Redis symptómy, `initialHypothesis`, evidence aj `sources`, odošle ich do Pythonu a výsledok uloží pod analyzovanú revíziu. Voliteľný `mockCase` sa pridá k uloženým dátam pre demo; takýto výsledok sa neukladá. ID evidence a ID záznamov v `sources` musia byť v rámci incidentu jedinečné. Požiadavka so `symptoms` alebo `evidence` priamo v tele sa odovzdá bez zmeny. Chyby: 404 `INCIDENT_NOT_FOUND`, 409 `INCIDENT_CONFLICT` (duplicitné ID incidentu, zdroja, evidence alebo záznamu), 400 `INVALID_REQUEST`, 503 `STORAGE_UNAVAILABLE` pri nedostupnom Redis.

Kľúče Redis: `incident:{id}` (JSON), `incidents` (množina ID), `incident:seq` (počítadlo ID) a `analysis:{id}:{revision}:{statistics|diagnosis}` s TTL `INCIDENTS_ANALYSIS_TTL` (predvolene 24 h).

Kontroly `/api/health` a `/health` potvrdzujú iba beh procesov, nie pripravenosť modelu alebo skutočné čítanie a zápis v Redis. Python API ani `ScriptService` nepovoľujú výber ľubovoľného skriptu alebo príkazu.

## Overenie a aktualizácia závislostí

Z koreňa projektu:

```powershell
mvn test
```

Z `services/python-analytics`:

```powershell
uv run --locked python -m unittest discover -s tests -v
```

Testy oboch jazykov používajú tie isté JSON príklady. Overujú validáciu, typované odpovede, nedostupnosť Pythonu, diagnostickú logiku, kontrolu evidence ID a perzistenciu výsledkov. Testy overujú vypočítané počty, časové poradie, finančné hypotézy a zmeny po odstránení dôkazov. Testy incidentov používajú pamäťový repozitár; nenahrádzajú overenie živého Redis.

Po úprave závislostí v `pyproject.toml` spustite `uv lock` a `uv sync --locked` v adresári služby Python a odovzdajte aktualizovaný `uv.lock`. Docker používa uzamknuté verzie. Po zmene modelov postupujte podľa `contracts/README.md` a znovu exportujte schémy.

## Docker E2E v CI a zdrojový ZIP

Job `docker-e2e` v `.github/workflows/ci.yml` zostaví a spustí Compose v režime `live`, počká na `/api/health/ready` a spustí existujúci `scripts/regression_diagnosis.py`. Overí uložený incident, štatistiku, diagnostiku a invalidáciu výsledkov po pridaní evidence. Pri chybe vypíše logy a vždy odstráni vlastné kontajnery aj testovací Redis volume.

Zdrojový ZIP vytvoríte z koreňa projektu (Python 3.10+, Git; bez ďalších balíkov):

```powershell
python scripts/package_submission.py
```

Výstup je `dist/diamond-dogs-source.zip`; inú cestu nastavíte cez `--output cesta.zip`. Skript balí aktuálne sledované aj neignorované nové súbory, vynecháva prostredia, buildy, Git históriu, lokálne `.env`, prihlasovacie súbory a kľúče. `.env.example` zostáva súčasťou zdrojov. Pri rozpoznanom vloženom tajnom kľúči balenie zastaví; pred distribúciou treba skontrolovať aj vlastné konfiguračné súbory. Overí integritu ZIP a prísny limit 35 000 000 bajtov; pri chybe nezmení predchádzajúci archív. Vypíše veľkosť a zdrojový commit. `SUBMISSION_MANIFEST.json` v ZIP obsahuje commit aj informáciu, či boli zahrnuté nezakomitované zmeny.

Kontroly balenia: `python -m unittest discover -s scripts/tests -v`.

## Rozšírenia kostry

- [Import CSV/JSON, jednotné chyby a requestId](docs/API_AND_TRACING_SK.md).
- [Syntetické vstupy a oddelené očakávané výsledky](data/README.md).
- [Kľúče Redis, verzie vstupov a neaktuálne výsledky](docs/REDIS_SK.md).

Import je funkčný krok normalizácie. Popisná štatistika a pravidlová diagnostika sú zapojené; incidenty a výsledky sa ukladajú v Redis; nové scenáre netvrdia kvalitu budúceho modelu.

## Identifikácia zostavenia a súbežné čítanie

Java health endpointy poskytujú build commit, verziu aplikácie a podporovaný analytický kontrakt. Čítanie uložených výsledkov znovu overuje revíziu incidentu; pri opakovaných súbežných zmenách vráti 409. Podrobnosti a rozhranie metadát pre Python sú v [dokumentácii backendu](docs/BACKEND_VERSIONING_SK.md).


Limity zápisu incidentov, stránkované API a izolované integračné testy Redis: [BACKEND_STORAGE_SK.md](docs/BACKEND_STORAGE_SK.md).


## Rozsah submission a overenie

Benchmark a vzorový incident používajú **syntetické scenáre**. Lokálny katalóg navyše sprístupňuje obnovené tabuľkové datasety na profilovanie; zdrojový ZIP ich zachováva. Ich pôvod a licencia zatiaľ nie sú doložené a nepredstavujú overenie predikčnej presnosti. Pôvod a obmedzenia sú v [data/README.md](data/README.md).

- [Syntetický benchmark: 24 prípadov a porovnanie vstupov](docs/BENCHMARK_EN.md). Nie je to nezávislá held-out ani public-data accuracy.
- [Aktuálne výsledky testov](docs/TEST_RESULTS_EN.md), [stav opráv gap analýzy](docs/GAP_RESOLUTION_EN.md).
- [Trojminútový scenár a screenshoty](docs/DEMO_EN.md), [Devpost checklist](docs/DEVPOST_CHECKLIST_EN.md).
- [Predvolené pravidlá a voliteľný experimentálny ML/Groq](docs/INFERENCE_MODES_EN.md).

`python scripts/start_demo.py` vyberie live režim a automaticky odovzdá skutočný Git SHA aj clean/dirty do oboch Docker obrazov. Pri priamom `docker compose up` treba BUILD_COMMIT a BUILD_SOURCE_STATE nastaviť ručne; bez dôkazu zostávajú unknown. ZIP bez Git histórie používa unknown, prípadne explicitné build argumenty z manifestu.
