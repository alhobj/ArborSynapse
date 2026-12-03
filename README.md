# GenArborSynapse

GenArborSynapse er et lokalt lærer­verktøy som kobler læreplan, vurderingsoppgaver og elevresultater. Hver elev kan få sin egen vurderingsrapport og et fagkart som viser hvilke oppgaver resultatene bygger på.

## Kom i gang på norsk

### Vil du ha hjelp av KI? Kopier teksten nedenfor

```text
Hjelp meg å installere og starte GenArborSynapse på min egen maskin.
Prosjektet ligger på https://github.com/alhobj/GenArborSynapse.

Begynn med å spørre om jeg bruker Windows, macOS eller Linux.
Gi meg ett steg om gangen og vent til jeg har prøvd det. Forklar
hvor jeg skal klikke, hvor jeg skal lime inn en kommando, og hva
jeg skal se hvis steget virker. Jeg kan være ny til både Python og Git.

Hjelp meg å sjekke om Python er installert, laste ned prosjektet,
installere det programmet trenger og åpne fagoppsettet i nettleseren.
Hvis noe feiler, be om feilmeldingen og hjelp meg med den før vi går videre.

Når programmet kjører, hjelp meg å opprette en fiktiv klasse og prøve
én vurdering. Bruk bare fiktive elevnavn og resultater i denne samtalen.
```

### 1. Last ned og start programmet

Installer **Python 3.10 eller nyere**. På Windows velger du **Add Python to PATH** hvis installasjonsprogrammet viser det valget. [Last ned Python](https://www.python.org/downloads/).

På prosjektsiden velger du **Code → Download ZIP** og pakker ut filen. Åpne den utpakkede mappen i VS Code og velg **Terminal → Ny terminal**. Terminalen skal stå i mappen som inneholder `run.py` og `requirements.txt`. [Åpne GenArborSynapse på GitHub](https://github.com/alhobj/GenArborSynapse).

Kjør én linje om gangen. De to første linjene trengs ved første oppstart. Bruk den siste linjen når du vil starte programmet igjen.

**Windows**

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Hvis Windows ikke finner `py`, prøv `python -m venv .venv` som første linje.

**macOS og Linux**

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python run.py
```

La terminalen stå åpen mens du bruker programmet. [Åpne fagoppsettet i nettleseren](http://127.0.0.1:5000/setup).

### 2. Lag et fagkart og opprett en klasse

1. Skriv inn fag og trinn, for eksempel **Naturfag Vg1**. Bokmål er valgt som standard. Du kan også legge inn læreboka du bruker.
2. Trykk **Lag KI-prompt**. Kopier teksten til KI-verktøyet og legg ved læreplanen og eventuelt lærebokas innholdsfortegnelse.
3. Lim inn JSON-svaret i fagoppsettet. Trykk **Forhåndsvis fagoppsettet**, og kontroller emner og kategorier før du oppretter klassen.
4. Legg inn en fiktiv elevliste første gang du prøver. Under **Faginnstillinger → LK20-klassifiseringer** kan du legge til ferdige kategorier for fellesfagene på studiespesialisering.

### 3. Prøv en vurdering og lag en elevrapport

1. Velg **Importer vurdering** i klassen. Kopier prompten til KI-verktøyet sammen med oppgavene. Lim inn svaret i programmet og kontroller forslagene til emner og klassifiseringer.
2. Velg **poeng**, **lav/middels/høy** eller **teksttilbakemelding** per oppgave. Registrer resultatene i programmet.
3. Merk emnene dere har gått gjennom i fagkartet. Trykk **Generer elevrapporter**. Du finner én mappe per elev i `output/`, med vurderingsrapport og fagkart som kan åpnes uten nett.

Send læreplan og oppgaver til KI-verktøyet. Hold elevnavn, elevbesvarelser og resultater utenfor KI-samtalen. Klassedata lagres lokalt i `data/`.

Deler av eldre visninger kan fortsatt ha engelsk tekst.
