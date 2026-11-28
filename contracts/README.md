# Kontrakty analytiky

Spoločný základ pre Java backend, službu Python a používateľské rozhranie. Všetky polia JSON používajú `camelCase`. Príklady v `examples/` sú syntetické testovacie údaje, nie výsledky skutočných výpočtov.

| Súbor | Význam |
| --- | --- |
| `examples/analysis-request.json` | Požiadavka pre obe analytické operácie |
| `examples/statistics-result.json` | Syntetický príklad odpovede vypočítanej štatistiky |
| `examples/diagnosis-result.json` | Syntetický príklad diagnostickej odpovede |
| `schemas/*.schema.json` | JSON Schema 2020-12 exportovaná z modelov Pythonu |

Obálka požiadavky zostáva `{"data": {...}}`. Analýza podporuje vstup priamo v `data` alebo požiadavku iba s `incidentId`; v druhom prípade Java načíta aktuálnu revíziu incidentu z Redis. `{"data":{}}` zostáva platná požiadavka a pri chýbajúcich dátach vráti diagnostika `insufficient_data`. Ak sa evidence uvedie, každý záznam potrebuje neprázdne `id`, `source`, `observation` a čas `timestamp` s časovým pásmom. `component` je voliteľný. Identifikátory evidence musia byť v jednej požiadavke jedinečné. Neznáme polia sa odmietajú.

Java prijíma rovnaký rozšírený obsah, ktorý odovzdáva Pythonu. Incidenty aj výsledky analýzy sa ukladajú v Redis; výsledky sú viazané na revíziu vstupu a zastarané revízie sa pri načítaní nevracajú ako aktuálne.

Časy v príkladoch sú v UTC. Zoznamy `evidenceIds`, `supportingEvidenceIds` a `contradictingEvidenceIds` majú odkazovať na pôvodnú evidence. Python diagnostika overuje existenciu týchto odkazov pred vrátením výsledku a Java `AnalysisResultValidator` ich overuje pred uložením; neexistujúce ID sú chyba, nie tichý úspech.

`status` diagnostiky môže byť `completed` alebo `insufficient_data`. Diagnostika (`/v1/predictions`) je implementovaná ako deterministická heuristika: porovnáva počiatočnú hypotézu s alternatívami, používa časové poradie udalostí a vracia `insufficient_data`, keď chýba nezávislé potvrdenie alebo prevládajú protidôkazy. Nejde o štatisticky kalibrovanú pravdepodobnosť. Štatistika (`/v1/statistics`) počíta dodané záznamy, kvalitu vstupov, zdrojové súhrny a časovú os. V režime `live` ide o výpočet zo vstupu; v režime `mock` sú odpovede označené ako fixtures. Podrobnosti sú v [docs/DIAGNOSIS.md](../docs/DIAGNOSIS.md) a [docs/FINANCE_WORKFLOW.md](../docs/FINANCE_WORKFLOW.md).

Po zmene modelov spustite z `services/python-analytics`:

```powershell
uv run --locked python tools/export_schemas.py
uv run --locked python -m unittest discover -s tests -v
```

Aktualizujte aj príslušné Java záznamy v `analytics/model/`, príklady a Java kontraktové testy. Testy oboch jazykov čítajú rovnaké príklady z `contracts/examples/`.
