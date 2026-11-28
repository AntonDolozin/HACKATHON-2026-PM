> **Historical planning/audit snapshot.** Version numbers, unfinished-work statements and test counts below describe an earlier revision, not the current product. See [current README](../../README.md), [current verification](../TEST_RESULTS_EN.md) and [gap resolution](../GAP_RESOLUTION_EN.md).

# Dr. House – stručný plán pre 7 ľudí

> Aktuálny stav integrácie a dohodnuté rozhodnutia: [INTEGRATION.md](INTEGRATION.md). Nasledujúci plán zahŕňa aj budúcu implementáciu live analytiky a UI.

## Cieľ a základ

Odhaľovať skrytú príčinu problému z viacerých zdrojov, porovnávať hypotézy a ukázať dôkazy. Pri nedostatku údajov priznať neistotu. Zvolená doména: **financie (odchod VIP klientov)**.

Hotová kostra: **Java 25 / Spring Boot 3.5.16 + Thymeleaf + Redis + samostatný Python servis**. Java beží na 8080, Python na 8001, Redis na 6379. Diagnostika je implementovaná ako deterministická heuristika; štatistika zostáva `501` a `mock` režim vracia označené ukážky. Typované kontrakty sú v `contracts/`; Compose spúšťa Java, Python a Redis. Python závislosti sú v `pyproject.toml` a `uv.lock`. Postup spustenia je v koreňovom README.

## Rozdelenie úloh

Úlohy sú priradené podľa dohody tímu. Yehor rieši diagnostiku, Anton AI.

Cesty sú relatívne ku koreňu repozitára. Java balíky sú v `src/main/java/com/hackathon/app/`.

| # | Meno | Rola | Úlohy a súbory |
| --- | --- | --- | --- |
| 1 | Vlad | Integrácia | Spustenie, spoločný kontrakt, gateway a timeouty: `compose.yaml`, `application.properties`, `analytics/`, `config/` |
| 2 | Maksim, Yehor | Java + Redis | Incidenty, dôkazy, API a ukladanie: `domain/`, `repository/`, `service/`, `server/webservice/` |
| 3 | Anton | Python štatistika | Anomálie, kvalita dát a pozorovania: `services/python-analytics/scripts/statistics.py` |
| 4 | Yehor (diagnostika), Anton (AI) | Python diagnostika / AI | Hypotézy, dôkazy za/proti a neistota: `scripts/prediction.py` a `analytics_service/service.py` v Python projekte |
| 5 | Anton, Ester | Dáta | Verejná vzorka, prevod formátov, prípady a oddelené odpovede; nové `data/samples/` a `data/expected/` |
| 6 | Michaela | Frontend | Výber incidentu, štatistika a výsledky: `templates/`, `static/`, `PageController.java` |
| 7 | Michaela, Olexi | QA + prezentácia | Java/Python testy, živá integrácia, presnosť, demo a pitch |

## Použitie existujúcej kostry

| Stránka | Obsah | Existujúca komunikácia Java → Python |
| --- | --- | --- |
| `/` | Výber incidentu a vstup údajov | Doplniť Java API incidentov a Redis |
| `/statistics` | Anomálie, kvalita dát, časová os | `POST /api/statistics` → `/v1/statistics` |
| `/predictions` | Diagnostika a porovnanie hypotéz | `POST /api/predictions` → `/v1/predictions` |

Zachováme obal `{"data": {...}}`. Java načíta dôkazy z Redis a pošle ich Pythonu. Výsledok má obsahovať príčinu alebo `insufficient_data`, alternatívy a ID dôkazov. Toto správanie treba implementovať.

## Postup

1. Rozdeliť roly, potvrdiť doménu a dohodnúť JSON kontrakt.
2. Pripraviť dáta a ukážkové odpovede; frontend a Python vyvíjať súbežne.
3. Implementovať Redis, oba skripty a ich zapojenie v `ScriptService.run`.
4. Spojiť celý tok a otestovať šum, chýbajúce údaje aj správnu prvú hypotézu.
5. Posledných 20 % času venovať opravám a prezentácii.

**Dáta:** kandidát [OpenRCA](https://github.com/microsoft/OpenRCA); overiť podmienky a vybrať malú vzorku. Syntetické prípady označiť a ich použitie pri hodnotení potvrdiť s mentormi. Správne odpovede neposielať analyzátoru.

**Pozor pri integrácii:** Java čaká na Python 60 sekúnd, Python má predvolený nastaviteľný limit 1 MiB. Compose a lokálny Python čítajú príslušný `.env`; lokálna Java ho automaticky nenačítava. Health endpointy nepotvrdzujú funkčnú analýzu ani Redis.

**Hotovo:** celý tok funguje, výsledok má dôkazy a alternatívy, neistota je viditeľná, testy majú zaznamenané výsledky a demo sa dá zopakovať. Priority hodnotenia: príčina 35 %, hypotézy 25 %, vysvetlenie 20 %, prototyp 20 %.

Podrobnosti: [úplný plán](DR_HOUSE_FULL_SK.md).
