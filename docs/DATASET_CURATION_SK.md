# Výber datasetov pre demo – 2026-11-29

Aktívny katalóg bol zúžený z 37 na **25 CSV**. Ide o použiteľnosť v aktuálnom
predvolenom deme, nie o všeobecné posúdenie kvality dát. Súbor bez potvrdenej
asociácie môže byť platným negatívnym príkladom alebo vyžadovať iný model.
Nepotvrdenie signálu v 300-riadkovej vzorke nedokazuje jeho neprítomnosť v populácii.
Samotné nerozpoznanie cieľového stĺpca nebolo dôvodom na vyradenie.

| Vyradený súbor | Dôvod |
| --- | --- |
| `european_government_debt.parquet` | Nepodporovaný formát; zostáva čitateľná široká CSV verzia. |
| `european_government_debt_codes.csv` | Číselník kódov a názvov, nie analytické pozorovania. |
| `european_government_debt_data_dictionary.csv` | Slovník schémy, nie vstup pre štatistické hypotézy. |
| `credit_card_fraud_detection_dataset.csv` | Aktuálny predvolený 300-riadkový profil nenašiel užitočný signál pre demo. |
| `fraud_transactions_detection.csv` | Chýba fraud label; predvolený profil nenašiel užitočné párové vzťahy. |
| `synthetic_financial_transactions.csv` | Predvolený profil nepotvrdil užitočný fraud/párový signál; vhodnejšie ako externá negatívna kontrola. |
| `gdp.csv` | Panel krajina–čas–hodnota vyžaduje samostatnú panelovú/časovú úlohu. |
| `global_aviation_industry_2010-2026-aviation_incidents.csv` | Čas a opis samotného výsledku dominujú; nezávislé vysvetľujúce údaje sú nedostatočné. |
| `netflix_stock_price_prediction.csv` | OHLC a upravené close z toho istého obdobia; chýba validácia predpovede do budúcnosti. |
| `tesla_stock_data.csv` | OHLC z rovnakého obdobia neposkytuje pripravené predikčné demo. |
| `financial_regression.csv` | Viacero cenových časových radov vyžaduje vlastný časový cieľ a validáciu. |
| `european_government_debt.csv` | Rôzne jednotky boli spojené v jednom value; zostáva quickstart so samostatnými veličinami. |

Originály boli pred zmenou skopírované mimo projektu do
`D:\hackathonproj\datasets-excluded\2026-11-29-d220219` spolu s manifestom a SHA-256.
Súbory sú obnoviteľné aj z pôvodného commitu v histórii Gitu. Archív mimo
projektu nie je súčasťou zdrojového submission ZIP-u.

Existujúce Redis incidenty a uložené výsledky sa nemažú. Obsah ich vstupov je
samostatný snapshot, takže načítanie histórie nezávisí od prítomnosti CSV v katalógu.
Ochranné letecké a mixed-unit testy používajú explicitné fikstúry namiesto
ponúkania nevhodných dát v predvolenom zozname. Negatívne kontroly zostávajú
v automatických testoch; syntetický benchmark sa nemení.

Overenie: 171 Python testov (1 voliteľný preskočený), 63 UI kontrol, browser smoke
na desktope aj mobile a regresie leteckých/mixed-unit/šumových vstupov prešli.
Aktívny katalóg v izolovanom kontajneri obsahuje 25 podporovaných CSV.
