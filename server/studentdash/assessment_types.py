"""Additive assessment types and non-mutating reporting filters."""
from copy import deepcopy

# Stable keys keep saved assessments independent of the interface language.
TYPES = {
    'assessment': ('Assessment', 'Vurdering'),
    'exit_ticket': ('Exit ticket', 'Utgangsbillett'),
    'test': ('Test', 'Prøve'),
    'subject_dialogue': ('Subject conversation', 'Fagsamtale'),
    'presentation': ('Presentation', 'Presentasjon'),
    'oral_exam': ('Oral examination', 'Muntlig høring'),
    'homework': ('Homework', 'Lekse'),
    'lab_report': ('Lab report', 'Labrapport'),
    'practical': ('Practical assessment', 'Praktisk vurdering'),
    'project': ('Project', 'Prosjekt'),
    'submission': ('Written assignment', 'Innlevering'),
}


def type_key(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80 or not value.strip().isprintable():
        raise ValueError('Enter an assessment type of 1 to 80 characters.')
    value = value.strip()
    for key, labels in TYPES.items():
        if value.casefold() in (key, *(label.casefold() for label in labels)):
            return key
    return value


def type_label(key, tr):
    return tr(*TYPES[key]) if key in TYPES else key


def type_options(keys, tr):
    return {key: type_label(key, tr) for key in dict.fromkeys(keys)}


def filtered(data, kind=''):
    if not kind:
        return data
    if kind not in TYPES and not any(a.assessment_type == kind for a in data.assessments.values()):
        raise ValueError('Choose a configured assessment type.')
    result = deepcopy(data)
    result.assessments = {k: a for k, a in data.assessments.items() if a.assessment_type == kind}
    result.questions = {k: q for k, q in data.questions.items() if q.assessment_id in result.assessments}
    result.results = [r for r in data.results if r.assessment_id in result.assessments]
    result.question_results = [r for r in data.question_results if r.assessment_id in result.assessments]
    result.memberships = {k: v for k, v in data.memberships.items() if k[0] in result.assessments}
    result.exit_tickets = [t for t in data.exit_tickets if t.assessment_id in result.assessments]
    result.question_tags = [t for t in data.question_tags if t.question_id in result.questions]
    result.assessment_confidence = {k: v for k, v in data.assessment_confidence.items() if k in result.assessments}
    result.question_curriculum = {k: v for k, v in data.question_curriculum.items() if k in result.questions}
    return result
