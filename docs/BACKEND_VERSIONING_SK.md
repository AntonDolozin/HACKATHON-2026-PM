# Verzia Java backendu a konzistentné čítanie výsledkov

## Metadáta zostavenia

`GET /api/health` zostáva nezávislý od Redis a Pythonu. Okrem pôvodných polí `status` a `service` vracia:

```json
{
  "contractVersion": "0.1",
  "build": {
    "version": "0.0.1-SNAPSHOT",
    "commit": "<full Git SHA alebo unknown>",
    "sourceState": "clean"
  }
}
```

Verzia aplikácie pochádza z Maven `build-info`. Pri zostavení v Git repozitári sa commit a stav zdrojov zapíšu do `git.properties`. `sourceState` je `clean`, `dirty` alebo `unknown`; dirty znamená, že zostavenie zahŕňalo necommitnuté zmeny. Metadáta sa čítajú z artefaktu, nie z aktuálneho pracovného adresára pri každej HTTP požiadavke. Git URL, meno autora ani e-mail sa do metadát negenerujú.

Pri zostavení zo ZIP alebo z IDE bez vygenerovaných metadát sa chýbajúce údaje označia `unknown`. Backend si SHA nevymýšľa. Po finálnom commite treba artefakt znovu zostaviť, aby obsahoval tento commit.

## Docker bez adresára .git

Docker kontext neobsahuje `.git`. Java Dockerfile preto prijíma argumenty `BUILD_COMMIT` a `BUILD_SOURCE_STATE`, ktoré Maven zapíše do artefaktu. Z koreňa projektu v PowerShelli:

```powershell
$env:BUILD_COMMIT = (git rev-parse HEAD).Trim()
$env:BUILD_SOURCE_STATE = if (git status --porcelain) { 'dirty' } else { 'clean' }
docker compose up --build
```

Compose odovzdáva tieto argumenty iba zostaveniu Java obrazu. Predvolená hodnota je `unknown`; samotné spustenie už zostaveného obrazu nemení jeho metadáta. Nastavenia režimu live/mock ani výpočty sa tým nemenia.

## Kompatibilita kontraktu

Java podporuje analytický kontrakt `0.1`, definovaný v `AnalyticsContract.VERSION`. Explicitne iná verzia štatistiky alebo diagnostiky sa odmietne cez existujúcu chybu `502 ANALYTICS_INVALID_RESULT`. Kontrola platí pre odpovede Pythonu aj uložené výsledky, ktoré sa vracajú z cache.

Staršie odpovede a výsledky bez poľa contractVersion zostávajú dočasne kompatibilné. Chýbajúca verzia nie je dôkaz zhody; je to režim spätnej kompatibility. Prázdna alebo iná explicitná verzia sa odmietne.

`GET /api/health/ready` zobrazuje vlastné build metadáta aj metadáta Pythonu. Pri peer službe uvádza `contractVersion`, `expectedContractVersion`, `contractStatus` a `build`:

- `MATCH`: Python deklaruje podporovanú verziu.
- `MISMATCH`: explicitne nekompatibilná verzia; readiness vráti 503.
- `UNKNOWN`: Python verziu ešte neposkytuje alebo neodpovedá. Pôvodná dostupná služba bez nových polí zostáva kompatibilná; nedostupná závislosť naďalej znamená 503.

### Implementované metadáta Pythonu

Python `/health` už poskytuje contractVersion a build. Docker zapíše metadáta do súboru artefaktu, ktorý sa načíta pri štarte; zdrojový checkout bez tohto súboru poctivo vracia unknown. Spúšťač `python scripts/start_demo.py` automaticky odovzdá rovnaký skutočný Git SHA a clean/dirty obom obrazom. Odpoveď má tieto polia:

```json
{
  "status": "ok",
  "service": "python-analytics",
  "mode": "live",
  "contractVersion": "0.1",
  "build": {
    "version": "0.1.0",
    "commit": "<full Git SHA>",
    "sourceState": "clean"
  }
}
```

Java ich zobrazuje a overuje; aktuálny zabalený Python preto hlási MATCH. Rozdielny commit Java/Pythonu sám osebe neznamená nekompatibilitu; rozhoduje verzia kontraktu. Bez nových Python polí sa zobrazí unknown, nie falošná zhoda.

## Súbežné zmeny evidence

Pri `GET /api/incidents/{id}/analysis` Java:

1. Načíta revíziu incidentu.
2. Načíta oba výsledky pre túto revíziu.
3. Znovu načíta revíziu. Ak sa zmenila, zahodí prečítanú snímku a skúsi čítanie znova.
4. Vráti iba snímku s revíziou, ktorá bola pri záverečnej kontrole stále platná. Overí aj explicitné verzie kontraktu uložených výsledkov.

Po troch neúspešných pokusoch vráti 409 `INCIDENT_CONFLICT` so štandardnou obálkou chyby a requestId. Čítanie nemení dáta, kľúče ani TTL. Starý výsledok nemôže úspešne prejsť cez zistenú zmenu revízie.

Zmena, ktorá nastane až po záverečnej kontrole, môže prirodzene vytvoriť novšiu revíziu. Odpoveď preto stále obsahuje revíziu snímky; rozhranie ju môže porovnať s neskôr načítaným incidentom.

Test používa dve skutočné vlákna a riadené bariéry: počas načítania výsledku sa pridá evidence a overí sa, že sa vráti nová revízia. Ďalšie testy overujú stabilné čítanie, obmedzený počet opakovaní, nekompatibilnú cache, build metadáta a HTTP reakciu na nekompatibilný Python kontrakt.
