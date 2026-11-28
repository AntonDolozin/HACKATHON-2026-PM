# Limity zápisu, stránkovanie a integračné testy Redis

## Limity incidentov

Všetky tri zápisové endpointy (`POST /api/incidents`, `POST /api/incidents/{id}/evidence`, `POST /api/incidents/{id}/sources`) kontrolujú veľkosť tela pred parsovaním JSON. Platí aj pre požiadavky bez Content-Length. Limit určuje existujúce `ANALYTICS_MAX_BODY_BYTES`, predvolene 1 048 576 bajtov.

Pred uložením nového incidentu a pred každou zmenou revízie sa navyše skontroluje celý výsledný incident:

| Obmedzenie | Maximum |
| --- | --- |
| Názov incidentu | 500 UTF-16 jednotiek, rovnako ako maxlength v prehliadači |
| Symptómy | 100 |
| Evidence položky | 1 000 |
| Zdroje | 100 |
| Záznamy spolu vo všetkých zdrojoch | 1 000 |
| Serializovaný analytický vstup vrátane obálky data a incidentId | ANALYTICS_MAX_BODY_BYTES v UTF-8 |

Limit výsledného vstupu používa rovnaký serializačný postup ako Java → Python gateway. Postupné malé pridávania preto nemôžu vytvoriť väčší uložený vstup, než dovolí gateway. Limity sa týkajú nových zápisov; existujúce väčšie incidenty zostávajú čitateľné. Import môže vrátiť normalizované údaje, ktoré ešte musia prejsť limitmi pri ukladaní.

Prekročenie vráti HTTP 413 `PAYLOAD_TOO_LARGE` so spoločnou obálkou chyby a requestId. Odmietnutá zmena nezapíše incident ani nezvýši jeho revíziu. Generovanie ID môže spotrebovať číslo aj pri neskôr odmietnutom vytvorení; číselný rad negarantuje neprerušenú postupnosť. Neplatný formát zostáva 400 a duplicitné ID zostáva 409.

## Stránkované API a rozhranie

```http
GET /api/incidents?limit=50
```

Telo zostáva pole incidentov. `X-Page-Limit` obsahuje limit. Ak existuje ďalšia stránka, odpoveď obsahuje `X-Next-Cursor` a `Link: <...>; rel="next"`.

```http
GET /api/incidents?limit=50&after=<X-Next-Cursor>
```

Chýbajúci kurzor znamená prvú stránku. Prázdny alebo neplatný kurzor a limit mimo 1–100 vracajú 400. Posledná stránka nemá X-Next-Cursor. Prázdne úložisko vracia prázdne pole. Pri súbežných zmenách zostáva kurzor založený na čase vytvorenia a ID, nie na číselnom posune.

Rozhranie načíta prvú stránku a ponúkne **Load more incidents**, ak existuje ďalšia. Predchádzajúce možnosti ponechá a ID neduplikuje. Práve uložený alebo obnovený incident pridá do výberu aj vtedy, keď sa nenachádza na prvej stránke. Obnova zoznamu začne znova od prvej stránky.

Podrobnosti o kľúčoch a doindexovaní existujúcich údajov sú v [REDIS_SK.md](REDIS_SK.md).

## Testy so skutočným Redis

Bežné `mvn test` spustí jednotkové a API testy. Šesť testov v `RedisPersistenceTest` sa bez RUN_REDIS_TESTS=true preskočí; samotný bežný test preto nedokazuje integračnú funkčnosť Redis.

Linux s dostupným redis-server:

```bash
RUN_REDIS_TESTS=true mvn -B -ntp verify
```

PowerShell s Redis v Ubuntu/WSL:

```powershell
$env:RUN_REDIS_TESTS = 'true'
$env:REDIS_TEST_WSL_DISTRO = 'Ubuntu-24.04'
$env:REDIS_TEST_EXECUTABLE = '/usr/bin/redis-server'
mvn -B -ntp verify
```

Premenná REDIS_TEST_EXECUTABLE môže určiť inú cestu k redis-server; predvolene sa použije redis-server z PATH. Pri natívnom spustení nechať REDIS_TEST_WSL_DISTRO nenastavené.

Každý integračný test spúšťa vlastný proces na voľnom porte a vlastný dočasný dátový adresár s AOF. Testy nepoužívajú REDIS_HOST ani REDIS_PORT aplikácie, nevykonávajú FLUSHDB a nemenia pracovnú databázu. Overujú:

1. Súbežné vytvorenie rovnakého ID: práve jeden úspech a oba indexy.
2. Chybný typ každého indexu: žiadny čiastočný zápis.
3. Reálny reštart Redis: incident, evidence, revízia, výsledok a indexy zostávajú uložené.
4. Expiráciu krátkeho TTL výsledku; incident a indexy neexpirujú.
5. Súbežné pridávanie evidence: každý úspešne prijatý zápis zostane uložený; vyčerpanie troch pokusov je riadny konflikt.
6. Pôvodné incidenty bez nového indexu, kurzory pri súbežnom vložení a poradie nanosekúnd/ID.

CI v Java úlohe zabezpečí redis-server, nastaví RUN_REDIS_TESTS=true a spustí verify. Chýbajúci alebo nefunkčný server potom spôsobí zlyhanie testov. Existujúca Docker E2E úloha zostáva zachovaná.


## Overenie tejto zmeny

Lokálne overenie 28. 11. 2026: JDK 25, Maven verify, **79 testov, 0 zlyhaní, 0 chýb, 0 preskočených**. Šesť integračných testov bežalo proti samostatným procesom oficiálneho Redis 7.4.12 v Ubuntu 24.04/WSL s AOF; pracovná databáza sa nepoužila. Toto overenie nenahrádza samostatnú Docker E2E úlohu v CI.
