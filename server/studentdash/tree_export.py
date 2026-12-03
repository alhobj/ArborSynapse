"""Teacher-reviewed adapter from saved classes to a local curriculum viewer."""
from pathlib import Path
import json
import hashlib
from html import escape
import secrets
import os
import tempfile

from flask import Blueprint, render_template, request, session
from .entry import as_workbook
from .local_tree import export_package, read_json
from .render import render_student, student_report_filename
from urllib.parse import quote
from .config import Config
from .workspace import Workspace
from .classification_export import learner_classifications, curriculum_labels, category_labels


def question_signature(question):
    fields = {k: question.get(k) for k in ('curriculum_nodes', 'curriculum_review', 'scope', 'text')}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def choices(doc, registry):
    """Only exact stable IDs are reused; broad links never become leaf evidence."""
    ids = {node['id'] for node in registry['nodes']}
    saved = doc.get('local_tree', {}).get('mapping', {})
    rows = []
    for assessment in doc['assessments']:
        for question in assessment['questions']:
            links = question.get('curriculum_nodes', [])
            candidates = list(dict.fromkeys(links))
            direct = (candidates[0] if len(candidates) == 1 and candidates[0] in ids
                      and question.get('curriculum_review', {}).get('status') == 'reviewed' else '')
            selected = saved.get(question['id'], direct)
            if question['id'] in saved and doc['local_tree'].get('signatures', {}).get(question['id']) != question_signature(question):
                selected = ''
            if selected not in ids:
                selected = ''
            rows.append(dict(question=question, assessment=assessment, selected=selected,
                             links=links, curriculum=curriculum_labels(doc, links)))
    return rows


def atomic_text(path, content):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('Linked destination files are not supported.')
    if path.is_file() and path.read_bytes() == content.encode('utf-8'):
        return
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(content)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def standalone_tree(report_url):
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Chemistree</title><link rel="stylesheet" href="tree.css">'
        f'<nav><a href="{report_url}">← Assessment report</a></nav>'
        '<div id="root"></div><script src="tree-marks.js"></script>'
        '<script src="tree.js"></script></html>'
    )


def register_tree_export(app, store, base_config):
    bp = Blueprint('tree_export', __name__)

    @bp.route('/classes/<key>/chemistree', methods=['GET', 'POST'])
    def page(key):
        session.setdefault('csrf_token', secrets.token_urlsafe(32))
        doc = store.read(key)
        curriculum_id = (doc['profile'].get('curriculum') or {}).get('id')
        if curriculum_id and curriculum_id != 'chemistry-2025':
            return render_template('entry_error.html', error='Chemistree export is available for Chemistry classes. Download the private report ZIP from your class page.'), 400
        session['entered_class'] = key
        settings = doc.get('local_tree', {})
        bundled = Path(__file__).resolve().parents[2] / 'tree' / 'local-package'
        default_viewer = str(bundled) if (bundled / 'curriculum.json').is_file() else ''
        viewer = request.form.get('viewer', default_viewer or settings.get('viewer', ''))
        destination = request.form.get('destination', '')
        student_id = request.form.get('student_id', '')
        message, error, registry, rows = '', None, None, []
        try:
            if viewer:
                registry = read_json(Path(viewer).expanduser() / 'curriculum.json')
                if registry.get('mapId') != 'chemistree' or registry.get('mapVersion') != '2.0':
                    raise ValueError('Choose a Chemistree 2.0 local-package folder.')
                rows = choices(doc, registry)
            if request.method == 'POST' and request.form.get('action') in {'save', 'export'}:
                if not registry:
                    raise ValueError('Load a built local-package folder first.')
                mapping = {r['question']['id']: request.form.get('node-' + r['question']['id'], '') for r in rows}
                ids = {n['id'] for n in registry['nodes']}
                if any(n and n not in ids for n in mapping.values()):
                    raise ValueError('Choose listed nodes only.')
                # Capture exclusions too, so a later visit never silently restores a suggestion.
                settings = dict(viewer=str(Path(viewer).expanduser().resolve()), mapping=mapping,
                                destinations=dict(settings.get('destinations', {})),
                                signatures={r['question']['id']: question_signature(r['question']) for r in rows})
                if request.form['action'] == 'export':
                    if student_id not in {s['id'] for s in doc['students']}:
                        raise ValueError('Choose one student.')
                    if not destination.strip() or not Path(destination).expanduser().is_absolute():
                        raise ValueError('Enter the full path to this student’s private local or OneDrive folder.')
                    target = Path(destination).expanduser().resolve()
                    private = store.directory.resolve()
                    if target == private or target in private.parents or private in target.parents:
                        raise ValueError('Choose a student folder outside the private class-data directory.')
                    bundle = Path(viewer).expanduser() / 'standalone'
                    try:
                        css = (bundle / 'tree.css').read_text(encoding='utf-8')
                        script = (bundle / 'tree.js').read_text(encoding='utf-8')
                    except OSError as exc:
                        raise ValueError('Rebuild the bundled viewer before exporting standalone HTML.') from exc
                    if '</script' in script.lower() or '</style' in css.lower():
                        raise ValueError('The viewer build cannot be embedded in HTML.')
                    # Render before filesystem export; it receives this learner only.
                    data = as_workbook(store.path(key))
                    config = Config(store.path(key), base_config.output / ('class-' + key))
                    state = Workspace(config.workspace).export_state()
                    classifications = learner_classifications(doc, data, student_id)
                    html = render_student(data, student_id, False, state, classification_export=classifications,
                                          tree_link=("chemistree.html", "Chemistree"))
                    # Save configuration with the same version check as score entry before exporting.
                    settings['destinations'][student_id] = str(target)
                    doc['local_tree'] = settings
                    store.save(doc, int(request.form.get('version', '0')))
                    result = export_package(data, student_id, {q: n for q, n in mapping.items() if n}, viewer, target)
                    classifications['packageId'] = read_json(target / 'package.json')['packageId']
                    atomic_text(target / 'classifications.json', json.dumps(classifications, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
                    filename = student_report_filename(data.students[student_id])
                    results = json.dumps(read_json(target / 'results.json'), ensure_ascii=True, allow_nan=False)
                    atomic_text(target / 'tree-marks.js', 'window.chemistreeResults = ' + results + ';')
                    atomic_text(target / 'tree.css', css)
                    atomic_text(target / 'tree.js', script)
                    atomic_text(target / 'chemistree.html', standalone_tree(quote(filename)))
                    atomic_text(target / filename, html)
                    # Keep the launcher stable and encode Unicode and spaces in the link.
                    report_url = quote(filename)
                    atomic_text(target / 'studentdash.html',
                                '<!doctype html><meta charset="utf-8">'
                                f'<meta http-equiv="refresh" content="0;url={report_url}">'
                                f'<a href="{report_url}">Open student report</a>')
                    atomic_text(target / 'Start ArborSynapse.cmd', '@echo off\r\nstart "" "%~dp0studentdash.html"\r\ncall "%~dp0Start.cmd"\r\n')
                    message = f'Exported one student: {len(classifications["questions"])} question parts with their saved classifications; {result["questions"]} graded parts also assigned to individual node rings. Share the student folder. Open {filename} to start.'
                else:
                    doc['local_tree'] = settings
                    store.save(doc, int(request.form.get('version', '0')))
                    message = 'Node assignments saved. Scores and existing classifications are unchanged.'
                doc = store.read(key)
                settings = doc['local_tree']
                rows = choices(doc, registry)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            error = str(exc)
            doc = store.read(key)
        return render_template('tree_export.html', doc=doc, viewer=viewer, registry=registry,
                               rows=rows, settings=settings, destination=destination, category_labels=category_labels(doc),
                               student_id=student_id, message=message, error=error), 400 if error else 200

    app.register_blueprint(bp)
