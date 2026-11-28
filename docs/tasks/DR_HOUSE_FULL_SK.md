> **Historical planning/audit snapshot.** Version numbers, unfinished-work statements and test counts below describe an earlier revision, not the current product. See [current README](../../README.md), [current verification](../TEST_RESULTS_EN.md) and [gap resolution](../GAP_RESOLUTION_EN.md).

# Dr. House – podrobný plán podľa hotovej kostry

> Aktuálny stav integrácie a dohodnuté rozhodnutia: [INTEGRATION.md](INTEGRATION.md). Nasledujúci plán zahŕňa aj budúcu implementáciu live analytiky a UI.

## 1. Cieľ

Vytvoriť funkčný prototyp, ktorý prepája rôzne údaje, porovnáva hypotézy a odhaľuje skrytú príčinu problému. Výsledok obsahuje overiteľné dôkazy, alternatívne vysvetlenia a chýbajúce informácie.

**Zvolená doména: financie**, scenár odchodu VIP klientov.

Príklad vlastného vývojového scenára: aplikácia spomaľuje a procesor je vyťažený. Prvé vysvetlenie je nárast návštevnosti. Logy, metriky a história zmien však ukážu, že nová konfigurácia zvýšila počet opakovaných požiadaviek a preťažila závislú službu. Tento príklad je syntetický a treba ho tak označiť.

## 2. Overený stav kostry

Plán používa aktuálnu kostru projektu. K dispozícii sú typované modely Java/Python, spoločné príklady a schémy v `contracts/`, uzamknuté závislosti Pythonu a Compose pre tri služby. Výpočty ani ukladanie do Redis zatiaľ nie sú implementované. Všetky cesty nižšie sú relatívne ku koreňu repozitára.

| Časť | Aktuálny stav | Čo doplníme |
| --- | --- | --- |
| Java 25, Spring Boot 3.5.16, Maven | Pripravený projekt `com.hackathon.app` | Doménové objekty a scenáre aplikácie |
| Thymeleaf | Stránky `/`, `/statistics`, `/predictions` | Formulár, prehľad dôkazov a výsledky |
| Redis | Konfigurácia, `StringRedisTemplate`, Docker Compose | Reálne čítanie a zápis incidentov |
| Java → Python | Typovaný `AnalyticsGateway`, validácia a spoločné schémy | Implementovať riadenie analýzy |
| Python | Samostatný WSGI proces, Pydantic modely/nastavenia a `uv.lock` | Výpočty a porovnávanie hypotéz |
| Skripty | `statistics.py` a `prediction.py` sú zástupné implementácie | Implementovať `run(data)` a zapojiť ich do služby |
| Testy | Testy infraštruktúry a API kontraktu | Funkčné testy, Redis a kvalita analýzy |

PostgreSQL, JPA a herná logika v tejto kostre nie sú. Vrstvy domény a repozitára už obsahujú `AnalysisVersion` a `RedisKeys`; skutočná perzistencia a aplikačné riadenie ešte nie sú implementované.

## 3. Architektúra a význam existujúcich stránok

Prehliadač komunikuje s Java aplikáciou na porte **8080**. Plánovaná implementácia Java bude spravovať incidenty, pripravovať dáta a ukladať ich do **Redis na porte 6379**. Výpočty odosiela cez HTTP do **Python služby na porte 8001**. Python zatiaľ nemá pripojenie k Redis; údaje mu posiela Java.

| Existujúca stránka | Navrhované použitie |
| --- | --- |
| `/` | Výber alebo vytvorenie incidentu a pridanie údajov |
| `/statistics` | Prehľad zdrojov, anomálií, chýbajúcich údajov a časovej osi |
| `/predictions` | Porovnanie hypotéz a výsledná diagnóza incidentu |

Existujúce URL zachováme. Texty rozhrania preložíme do slovenčiny, názov poslednej stránky môže byť „Diagnostika“.

## 4. Úlohy pre 7 ľudí

Úlohy sú priradené podľa dohody tímu. Jeden človek môže pôsobiť vo viacerých oblastiach. Yehor zodpovedá za diagnostiku a Anton za AI v rámci roly 4.

| # | Meno | Rola | Hlavná zodpovednosť |
| --- | --- | --- | --- |
| 1 | Vlad | Integrácia a prevádzka | Spustenie všetkých procesov, konfigurácia, spoločný kontrakt a integrácia |
| 2 | Maksim, Yehor | Java backend a Redis | Incidenty, dôkazy, API a ukladanie |
| 3 | Anton | Python – štatistika | Normalizované pozorovania, anomálie a kvalita údajov |
| 4 | Yehor (diagnostika), Anton (AI) | Python – diagnostika / AI | Hypotézy, ich hodnotenie a vysvetlenie výsledku |
| 5 | Anton, Ester | Dáta a scenáre | Verejné dáta, prevod formátov a očakávané výsledky |
| 6 | Michaela | Frontend a UX | Všetky tri stránky a prepojenie s Java API |
| 7 | Michaela, Olexi | QA a prezentácia | Testovanie, meranie výsledkov, demo a pitch |

### 1. Vlad – integrácia a prevádzka

**Existujúce súbory:** `compose.yaml`, `pom.xml`, `README.md`, `src/main/resources/application.properties`, `src/main/java/com/hackathon/app/config/AnalyticsConfiguration.java` a balík `analytics/`.

- Overiť lokálne spustenie Java, Python a Redis.
- S členmi 2–5 uzavrieť vstupný a výstupný kontrakt.
- Koordinovať zmeny `AnalyticsGateway`, `HttpAnalyticsGateway` a spoločnej konfigurácie.
- Vyriešiť časový rozpočet analýzy. Aktuálne HTTP limity sú 2 sekundy na pripojenie a 60 sekúnd na odpoveď; dlhšia analýza si vyžiada úpravu alebo asynchrónny postup.
- Udržiavať návod na spustenie a priebežne spájať malé pull requesty.

**Hotovo:** celý tok funguje a ďalší člen ho spustí podľa README.

### 2. Maksim, Yehor – Java backend a Redis

**Existujúce miesta:** `src/main/java/com/hackathon/app/domain/`, `repository/`, `service/`, `server/webservice/AnalyticsController.java` a `AnalyticsExceptionHandler.java`.

**Navrhované nové súbory:** `Incident.java`, `Evidence.java`, `IncidentRepository.java`, `IncidentService.java` a `IncidentController.java` v príslušných balíkoch.

- Implementovať vytvorenie a načítanie incidentu a pridávanie dôkazov.
- Ukladať incidenty a výsledky cez `StringRedisTemplate`; automatické Redis repositories sú vypnuté.
- Dohodnúť JSON serializáciu, schému kľúčov a prípadné TTL. Použiť `RedisKeys` a pravidlá verziovania v `docs/REDIS_SK.md`.
- Pri zmene dôkazov zneplatniť starý výsledok alebo ho označiť ako neaktuálny.
- Pred analýzou načítať dáta incidentu a odoslať ich cez existujúci gateway.
- Rozšíriť validáciu a mapovanie chýb. Chyby vstupu 400/413 z Pythonu sa zachovávajú, 501 zostáva 501, ostatné chyby sa mapujú na 502 a nedostupnosť na 503. Chyby majú spoločný formát s requestId a details.

**Hotovo:** incident sa po obnovení stránky načíta z Redis a analýza používa správne dôkazy.

### 3. Anton – Python štatistika

**Existujúce súbory:** `services/python-analytics/scripts/statistics.py` a testy v `services/python-analytics/tests/`.

- Implementovať `run(data)` pre dohodnutý formát dôkazov.
- Vytvoriť prehľad zdrojov, časových rozsahov, chýbajúcich a duplicitných záznamov.
- Vypočítať jednoduché zmeny a anomálie vhodné pre zvolené dáta.
- Vrátiť štruktúrované pozorovania s ID pôvodných dôkazov.
- Ošetriť prázdne vstupy a neplatné časové údaje.

**Hotovo:** štatistika poskytne overiteľné pozorovania použiteľné na stránke aj v diagnostike.

### 4. Yehor, Anton – Python diagnostika / AI

**Rozdelenie:** Yehor – diagnostická logika, porovnanie hypotéz a dôkazy. Anton – AI integrácia, štruktúrované odpovede a ošetrenie chýb modelu.

**Existujúce súbory:** `services/python-analytics/scripts/prediction.py`, `analytics_service/service.py` a podľa potreby `analytics_service/api.py` v rovnakom Python projekte.

- Implementovať `run(data)` a porovnávanie viacerých hypotéz.
- Použiť pozorovania zo štatistiky; v MVP môže `prediction.run(data)` zavolať spoločnú štatistickú funkciu nad rovnakými dôkazmi.
- Zahrnúť prvé zrejmé vysvetlenie aj alternatívy. Ak dôkazy potvrdia prvé vysvetlenie, prijať ho.
- Pre každú hypotézu uviesť dôkazy za/proti a chýbajúce údaje. Zohľadniť časové poradie; samotná korelácia nepotvrdzuje príčinu.
- V `ScriptService.run` zapojiť obe pevne určené operácie. Vstup nesmie určovať ľubovoľný skript alebo príkaz.
- Kontrolovať existenciu uvedených ID dôkazov; pri nedostatku údajov vrátiť `insufficient_data`.
- Pri použití LLM ošetriť neplatný výstup, časový limit a výpadok. API kľúč zostáva na serveri.

**Hotovo:** `/v1/predictions` vracia výsledok s dôkazmi namiesto 501. Zapojenie štatistiky koordinuje s členom 3.

### 5. Anton, Ester – dáta a scenáre

**Navrhované nové priečinky:** `data/samples/`, `data/expected/` a `data/README.md`.

- Vybrať malú verejne dostupnú vzorku; kandidát pre IT Ops je [OpenRCA](https://github.com/microsoft/OpenRCA).
- Overiť dostupnosť, podmienky použitia a zapísať pôvod dát.
- Previesť vstupy na spoločný formát a zachovať zdroj, čas a ID dôkazu.
- Pripraviť prípad so skrytou príčinou, prípad so správnym prvým vysvetlením a variant s nedostatkom údajov.
- Oddeliť očakávané odpovede od dát posielaných analyzátoru. Aspoň jeden prípad ponechať mimo ladenia.
- Syntetické prípady označiť; ich použitie pri hodnotení potvrdiť s mentormi.

**Hotovo:** tím má načítateľné incidenty a QA má samostatné očakávané výsledky.

### 6. Michaela – frontend a UX

**Existujúce súbory:** `src/main/resources/templates/index.html`, `placeholder.html`, `fragments/header.html`, `fragments/footer.html`, `static/css/app.css` a `src/main/java/com/hackathon/app/server/controller/PageController.java`.

**Navrhované nové súbory:** `templates/statistics.html`, `templates/predictions.html` a `static/js/app.js`.

- Na úvodnej stránke zobraziť incident a vstup údajov. MVP môže používať pripravený JSON a výber ukážky.
- Nahradiť spoločný placeholder samostatnými obrazovkami štatistiky a diagnostiky.
- Pri navigácii zachovať vybraný incident, napríklad parametrom `incidentId`.
- Zobraziť dôkazy za/proti, alternatívy, zdroje a chýbajúce informácie.
- Implementovať stavy čakania, prázdneho výsledku a chýb. Prehliadač volá Java API.
- Zjednotiť slovenčinu vrátane `lang="sk"`, navigácie a titulkov.

**Hotovo:** používateľ prejde od výberu incidentu k vysvetlenému výsledku bez pomoci vývojára.

### 7. Michaela, Olexi – QA a prezentácia

**Existujúce súbory:** `src/test/java/com/hackathon/app/ApplicationSkeletonTest.java` a `services/python-analytics/tests/test_api.py`.

**Navrhované nové súbory:** `docs/TEST_RESULTS_SK.md` a `docs/DEMO_SK.md`.

- Od začiatku pripraviť akceptačné prípady a skúšať nové časti.
- Po implementácii upraviť testy, ktoré dnes očakávajú 501. Zachovať testy kontraktu, neplatných vstupov a nedostupnej služby.
- Overiť skutočný zápis a čítanie Redis aj živú komunikáciu Java → Python.
- Skontrolovať šum, chýbajúce dôkazy, rozpory, poradie záznamov a oddelenie incidentov.
- Porovnať výsledky iba zo symptómov s výsledkami zo všetkých zdrojov na rovnakých prípadoch. Uviesť počet testov a správnych odpovedí.
- Pripraviť krátky pitch a záložný záznam. Uložené výsledky označiť ako ukážku.

**Hotovo:** existuje prehľad reálnych výsledkov a opakovateľné demo.

## 5. API: čo už existuje a čo navrhujeme

| Existujúca Java cesta | Existujúca Python cesta | Stav / plán |
| --- | --- | --- |
| `GET /api/health` | `GET /health` | Samostatné kontroly procesov, nepotvrdzujú funkčnosť Redis ani modelu |
| `POST /api/statistics` | `POST /v1/statistics` | Dnes 501; doplniť štatistiku a kvalitu dát |
| `POST /api/predictions` | `POST /v1/predictions` | Dnes 501; doplniť porovnanie hypotéz |

Existujúci obal požiadavky zostáva `{"data": {...}}`. Typované vstupy a výsledky sú definované v `contracts/`; oba jazyky testujú rovnaké JSON príklady. Zmeny doménových požiadaviek premietneme do spoločného kontraktu.

**Navrhované nové Java cesty, ktoré ešte treba implementovať:**

| Metóda a cesta | Účel |
| --- | --- |
| `GET /api/incidents` | Zoznam incidentov |
| `POST /api/incidents` | Vytvorenie incidentu |
| `GET /api/incidents/{id}` | Detail incidentu |
| `POST /api/incidents/{id}/evidence` | Pridanie dôkazov |

Návrh toku: prehliadač pošle na existujúcu analytickú cestu `{"data":{"incidentId":"INC-001"}}`. Java overí ID, načíta aktuálne dôkazy z Redis a Pythonu pošle rozšírené `data`. Toto správanie treba doplniť do Java vrstvy `service/`; dnešný controller iba preposiela požiadavku.

### Návrh vstupu Java → Python

```json
{
  "data": {
    "incidentId": "INC-001",
    "symptoms": ["Vysoká odozva"],
    "evidence": [
      {
        "id": "E1",
        "source": "application-log",
        "timestamp": "2026-11-28T12:00:00Z",
        "component": "api",
        "observation": "Počet opakovaných požiadaviek výrazne vzrástol"
      }
    ]
  }
}
```

### Návrh výsledku diagnostiky

```json
{
  "incidentId": "INC-001",
  "status": "insufficient_data",
  "rootCause": null,
  "hypotheses": [
    {
      "id": "H1",
      "title": "Zmena nastavenia opakovaných požiadaviek",
      "supportingEvidenceIds": ["E1"],
      "contradictingEvidenceIds": [],
      "missingInformation": ["História zmien konfigurácie"]
    }
  ],
  "explanation": "Samotný nárast opakovaní nestačí na potvrdenie pôvodnej príčiny."
}
```

Príklady zodpovedajú spoločným modelom; výpočty odpovedí ešte nie sú implementované. Štruktúru štatistiky, kvalitu dát, časovú os a JSON Schema nájdete v `contracts/`.

## 6. Poradie implementácie a závislosti

1. **Prvých 30–45 minút:** rozdeliť roly, potvrdiť doménu, vstupné dáta a spoločné JSON príklady. Člen 1 overí spustenie.
2. **Prvý funkčný tok:** člen 2 pripraví incident a Redis; člen 6 pracuje s ukážkovými odpoveďami; členovia 3 a 4 implementujú pevne dohodnuté vstupy od člena 5.
3. **Integrácia:** zapojiť skutočnú štatistiku a diagnostiku cez existujúci gateway. Overiť uloženie a neaktuálnosť výsledkov po zmene dôkazov.
4. **Overenie kvality:** člen 7 testuje aj prípady nepoužité pri ladení, šum a nedostatok údajov.
5. **Posledných 20 % času:** opravy, prezentácia a skúška dema.

Závislosti: dáta a kontrakt odblokujú Python aj frontend. Spoločný `ScriptService.run` vlastní člen 4, HTTP adaptér člen 1 a Java API člen 2. Zmeny týchto súborov koordinujeme.

## 7. Spustenie a kontroly

Lokálny vývoj vyžaduje JDK 21, Maven 3.6.3+, Python 3.10+ a uv. Python závislosti sú definované v `pyproject.toml` a uzamknuté v `uv.lock`. Celý projekt možno spustiť aj príkazom `docker compose up --build`; podrobnosti sú v koreňovom README. Nasledujúci postup spúšťa Java a Python lokálne a Redis v Dockeri.

Z koreňa projektu spustiť Redis:

```bash
docker compose up -d redis
```

V druhom termináli z koreňa projektu:

```bash
cd services/python-analytics
uv sync --locked
uv run --locked python -m analytics_service
```

V treťom termináli z koreňa projektu:

```bash
mvn spring-boot:run
```

Otvoriť `http://localhost:8080`. Health cesty sú `http://localhost:8080/api/health` a `http://127.0.0.1:8001/health`. Funkčné overenie navyše musí zahŕňať Redis a reálnu analýzu.

Testy Java z koreňa projektu:

```bash
mvn test
```

Testy Python zo `services/python-analytics`:

```bash
uv run --locked python -m unittest discover -s tests -v
```

Compose číta koreňový `.env`; lokálny Python číta `.env` z pracovného adresára cez validované nastavenia. Lokálna Java číta priamo premenné procesu. Predvolený limit požiadavky Pythonu je 1 MiB a mení sa cez `ANALYTICS_MAX_BODY_BYTES`. Compose už spúšťa Java, Python a Redis. Pri zmene závislostí aktualizujeme aj `uv.lock`.

## 8. Minimum na odovzdanie

- [ ] Spustiteľný projekt a aktuálny návod.
- [ ] Výber incidentu, viac zdrojov a funkčné ukladanie do Redis.
- [ ] Skutočné výsledky z oboch Python operácií namiesto 501.
- [ ] Porovnanie hypotéz a overiteľné odkazy na dôkazy.
- [ ] Zrozumiteľná neistota pri nedostatku alebo rozpore údajov.
- [ ] Testy kvality, zaznamenané výsledky a funkčné demo.

Priority podľa zadania: správna príčina **35 %**, testovanie hypotéz **25 %**, vysvetliteľnosť **20 %**, prototyp **20 %**. Autentifikáciu, rebríčky a ďalšie domény odložíme za hotový hlavný tok.

## 9. Demo a spolupráca

Demo: symptómy a prvá hypotéza → ďalší zdroj → konkrétny dôkaz, ktorý zmení záver → výsledok a alternatívy → variant s nedostatkom údajov → namerané výsledky.

Každá úloha má vlastníka, vlastnú vetvu a malé pull requesty. Kľúče a heslá zostávajú mimo Gitu. Správne odpovede z datasetu nesmú byť vo vstupoch analýzy. Pred odovzdaním overíme prípadné doplňujúce požiadavky samostatného HTML briefu, ktorý nebol v dostupných podkladoch.
