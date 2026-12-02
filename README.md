# GenArborSynapse

A local teacher workspace for building a curriculum, assessing learners, and
exporting individual offline reports for any subject. Reuses ArborSynapse's
class, assessment, classification, score entry and reporting code.

## Kom i gang på norsk

GenArborSynapse kobler læreplanen, vurderingene og elevens resultater i et interaktivt fagkart. Programmet kjøres lokalt.

1. Installer Python 3.10 eller nyere, og klon prosjektet. Se oppstartskommandoene for Windows, macOS og Linux nedenfor.
2. Åpne [fagoppsettet](http://127.0.0.1:5000/setup) og velg **Norsk bokmål**. Legg læreplanen og eventuelt lærebokas innholdsfortegnelse ved prompten fra oppsettet i KI-verktøyet. Lim JSON-svaret tilbake og kontroller emnene før du oppretter klassen.
3. Opprett eller importer en vurdering. Velg poeng, lav/middels/høy eller teksttilbakemelding per oppgave, og registrer resultater.
4. Merk gjennomgåtte emner i fagkartet. Velg **Generer elevrapporter** for å få én mappe per elev med vurderingsrapport og fagkart. HTML-filene kan åpnes uten nett etter eksport.

Ved utprøving kan du bruke en fiktiv elevliste. Importpromptene brukes med læreplaner og oppgaver. Elevlisten og resultatene lagres lokalt.

## Start

Install Python 3.10 or newer. In this folder run:

```sh
python -m venv .venv
```

On Windows:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py
```

On macOS or Linux:

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Open [course setup](http://127.0.0.1:5000/setup). Choose English or Norsk bokmål,
enter the subject, and optionally specify a textbook and give guidance about
categories or topic divisions. Attach the syllabus and any textbook contents
page in your AI tool with the prompt from setup. Paste its JSON into setup,
review the hierarchy, source references, and categories, then create the class.
The class roster stays in the local app.

Use **Import assessment** to generate a prompt that uses your course's topics
and categories. Review the response, enter or paste scores, and use **Generate
student dashboards**. Open the class's course tree to mark topics covered.
Each student's folder contains the report and a linked offline course tree.
Files are generated locally under `output/`; class data lives in `data/`.

Setup, the course tree, assessment and score-entry controls, and key report headings
support English and Norwegian Bokmål. Some inherited help text, validation messages,
and secondary teacher screens are still English. The general
course tree has searchable topic cards, optional prerequisite links, classroom coverage, and marks.

## Test

```sh
python -m unittest discover -s tests -v
```
