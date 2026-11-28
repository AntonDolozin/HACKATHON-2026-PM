# Pravidlá ukladania v Redis

Incidenty a výsledky už ukladá `RedisIncidentRepository`. Metódy `RedisKeys` vytvárajú rovnaké kľúče, aké používa existujúca implementácia. Ich zjednotenie nemení kľúče už uložených incidentov a nevyžaduje migráciu údajov.

## Aktívne kľúče

| Príklad kľúča | Typ | Obsah | TTL |
| --- | --- | --- | --- |
| `incident:INC-001` | String/JSON | Celý `Incident`, vrátane `revision` | Bez automatickej expirácie |
| `incidents` | Set | Identifikátory incidentov | Bez automatickej expirácie |
| `incident:seq` | Counter | Číselná časť generovaného ID | Bez automatickej expirácie |
| `analysis:INC-001:1:statistics` | String/JSON | Štatistika pre revíziu 1 | Predvolene 24 hodín |
| `analysis:INC-001:1:diagnosis` | String/JSON | Diagnostika pre revíziu 1 | Predvolene 24 hodín |

TTL výsledkov nastavuje `INCIDENTS_ANALYSIS_TTL`, predvolene `24h`. Compose ho odovzdáva Java aplikácii. `RedisKeys.ANALYSIS_TTL` dokumentuje rovnakú predvolenú hodnotu.

Doménové ID sú obmedzené na 1–64 znakov: písmená ASCII, číslice, pomlčka a podčiarkovník. Pomocné metódy kľúčov navyše kódujú vstup cez `URLEncoder`; pri platných doménových ID preto zostáva doterajší kľúč nezmenený. Kľúče sa skladajú centrálne, nie v jednotlivých službách. Index a počítadlo sa získavajú cez `RedisKeys.index()` a `RedisKeys.sequence()`.

## Verzie a aktuálnosť

1. Prvá revízia incidentu je 1. Pridanie evidence zvýši revíziu.
2. Nahradenie incidentu v Redis používa Lua porovnanie očakávanej revízie. Súbežná zmena vyvolá opakovanie; po vyčerpaní pokusov API vráti 409.
3. Analýza dostane snímku konkrétnej revízie. Výsledok sa uloží pod jej revíziu a typ operácie.
4. Ak počas výpočtu pribudne evidence, výsledok zostane pod pôvodnou revíziou a neprepíše novší výsledok.
5. `GET /api/incidents/{id}/analysis` vyhľadáva iba výsledky revízie načítaného incidentu. Chýbajúci, expirovaný alebo starší výsledok vráti ako `null`.
6. `AnalysisVersion.isCurrent(...)` porovnáva revíziu metadát s aktuálnou revíziou toho istého incidentu; `dataRevision` v tejto pomocnej triede zodpovedá `Incident.revision`.

Čítanie aktuálnej revízie a výsledkov zatiaľ nie je jedna atómová transakcia. Pri súbežných zmenách môže odpoveď predstavovať snímku revízie načítanej na začiatku požiadavky; rozhranie má porovnávať jej `revision` s aktuálnym incidentom. Pri ďalších operáciách meniacich symptómy alebo iné analytické vstupy treba tiež zvyšovať revíziu.

Aktívny formát výsledku je priamo JSON podľa analytického kontraktu. Dodatočná obálka so `schemaVersion` alebo samostatný verzovaný namespace by boli budúcou migráciou, nie súčasťou dnešného úložiska.

Python nemá priamy prístup k Redis. Java mu odovzdáva vstupy; import iba normalizuje údaje a nič neukladá. Očakávané odpovede z `data/expected/` nepatria do vstupov analýzy.

Testy incidentov používajú pamäťový repozitár. Kontrolujú API, revízie a neaktuálne výsledky, ale nenahrádzajú integračnú skúšku s reálnym Redis.
