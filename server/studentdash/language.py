"""Choose translated interface strings without changing saved course metadata."""
from functools import partial


def translate(language, english, bokmal):
    return bokmal if language == 'nb' else english


def translator(language):
    return partial(translate, language)

ERRORS_NB = {
    'Choose an LK20 subject.': 'Velg et LK20-fag.',
    'Choose topics from this course tree.': 'Velg emner fra dette fagkartet.',
    'Check the required text fields and their lengths.': 'Kontroller at de obligatoriske tekstfeltene er fylt ut, og at teksten er kort nok.',
    'Use IDs of at most 64 letters, numbers, dots, dashes or underscores.': 'Bruk ID-er på inntil 64 bokstaver, tall, punktum, bindestreker eller understreker.',
    'Include between 1 and 400 syllabus topics.': 'Ta med mellom 1 og 400 emner fra læreplanen.',
    'Each topic must have an ID, title and valid prerequisite list.': 'Hvert emne må ha en ID, en tittel og en gyldig liste over forkunnskaper.',
    'Include up to 20 classification categories.': 'Ta med inntil 20 klassifiseringskategorier.',
    'Each classification category needs a name and 1–100 values.': 'Hver kategori trenger et navn og 1–100 verdier.',
    'Classification category IDs must be unique.': 'Hver kategori må ha en unik ID.',
    'The action-verb category must refer to a configured category.': 'ID-en for handlingsverb må vise til en kategori som er satt opp.',

    'Choose points, level or text for each question.': 'Velg poeng, nivå eller tekst for hver oppgave.',
    'Clear recorded entries before changing a question’s scoring mode.': 'Tøm registrerte resultater før du endrer vurderingsformen for en oppgave.',
    'Entries were not saved. Correct the highlighted cells.': 'Resultatene ble ikke lagret. Rett de markerte cellene.',
    'Paste a complete JSON response of at most 1 MB.': 'Lim inn et fullstendig JSON-svar på maksimalt 1 MB.',
    'Include 1–200 individually scored questions.': 'Ta med 1–200 oppgaver som vurderes separat.',

    'Choose a supported grading scale.': 'Velg en gyldig karakterskala.',
    'Enter one increasing percentage per grade, or leave the field blank.': 'Skriv én stigende prosentgrense per karakter, eller la feltet stå tomt.',
    'Assessment questions still use a removed classification. Reclassify them first.': 'Vurderingsoppgaver bruker fortsatt en fjernet klassifisering. Endre klassifiseringen på oppgavene først.',
    'Assessment questions or coverage still use a removed topic. Clear those links first.': 'Et fjernet emne brukes fortsatt i vurderinger eller dekning. Fjern disse koblingene først.',
    'Paste the complete course JSON.': 'Lim inn hele JSON-objektet for faget.',
    'Use the course JSON format from the setup prompt.': 'Bruk JSON-formatet fra oppsettsprompten.',
    'Choose a grade on the class scale or leave it blank.': 'Velg en karakter på klassens skala, eller la feltet stå tomt.',
}

def translate_error(language, message):
    return ERRORS_NB.get(message, message) if language == 'nb' else message


def preferred_language(value):
    return "en" if value == "en" else "nb"
