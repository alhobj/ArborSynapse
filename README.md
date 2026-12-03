# ArborSynapse

ArborSynapse er et lokalt lærer­verktøy som kobler læreplan, vurderingsoppgaver og elevresultater. Hver elev kan få sin egen vurderingsrapport og et fagtre som viser hvilke oppgaver resultatene bygger på.

## Slik åpner du ArborSynapse

1. Last ned [ArborSynapse som ZIP](https://github.com/alhobj/ArborSynapse/archive/refs/heads/main.zip) og pakk ut hele mappen.
2. Dobbeltklikk på **ArborSynapse.cmd** på Windows eller **ArborSynapse.app** på Mac. La programfilen ligge i prosjektmappen.
3. ArborSynapse klargjør nødvendige pakker ved første oppstart og åpner nettleseren. Lukk ledetekstvinduet på Windows, eller velg **Avslutt** i appen på Mac, for å stoppe ArborSynapse.

Hvis oppstarten melder at Python mangler, installer [Python 3.10 eller nyere](https://www.python.org/downloads/) og åpne programmet igjen. På Mac trenger du Python med Tk, som følger med installasjonsprogrammet fra python.org. Mac-appen er usignert.

### Få hjelp av din valgte KI

Kopier prompten nedenfor, eller bruk **Kopier KI-prompt** på forsiden.

```text
Jeg er lærer og vil bruke ArborSynapse fra første oppstart til hver elev har en delt mappe jeg kan oppdatere. Jeg bruker versjonen på https://github.com/alhobj/ArborSynapse.

Spør først om jeg bruker Windows, macOS eller Linux, om programmet kjører, og hvilket steg jeg trenger hjelp med. Gi meg ett steg om gangen. Bruk de norske menynavnene, forklar hva jeg skal se når steget er fullført, og vent på svaret mitt.

Hvis programmet allerede kjører, fortsett fra steget jeg er på. Hvis jeg trenger hjelp med oppstart, vis hvordan jeg pakker ut hele ZIP-mappen og dobbeltklikker på ArborSynapse.cmd på Windows eller ArborSynapse.app på Mac. ArborSynapse klargjør det som trengs og åpner nettleseren. På Windows må ledetekstvinduet stå åpent mens jeg bruker programmet. Hvis oppstarten stopper, spør hva feilmeldingen sier. Ved manglende Python trenger jeg versjon 3.10 eller nyere, med Tk på Mac.

Veiled meg deretter gjennom et lite eksempel med et fagtre, en klasse med to fiktive elever og én vurdering. Forklar hvordan jeg kan importere oppgavene med vurderingsprompten, kontrollere emnekoblingene, registrere resultater, bruke «Vis elevresultater» i lærerens fagtre og legge inn forslag til øving.

Hjelp meg å generere elevrapportene, finne elevmappene og kontrollere hva hver elev ser. Spør hvor jeg vil dele mappene, og vis hvordan jeg gir hver elev tilgang til sin egen mappe. Avslutt med å vise hvordan jeg kan oppdatere rapportene i de samme mappene og legge ved egen tekst eller bilder. Bruk fiktive navn, besvarelser og resultater i samtalen.
```

## Velg et fagtre og opprett en klasse

Velg et publisert fagtre fra AI Skill Trees i fagoppsettet. Appen henter katalogen og det valgte treet over nett. Oppgi klassenavn, karakterskala og elevliste. Ved utprøving bruker du fiktive navn.

## Prøv en vurdering og lag en elevrapport

1. Velg **Importer vurdering** i klassen. Kopier prompten til KI-verktøyet sammen med oppgavene. Lim inn svaret i programmet og kontroller forslagene til emner og klassifiseringer.
2. Velg **poeng**, **lav/middels/høy** eller **teksttilbakemelding** per oppgave. Registrer resultatene i programmet.
3. Merk emnene dere har gått gjennom i fagtreet. Velg **Vis elevresultater** for å se klassens samlede poeng per emne. Åpne **Klasseoversikt** og trykk **Generer elevrapporter**. Du finner én mappe per elev i `output/`, med vurderingsrapport og fagtre som kan åpnes uten nett.

Send læreplan og oppgaver til KI-verktøyet. Hold elevnavn, elevbesvarelser og resultater utenfor KI-samtalen. Klassedata lagres lokalt i `data/`.

Deler av eldre visninger kan fortsatt ha engelsk tekst.
