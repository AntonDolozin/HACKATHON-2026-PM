# Import, chyby a sledovanie požiadaviek

## Import údajov

`POST /api/imports` v Java aplikácii volá `POST /v1/imports` v Pythone. Telo má polia `format` (`csv` alebo `json`), `content` a voliteľné `incidentId`. Výsledkom HTTP 200 je normalizovaný `AnalysisRequest`, nie uložený incident ani vypočítaná analýza. Príklady sú v `contracts/examples/import-request.json` a `data/samples/`.

Adaptéry sú oddelené od HTTP vrstvy a výpočtov. `SourceAdapter` definuje normalizáciu; `CsvAdapter` a `JsonAdapter` sú registrované pod pevnými názvami. Ďalší zdroj sa pridá ako nový adaptér s vlastnými testami a explicitným kontraktom.

## Jednotný formát chyby

Každá spracovaná HTTP chyba obsahuje tieto polia:

```json
{
  "code": "INVALID_DATA",
  "message": "Request does not match the contract.",
  "details": [
    {"field": "data.evidence[0].timestamp", "message": "Timestamp must include a timezone."}
  ],
  "requestId": "demo-request-001"
}
```

`details` je vždy pole; ak nie sú podrobnosti, je prázdne. `field` označuje chybné miesto. Odpovede neobsahujú traceback ani pôvodný celý vstup. Interné chyby sa zaznamenajú na serveri.

| HTTP | Bežné kódy |
| --- | --- |
| 400 | `INVALID_JSON`, `INVALID_DATA`, `INVALID_IMPORT`, `INVALID_LENGTH`, `INVALID_REQUEST` |
| 404 | `NOT_FOUND`, `INCIDENT_NOT_FOUND` |
| 409 | `INCIDENT_CONFLICT` |
| 405 | `METHOD_NOT_ALLOWED` |
| 413 | `PAYLOAD_TOO_LARGE` |
| 415 | `JSON_REQUIRED` |
| 500 | `INTERNAL_ERROR`, `ANALYSIS_FAILED` |
| 501 | `NOT_IMPLEMENTED` |
| 502 | `ANALYTICS_ERROR` |
| 503 | `ANALYTICS_UNAVAILABLE`, `STORAGE_UNAVAILABLE` |

Java zachováva klientské chyby 400 a 413 z Pythonu, ale vždy použije ID aktuálnej Java požiadavky. Chyba Pythonu 501 zostáva 501. Ostatné chybové odpovede Pythonu sa mapujú na 502 a nedostupné spojenie na 503. Kódy sú určené pre rozhranie; text `message` je stručný anglický opis.

## X-Request-Id

Java aj Python prijmú platné `X-Request-Id` alebo vytvoria nové UUID. Povolené sú písmená ASCII, číslice, bodka, podčiarkovník a pomlčka; prvý znak musí byť písmeno alebo číslica a dĺžka najviac 64 znakov. Neplatná hodnota sa nahradí novým UUID.

Java odovzdáva toto ID Pythonu. Oba procesy ho vracajú v hlavičke odpovede; chyby ho obsahujú aj v tele. Úspešné odpovede nemenia existujúci dátový kontrakt a ID nesú iba v hlavičke.

Java ho počas požiadavky ukladá do MDC, Python do `ContextVar`. Po skončení sa kontext obnoví, aby sa ID neprenieslo do inej požiadavky. Logy obsahujú ID, cestu, metódu, stav a trvanie. Vyhľadaním jedného ID možno spojiť záznamy Java a Pythonu. Testy overujú aj súbežné Python požiadavky a vyčistenie kontextu.

Príklad:

```powershell
Invoke-WebRequest -Uri http://localhost:8080/api/health -Headers @{"X-Request-Id"="demo-health-001"}
```

Identifikátor slúži na koreláciu logov, nie na autentifikáciu alebo autorizáciu.

Java kontroluje veľkosť serializovaného vstupu ešte pred odoslaním do Pythonu. `ANALYTICS_MAX_BODY_BYTES` nastavuje limit v oboch procesoch; Compose im odovzdáva rovnakú hodnotu. Pri lokálnom spustení udržujte tieto hodnoty zhodné.

Incident API používa rovnakú obálku a hlavičku requestId. Doménové chyby sa spracujú pred všeobecným handlerom, takže chýbajúci incident zostáva 404 a konflikt revízie alebo ID zostáva 409.
