# Pravidlá ukladania v Redis

Tento dokument definuje konvencie pre budúcu perzistenciu. Zápis, čítanie, transakcie ani mazanie incidentov ešte nie sú implementované. Java pomocné triedy `RedisKeys` a `AnalysisVersion` pripravujú kľúče a posudzujú aktuálnosť metadát bez pripojenia k Redis.

## Kľúče a typy

| Kľúč | Typ | Plánovaný obsah | TTL |
| --- | --- | --- | --- |
| `hackathon:v1:incident:{INC-001}` | Hash | `revision` a `payload` | Bez automatickej expirácie |
| `hackathon:v1:analysis:{INC-001}:r1:statistics` | String/JSON | Štatistika pre konkrétnu verziu vstupu | 24 hodín |
| `hackathon:v1:analysis:{INC-001}:r1:prediction` | String/JSON | Diagnostika pre konkrétnu verziu vstupu | 24 hodín |

`v1` označuje verziu formátu uložených údajov. Identifikátor v zložených zátvorkách je UTF-8 kódovaný pomocou `URLEncoder`; doslovné zátvorky, dvojbodky a ďalšie oddeľovače v ID sa zakódujú. Medzera sa zapisuje ako `+`, doslovné `+` ako `%2B`. Kľúče sa vytvárajú výhradne cez `RedisKeys`, nie ručným skladaním.

Hash tag zabezpečuje, že údaje jedného incidentu patria v prípadnom Redis Clusteri do rovnakého slotu. Incidenty a druhy analýzy majú samostatné kľúče. Konštanta `RedisKeys.ANALYSIS_TTL` určuje plánované TTL; samotná konštanta žiadnu expiráciu v Redis nenastavuje.

## Verzia vstupov a neaktuálne výsledky

1. Prvá verzia vstupov je 1. Verzia musí byť kladná a pri zmene vstupov monotónne rastie.
2. Zmena evidence, symptómov alebo iného vstupu ovplyvňujúceho analýzu musí aktualizovať `payload` a `revision` v jednej atómovej operácii.
3. Analýza pracuje so snímkou konkrétnej verzie. Výsledok sa uloží pod kľúč s touto verziou a operáciou.
4. Výsledok je aktuálny iba vtedy, ak jeho `dataRevision` zodpovedá aktuálnej verzii toho istého incidentu. `AnalysisVersion.isCurrent(...)` vykonáva toto porovnanie verzií.
5. Po zmene vstupov sa starý výsledok neprepisuje a nesmie sa prezentovať ako aktuálny. Rozhranie ho môže označiť ako neaktuálny alebo vyžiadať novú analýzu.
6. Ak výpočet skončí po ďalšej zmene vstupov, jeho výsledok zostane viazaný na pôvodnú verziu. Nikdy nesmie prepísať novší výsledok.

Budúci repozitár musí pri čítaní overiť verziu konzistentne, napríklad pomocou Lua alebo transakcie s kontrolou verzie a opakovaním. Samotné oddelené načítanie a následné prepísanie verzie nestačí pri súbežných požiadavkách. Tento mechanizmus je zatiaľ iba špecifikovaný.

## Plánovaná obálka uloženého výsledku

Metadáta: `schemaVersion`, `incidentId`, `dataRevision`, `operation`, `createdAt` a `result`. Časy sú v UTC, obsah sa serializuje ako JSON. API výsledok ostáva podľa kontraktu v `contracts/`; obálka perzistencie je interná vec Java aplikácie.

TTL výsledkov nemení aktuálnosť: neaktuálny výsledok môže ešte existovať do expirácie. Neexistujúci výsledok, expirovaný výsledok a neaktuálny výsledok sú odlišné stavy. Politiku mazania samotných incidentov doplní tím pri implementácii úložiska.

Python zostáva bez prístupu k Redis. Java mu odovzdáva konkrétne vstupy a nesie zodpovednosť za ich verziu. Správne odpovede zo súborov `data/expected/` nepatria do uložených vstupov analýzy.
