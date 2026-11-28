# Údaje a pôvod

Aktuálny submission je **synthetic-only**. Nepoužíva verejný dataset ani netvrdí presnosť na reálnych uzavretých incidentoch. Nevyužité CSV/parquet súbory z analytics_service/datasets boli odstránené, pretože nemali doložený pôvod/licenciu ani cestu do runtime. Skript balenia tento priečinok vylučuje aj pri náhodnom opätovnom pridaní.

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
