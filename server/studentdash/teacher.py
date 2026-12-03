import os
"""Private local teacher controls; no network integration or authentication."""
import secrets
import json
import hashlib
from datetime import date
from pathlib import Path
import sqlite3

from flask import Flask, abort, redirect, render_template, request, send_from_directory, session, url_for

from .config import ROOT, Config
from .excel import WorkbookError, read_workbook
from .render import dashboard_filenames, generate_dashboards, render_student
from .overview import build_overview, curriculum_groups
from .workspace import Workspace, WorkspaceError
from .freshness import stale_reasons
from .exit_routes import register_exit_routes, STUDENT_ENDPOINTS
from .entry_routes import register_entry_routes
from .portability_routes import register_portability_routes


def create_app(config=None):
    config = config or Config.from_env()
    app = Flask(__name__, template_folder=str(ROOT / 'templates'), static_folder=None)
    app.secret_key = secrets.token_hex(32)
    active_config = register_entry_routes(app, config)
    register_portability_routes(app, active_config, config)

    def workspace():
        return Workspace(active_config().workspace)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', MAX_CONTENT_LENGTH=2097152)

    @app.before_request
    def local_host_only():
        if request.endpoint == 'portability.transfer':
            request.max_content_length = 100 * 1024 * 1024
        if request.endpoint == 'assessment_import.upload':
            request.max_content_length = 21 * 1024 * 1024
        # Reject foreign Host headers (including DNS-rebinding requests).
        allowed_hosts = {'127.0.0.1', 'localhost'}
        if os.environ.get('ARBOR_DEMO') == '1':
            allowed_hosts.update(h.strip().lower() for h in os.environ.get('ARBOR_TEST_HOSTS', 'atlas').split(',') if h.strip())
        if request.host.split(':', 1)[0].lower() not in allowed_hosts:
            abort(400)
        if active_config().workbook.suffix == '.sdclass' and ((request.endpoint or '').startswith('exit_tickets.') or request.endpoint in {'entry.learning_workspace', 'record_attempt', 'practice_asset'}):
            abort(404, description='This interaction is retired. Use assessment imports and student results.')
        if session.get('simulated_student'):
            if request.endpoint not in STUDENT_ENDPOINTS | {'exit_tickets.simulate_teacher', 'practice_asset'}:
                abort(403, description='Return to teacher simulation before opening teacher-only pages.')
        elif request.endpoint in STUDENT_ENDPOINTS:
            abort(403, description='Choose a fictional student from the teacher Exit Tickets area first.')
        if request.method == 'POST':
            token = session.get('csrf_token', '')
            if not token or not secrets.compare_digest(token, request.form.get('csrf_token', '')):
                abort(400, description='Invalid form token. Reload the teacher page and retry.')

    @app.get('/practice/<path:filename>')
    @app.get('/preview/resources/<path:filename>')
    def practice_asset(filename):
        from pathlib import Path
        root = (ROOT / 'resources').resolve()
        target = (root / filename).resolve()
        if not target.is_relative_to(root) or target.suffix not in {'.html', '.css', '.js', '.json'}:
            abort(404)
        return send_from_directory(root, filename)

    @app.errorhandler(413)
    def upload_too_large(error):
        return render_template('entry_error.html', error='The upload is too large. Use a PDF/DOCX of at most 20 MB or a shorter review form.'), 413

    @app.errorhandler(WorkspaceError)
    @app.errorhandler(WorkbookError)
    def invalid_workspace(error):
        return render_template('error.html', error=str(error)), 400

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        return render_template('error.html', error='The local teacher workspace could not be read or saved. Check file access and retry.'), 503

    @app.after_request
    def private_response(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    def status_page(error=None, status=200):
        data = None
        try:
            data = read_workbook(active_config().workbook)
        except WorkbookError as exc:
            error = str(exc)
        session.setdefault('csrf_token', secrets.token_urlsafe(32))
        filenames = dashboard_filenames(data, active_config().output) if data else {}
        names = [name for name in filenames.values() if (active_config().output / name).is_file()]
        message = session.pop('generation_message', None)
        generation = None
        stale = False
        reasons = []
        try:
            generation = json.loads((active_config().output / 'generation.json').read_text(encoding='utf-8'))
            if not isinstance(generation, dict):
                generation = None
            elif data:
                reasons = stale_reasons(active_config(), generation)
                stale = bool(reasons)
        except (OSError, ValueError):
            pass
        groups = {}
        for warning in data.warnings if data else []:
            group = ('Summary reconciliation' if warning.startswith('Reconciliation') else
                     'Question metadata' if warning.startswith(('Questions', 'Assessment ')) else
                     'Workbook and assessment totals')
            groups.setdefault(group, []).append(warning)
        from .assessment_types import TYPES, filtered
        overview_types = list(TYPES) + ([a.assessment_type for a in data.assessments.values()] if data else [])
        all_assessment_ids = set(data.assessments) if data else set()
        kind = request.args.get('assessment_type', '')
        try:
            data = filtered(data, kind) if data else data
        except ValueError:
            abort(400, description='Unknown assessment type.')
        assessment_id = request.args.get('assessment', '')
        if kind and assessment_id in all_assessment_ids and assessment_id not in data.assessments:
            assessment_id = ''
        class_name = request.args.get('class_name', '')
        classes = sorted({s.class_name for s in data.students.values() if s.class_name}) if data else []
        if data and ((assessment_id and assessment_id not in data.assessments)
                     or (class_name and class_name not in classes)):
            abort(400, description='Unknown assessment or class filter.')
        learners, items = build_overview(data, assessment_id, class_name) if data else ([], [])
        recorded_pages = generation.get('pages', {}) if generation else {}
        if not isinstance(recorded_pages, dict):
            recorded_pages = {}
        snapshots_to_refresh = []
        for sid in data.students if data else []:
            name = filenames[sid]
            needs_refresh = stale or not generation or name not in names
            if not needs_refresh:
                expected = recorded_pages.get(name)
                try:
                    needs_refresh = not expected or hashlib.sha256((active_config().output / name).read_bytes()).hexdigest() != expected
                except OSError:
                    needs_refresh = True
            if needs_refresh:
                snapshots_to_refresh.append(name)
        return render_template('teacher.html', overview_types=dict.fromkeys(overview_types), managed=active_config().workbook.suffix == '.sdclass', workbook_name=active_config().workbook.name, data=data,
                               error=error, names=names, filenames=filenames, message=message, warning_groups=groups,
                               generation=generation, stale=stale, learners=learners, items=items, review_groups=curriculum_groups(data, items) if data else [],
                               stale_reasons=reasons, snapshots_to_refresh=snapshots_to_refresh,
                               classes=classes, selected_class=class_name, selected_assessment=assessment_id), status

    @app.get('/welcome')
    def welcome():
        return render_template('welcome.html')

    @app.get('/')
    def index():
        from .entry import ClassStore
        store = ClassStore(config.workbook.parent / 'entered_classes')
        if not request.args and not request.values.get('class_key'):
            return redirect(url_for('entry.classes' if store.list() else 'welcome'))
        if not (request.args.get('class_key') or session.get('entered_class')) and not config.workbook.exists():
            return redirect(url_for('entry.classes'))
        return status_page()

    @app.post('/generate')
    def generate():
        try:
            config_for_export = active_config()
            data, names = generate_dashboards(config_for_export, include_examples=request.form.get('include_examples') == 'on')
            message = f'Generated {len(names)} student dashboards successfully.'
            if data.learning_settings.get('class_based') and (data.curriculum or {}).get('id') == 'chemistry-2025':
                from .entry import read_document
                from .local_tree import read_json
                from .tree_export import choices
                registry = read_json(ROOT.parent / 'tree/local-package/curriculum.json')
                doc = read_document(config_for_export.workbook)
                mapped = {row['question']['id'] for row in choices(doc, registry) if row['selected']}
                eligible = {row.question_id for row in data.question_results if row.status == 'graded'}
                count = len(mapped & eligible)
                if count:
                    message += f' Chemistree includes {count} of {len(eligible)} graded question parts with exact node assignments.'
                else:
                    message += (' Chemistree has no graded question parts with exact node assignments. '
                                'Open Review Chemistree question mappings from the class page, assign nodes, '
                                'click Save optional node assignments, then generate again.')
        except (WorkbookError, OSError) as exc:
            return status_page(f'Generation failed: {exc}', 400)
        session['generation_message'] = message
        return redirect(url_for('index'), code=303)

    def learner_data(sid, aid=None):
        data = read_workbook(active_config().workbook)
        if sid not in data.students:
            abort(404)
        aids = {a for a, s in data.memberships if s == sid}
        aids.update(r.assessment_id for r in data.results if r.student_id == sid)
        if aid is not None and aid not in aids:
            abort(404)
        return data, sorted(aids, key=lambda a: (data.assessments[a].date, a))

    def form_version():
        try:
            return int(request.form['version'])
        except (ValueError, KeyError):
            raise WorkspaceError('Missing draft version. Reload the editor and retry.') from None

    @app.get('/feedback/<sid>')
    def feedback_editor(sid):
        data, aids = learner_data(sid)
        aid = request.args.get('assessment') or (aids[-1] if aids else None)
        if aid is not None and aid not in aids:
            abort(404)
        session.setdefault('csrf_token', secrets.token_urlsafe(32))
        record = workspace().feedback(sid, aid) if aid else None
        questions = [(data.questions[r.question_id], r.score) for r in data.question_results
                     if (r.student_id, r.assessment_id, r.status) == (sid, aid, 'graded')]
        from .analytics import build_dashboard
        view = build_dashboard(data, sid, False, aid, workspace().export_state())
        return render_template('feedback.html', learner=data.students[sid], data=data, aids=aids, aid=aid,
                               record=record, questions=questions, attempts=view.attempts,
                               today=date.today().isoformat(), message=session.pop('generation_message', None))

    @app.post('/feedback/<sid>/<aid>/draft')
    def save_draft(sid, aid):
        learner_data(sid, aid)
        workspace().save_draft(sid, aid, request.form.get('comment', ''), request.form.get('tasks', ''), form_version())
        session['generation_message'] = 'Draft saved. Preview it before publishing. Existing student snapshots are unchanged.'
        return redirect(url_for('feedback_editor', sid=sid, assessment=aid), code=303)

    @app.get('/feedback/<sid>/<aid>/preview')
    def feedback_preview(sid, aid):
        data, _ = learner_data(sid, aid)
        session.setdefault('csrf_token', secrets.token_urlsafe(32))
        record = workspace().feedback(sid, aid)
        state = workspace().export_state()
        state['feedback'] = [r for r in state['feedback'] if (r['student'], r['assessment']) != (sid, aid)]
        state['feedback'].append(dict(student=sid, assessment=aid, comment=record['comment'], tasks=record['tasks']))
        return render_student(data, sid, False, state, draft_preview=True, draft_record=record,
                              draft_assessment=data.assessments[aid].name,
                              publish_url=url_for('publish_feedback', sid=sid, aid=aid),
                              editor_url=url_for('feedback_editor', sid=sid, assessment=aid),
                              csrf_token=session['csrf_token'])

    @app.post('/feedback/<sid>/<aid>/publish')
    def publish_feedback(sid, aid):
        learner_data(sid, aid)
        workspace().publish(sid, aid, form_version())
        session['generation_message'] = 'Feedback published locally. Generate student dashboards to include it in the snapshots.'
        return redirect(url_for('feedback_editor', sid=sid, assessment=aid), code=303)

    @app.post('/feedback/<sid>/<aid>/attempts')
    def record_attempt(sid, aid):
        data, _ = learner_data(sid, aid)
        workspace().add_attempt(data, sid, aid, request.form.get('question', ''), request.form.get('day', ''),
                              request.form.get('score', ''), request.form.get('note', ''))
        session['generation_message'] = 'Revision attempt recorded. Original marks are unchanged. Regenerate snapshots to show the attempt.'
        return redirect(url_for('feedback_editor', sid=sid, assessment=aid), code=303)

    @app.get('/preview/<path:filename>')
    def preview(filename):
        try:
            data = read_workbook(active_config().workbook)
        except WorkbookError:
            abort(404)
        reports = set(dashboard_filenames(data, active_config().output).values())
        tree_files = {'mathtree.html', 'math-marks.js', 'completed-nodes.js', 'math-syllabus.js', 'syllabus-graph.js',
                      'syllabus-graph.css', 'skills-practice.css', 'learning.css', 'math-theme.css'}
        curriculum_id = (data.curriculum or {}).get('id')
        if curriculum_id == 'chemistry-2025':
            tree_files = {'chemistree.html', 'tree-marks.js', 'tree.js', 'tree.css'}
        if curriculum_id == 'custom-course':
            tree_files = {'course-tree.html'}
        requested = Path(filename)
        allowed_tree = (curriculum_id in {'math-ai-sl-2021', 'chemistry-2025', 'custom-course'}
                        and requested.name in tree_files
                        and requested.parent in {Path(report).parent for report in reports})
        if filename not in reports and not allowed_tree:
            abort(404)
        return send_from_directory(active_config().output, filename)

    register_exit_routes(app, active_config)
    return app
