# Testovacie scenáre

Všetky nové súbory v `samples/` sú malé **syntetické** príklady na overenie kontraktov a integrácie. Neurčujú finálnu doménu projektu. Existujúce datasety tímu v `services/python-analytics/analytics_service/datasets/` zostávajú nezmenené.

| Scenár | Vstup | Očakávané údaje pre testy |
| --- | --- | --- |
| Bežný prípad | `samples/normal.json`, `samples/normal.csv` | `expected/normal.json` |
| Prázdna evidence | `samples/empty.json` | `expected/empty.json` |
| Protichodné pozorovania | `samples/contradictory.json` | `expected/contradictory.json` |

`expected/` je určené výhradne pre testy a QA. Tieto súbory sa nesmú posielať analytickej službe ako vstup. Vstupné identifikátory incidentov sú neutrálne a neobsahujú správnu odpoveď.

Aktuálne testy overujú normalizáciu, zachovanie ID evidence a HTTP kontrakt. Analytické operácie v live režime vracajú vypočítané výsledky (HTTP 200). Pole `futureEvaluation` obsahuje cieľové kritériá pre budúcu diagnostiku; zatiaľ sa podľa neho netvrdí presnosť neimplementovaného modelu.

## Import CSV a JSON

Z koreňového adresára projektu pri spustených službách:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:18080/api/imports -ContentType application/json -InFile contracts/examples/import-request.json -Headers @{"X-Request-Id"="demo-import-001"}
```

Výsledkom je normalizovaný objekt `{"data": {...}}`, ktorý sa dá následne poslať na `/api/statistics` alebo `/api/predictions`. Import nespúšťa výpočty ani neukladá údaje do Redis.

CSV adaptér vyžaduje hlavičku `id,source,timestamp,observation`; `component` je voliteľný. Poradie stĺpcov je ľubovoľné. Duplicitné, chýbajúce alebo neznáme stĺpce sa odmietajú. Časy musia obsahovať časové pásmo a ID evidence musia byť jedinečné. Adaptér nevymýšľa chýbajúce ID, zdroje ani časy.

JSON adaptér očakáva existujúci kontrakt `AnalysisRequest`. Voliteľné vonkajšie `incidentId` musí súhlasiť s ID v obsahu; ak v obsahu chýba, adaptér ho doplní. Predvolený limit importu je 1000 záznamov a limit celej HTTP požiadavky 1 MiB. Menia sa cez `ANALYTICS_MAX_IMPORT_ROWS` a `ANALYTICS_MAX_BODY_BYTES`.

Pre finančné CSV s inými stĺpcami treba doplniť doménový mapovací adaptér. Rozhranie `SourceAdapter` a pevný register sú v `analytics_service/adapters/`. API neprijíma cestu k súboru, URL ani názov spustiteľného modulu; odovzdáva sa obsah.

## Testy

Z `services/python-analytics`:

```powershell
uv run --locked python -m unittest discover -s tests -v
```

Scenáre analytických testov sa odovzdávajú priamo Pythonu. Java požiadavku s incidentId a prázdnymi symptómami aj evidence chápe ako analýzu uloženého incidentu; ten musí najprv existovať v Redis. Samotný import incident neukladá.
