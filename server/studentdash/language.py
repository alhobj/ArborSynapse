"""Choose translated interface strings without changing saved course metadata."""
from functools import partial


def translate(language, english, bokmal):
    return bokmal if language == 'nb' else english


def translator(language):
    return partial(translate, language)

ERRORS_NB = {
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
