# Údaje a pôvod

Benchmark a demo fixtures sú **synthetic-only**. Verejný dataset sa nepoužíva na meranie presnosti a projekt netvrdí presnosť na reálnych uzavretých incidentoch. Priečinok `services/python-analytics/analytics_service/datasets/` však obsahuje 37 tabuľkových súborov vrátených do repozitára commitom `6d9c58d`; ich pôvod a licencia nie sú doložené. Sú dostupné cez lokálny dataset catalog a zdrojový ZIP ich zachováva, aby po rozbalení fungoval rovnaký katalóg. Ich pôvod a licenciu treba doložiť pred verejnou distribúciou.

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

## Local dataset catalog

`services/python-analytics/analytics_service/datasets/` contains 37 restored
tabular files (36 CSV and one parquet). Their provenance and licence are **not**
recorded in the repository. They are therefore:

- excluded from `data/benchmark` and from `benchmark/expected`;
- included in the source archive to preserve the local catalog; provenance and redistribution rights still need verification;
- available only through the local dataset catalog for profiling and demos.

The catalog exposes `GET /v1/datasets` (Java: `/api/datasets`) and
`POST /v1/datasets/request` (Java: `/api/datasets/request`):

```json
{"dataset": "diamonds", "limit": 300, "target": "price"}
```

The adapter takes a deterministic content-hash sample, stratified for recognized class outcomes (default 300, maximum
1000), keeps the original columns as scalar source-record fields, derives a UTC
timestamp only when the table has no usable date column, and marks the result in
`source.description` so diagnosis routes it to the tabular engine. Parquet is
listed as unsupported because the runtime image has no parquet engine.

Dataset diagnosis reports the strongest measured association with the chosen
outcome column and labels it as observational. It does not claim a causal root
cause, a calibrated probability or real-world accuracy. If no outcome column is
found, the result stays `insufficient_data` and reports measured anomalies.
