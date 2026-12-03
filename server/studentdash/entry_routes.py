"""Teacher-only class setup, assessment editing and score entry."""
from datetime import date, datetime, timezone
import json
import secrets

from flask import abort, Blueprint, redirect, render_template, request, session, url_for

from .config import Config, ROOT
from .local_tree import read_json
from .render import load_hodder_graph, safe_export_label
from .curriculum import evidence_by_node, catalog, selected_curriculum, node_index, next_steps
from .entry import as_workbook
from .entry import ClassStore, EntryError, assessment, save_assessment, save_scores, score_rows, summary_label
from .import_routes import register_import_routes
from .learning import intervention_rows, save_learning_plan
from .teacher_navigation import register_navigation
from .question_levels import settings as level_settings
from .curriculum_tree import tree, selection


def register_entry_routes(app, base_config):
    bp = Blueprint('entry', __name__)
    store = ClassStore(base_config.workbook.parent / 'entered_classes')
    register_navigation(app, store)
    register_import_routes(app, store)
    from .tree_export import register_tree_export
    register_tree_export(app, store, base_config)

    def active_config():
        key = request.values.get('class_key', session.get('entered_class'))
        if not key:
            return base_config
        source = store.path(key)
        doc = store.read(key)
        label = safe_export_label(doc['name'], 'Class')
        folder = base_config.output / label
        # Reuse the class's existing output directory even if its label changed.
        if base_config.output.is_dir():
            for candidate in sorted(base_config.output.iterdir(), key=lambda path: (path != folder, path.name)):
                if not candidate.is_dir() or candidate.is_symlink():
                    continue
                try:
                    owner = json.loads((candidate / 'generation.json').read_text(encoding='utf-8')).get('class_id')
                except (OSError, ValueError, AttributeError):
                    continue
                if owner == key:
                    return Config(source, candidate)
        duplicate = any(other['id'] != key and
                        safe_export_label(other['name'], 'Class').casefold() == label.casefold()
                        for other in store.list())
        if duplicate:
            return Config(source, base_config.output / f'{label} [{key}]')
        if folder.exists():
            try:
                owner = json.loads((folder / 'generation.json').read_text(encoding='utf-8')).get('class_id')
            except (OSError, ValueError, AttributeError):
                owner = None
            if owner != key:
                folder = base_config.output / f'{label} [{key}]'
        return Config(source, folder)

    @app.url_defaults
    def keep_class_context(endpoint, values):
        if endpoint in {'index', 'generate', 'feedback_editor', 'feedback_preview', 'save_draft',
                        'publish_feedback', 'record_attempt', 'preview', 'portability.transfer', 'portability.download'}:
            values.setdefault('class_key', request.values.get('class_key', session.get('entered_class', '')))

    def version():
        try:
            return int(request.form['version'])
        except (ValueError, KeyError):
            raise EntryError('Reload this page before saving; its version is missing.') from None

    def payload():
        try:
            return json.loads(request.form.get('payload', ''))
        except ValueError:
            raise EntryError('The form could not be read. Keep this page open and retry.') from None

    @bp.before_request
    def token():
        session.setdefault('csrf_token', secrets.token_urlsafe(32))

    @bp.errorhandler(EntryError)
    def invalid(error):
        return render_template('entry_error.html', error=str(error)), 400

    @bp.route('/classes', methods=['GET', 'POST'])
    def classes():
        if request.method == 'POST':
            return redirect(url_for('entry.setup'), code=303)
        return render_template('classes.html', classes=store.list(), curricula=[], error=None)

    @bp.post('/classes/demo')
    def demo_class():
        from .course_setup import COURSE_SCHEMA, parse_course
        profile = parse_course(json.dumps(dict(schema=COURSE_SCHEMA, nodes=[
            dict(id='percent', title='Prosentvis endring'),
            dict(id='growth', title='Vekstfaktor', prerequisites=['percent']),
        ], categories=[dict(id='verb', name='Handlingsverb', values=['Beregn', 'Forklar'])],
            action_verb_category='verb')), 'Matematikkdemo', '', 'nb')
        profile['grade_scale'] = 6
        doc = store.create('Matematikkdemo (fiktiv)', 'Eksempelelev A\nEksempelelev B', profile)
        key = doc['id']
        for title, topic, day in [('Prosent', 'percent', '2026-09-01'), ('Vekstfaktor', 'growth', '2026-09-15')]:
            doc = store.read(key)
            aid = save_assessment(store, key, None, dict(
                name=title, date=day, participants=[s['id'] for s in doc['students']], questions=[
                    dict(number='1', marks=2, tags={'verb': ['Beregn']}, curriculum_nodes=[topic]),
                    dict(number='2', marks=2, tags={'verb': ['Forklar']}, curriculum_nodes=[topic]),
                ]), doc['version'])
            save_scores(store, key, aid, [['2', '0'], ['1', '2']], store.read(key)['version'])
        session['entered_class'] = key
        return redirect(url_for('entry.class_page', key=key), code=303)

    @bp.route('/setup', methods=['GET', 'POST'])
    def setup():
        from .aiskilltrees import catalogue, load_profile
        from .language import preferred_language
        language = preferred_language(session.get('language'))
        session['language'] = language
        error, choices, preview = None, {}, None
        try:
            choices = catalogue()
            if request.method == 'POST':
                profile = load_profile(request.form.get('tree'), language)
                if request.form.get('action') == 'preview':
                    from .course_setup import course_nodes
                    return render_template('aiskilltrees_setup.html', choices=choices, error=None,
                                           preview=course_nodes(profile['curriculum']))
                scale = request.form.get('grade_scale')
                if scale not in {'0', '6', '7'}:
                    raise EntryError('Velg en gyldig karakterskala.')
                profile['grade_scale'] = int(scale)
                first_class = not store.list()
                doc = store.create(request.form.get('name', ''), request.form.get('roster', ''), profile)
                session['entered_class'] = doc['id']
                if first_class:
                    return redirect(url_for('index', class_key=doc['id'], section='home'), code=303)
                return redirect(url_for('entry.class_page', key=doc['id']), code=303)
        except OSError:
            error = 'Kunne ikke hente data fra AI Skill Trees. Prøv igjen.'
        except ValueError as exc:
            error = str(exc)
        return render_template('aiskilltrees_setup.html', choices=choices, error=error), 400 if error else 200

    @bp.route('/setup/custom', methods=['GET', 'POST'])
    def custom_setup():
        from .course_setup import course_nodes, parse_course, syllabus_prompt
        from .language import preferred_language, translate_error
        language = preferred_language(request.values.get('language', session.get('language')))
        session['language'] = language
        values = {name: request.form.get(name, '') for name in ('subject', 'book', 'guidance', 'raw', 'name', 'roster')}
        values['grade_scale'] = request.form.get('grade_scale', '7')
        action = request.form.get('action')
        profile, error = None, None
        if action in {'review', 'create'}:
            try:
                profile = parse_course(values['raw'], values['subject'], values['book'], language)
                if action == 'create':
                    if values['grade_scale'] not in {'0', '6', '7'}:
                        raise EntryError('Choose a supported grading scale.')
                    profile['grade_scale'] = int(values['grade_scale'])
                    first_class = not store.list()
                    doc = store.create(values['name'], values['roster'], profile)
                    session['entered_class'] = doc['id']
                    if first_class:
                        return redirect(url_for('index', class_key=doc['id'], section='home'), code=303)
                    return redirect(url_for('entry.class_page', key=doc['id']), code=303)
            except (ValueError, EntryError) as exc:
                error = str(exc)
        return render_template('course_setup.html', language=language, values=values, profile=profile, error=translate_error(language, error),
                               nodes=course_nodes(profile['curriculum']) if profile else [],
                               prompt=syllabus_prompt(values['subject'], values['book'], values['guidance'], language)
                               if values['subject'] else ''), 400 if error else 200


    @bp.route('/classes/<key>/course-settings', methods=['GET', 'POST'])
    def course_settings(key):
        from .course_setup import editable_course, parse_course, check_course_update
        from .lk20_presets import PRESETS, add_classifications
        from .language import translate_error
        doc = store.read(key)
        profile = doc['profile']
        curriculum = profile.get('curriculum') or {}
        if curriculum.get('id') != 'custom-course':
            abort(404)
        raw = json.dumps(editable_course(profile), ensure_ascii=False, indent=2)
        error, tree_update = None, None
        if request.method == 'POST':
            raw = request.form.get('raw', raw)
            try:
                action = request.form.get('action')
                source = curriculum.get('external_source', {})
                if action in {'check_tree', 'update_tree'} and source:
                    from .aiskilltrees import load_profile
                    from urllib.parse import urlsplit
                    slug = source.get('slug') or urlsplit(source['url']).path.rstrip('/').rsplit('/', 1)[-1]
                    new_tree = load_profile(slug, curriculum['language'])['curriculum']
                    old_nodes, new_nodes = node_index(curriculum), node_index(new_tree)
                    tree_update = dict(
                        revision=new_tree['external_source']['revision'],
                        added=[new_nodes[k]['label'] for k in new_nodes.keys() - old_nodes.keys()],
                        removed=[old_nodes[k]['label'] for k in old_nodes.keys() - new_nodes.keys()],
                        changed=[new_nodes[k]['label'] for k in new_nodes.keys() & old_nodes.keys()
                                 if old_nodes[k] != new_nodes[k]],
                    )
                    if action == 'update_tree':
                        if request.form.get('revision') != tree_update['revision']:
                            raise EntryError('Kilden er endret. Kontroller endringene på nytt.')
                        check_course_update(doc, dict(profile, curriculum=new_tree))
                        doc['profile']['curriculum'] = new_tree
                        store.save(doc, version())
                        return redirect(url_for('entry.course_settings', key=key, saved=1), code=303)
                    return render_template('course_settings.html', doc=doc, raw=raw, presets=PRESETS,
                                           tree_update=tree_update)
                if action == 'reuse':
                    if not curriculum.get('external_source'):
                        return redirect(url_for('entry.setup'), code=303)
                    new = store.create(request.form.get('name', ''), request.form.get('roster', ''), profile)
                    session['entered_class'] = new['id']
                    return redirect(url_for('entry.class_page', key=new['id']), code=303)
                if request.form.get('action') == 'add_lk20':
                    preset = request.form.get('preset')
                    if preset not in PRESETS:
                        raise EntryError('Choose an LK20 subject.')
                    configured = add_classifications(editable_course(profile), preset)
                    updated = parse_course(json.dumps(configured), curriculum['label'],
                                           curriculum.get('textbook', ''), curriculum['language'])
                    doc['profile'] = dict(profile, categories=updated['categories'],
                                          category_options=dict(updated['category_options'],
                                                                **profile.get('category_options', {})))
                    store.save(doc, version())
                    return redirect(url_for('entry.course_settings', key=key, saved=1), code=303)
                updated = parse_course(raw, curriculum['label'], curriculum.get('textbook', ''), curriculum['language'])
                if curriculum.get('external_source'):
                    if editable_course(updated)['nodes'] != editable_course(profile)['nodes']:
                        raise EntryError('Fagtreet kommer fra AI Skill Trees og kan ikke endres her.')
                    updated['curriculum'] = curriculum
                check_course_update(doc, updated)
                scale = request.form.get('grade_scale', '7')
                if scale not in {'0', '6', '7'}:
                    raise EntryError('Choose a supported grading scale.')
                limits = request.form.get('grade_boundaries', '').split()
                boundaries = [float(value.replace(',', '.')) for value in limits]
                if boundaries and (len(boundaries) != int(scale) or
                                    any(not 0 <= value <= 100 for value in boundaries) or
                                    any(a >= b for a, b in zip(boundaries, boundaries[1:]))):
                    raise EntryError('Enter one increasing percentage per grade, or leave the field blank.')
                doc['profile'] = dict(profile, **updated, grade_scale=int(scale), grade_boundaries=boundaries)
                store.save(doc, version())
                return redirect(url_for('entry.course_settings', key=key, saved=1), code=303)
            except OSError:
                error = 'Kunne ikke hente fagtreet fra AI Skill Trees.'
            except (ValueError, EntryError) as exc:
                error = str(exc)
        return render_template('course_settings.html', doc=doc, raw=raw, presets=PRESETS, error=translate_error(curriculum['language'], error),
                               saved=request.args.get('saved') == '1'), 400 if error else 200

    @bp.route('/classes/<key>/course-tree', methods=['GET', 'POST'])
    def course_tree(key):
        from .course_setup import course_nodes
        doc = store.read(key)
        curriculum = doc['profile'].get('curriculum') or {}
        if curriculum.get('id') != 'custom-course':
            abort(404)
        if request.method == 'POST':
            allowed = node_index(curriculum)
            if request.form.get('action') == 'practice':
                node = request.form.get('node')
                if node not in allowed:
                    raise EntryError('Velg et emne fra fagtreet.')
                practice = doc.setdefault('learning', {}).setdefault('course_practice', {})
                note = '' if request.form.get('delete_practice') else request.form.get('practice', '').strip()
                if len(note) > 1500:
                    raise EntryError('Øvingsteksten kan være på maksimalt 1500 tegn.')
                if note:
                    practice[node] = note
                else:
                    practice.pop(node, None)
                store.save(doc, version())
                return redirect(url_for('entry.course_tree', key=key, saved=1, topic=node), code=303)
            selected = set(request.form.getlist('covered'))
            if selected - allowed.keys():
                raise EntryError('Choose topics from this course tree.')
            doc.setdefault('learning', {})['covered_course_topics'] = [key for key in allowed if key in selected]
            store.save(doc, version())
            return redirect(url_for('entry.course_tree', key=key, saved=1), code=303)
        return render_template('course_tree.html', curriculum=curriculum, nodes=course_nodes(curriculum),
                               back=url_for('entry.class_page', key=key),
                               evidence=evidence_by_node(as_workbook(store.path(key)), sid=None), questions={},
                               covered=doc.get('learning', {}).get('covered_course_topics', []),
                               practice=doc.get('learning', {}).get('course_practice', {}),
                               editor=True, csrf_token=session['csrf_token'], version=doc['version'],
                               saved=request.args.get('saved') == '1',
                               node_labels={node['id']: node['label'] for node in curriculum['nodes']})

    @bp.post('/classes/legacy')
    def legacy():
        session.pop('entered_class', None)
        return redirect(url_for('index'), code=303)

    @bp.route('/classes/<key>', methods=['GET', 'POST'])
    def class_page(key):
        doc = store.read(key)
        session['entered_class'] = key
        is_math = (doc['profile'].get('curriculum') or {}).get('id') == 'math-ai-sl-2021'
        math_topics = [
            dict(node, chapter=int(node['code'][:-1])) for node in load_hodder_graph()['nodes']
        ] if is_math else []
        is_chemistry = (doc['profile'].get('curriculum') or {}).get('id') == 'chemistry-2025'
        chemistry_topics = []
        if is_chemistry:
            registry = ROOT.parent / 'tree/local-package/curriculum.json'
            if registry.is_file():
                for node in read_json(registry)['nodes']:
                    kind, number = node['code'].split()
                    major, section, statement = map(int, number.split('.'))
                    chemistry_topics.append(dict(node, chapter=f'{kind} {major}',
                        section=f'{kind[0]}{major}.{section}', order=(kind != 'Structure', major, section, statement)))
                chemistry_topics.sort(key=lambda node: node['order'])
        error = None
        if request.method == 'POST':
            try:
                if request.form.get('action') == 'math_coverage':
                    if not is_math:
                        abort(404)
                    covered = set(request.form.getlist('covered'))
                    allowed = [node['id'] for node in math_topics]
                    if covered.difference(allowed):
                        raise EntryError('Choose topics from this class’s Mathtree.')
                    doc.setdefault('learning', {})['covered_math_topics'] = [
                        code for code in allowed if code in covered
                    ]
                    store.save(doc, version())
                    session['coverage_message'] = 'Mathtree coverage saved.'
                    return redirect(url_for('entry.class_page', key=key, _anchor='mathtree-coverage'), code=303)
                if request.form.get('action') == 'chemistry_coverage':
                    if not is_chemistry or not chemistry_topics:
                        abort(404)
                    covered = set(request.form.getlist('covered'))
                    allowed = [node['id'] for node in chemistry_topics]
                    if covered.difference(allowed):
                        raise EntryError('Choose topics from this class’s Chemistree.')
                    doc.setdefault('learning', {})['covered_chemistry_topics'] = [
                        node_id for node_id in allowed if node_id in covered
                    ]
                    store.save(doc, version())
                    session['coverage_message'] = 'Chemistree coverage saved.'
                    return redirect(url_for('entry.class_page', key=key, _anchor='chemistry-coverage'), code=303)
                if request.form.get('action') == 'levels':
                    levels = request.form.getlist('course_levels')
                    allowed = level_settings(doc)['course_options']
                    if not levels or any(level not in allowed for level in levels):
                        raise EntryError('Choose one or more configured class levels.')
                    doc['course_levels'] = list(dict.fromkeys(levels))
                    store.save(doc, version())
                    session['level_message'] = 'Class level settings saved. Existing assessments and scoring rules are unchanged.'
                    return redirect(url_for('portability.transfer', class_key=key), code=303)
                store.add_students(key, request.form.get('roster', ''), version())
                return redirect(url_for('entry.class_page', key=key), code=303)
            except EntryError as exc:
                error = str(exc)
        kind = request.args.get('assessment_type', '')
        from .assessment_types import TYPES
        if kind and kind not in TYPES and not any(a.get('assessment_type') == kind for a in doc['assessments']):
            abort(400, description='Unknown assessment type.')
        visible_assessments = [a for a in doc['assessments'] if not kind or a.get('assessment_type', 'assessment') == kind]
        data = as_workbook(store.path(key))
        by_tag = {}
        for tag in data.question_tags:
            by_tag.setdefault(tag.question_id, []).append((tag.category, tag.tag))
        totals = {}
        for result in data.question_results:
            if result.status != 'graded':
                continue
            question = data.questions[result.question_id]
            for category, label in by_tag.get(question.id, []):
                row = totals.setdefault((category, label), dict(score=0, maximum=0, assessments=set()))
                row['score'] += result.score
                row['maximum'] += question.marks
                row['assessments'].add(question.assessment_id)
        from .overview import build_overview, curriculum_groups
        review_data = data
        if kind:
            from .assessment_types import filtered
            review_data = filtered(data, kind)
        review_groups = curriculum_groups(review_data, build_overview(review_data)[1])
        return render_template('class_entry.html', doc=doc, review_groups=review_groups, tag_totals=sorted(totals.items()), math_topics=math_topics, chemistry_topics=chemistry_topics,
                               coverage_message=session.pop('coverage_message', None),
                               visible_assessments=visible_assessments, error=error, draft_message=session.pop('draft_message', None)), 400 if error else 200

    @bp.route('/classes/<key>/curriculum', methods=['GET', 'POST'])
    def curriculum_review(key):
        doc = store.read(key)
        curriculum = doc['profile'].get('curriculum')
        if request.method == 'POST':
            if not curriculum:
                try:
                    doc['profile']['curriculum'] = selected_curriculum(request.form.get('curriculum_id', ''))
                except ValueError as exc:
                    raise EntryError(str(exc)) from exc
            else:
                allowed = node_index(curriculum)
                for item in doc['assessments']:
                    for q in item['questions']:
                        links = request.form.getlist('node-' + q['id'])
                        if any(k not in allowed for k in links):
                            raise EntryError('Choose links from the captured class curriculum.')
                        if links != q.get('curriculum_nodes', []):
                            q.setdefault('curriculum_history', []).append(dict(
                                previous=list(q.get('curriculum_nodes', [])), selected=links,
                                source='teacher', date=datetime.now(timezone.utc).isoformat()))
                        q['curriculum_nodes'] = list(dict.fromkeys(links))
                        q['curriculum_review'] = dict(status='reviewed', source='teacher')
            store.save(doc, version())
            return redirect(url_for('entry.curriculum_review', key=key), code=303)
        return render_template('curriculum_review.html', doc=doc, curriculum=curriculum,
                               nodes=node_index(curriculum or {}), curriculum_tree=tree(curriculum), curricula=catalog().values())

    @bp.route('/classes/<key>/learning', methods=['GET', 'POST'])
    def learning_workspace(key):
        doc = store.read(key)
        session['entered_class'] = key
        data = as_workbook(store.path(key))
        nodes = node_index(data.curriculum or {})
        workspace_path = Config(store.path(key), base_config.output).workspace
        from .learning import completed_tickets
        ticket_rows = []
        # Read completed tickets through learner-scoped views, not answer-key definitions.
        for sid in data.students:
            for ticket in completed_tickets(workspace_path, sid):
                if not any(t['id']=='interactive:'+ticket['ticket_id'] for t in ticket_rows):
                    ticket_rows.append(dict(id='interactive:'+ticket['ticket_id'], title=ticket['title']))
        for ticket in data.exit_tickets:
            if not any(t['id']=='reflection:'+ticket.id for t in ticket_rows):
                ticket_rows.append(dict(id='reflection:'+ticket.id, title=ticket.prompt))
        if request.method == 'POST':
            if request.form.get('action') == 'ticket-links':
                links = {}
                for ticket in ticket_rows:
                    selected = request.form.getlist('ticket-'+ticket['id'])
                    if any(node not in nodes for node in selected):
                        raise EntryError('Choose ticket links from the class curriculum.')
                    links[ticket['id']] = list(dict.fromkeys(selected))
                doc.setdefault('learning', {}).setdefault('ticket_links', {}).update(links)
                store.save(doc, version())
            elif request.form.get('action') == 'remove':
                kind = request.form.get('collection')
                if kind not in {'interventions', 'exams'}:
                    raise EntryError('Choose an existing plan.')
                items = doc.get('learning', {}).get(kind, [])
                item_id = request.form.get('id')
                if not any(i['id']==item_id for i in items):
                    raise EntryError('That plan is no longer available.')
                doc['learning'][kind] = [i for i in items if i['id']!=item_id]
                store.save(doc, version())
            else:
                raw = dict(request.form)
                raw.update(nodes=request.form.getlist('nodes'), students=request.form.getlist('students'))
                save_learning_plan(store, key, version(), raw)
            return redirect(url_for('entry.learning_workspace', key=key), code=303)
        node = request.args.get('node', '')
        skill = request.args.get('skill', '')
        since = request.args.get('since', '')
        skills = sorted({t.category+': '+t.tag for t in data.question_tags})
        if (node and node not in nodes) or (skill and skill not in skills):
            raise EntryError('Select a topic or skill from this class.')
        if since:
            try:
                date.fromisoformat(since)
            except ValueError:
                raise EntryError('Enter a valid evidence start date.') from None
        rows = intervention_rows(data, node, skill, since, workspace_path)
        return render_template('learning_teacher.html', doc=doc, nodes=nodes, skills=skills,
                               rows=rows, selected_node=node, selected_skill=skill, since=since,
                               today=date.today().isoformat(), ticket_rows=ticket_rows)

    @bp.get('/classes/<key>/students/<sid>/next')
    def student_next(key, sid):
        data = as_workbook(store.path(key))
        if sid not in data.students:
            abort(404)
        # Teacher preview is private; shared snapshots contain only this learner's plan.
        return render_template('next_steps.html', plan=next_steps(data, sid), resource_base='/practice/')

    @bp.route('/classes/<key>/assessments/new', methods=['GET', 'POST'])
    @bp.route('/classes/<key>/assessments/<aid>/edit', methods=['GET', 'POST'])
    def edit(key, aid=None):
        doc = store.read(key)
        session['entered_class'] = key
        item = assessment(doc, aid) if aid else dict(name='', date=date.today().isoformat(), description='',
            participants=[s['id'] for s in doc['students']], questions=[dict(number='1', marks='', text='', tags={}, curriculum='')])
        error = None
        form_version = doc['version']
        if request.method == 'POST':
            try:
                form_version = version()
                submitted = payload()
                if isinstance(submitted, dict):
                    item = submitted
                saved = save_assessment(store, key, aid, submitted, form_version)
                return redirect(url_for('entry.scores', key=key, aid=saved, saved='1'), code=303)
            except EntryError as exc:
                error = str(exc)
        return render_template('assessment_entry.html', doc=doc, item=item, aid=aid,
                               form_version=form_version, error=error, curriculum_nodes=node_index(doc['profile'].get('curriculum', {})), curriculum_selection=selection(doc['profile'].get('curriculum', {}))), 400 if error else 200

    @bp.route('/classes/<key>/assessments/<aid>/confidence-correction', methods=['GET', 'POST'])
    def confidence_correction(key, aid):
        from copy import deepcopy
        from .confidence import correct_scored_question
        doc = store.read(key)
        item = assessment(doc, aid)
        qid = request.values.get('question', '')
        question = next((q for q in item['questions'] if q['id'] == qid), None)
        if request.method == 'POST':
            if request.form.get('confirm') != 'archive':
                raise EntryError('Explicitly confirm archiving the scored question and changing totals.')
            correct_scored_question(store, key, aid, qid, version())
            return redirect(url_for('entry.scores', key=key, aid=aid, saved='1'), code=303)
        revised = deepcopy(item)
        revised['questions'] = [q for q in item['questions'] if q['id'] != qid]
        totals = [(student['name'], summary_label(item, student['id']), summary_label(revised, student['id']))
                  for student in score_rows(doc, item)] if question else []
        return render_template('confidence_correction.html', doc=doc, item=item, question=question,
                               previous_maximum=sum(q['marks'] for q in item['questions']),
                               new_maximum=sum(q['marks'] for q in revised['questions']), totals=totals)

    @bp.route('/classes/<key>/assessments/<aid>/scores', methods=['GET', 'POST'])
    def scores(key, aid):
        doc = store.read(key)
        session['entered_class'] = key
        item = assessment(doc, aid)
        students = score_rows(doc, item)
        rows = []
        for student in students:
            row = []
            for q in item['questions']:
                value = item['scores'].get(student['id'], {}).get(q['id'], {'status': 'pending'})
                row.append(f"{value['score']:g}" if value['status'] == 'graded' else
                           (value.get('feedback', '') if value['status'] in {'recorded', 'pending'} else value['status'][0].upper()))
            rows.append(row)
        error, cells = None, {}
        form_version = doc['version']
        if request.method == 'POST':
            try:
                form_version = version()
                submitted = payload()
                if isinstance(submitted, list) and len(submitted) == len(students) and all(isinstance(r, list) and len(r) == len(item['questions']) for r in submitted):
                    rows = submitted
                try:
                    student_order = json.loads(request.form['student_order']) if 'student_order' in request.form else None
                except ValueError as exc:
                    raise EntryError('Invalid student row order. Reload before saving.') from exc
                save_scores(store, key, aid, submitted, form_version,
                    {s['id']: request.form['confidence-' + s['id']] for s in students if 'confidence-' + s['id'] in request.form},
                    student_order=student_order,
                    suggested_grades={s['id']: request.form['grade-' + s['id']] for s in students
                                      if 'grade-' + s['id'] in request.form})
                return redirect(url_for('entry.scores', key=key, aid=aid, saved='1'), code=303)
            except EntryError as exc:
                error, cells = str(exc), exc.cells
        totals = [summary_label(item, s['id']) for s in students]
        return render_template('score_entry.html', doc=doc, item=item, students=students, rows=rows,
                               totals=totals, form_version=form_version, error=error, cells=cells), 400 if error else 200

    app.register_blueprint(bp)
    app.register_error_handler(EntryError, lambda e: (render_template('entry_error.html', error=str(e)), 400))
    return active_config
