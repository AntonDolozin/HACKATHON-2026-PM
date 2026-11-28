# Kontrakty analytiky

Spoločný základ pre Java backend, službu Python a používateľské rozhranie. Všetky polia JSON používajú `camelCase`. Príklady v `examples/` sú syntetické testovacie údaje, nie výsledky skutočných výpočtov.

| Súbor | Význam |
| --- | --- |
| `examples/analysis-request.json` | Požiadavka pre obe analytické operácie |
| `examples/statistics-result.json` | Dohodnutá štruktúra budúcej odpovede štatistiky |
| `examples/diagnosis-result.json` | Dohodnutá štruktúra budúcej diagnostickej odpovede |
| `schemas/*.schema.json` | JSON Schema 2020-12 exportovaná z modelov Pythonu |

Obálka požiadavky zostáva `{"data": {...}}`. `incidentId`, `symptoms` a `evidence` sú zatiaľ voliteľné; `{"data":{}}` je platná požiadavka na zástupnú implementáciu. Ak sa evidence uvedie, každý záznam potrebuje neprázdne `id`, `source`, `observation` a čas `timestamp` s časovým pásmom. `component` je voliteľný. Identifikátory evidence musia byť v jednej požiadavke jedinečné. Neznáme polia sa odmietajú.

Java prijíma rovnaký rozšírený obsah, ktorý odovzdáva Pythonu. Ak požiadavka obsahuje iba `incidentId` (bez `symptoms` a `evidence`), Java načíta symptómy a evidence incidentu z Redis a Pythonu odošle rozšírený obsah.

Časy v príkladoch sú v UTC. Zoznamy `evidenceIds`, `supportingEvidenceIds` a `contradictingEvidenceIds` majú odkazovať na pôvodnú evidence. Python diagnostika overuje existenciu týchto odkazov pred vrátením výsledku a Java `AnalysisResultValidator` ich overuje pred uložením; neexistujúce ID sú chyba, nie tichý úspech.

`status` diagnostiky môže byť `completed` alebo `insufficient_data`. Diagnostika (`/v1/predictions`) je implementovaná ako deterministická heuristika: porovnáva počiatočnú hypotézu s alternatívami, používa časové poradie udalostí a vracia `insufficient_data`, keď chýba nezávislé potvrdenie alebo prevládajú protidôkazy. Nejde o štatisticky kalibrovanú pravdepodobnosť. Štatistika (`/v1/statistics`) zostáva zástupná a vracia `501 NOT_IMPLEMENTED`. Podrobnosti sú v [docs/DIAGNOSIS.md](../docs/DIAGNOSIS.md). Štruktúra výsledkov neurčuje konkrétnu metódu výpočtu ani model.

Po zmene modelov spustite z `services/python-analytics`:

```powershell
uv run --locked python tools/export_schemas.py
uv run --locked python -m unittest discover -s tests -v
```

Aktualizujte aj príslušné Java záznamy v `analytics/model/`, príklady a Java kontraktové testy. Testy oboch jazykov čítajú rovnaké príklady z `contracts/examples/`.

## Import a chyby

`examples/import-request.json` ukazuje požiadavku pre `/api/imports` a `/v1/imports`. Odpoveď importu používa existujúci `AnalysisRequest`; import nič neukladá a nespúšťa analýzu. `schemas/import-request.schema.json` definuje vstup.

`examples/api-error.json` a `schemas/api-error.schema.json` definujú spoločnú chybu `code`, `message`, `details`, `requestId`. Hlavička `X-Request-Id` sa prenáša medzi Java a Pythonom. Podrobnosti sú v [dokumentácii API](../docs/API_AND_TRACING_SK.md).

Testovacie vstupy sú v `data/samples/`, očakávané odpovede iba v `data/expected/`. [Pravidlá Redis](../docs/REDIS_SK.md) nemenia transportný kontrakt a zatiaľ nevykonávajú operácie v databáze.
