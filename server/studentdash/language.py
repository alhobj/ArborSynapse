"""Choose translated interface strings without changing saved course metadata."""
from functools import partial


def translate(language, english, bokmal):
    return bokmal if language == 'nb' else english


def translator(language):
    return partial(translate, language)
