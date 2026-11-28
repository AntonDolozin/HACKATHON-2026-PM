# Pravidlá ukladania v Redis

Incidenty a výsledky už ukladá `RedisIncidentRepository`. Metódy `RedisKeys` vytvárajú rovnaké kľúče, aké používa existujúca implementácia. Ich zjednotenie nemení kľúče už uložených incidentov a nevyžaduje migráciu údajov.

## Aktívne kľúče

| Príklad kľúča | Typ | Obsah | TTL |
| --- | --- | --- | --- |
| `incident:INC-001` | String/JSON | Celý `Incident`, vrátane `revision` | Bez automatickej expirácie |
| `incidents` | Set | Identifikátory incidentov, zachovaný pôvodný index | Bez automatickej expirácie |
| `incidents:created:v1` | Sorted Set | Lexikografický index času vytvorenia a ID; všetky skóre sú 0 | Bez automatickej expirácie |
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

Čítanie nie je jedna Redis transakcia, ale Java po načítaní oboch výsledkov znovu overuje revíziu. Pri zmene čítanie zopakuje, najviac trikrát; potom vráti 409. Vrátená snímka zodpovedá revízii platnej pri záverečnej kontrole. Rozhranie môže jej `revision` porovnať s neskôr načítaným incidentom. Pri ďalších operáciách meniacich symptómy alebo iné analytické vstupy treba tiež zvyšovať revíziu.

Aktívny formát výsledku je priamo JSON podľa analytického kontraktu. Dodatočná obálka so `schemaVersion` alebo samostatný verzovaný namespace by boli budúcou migráciou, nie súčasťou dnešného úložiska.

Python nemá priamy prístup k Redis. Java mu odovzdáva vstupy; import iba normalizuje údaje a nič neukladá. Očakávané odpovede z `data/expected/` nepatria do vstupov analýzy.

API testy používajú pamäťový repozitár. `RedisPersistenceTest` navyše spúšťa vlastný dočasný proces skutočného Redis; overuje atómové vytvorenie, chybný typ indexu, súbežné zápisy, TTL, reštart a stránkovanie starých údajov. Spustenie a limity opisuje [BACKEND_STORAGE_SK.md](BACKEND_STORAGE_SK.md).


## Atómové vytvorenie a stránkovanie

Vytvorenie incidentu zapisuje JSON, pôvodný set a nový zoradený index jedným Lua skriptom. Pred prvým zápisom kontroluje duplicitu ID a typy oboch indexov. Chybný typ indexu preto nezanechá čiastočne vytvorený incident. Redis Lua zaručuje neprerušované vykonanie, nie všeobecný rollback ľubovoľnej chyby.

`GET /api/incidents` vracia najviac 50 incidentov, parameter `limit` povoľuje 1–100. Ďalšiu stránku určuje nepriehľadný kurzor `after` z hlavičky `X-Next-Cursor`; hlavička `Link` obsahuje celý odkaz. Telo zostáva JSON pole. Redis načíta najviac `limit + 1` položiek zoradeného indexu a iba dokumenty danej stránky.

Pri prvom čítaní v každom procese sa pôvodný set prejde cez SSCAN a dokumenty sa doindexujú v dávkach po 256; údaje ani ich revízie sa nemenia. Obnova je opakovateľná a súbežné nové zápisy už aktualizujú oba indexy atómovo. Všetky aktívne backendy majú používať novú verziu. Tento jednorazový prechod môže prvú požiadavku spomaliť pri veľkom starom úložisku.

Poradie používa nemenný UTC čas s nanosekundami a ID. Nové záznamy pred kurzorom neposunú ďalšiu stránku; na ich zobrazenie treba obnoviť zoznam. Stránkovanie nepredstavuje snímku celého úložiska v jednom čase.
