# Kontrola projektu – 2026-11-29

Základ kontroly: `2d980e3b3399ff3efb5bed27f1fd5d43a0ef3736` plus nižšie uvedené lokálne opravy. Overenie prebehlo v oddelenej kópii s vlastným Redisom; produkčné údaje a lokálny `.env` sa nekopírovali.

## Opravené chyby

- Zdrojový ZIP už nevynecháva datasety potrebné pre katalóg. Kontrola limitu 35 MB, vylúčenie `.env` a generovaných súborov zostávajú aktívne; pribudla detekcia vložených Groq kľúčov.
- CSV a Parquet s rovnakým základom názvu majú jedinečné ID; existujúce CSV ID zostáva zachované.
- Názvy cieľových stĺpcov s `;`, `=` alebo `%` sa prenášajú bez poškodenia. Starší formát metadát zostáva čitateľný. Počítanie CSV riadkov rešpektuje viacriadkové bunky.
- Neexistujúci dataset vracia cez Java API `404 DATASET_NOT_FOUND`, nie chybu brány. Chybná upstream cesta stále vracia 502; odpoveď používa lokálne request ID.
- Dlhá analýza už neblokuje health endpoint jednovláknového Python servera. WSGI správne oznamuje viacvláknové spracovanie.
- UI obnoví použiteľný stav po odstránení uloženého incidentu a vyčistí zastarané localStorage ID. Nedostupný katalóg zostane vypnutý aj po ďalšej akcii.
- Prázdny Groq kľúč použije offline fallback. Predvolený model je `openai/gpt-oss-20b`; explicitná konfigurácia sa nemení. Chyba LLM vysvetlenia neloguje celý obsah výnimky.
- Dokumentácia rozlišuje syntetický benchmark od voliteľného profilovania lokálnych tabuliek.

## Overenie

| Kontrola | Výsledok |
| --- | --- |
| Maven verify vrátane skutočného Redis persistence testu | 85 testov, bez chýb a preskočení |
| Python bez voliteľných balíkov | 124 testov, bez chýb; 1 test scikit-learn preskočený |
| Voliteľné ML a Groq SDK v oddelenom prostredí | 3 testy úspešné; provider simulovaný, bez platených API volaní |
| UI kontrolný skript | 54 kontrol úspešných |
| Balenie | 6 testov úspešných |
| Java → Python → Redis regresie | 60 kontrol úspešných |
| Zmrazený syntetický benchmark | 24/24 plných scenárov zodpovedá očakávaniam |
| Chromium desktop 1440×1000 a mobil 390×844 | úspešné uloženie/obnovenie, invalidácia revízie, neúplný vstup, bez horizontálneho pretečenia; 0 automaticky nájdených WCAG A/AA porušení |
| Obnova po chybách v prehliadači | zastarané ID a nedostupný katalóg úspešné |
| Katalóg a vzorkovanie všetkých súborov | 37 jedinečných ID, všetkých 36 CSV sa načíta; Parquet výslovne nepodporovaný |

Počas prvého Docker behu sa naraz zastavili všetky projektové kontajnery (exit 255, bez OOM príznaku). Po obnove boli skontrolované vyššie uvedené scenáre znova a úspešne; príčina reštartu Docker prostredia nebola preukázaná.

## Zostávajúce obmedzenia

- Vývojový WSGI server je určený pre lokálne demo. Verejné nasadenie vyžaduje produkčný server a samostatné overenie súbežnej záťaže.
- Profilovanie tabuliek meria asociácie; neposkytuje kauzálny dôkaz ani overenú predikčnú presnosť. Syntetický benchmark nie je nezávislé overenie na reálnych incidentoch.
- Pôvod a licencie obnovených datasetov nie sú doložené. Pred verejnou distribúciou ich treba overiť.
- Živý Groq provider sa počas tejto kontroly nevolal; offline SDK testy overili integráciu a fallback.
- Automatická kontrola prístupnosti nenahrádza úplnú manuálnu kontrolu.

Devpost, videá, obsah dát, existujúce Redis záznamy a skutočné tajné kľúče sa neupravovali.
