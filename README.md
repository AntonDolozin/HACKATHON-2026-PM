# Hackathon App

Technológie aplikácie: Java 21, Maven, Spring Boot 3.2.4 a Thymeleaf. Databáza je **Redis**. Python beží v samostatnom procese. Verzia Spring Boot bola zachovaná z pôvodného projektu.

Pripravená je iba infraštruktúra: stránky, smerovanie požiadaviek, HTTP klient služby Python, nastavenia Redis a body na ďalšie rozšírenie. Aplikačná logika, štatistické výpočty, predikčný model, spúšťanie skriptov a operácie ukladania údajov **zatiaľ nie sú implementované**. Herná logika, bot, komentáre, hodnotenia, používatelia, pôvodné testy ani herné zdroje neboli prenesené. PostgreSQL, JPA a pôvodné prihlasovacie údaje boli z kostry odstránené. Pôvodný archív zostal nezmenený.

## Architektúra

```text
Prehliadač → Java / Spring Boot :8080
             ├── Thymeleaf: úvodná stránka, štatistika, predikcie
             ├── Redis :6379 (pripojenie je nastavené, operácie s údajmi zatiaľ chýbajú)
             └── AnalyticsGateway → HTTP → Python :8001
                                            └── ScriptService.run(...) [zástupná implementácia]
                                                  ├── scripts/statistics.py
                                                  └── scripts/prediction.py
```

Služba Python zatiaľ nepristupuje k Redis: údaje na budúce výpočty jej odovzdáva aplikácia Java. Priame pripojenie Pythonu k databáze možno pridať po definovaní požiadaviek na údaje.

## Štruktúra

```text
pom.xml                           Aplikácia Java
compose.yaml                      Lokálny Redis s trvalým zväzkom
src/main/java/com/hackathon/app/
  Application.java                Hlavný vstupný bod
  config/                         Nastavenia HTTP klienta
  server/controller/              Stránky Thymeleaf
  server/webservice/              API a spracovanie chýb služby Python
  analytics/                      Kontrakt a HTTP adaptér služby Python
  domain/                         Priestor pre budúce doménové entity
  repository/                     Priestor na prácu s Redis
  service/                        Priestor pre aplikačné scenáre
src/main/resources/
  application.properties          Porty, Redis, adresa Pythonu a časové limity
  templates/                      Základ používateľského rozhrania a spoločné fragmenty
  static/css/                     Základné štýly
services/python-analytics/
  analytics_service/api.py         HTTP smerovanie
  analytics_service/service.py     Rozhranie budúceho spúšťania skriptov
  scripts/                        Zástupné implementácie štatistiky a modelu
  tests/                          Testy smerovania a kontraktu
```

Hlavný Java balík je `com.hackathon.app`, Maven súradnice sú `com.hackathon:hackathon-app`. Prázdne vrstvy sú označené súbormi `package-info.java`.

## Spustenie

Potrebné sú JDK 21, Maven 3.6.3+ a Python 3.10+. Docker slúži iba na pohodlné spustenie lokálneho Redis. Služba Python zatiaľ nevyžaduje žiadne externé balíky.

Z koreňového adresára projektu:

```powershell
docker compose up -d redis
```

V samostatnom termináli z koreňového adresára projektu:

```powershell
cd services/python-analytics
python -m analytics_service
```

V ďalšom termináli z koreňového adresára projektu:

```powershell
mvn spring-boot:run
```

Otvorte <http://localhost:8080>. Kontroly dostupnosti: `GET http://localhost:8080/api/health` a `GET http://127.0.0.1:8001/health`.

Kontroly dostupnosti potvrdzujú beh procesov, nie pripojenie k Redis ani pripravenosť modelu. Základ aplikácie Java sa spustí aj bez bežiaceho Redis alebo Pythonu: pripojenia budú potrebné pri budúcich operáciách. Vstavaný WSGI server Pythonu je určený na lokálny vývoj.

## Nastavenia

Procesy čítajú premenné prostredia priamo; súbor `.env` sa automaticky nenačítava.

| Premenná | Predvolená hodnota | Účel |
| --- | --- | --- |
| `APP_PORT` | `8080` | Port aplikácie Java |
| `ANALYTICS_BASE_URL` | `http://127.0.0.1:8001` | Adresa služby Python pre aplikáciu Java |
| `ANALYTICS_HOST` | `127.0.0.1` | Adresa, na ktorej služba Python prijíma spojenia |
| `ANALYTICS_PORT` | `8001` | Port služby Python |
| `REDIS_HOST` | `127.0.0.1` | Adresa Redis |
| `REDIS_PORT` | `6379` | Port Redis |
| `REDIS_DATABASE` | `0` | Číslo databázy |
| `REDIS_USERNAME` | prázdne | Používateľské meno Redis, ak sa vyžaduje |
| `REDIS_PASSWORD` | prázdne | Heslo Redis, ak sa vyžaduje |

Redis v `compose.yaml` je sprístupnený iba cez adresu loopback a ukladá údaje do zväzku `redis-data`. Spring Boot vytvára `StringRedisTemplate`; vlastné repozitáre zatiaľ nie sú implementované a ich automatické vyhľadávanie je vypnuté. Schémy kľúčov, TTL a formát hodnôt sa určia pri implementácii doménovej logiky.

## Kontrakt analytiky

| Java API | Python API | Aktuálny výsledok |
| --- | --- | --- |
| `POST /api/statistics` | `POST /v1/statistics` | `501 NOT_IMPLEMENTED` |
| `POST /api/predictions` | `POST /v1/predictions` | `501 NOT_IMPLEMENTED` |

Dočasný formát JSON požiadavky je rovnaký pre obe operácie:

```json
{"data": {}}
```

Pole `data` je povinné a musí byť objektom. Konkrétne polia ani formát úspešného výsledku zatiaľ nie sú definované. Java vracia `503 ANALYTICS_UNAVAILABLE`, ak služba Python nie je dostupná, a `502 ANALYTICS_ERROR` pri inej chybovej odpovedi služby Python. Časový limit pripojenia je 2 sekundy a časový limit odpovede 5 sekúnd.

Overenie zástupnej implementácie v PowerShelli:

```powershell
Invoke-WebRequest -Method Post -Uri http://localhost:8080/api/statistics -ContentType application/json -Body '{"data":{}}'
```

Očakávaná odpoveď je HTTP 501; PowerShell ju môže zobraziť ako chybu požiadavky. Ide o zámerné správanie zástupnej implementácie. Skripty sa zatiaľ neimportujú ani nespúšťajú. API neobsahuje parametre na odovzdanie ľubovoľného názvu skriptu alebo príkazu.

## Overenie

Z koreňového adresára projektu:

```powershell
mvn test
```

Z adresára `services/python-analytics`:

```powershell
python -m unittest discover -s tests -v
```

Java testy overujú spustenie kontextu s konfiguráciou Redis, stránky, odovzdanie požiadavky HTTP klientom a spracovanie nedostupnosti Pythonu; externá HTTP služba je v nich nahradená testovacou náhradou. Python testy overujú HTTP kontrakt a zástupné implementácie. Skutočné čítanie a zápis do Redis ani kvalita modelu sa neoverujú: táto funkcionalita zatiaľ nie je implementovaná.

## Ďalšie kroky implementácie

1. Definovať doménový model a polia požiadaviek a odpovedí.
2. Určiť kľúče a dátové štruktúry Redis a pridať repozitáre.
3. Implementovať štatistické výpočty v `scripts/statistics.py`.
4. Pripojiť model v `scripts/prediction.py`.
5. Nahradiť zástupnú implementáciu `ScriptService.run` pevným výberom skriptu, časovým limitom vykonávania a spracovaním chýb.
6. Prepojiť zadávanie údajov a zobrazovanie výsledkov s pripravenými stránkami.
