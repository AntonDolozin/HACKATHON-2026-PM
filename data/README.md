# Údaje a pôvod

Benchmark a VIP demo vzorka sú **synthetic-only**. Verejný dataset sa nepoužíva na meranie presnosti a projekt netvrdí presnosť na reálnych uzavretých incidentoch. Priečinok `services/python-analytics/analytics_service/datasets/` obsahuje 25 CSV súborov pre aktuálne demo. Z pôvodných 37 súborov bolo 12 vyradených z aktívneho katalógu; dôvody sú v [DATASET_CURATION_SK.md](../docs/DATASET_CURATION_SK.md). Pôvod a licencia ponechaných aj vyradených verejných dát nie sú doložené. Ponechané dáta sú dostupné cez lokálny dataset catalog a zdrojový ZIP ich zachováva, aby po rozbalení fungoval rovnaký katalóg. Ich pôvod a licenciu treba doložiť pred verejnou distribúciou.

| Súbory | Pôvod a použitie |
| --- | --- |
| `../contracts/examples/request-vip-churn.json` | Ručne vytvorená syntetická vzorka v tomto repozitári; žiadne skutočné účty/klienti. Slúži pre demo a kontrakty. |
| `samples/`, `expected/` | Pôvodné syntetické prípady normalizácie a kontraktu. Odpovede sú oddelené od vstupu. |
| `benchmark/cases/` | 24 zmrazených syntetických scenárov: variácie VIP vzorky, explicitné rate-chain scenáre, neúplné/protichodné prípady a dve IT tabuľky. |
| `benchmark/expected/` | Samostatné manuálne očakávané príčiny a labely pre vyhodnocovací skript. Nikdy sa neposielajú analyzátoru. |

Na zdrojový kód a projektové syntetické artefakty sa vzťahuje koreňový LICENSE (MIT). Nepripisujeme túto licenciu žiadnemu cudziemu datasetu. Syntetické labely vznikli po vývoji pravidiel; nie sú nezávislé held-out dáta. Zmena dátového súboru alebo odpovedí zmení SHA-256 benchmarku.

Vyhodnotenie z koreňa projektu:

```bash
uv run --locked --project services/python-analytics python scripts/evaluate_diagnosis.py --check
```

Výsledky a definície metrík sú v [BENCHMARK_EN.md](../docs/BENCHMARK_EN.md); JSON obsahuje aj výsledok každého prípadu a menovatele metrík. Výpočty nepoužívajú benchmark/expected. Neznáme domény môžu vyžadovať nový adaptér a overené labely.

## Import

CSV vyžaduje `id,source,timestamp,observation`; `component` je voliteľný. JSON používa spoločný AnalysisRequest kontrakt. Pre ľubovoľné finančné CSV treba mapovanie stĺpcov. `POST /api/imports` iba normalizuje obsah, nič neukladá. Predvolene povoľuje 1 000 záznamov a 1 MiB tela. Uloženie incidentu navyše kontroluje celkovú veľkosť a limity v [BACKEND_STORAGE_SK.md](../docs/BACKEND_STORAGE_SK.md).

ID, source a timestamp sa nevymýšľajú. Časy musia obsahovať zónu a identifikátory evidence/records musia byť jedinečné. Viac obchodne rovnakých udalostí s rôznymi ID sa môže označiť ako obsahová duplicita. Nesú to isté ako neplatné opakované ID.

## Lokálny katalóg datasetov

Aktívny katalóg obsahuje **25 CSV súborov**. Dvanásť pôvodných súborov bolo
vyradených z predvoleného dema: číselníky, slovník, nepodporovaný Parquet,
nevhodné časové rady, zmiešané jednotky a slabé/príliš výsledkové príklady.
Podrobnosti a hranice výberu sú v [DATASET_CURATION_SK.md](../docs/DATASET_CURATION_SK.md).
Žiadny ponechaný súbor nebol prepísaný. Výber nie je benchmark ani dôkaz presnosti.

- Datasety sa nepoužívajú ako nezávislé testovacie dáta v `data/benchmark`.
- Zdrojový ZIP zachováva aktuálny katalóg; práva na redistribúciu treba doložiť.
- Archív vyradených originálov sa uchováva mimo projektu; zvyšné súbory sú
  naďalej dostupné aj z histórie Gitu.
- `european_government_debt_quickstart.csv` zostáva: jednotlivé veličiny majú
  samostatné stĺpce, napríklad `debt_pct_gdp`.

Katalóg používa `GET /v1/datasets` (Java: `/api/datasets`) a
`POST /v1/datasets/request` (Java: `/api/datasets/request`):

```json
{"dataset": "diamonds", "limit": 300, "target": "price"}
```

Adapter vyberie deterministickú vzorku pomocou content-hash, pri známych
triedach so stratifikáciou (predvolene 300, najviac 1000 riadkov). Pôvodné
stĺpce zostávajú v záznamoch. Syntetické časy sú označené ako transportné
placeholdery. Parquet nie je súčasťou aktívneho katalógu; runtime ho zatiaľ nevie čítať.

Analýza opisuje merané asociácie s vybraným výsledkom alebo medzi stĺpcami.
Neurčuje kauzálnu príčinu, kalibrovanú pravdepodobnosť ani overenú presnosť
predikcie. Niektoré ponechané tabuľky vyžadujú ručný výber cieľového stĺpca.

## Regresné fikstúry

`services/python-analytics/tests/fixtures/aviation-incidents.json` je vstup
pre test interpretácie výsledkov, odvodený z vyradeného leteckého súboru.
Nie je súčasťou aktívneho katalógu a jeho pôvod/licencia ostávajú nedoložené.
`mixed-units.json` v rovnakom priečinku je ručne vytvorená syntetická fikstúra.
Obe zachovávajú ochranné testy po vyčistení dema; nemenia syntetický benchmark.
