"""Shared teacher navigation, reusing existing routes and preserving class context."""
from flask import request, session, url_for
import sqlite3

from .assessment_types import TYPES, type_options, type_label
from .entry import EntryError
from .question_levels import settings
from functools import partial
from .language import preferred_language, translate_error, translator


def register_navigation(app, store):
    @app.context_processor
    def navigation():
        if session.get('simulated_student'):
            return dict(teacher_nav=[], teacher_section='', nav_class=None, nav_levels=None, tr=translator('en'))
        key = (request.view_args or {}).get('key') or request.values.get('class_key') or session.get('entered_class')
        doc = None
        if key:
            try:
                doc = store.read(key)
            except (EntryError, sqlite3.Error, OSError, ValueError):
                pass
        course = (doc or {}).get('profile', {}).get('curriculum') or {}
        preference = session.get('language')
        language = preferred_language(preference if request.endpoint in {'entry.setup', 'entry.custom_setup'}
                                      else course.get('language') or preference)
        tr = translator(language)
        key = doc['id'] if doc else None
        if doc:
            session['entered_class'] = key
        endpoint = request.endpoint or ''
        section = 'tree' if endpoint == 'entry.course_tree' else request.args.get('section')
        if request.endpoint == 'entry.class_page' and request.method == 'POST' and request.form.get('roster'):
            section = 'classes'
        if section not in {'tree', 'home', 'assessments', 'students', 'curriculum', 'settings'}:
            if endpoint.startswith('portability.'):
                section = 'settings'
            elif endpoint == 'entry.curriculum_review':
                section = 'curriculum'
            elif endpoint in {'entry.classes', 'entry.class_page', 'entry.legacy'}:
                section = 'classes'
            elif endpoint.startswith('assessment_import.') or endpoint in {'entry.edit', 'entry.scores', 'entry.confidence_correction', 'entry.learning_workspace'} or endpoint.startswith('exit_tickets.'):
                section = 'assessments'
            elif endpoint == 'index':
                section = 'home'
            else:
                section = 'students'
        fallback = url_for('entry.classes')
        links = [
            ('tree', tr('Course map', 'Fagtre'), url_for('entry.course_tree', key=key)
             if key and course.get('id') == 'custom-course' else fallback),
            ('classes', tr('My classes', 'Mine klasser'), fallback),
            ('home', tr('Class overview', 'Klasseoversikt'), url_for('index', class_key=key, section='home') if key else fallback),
            ('assessments', tr('Assessments', 'Vurderinger'), url_for('entry.class_page', key=key, section='assessments') if key else fallback),
            ('students', tr('Students', 'Elever'), url_for('index', class_key=key or '', section='students')),
            ('curriculum', tr('Curriculum', 'Læreplan'), url_for('entry.curriculum_review', key=key) if key else fallback),
            ('settings', tr('Settings', 'Innstillinger'), url_for('portability.transfer', class_key=key or '')),
        ]
        kinds = (a.get('assessment_type', 'assessment') for a in (doc or {}).get('assessments', []))
        return dict(assessment_options=type_options([*TYPES, *kinds], tr), type_label=type_label, language=language, local_error=partial(translate_error, language), tr=tr, teacher_nav=links, teacher_section=section, nav_class=doc,
                    nav_levels=settings(doc) if doc else None,
                    nav_has_classes=bool(doc or store.list()))
